"""Brand routes: create a brand (#39), read (#37) and update (#38) its profile, list its posts (#61),
generate posts (#58) and report critic warnings (#76)."""

from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlmodel import delete, select

from app.ai.critic import Violation, find_banned_words
from app.ai.edit_learning import suggest_banned_words
from app.ai.graph.builder import run_post_pipeline, run_text_post_pipeline
from app.core.auth import CurrentUser
from app.core.security import create_access_token
from app.db import SessionDep
from app.models import (
    BannedWord,
    Brand,
    ContentPost,
    PostFormat,
    PostStatus,
    User,
    UserBrandMembership,
)
from app.schemas.auth import Role, TokenResponse
from app.schemas.post_formats import post_title
from app.schemas.text_post import TextPostOutput
from app.services.retrieval import build_rag_context

router = APIRouter(prefix="/brands", tags=["brands"])


class BrandCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Name must not be empty.")
        return value


class BrandCreated(BaseModel):
    id: int


class BrandSummary(BaseModel):
    id: int
    name: str


class BrandProfile(BaseModel):
    id: int
    name: str
    business_type: str | None
    tone: str | None
    audience: str | None
    banned_words: list[str]
    # True for the owner or an admin, so the screen knows to show Save.
    can_edit: bool


class BrandProfileUpdate(BaseModel):
    business_type: str | None = Field(default=None, max_length=100)
    tone: str
    audience: str | None = None
    banned_words: list[str] = Field(default_factory=list)

    @field_validator("tone")
    @classmethod
    def tone_not_empty(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Tone must not be empty.")
        return value

    @field_validator("banned_words")
    @classmethod
    def clean_words(cls, words: list[str]) -> list[str]:
        # Trim, drop empty ones and duplicates, keep the order the owner typed.
        cleaned = dict.fromkeys(w.strip() for w in words if w.strip())
        if any(len(w) > 100 for w in cleaned):
            raise ValueError("Each banned word must be at most 100 characters.")
        return list(cleaned)


def _is_owner(user: User, brand: Brand) -> bool:
    return user.role == Role.ADMIN or brand.owner_user_id == user.id


def can_access_brand(brand: Brand, user: User, session: SessionDep) -> bool:
    """True for an admin, the brand's owner, or a member of the brand."""
    if _is_owner(user, brand):
        return True
    is_member = session.exec(
        select(UserBrandMembership).where(
            UserBrandMembership.user_id == user.id,
            UserBrandMembership.brand_id == brand.id,
        )
    ).first()
    return is_member is not None


def _get_brand_for_member(brand_id: int, user: User, session: SessionDep) -> Brand:
    """The brand, if the user may see it: admin, its owner, or a member. Else 404/403."""
    brand = session.get(Brand, brand_id)
    if brand is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Brand not found.")
    if not can_access_brand(brand, user, session):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="You do not have access to this brand.")
    return brand


def _profile(brand: Brand, user: User) -> BrandProfile:
    return BrandProfile(
        id=brand.id,
        name=brand.name,
        business_type=brand.business_type,
        tone=brand.tone,
        audience=brand.audience,
        banned_words=sorted(w.word for w in brand.banned_words),
        can_edit=_is_owner(user, brand),
    )


@router.get("")
def list_my_brands(user: CurrentUser, session: SessionDep) -> list[BrandSummary]:
    """Brands the current user owns or is a member of, oldest first."""
    member_of = select(UserBrandMembership.brand_id).where(UserBrandMembership.user_id == user.id)
    brands = session.exec(
        select(Brand)
        .where((Brand.owner_user_id == user.id) | Brand.id.in_(member_of))
        .order_by(Brand.id)
    ).all()
    return [BrandSummary(id=b.id, name=b.name) for b in brands]


@router.post("/{brand_id}/switch")
def switch_brand(brand_id: int, user: CurrentUser, session: SessionDep) -> TokenResponse:
    """Make this brand the active one (#106): returns a new token with `brand_id` set.

    A user can belong to many brands; the frontend swaps in this token to change context.
    """
    brand = _get_brand_for_member(brand_id, user, session)
    return TokenResponse(access_token=create_access_token(user.id, user.role, brand_id=brand.id))


@router.post("", status_code=status.HTTP_201_CREATED)
def create_brand(body: BrandCreate, user: CurrentUser, session: SessionDep) -> BrandCreated:
    """Create a brand owned by the current user. Its profile starts empty."""
    if user.role not in (Role.OWNER, Role.ADMIN):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Only brand owners can create brands.")
    brand = Brand(name=body.name, owner_user_id=user.id)
    session.add(brand)
    session.commit()
    session.refresh(brand)
    return BrandCreated(id=brand.id)


@router.get("/{brand_id}/profile")
def get_brand_profile(brand_id: int, user: CurrentUser, session: SessionDep) -> BrandProfile:
    """The brand's voice settings and banned words, for anyone on the brand."""
    return _profile(_get_brand_for_member(brand_id, user, session), user)


@router.put("/{brand_id}/profile")
def update_brand_profile(
    brand_id: int, body: BrandProfileUpdate, user: CurrentUser, session: SessionDep
) -> BrandProfile:
    """Replace the brand's voice settings and banned words. Owner (or admin) only."""
    brand = _get_brand_for_member(brand_id, user, session)
    if not _is_owner(user, brand):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Only the brand owner can edit the profile.")

    brand.business_type = body.business_type
    brand.tone = body.tone
    brand.audience = body.audience
    # Delete first and flush, so re-adding a word that was already there
    # doesn't hit the unique constraint. One commit keeps it all-or-nothing.
    session.exec(delete(BannedWord).where(BannedWord.brand_id == brand_id))
    session.flush()
    session.add_all(BannedWord(brand_id=brand_id, word=w) for w in body.banned_words)
    session.commit()
    session.refresh(brand)
    return _profile(brand, user)


class MemberOut(BaseModel):
    user_id: int
    email: str


class MemberAdd(BaseModel):
    email: str = Field(min_length=3, max_length=254)


def _get_brand_for_owner(brand_id: int, user: User, session: SessionDep) -> Brand:
    brand = _get_brand_for_member(brand_id, user, session)
    if not _is_owner(user, brand):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Only the brand owner can manage the team.")
    return brand


@router.get("/{brand_id}/members")
def list_members(brand_id: int, user: CurrentUser, session: SessionDep) -> list[MemberOut]:
    """The creators on the brand. Owner (or admin) only."""
    _get_brand_for_owner(brand_id, user, session)
    rows = session.exec(
        select(User)
        .join(UserBrandMembership, UserBrandMembership.user_id == User.id)
        .where(UserBrandMembership.brand_id == brand_id)
        .order_by(User.email)
    ).all()
    return [MemberOut(user_id=u.id, email=u.email) for u in rows]


@router.post("/{brand_id}/members", status_code=status.HTTP_201_CREATED)
def add_member(brand_id: int, body: MemberAdd, user: CurrentUser, session: SessionDep) -> MemberOut:
    """Add a registered content creator to the brand, by email. Owner (or admin) only."""
    _get_brand_for_owner(brand_id, user, session)
    creator = session.exec(select(User).where(User.email == body.email.strip().lower())).first()
    if creator is None or creator.role != Role.CREATOR:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No content creator with this email.")
    exists = session.exec(
        select(UserBrandMembership).where(
            UserBrandMembership.user_id == creator.id, UserBrandMembership.brand_id == brand_id
        )
    ).first()
    if exists is None:
        session.add(UserBrandMembership(user_id=creator.id, brand_id=brand_id))
        session.commit()
    return MemberOut(user_id=creator.id, email=creator.email)


@router.delete("/{brand_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(brand_id: int, user_id: int, user: CurrentUser, session: SessionDep) -> None:
    """Remove a creator from the brand. Owner (or admin) only."""
    _get_brand_for_owner(brand_id, user, session)
    session.exec(
        delete(UserBrandMembership).where(
            UserBrandMembership.user_id == user_id, UserBrandMembership.brand_id == brand_id
        )
    )
    session.commit()


class PostSummary(BaseModel):
    id: int
    title: str
    format: PostFormat
    status: PostStatus
    body_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime


def _start_of(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=timezone.utc)


@router.get("/{brand_id}/posts")
def list_brand_posts(
    brand_id: int,
    user: CurrentUser,
    session: SessionDep,
    status_filter: PostStatus | None = Query(default=None, alias="status"),
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[PostSummary]:
    """The brand's posts, last updated first. Dates filter on creation day (UTC), both ends included."""
    _get_brand_for_member(brand_id, user, session)
    query = select(ContentPost).where(ContentPost.brand_id == brand_id)
    if status_filter is not None:
        query = query.where(ContentPost.status == status_filter)
    if date_from is not None:
        query = query.where(ContentPost.created_at >= _start_of(date_from))
    if date_to is not None:
        query = query.where(ContentPost.created_at < _start_of(date_to + timedelta(days=1)))
    posts = session.exec(
        query.order_by(ContentPost.updated_at.desc(), ContentPost.id.desc()).offset(offset).limit(limit)
    ).all()
    return [PostSummary.model_validate(p, from_attributes=True) for p in posts]


class GenerateTextRequest(BaseModel):
    brief: str = Field(min_length=1, max_length=2000)

    @field_validator("brief")
    @classmethod
    def strip_brief(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Brief must not be empty.")
        return value


class GeneratedPost(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": 12,
                "status": "draft",
                "text_post": {"hook": "Smell that?", "body": "Cheap challah, fresh at 7am.", "cta": "Order by Thursday."},
                "warnings": [{"word": "cheap", "field": "body"}],
            }
        }
    )

    id: int
    # approved when the brand owner made it (#88), else draft.
    status: PostStatus
    text_post: TextPostOutput
    warnings: list[Violation]


class GenerateRequest(GenerateTextRequest):
    format: PostFormat = PostFormat.TEXT


class GeneratedAnyPost(BaseModel):
    id: int
    status: PostStatus
    format: PostFormat
    post: dict[str, Any]  # shape per format, see app/schemas/post_formats.py
    # False when the last retry still failed review; the draft is saved anyway for a human to fix.
    critic_passed: bool
    critic_feedback: list[str]
    attempts: int
    warnings: list[Violation]


def _brand_info(brand: Brand) -> dict[str, Any]:
    return {
        "name": brand.name,
        "business_type": brand.business_type or "",
        "tone": brand.tone or "",
        "audience": brand.audience or "",
        "banned_words": sorted(w.word for w in brand.banned_words),
    }


def _save_generated(session: SessionDep, brand: Brand, user: User, post_format: PostFormat, body: dict) -> ContentPost:
    """A post by the brand owner is approved right away (#88); everyone else gets a draft."""
    post = ContentPost(
        brand_id=brand.id,
        author_id=user.id,
        format=post_format,
        title=post_title(body),
        body_json=body,
        status=PostStatus.APPROVED if brand.owner_user_id == user.id else PostStatus.DRAFT,
    )
    session.add(post)
    session.commit()
    session.refresh(post)
    return post


AI_TIMEOUT = HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, detail="The AI did not answer in time. Try again.")


def _banned_warnings(brand: Brand, post: Any) -> list[Violation]:
    return find_banned_words(post, sorted(w.word for w in brand.banned_words))


def _reject_if_strict(strict: bool, warnings: list[Violation]) -> None:
    if strict and warnings:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"message": "The generated post contains banned words.", "warnings": [w.model_dump() for w in warnings]},
        )


@router.post("/{brand_id}/generate/text", status_code=status.HTTP_201_CREATED)
def generate_text_post(
    brand_id: int,
    body: GenerateTextRequest,
    user: CurrentUser,
    session: SessionDep,
    strict: bool = Query(default=False, description="Reject a post that contains banned words (422) instead of saving it."),
) -> GeneratedPost:
    """Generate a text post (Researcher -> Creator -> Critic, with RAG) and save it. Any brand member.

    Kept for the current New Post screen; POST /brands/{id}/generate does every format.
    """
    brand = _get_brand_for_member(brand_id, user, session)
    try:
        # shortcut: runs inside the request (several Gemini calls); move to a background job if users wait too long.
        rag_context = build_rag_context(session, brand.id, body.brief)
        text_post = run_text_post_pipeline(body.brief, _brand_info(brand), rag_context=rag_context)
    except TimeoutError:
        raise AI_TIMEOUT
    warnings = _banned_warnings(brand, text_post)
    _reject_if_strict(strict, warnings)
    post = _save_generated(session, brand, user, PostFormat.TEXT, text_post)
    return GeneratedPost(id=post.id, status=post.status, text_post=text_post, warnings=warnings)


@router.post("/{brand_id}/generate", status_code=status.HTTP_201_CREATED)
def generate_post(
    brand_id: int,
    body: GenerateRequest,
    user: CurrentUser,
    session: SessionDep,
    strict: bool = Query(default=False, description="Reject a post that contains banned words (422) instead of saving it."),
) -> GeneratedAnyPost:
    """Generate a text, carousel, image or reel post and save it. Any brand member.

    The Creator sees the brand's most similar past posts (RAG). The Critic checks lengths, CTA,
    banned words and quality; a failed draft is rewritten up to 2 times.
    """
    brand = _get_brand_for_member(brand_id, user, session)
    try:
        rag_context = build_rag_context(session, brand.id, body.brief)
        state = run_post_pipeline(body.brief, _brand_info(brand), body.format.value, rag_context=rag_context)
    except TimeoutError:
        raise AI_TIMEOUT
    warnings = _banned_warnings(brand, state["post"])
    _reject_if_strict(strict, warnings)
    post = _save_generated(session, brand, user, body.format, state["post"])
    return GeneratedAnyPost(
        id=post.id,
        status=post.status,
        format=post.format,
        post=state["post"],
        critic_passed=state.get("critic_passed", False),
        critic_feedback=state.get("critic_feedback") or [],
        attempts=state.get("attempts", 1),
        warnings=warnings,
    )


class BannedWordSuggestionRequest(BaseModel):
    before: dict[str, Any] = Field(description="The AI draft as generated")
    after: dict[str, Any] = Field(description="The same post after the user edited it")


class BannedWordSuggestions(BaseModel):
    suggestions: list[str]


@router.post("/{brand_id}/banned-words/suggestions")
def suggest_banned_words_from_edit(
    brand_id: int, body: BannedWordSuggestionRequest, user: CurrentUser, session: SessionDep
) -> BannedWordSuggestions:
    """Words the user deleted from an AI draft, as banned-word candidates (#109). Owner (or admin) only.

    Nothing is saved: the owner adds the ones they want through PUT /brands/{id}/profile.
    """
    brand = _get_brand_for_member(brand_id, user, session)
    if not _is_owner(user, brand):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Only the brand owner can edit banned words.")
    words = suggest_banned_words(body.before, body.after, (w.word for w in brand.banned_words))
    return BannedWordSuggestions(suggestions=words)
