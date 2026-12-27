"""Tests for the brand routes (create, profile, posts list), with an in-memory SQLite DB."""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.security import create_access_token
from app.db import get_session
from app.main import app
from app.models import BannedWord, Brand, ContentPost, PostStatus, User, UserBrandMembership
from app.schemas.auth import Role

SECRET = "test-secret-that-is-at-least-32-bytes-long"


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def client(session):
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


def make_user(session, email: str, role: Role) -> User:
    user = User(email=email, hashed_password="x", role=role)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def auth(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}


@pytest.fixture
def owner(session):
    return make_user(session, "owner@example.com", Role.OWNER)


@pytest.fixture
def brand(session, owner):
    brand = Brand(name="Cafe Dana", owner_user_id=owner.id)
    session.add(brand)
    session.commit()
    session.refresh(brand)
    return brand


PROFILE = {
    "business_type": "Bakery",
    "tone": "Warm and playful",
    "audience": "Young families",
    "banned_words": ["cheap", " זול ", "cheap", ""],
}


def test_owner_creates_brand_with_empty_profile(client, owner):
    response = client.post("/brands", json={"name": "  My Bakery "}, headers=auth(owner))
    assert response.status_code == 201
    brand_id = response.json()["id"]

    profile = client.get(f"/brands/{brand_id}/profile", headers=auth(owner)).json()
    assert profile["name"] == "My Bakery"
    assert profile["tone"] is None
    assert profile["banned_words"] == []


def test_creator_cannot_create_brand(client, session):
    creator = make_user(session, "c@example.com", Role.CREATOR)
    response = client.post("/brands", json={"name": "X"}, headers=auth(creator))
    assert response.status_code == 403


@pytest.mark.parametrize("name", ["", "   ", "x" * 101])
def test_brand_name_is_validated(client, owner, name):
    response = client.post("/brands", json={"name": name}, headers=auth(owner))
    assert response.status_code == 422


def test_owner_updates_profile_and_it_persists(client, owner, brand):
    response = client.put(f"/brands/{brand.id}/profile", json=PROFILE, headers=auth(owner))
    assert response.status_code == 200

    profile = client.get(f"/brands/{brand.id}/profile", headers=auth(owner)).json()
    assert profile["tone"] == "Warm and playful"
    assert profile["banned_words"] == sorted(["cheap", "זול"])


def test_update_replaces_banned_words_even_when_one_repeats(client, owner, brand):
    client.put(f"/brands/{brand.id}/profile", json=PROFILE, headers=auth(owner))
    new = {**PROFILE, "banned_words": ["cheap", "sale"]}
    response = client.put(f"/brands/{brand.id}/profile", json=new, headers=auth(owner))
    assert response.status_code == 200
    assert response.json()["banned_words"] == ["cheap", "sale"]


def test_empty_tone_is_rejected(client, owner, brand):
    response = client.put(
        f"/brands/{brand.id}/profile", json={**PROFILE, "tone": "  "}, headers=auth(owner)
    )
    assert response.status_code == 422


def test_member_creator_can_read_but_not_update(client, session, brand):
    creator = make_user(session, "c@example.com", Role.CREATOR)
    session.add(UserBrandMembership(user_id=creator.id, brand_id=brand.id))
    session.commit()

    assert client.get(f"/brands/{brand.id}/profile", headers=auth(creator)).status_code == 200
    response = client.put(f"/brands/{brand.id}/profile", json=PROFILE, headers=auth(creator))
    assert response.status_code == 403


def test_outsider_gets_403_and_missing_brand_404(client, session, brand):
    stranger = make_user(session, "s@example.com", Role.OWNER)
    assert client.get(f"/brands/{brand.id}/profile", headers=auth(stranger)).status_code == 403
    assert client.get("/brands/999/profile", headers=auth(stranger)).status_code == 404


def test_list_my_brands_shows_owned_and_member_brands_only(client, session, owner, brand):
    creator = make_user(session, "c@example.com", Role.CREATOR)
    other_owner = make_user(session, "o2@example.com", Role.OWNER)
    session.add(Brand(name="Not mine", owner_user_id=other_owner.id))
    session.add(UserBrandMembership(user_id=creator.id, brand_id=brand.id))
    session.commit()

    assert client.get("/brands", headers=auth(owner)).json() == [{"id": brand.id, "name": "Cafe Dana"}]
    assert client.get("/brands", headers=auth(creator)).json() == [{"id": brand.id, "name": "Cafe Dana"}]


def test_can_edit_is_true_for_owner_only(client, session, owner, brand):
    creator = make_user(session, "c@example.com", Role.CREATOR)
    session.add(UserBrandMembership(user_id=creator.id, brand_id=brand.id))
    session.commit()

    assert client.get(f"/brands/{brand.id}/profile", headers=auth(owner)).json()["can_edit"] is True
    assert client.get(f"/brands/{brand.id}/profile", headers=auth(creator)).json()["can_edit"] is False


def test_no_token_is_401(client, brand):
    assert client.get(f"/brands/{brand.id}/profile").status_code == 401

def add_post(session, brand, title, status=PostStatus.DRAFT, created="2026-12-01", updated="2026-12-01"):
    post = ContentPost(
        brand_id=brand.id,
        title=title,
        status=status,
        body_json={"hook": "h", "body": "b", "cta": "c"},
        created_at=datetime.fromisoformat(created).replace(tzinfo=timezone.utc),
        updated_at=datetime.fromisoformat(updated).replace(tzinfo=timezone.utc),
    )
    session.add(post)
    session.commit()


def test_posts_list_newest_update_first_with_filters(client, session, owner, brand):
    add_post(session, brand, "old", created="2026-11-01", updated="2026-11-01")
    add_post(session, brand, "approved", status=PostStatus.APPROVED, created="2026-12-02", updated="2026-12-05")
    add_post(session, brand, "recent", created="2026-12-03", updated="2026-12-04")

    titles = lambda r: [p["title"] for p in r.json()]
    url = f"/brands/{brand.id}/posts"
    assert titles(client.get(url, headers=auth(owner))) == ["approved", "recent", "old"]
    assert titles(client.get(url, params={"status": "draft"}, headers=auth(owner))) == ["recent", "old"]
    # date_to is inclusive: a post created on 2026-12-02 counts.
    assert titles(client.get(url, params={"date_from": "2026-12-01", "date_to": "2026-12-02"}, headers=auth(owner))) == ["approved"]
    assert titles(client.get(url, params={"limit": 1, "offset": 1}, headers=auth(owner))) == ["recent"]


def test_posts_list_is_for_brand_members_only(client, session, brand):
    outsider = make_user(session, "outsider@example.com", Role.CREATOR)
    assert client.get(f"/brands/{brand.id}/posts", headers=auth(outsider)).status_code == 403

POST_OUT = {"hook": "Smell that?", "body": "Challah at 7am.", "cta": "Order by Thursday."}


def test_owner_generates_an_approved_post_and_passes_the_brand(client, session, owner, brand, monkeypatch):
    calls = []
    monkeypatch.setattr(
        "app.routes.brands.run_text_post_pipeline", lambda brief, info, **_: calls.append((brief, info)) or POST_OUT
    )
    brand.tone = "Warm"
    session.add(brand)
    session.commit()

    r = client.post(f"/brands/{brand.id}/generate/text", json={"brief": "  Friday challah "}, headers=auth(owner))

    assert r.status_code == 201
    assert r.json()["text_post"] == POST_OUT
    assert r.json()["status"] == "approved"
    assert calls == [("Friday challah", {"name": "Cafe Dana", "business_type": "", "tone": "Warm", "audience": "", "banned_words": []})]
    post = session.get(ContentPost, r.json()["id"])
    # The owner's own post skips the approval queue (#88).
    assert (post.title, post.status, post.author_id, post.body_json) == ("Smell that?", PostStatus.APPROVED, owner.id, POST_OUT)


def test_generate_passes_the_brands_rag_examples(client, owner, brand, monkeypatch):
    calls = []
    monkeypatch.setattr("app.routes.brands.build_rag_context", lambda session, brand_id, brief: f"1. past post of {brand_id}")
    monkeypatch.setattr(
        "app.routes.brands.run_text_post_pipeline",
        lambda brief, info, rag_context: calls.append(rag_context) or POST_OUT,
    )
    r = client.post(f"/brands/{brand.id}/generate/text", json={"brief": "Friday challah"}, headers=auth(owner))
    assert r.status_code == 201
    assert calls == [f"1. past post of {brand.id}"]


def test_creator_generates_a_draft(client, session, brand, monkeypatch):
    monkeypatch.setattr("app.routes.brands.run_text_post_pipeline", lambda brief, info, **_: POST_OUT)
    creator = make_user(session, "creator@example.com", Role.CREATOR)
    session.add(UserBrandMembership(user_id=creator.id, brand_id=brand.id))
    session.commit()

    r = client.post(f"/brands/{brand.id}/generate/text", json={"brief": "Friday challah"}, headers=auth(creator))

    assert r.status_code == 201
    assert r.json()["status"] == "draft"
    post = session.get(ContentPost, r.json()["id"])
    assert (post.status, post.author_id) == (PostStatus.DRAFT, creator.id)


def test_admin_generates_a_draft(client, session, brand, monkeypatch):
    # An admin can see every brand but is not its owner, so their post still needs approval.
    monkeypatch.setattr("app.routes.brands.run_text_post_pipeline", lambda brief, info, **_: POST_OUT)
    admin = make_user(session, "admin@example.com", Role.ADMIN)

    r = client.post(f"/brands/{brand.id}/generate/text", json={"brief": "Friday challah"}, headers=auth(admin))

    assert r.status_code == 201
    assert r.json()["status"] == "draft"


def test_generate_timeout_returns_504_and_saves_nothing(client, session, owner, brand, monkeypatch):
    def too_slow(brief, info, **_):
        raise TimeoutError("slow")

    monkeypatch.setattr("app.routes.brands.run_text_post_pipeline", too_slow)
    r = client.post(f"/brands/{brand.id}/generate/text", json={"brief": "x"}, headers=auth(owner))
    assert r.status_code == 504
    assert client.get(f"/brands/{brand.id}/posts", headers=auth(owner)).json() == []


# --- Critic warnings (#76) ---


def ban(session, brand, *words):
    session.add_all(BannedWord(brand_id=brand.id, word=w) for w in words)
    session.commit()


def fake_text_pipeline(brief, info, **_):
    return POST_OUT


@pytest.mark.parametrize("strict", [False, True])
def test_clean_post_has_no_warnings_and_is_saved(client, session, owner, brand, monkeypatch, strict):
    monkeypatch.setattr("app.routes.brands.run_text_post_pipeline", fake_text_pipeline)
    ban(session, brand, "cheap")
    r = client.post(
        f"/brands/{brand.id}/generate/text", params={"strict": strict}, json={"brief": "x"}, headers=auth(owner)
    )
    assert r.status_code == 201
    assert r.json()["warnings"] == []
    assert session.get(ContentPost, r.json()["id"]) is not None


def test_banned_words_are_returned_as_warnings_and_post_is_saved(client, session, owner, brand, monkeypatch):
    monkeypatch.setattr("app.routes.brands.run_text_post_pipeline", fake_text_pipeline)
    ban(session, brand, "thursday", "CHALLAH")
    r = client.post(f"/brands/{brand.id}/generate/text", json={"brief": "x"}, headers=auth(owner))
    assert r.status_code == 201
    assert r.json()["warnings"] == [{"word": "CHALLAH", "field": "body"}, {"word": "thursday", "field": "cta"}]


def test_strict_rejects_banned_words_and_saves_nothing(client, session, owner, brand, monkeypatch):
    monkeypatch.setattr("app.routes.brands.run_text_post_pipeline", fake_text_pipeline)
    ban(session, brand, "challah")
    r = client.post(
        f"/brands/{brand.id}/generate/text", params={"strict": True}, json={"brief": "x"}, headers=auth(owner)
    )
    assert r.status_code == 422
    assert r.json()["detail"]["warnings"] == [{"word": "challah", "field": "body"}]
    assert session.exec(select(ContentPost)).all() == []


def test_another_brands_banned_words_do_not_count(client, session, owner, brand, monkeypatch):
    monkeypatch.setattr("app.routes.brands.run_text_post_pipeline", fake_text_pipeline)
    other = Brand(name="Other", owner_user_id=owner.id)
    session.add(other)
    session.commit()
    ban(session, other, "challah")
    r = client.post(f"/brands/{brand.id}/generate/text", json={"brief": "x"}, headers=auth(owner))
    assert r.json()["warnings"] == []


def test_generate_rejects_blank_brief_and_outsiders(client, session, owner, brand):
    assert client.post(f"/brands/{brand.id}/generate/text", json={"brief": "   "}, headers=auth(owner)).status_code == 422
    outsider = make_user(session, "outsider@example.com", Role.CREATOR)
    assert client.post(f"/brands/{brand.id}/generate/text", json={"brief": "x"}, headers=auth(outsider)).status_code == 403


# --- Sign-up and team (#26) ---


def test_register_then_login_and_me(client):
    r = client.post("/auth/register", json={"email": " New@Example.com ", "password": "longenough", "role": "creator"})
    assert r.status_code == 201
    assert r.json()["email"] == "new@example.com" and "hashed_password" not in r.json()
    again = client.post("/auth/register", json={"email": "new@example.com", "password": "longenough", "role": "owner"})
    assert again.status_code == 409
    token = client.post("/auth/login", json={"email": "NEW@example.com", "password": "longenough"}).json()["access_token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["role"] == "creator"


@pytest.mark.parametrize(
    "body",
    [
        {"email": "a@b.co", "password": "short", "role": "owner"},
        {"email": "not-an-email", "password": "longenough", "role": "owner"},
        {"email": "a@b.co", "password": "longenough", "role": "admin"},
    ],
)
def test_register_rejects_bad_input_and_admin(client, body):
    assert client.post("/auth/register", json=body).status_code == 422


def test_owner_adds_lists_and_removes_creator(client, session, owner, brand):
    creator = make_user(session, "Creator@example.com".lower(), Role.CREATOR)
    url = f"/brands/{brand.id}/members"
    assert client.post(url, json={"email": "CREATOR@example.com"}, headers=auth(owner)).status_code == 201
    assert client.post(url, json={"email": "creator@example.com"}, headers=auth(owner)).status_code == 201
    assert client.get(url, headers=auth(owner)).json() == [{"user_id": creator.id, "email": "creator@example.com"}]
    # Now the creator sees the brand.
    assert [b["id"] for b in client.get("/brands", headers=auth(creator)).json()] == [brand.id]
    assert client.delete(f"{url}/{creator.id}", headers=auth(owner)).status_code == 204
    assert client.get("/brands", headers=auth(creator)).json() == []


def test_only_owner_manages_team_and_only_creators_can_join(client, session, owner, brand):
    creator = make_user(session, "c@example.com", Role.CREATOR)
    other_owner = make_user(session, "o2@example.com", Role.OWNER)
    url = f"/brands/{brand.id}/members"
    assert client.post(url, json={"email": "o2@example.com"}, headers=auth(owner)).status_code == 404
    assert client.post(url, json={"email": "nobody@example.com"}, headers=auth(owner)).status_code == 404
    client.post(url, json={"email": "c@example.com"}, headers=auth(owner))
    assert client.get(url, headers=auth(creator)).status_code == 403
    assert client.post(url, json={"email": "c@example.com"}, headers=auth(other_owner)).status_code == 403


# --- Post detail (#116) ---


def test_post_detail_for_brand_members_only(client, session, owner, brand):
    add_post(session, brand, "Hello")
    post = session.exec(select(ContentPost)).one()
    post.author_id = owner.id
    session.commit()
    r = client.get(f"/posts/{post.id}", headers=auth(owner))
    assert r.status_code == 200
    assert r.json()["body_json"] == {"hook": "h", "body": "b", "cta": "c"}
    assert r.json()["author_email"] == "owner@example.com" and r.json()["status"] == "draft"
    outsider = make_user(session, "out@example.com", Role.CREATOR)
    assert client.get(f"/posts/{post.id}", headers=auth(outsider)).status_code == 403
    assert client.get("/posts/9999", headers=auth(owner)).status_code == 404


# --- Any-format generation (#66, #75), AI edit (#77), edit learning (#109), image stub (#113) ---
from app.models import PostFormat  # noqa: E402

CAROUSEL = {"hook": "How challah is made", "slides": [{"headline": "Flour", "text": "We start at 5."}], "cta": "Pre-order"}


def test_generate_any_format_saves_the_post_and_critic_result(client, session, owner, brand, monkeypatch):
    calls = []

    def fake_pipeline(brief, info, post_type, rag_context=""):
        calls.append(post_type)
        return {"post": CAROUSEL, "critic_passed": True, "critic_feedback": [], "attempts": 2}

    monkeypatch.setattr("app.routes.brands.run_post_pipeline", fake_pipeline)
    r = client.post(f"/brands/{brand.id}/generate", json={"brief": "Challah steps", "format": "carousel"}, headers=auth(owner))

    assert r.status_code == 201, r.text
    assert calls == ["carousel"]
    assert (r.json()["format"], r.json()["post"], r.json()["attempts"], r.json()["critic_passed"], r.json()["warnings"]) == (
        "carousel", CAROUSEL, 2, True, [],
    )
    post = session.get(ContentPost, r.json()["id"])
    assert (post.format, post.title, post.body_json) == (PostFormat.CAROUSEL, "How challah is made", CAROUSEL)


def test_generate_any_format_rejects_unknown_format(client, owner, brand):
    r = client.post(f"/brands/{brand.id}/generate", json={"brief": "x", "format": "story"}, headers=auth(owner))
    assert r.status_code == 422


def make_draft(session, brand, author, fmt=PostFormat.TEXT, body=None, status=PostStatus.DRAFT):
    post = ContentPost(brand_id=brand.id, author_id=author.id, title="h", status=status, format=fmt,
                       body_json=body or {"hook": "h", "body": "b", "cta": "c"})
    session.add(post)
    session.commit()
    return post


def test_edit_ai_rewrites_the_draft(client, session, owner, brand, monkeypatch):
    calls = []
    new = {"hook": "Shorter hook", "body": "Short body", "cta": "Go"}
    monkeypatch.setattr("app.routes.posts.edit_post", lambda body, fmt, instruction, info: calls.append(instruction) or new)
    post = make_draft(session, brand, owner)

    r = client.post(f"/posts/{post.id}/edit-ai", json={"action": "shorter"}, headers=auth(owner))
    assert r.status_code == 200, r.text
    assert "shorter" in calls[0]
    session.refresh(post)
    assert (post.title, post.body_json) == ("Shorter hook", new)

    r = client.post(f"/posts/{post.id}/edit-ai", json={"action": "custom", "custom_prompt": "Mention Friday"}, headers=auth(owner))
    assert r.status_code == 200 and calls[1] == "Mention Friday"


def test_edit_ai_guards(client, session, owner, brand, monkeypatch):
    monkeypatch.setattr("app.routes.posts.edit_post", lambda *a: (_ for _ in ()).throw(TimeoutError()))
    post = make_draft(session, brand, owner)
    url = f"/posts/{post.id}/edit-ai"
    assert client.post(url, json={"action": "custom"}, headers=auth(owner)).status_code == 422
    assert client.post(url, json={"action": "shorter"}, headers=auth(owner)).status_code == 504

    creator = make_user(session, "creator@example.com", Role.CREATOR)
    session.add(UserBrandMembership(user_id=creator.id, brand_id=brand.id))
    session.commit()
    assert client.post(url, json={"action": "shorter"}, headers=auth(creator)).status_code == 403

    approved = make_draft(session, brand, owner, status=PostStatus.APPROVED)
    assert client.post(f"/posts/{approved.id}/edit-ai", json={"action": "shorter"}, headers=auth(owner)).status_code == 409


def test_banned_word_suggestions_are_owner_only_and_skip_existing(client, session, owner, brand):
    client.put(f"/brands/{brand.id}/profile", json={"tone": "Warm", "banned_words": ["sale"]}, headers=auth(owner))
    body = {"before": {"body": "Cheap cheap sale bread"}, "after": {"body": "Fresh bread"}}

    r = client.post(f"/brands/{brand.id}/banned-words/suggestions", json=body, headers=auth(owner))
    assert r.status_code == 200 and r.json() == {"suggestions": ["cheap"]}

    creator = make_user(session, "creator@example.com", Role.CREATOR)
    session.add(UserBrandMembership(user_id=creator.id, brand_id=brand.id))
    session.commit()
    assert client.post(f"/brands/{brand.id}/banned-words/suggestions", json=body, headers=auth(creator)).status_code == 403


def test_generate_image_stub(client, session, owner, brand, monkeypatch):
    image = make_draft(session, brand, owner, PostFormat.IMAGE, {"image_prompt": "Golden challah", "caption": "c"})
    text = make_draft(session, brand, owner)
    url = f"/posts/{image.id}/generate-image"

    monkeypatch.delenv("IMAGE_GENERATION_ENABLED", raising=False)
    assert client.post(url, headers=auth(owner)).status_code == 501
    monkeypatch.setenv("IMAGE_GENERATION_ENABLED", "true")
    r = client.post(url, headers=auth(owner))
    assert r.status_code == 200 and r.json()["prompt"] == "Golden challah"
    assert r.json()["image_url"].startswith("https://placehold.co/")
    assert client.post(f"/posts/{text.id}/generate-image", headers=auth(owner)).status_code == 409
