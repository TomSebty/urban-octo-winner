"""Past-posts upload (#44, #45): the brand owner uploads a CSV or Excel file of posts the brand
already published. Valid rows are saved as PastPost rows; the response says what was skipped and why.

The file checks themselves live in app/services/ingest.py. See docs/INGEST.md for the file format.
"""

import logging
import threading
from collections import Counter

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field
from sqlalchemy import Engine
from sqlmodel import Session, select

from app.core.auth import CurrentUser
from app.db import SessionDep
from app.models import Brand, PastPost
from app.routes.brands import _get_brand_for_member, _is_owner
from app.services.ingest import (
    FileFormat,
    IngestFileError,
    IngestSettings,
    RowIssue,
    check_rows,
    file_too_large,
    parse_file,
)

logger = logging.getLogger(__name__)

# "Payload too large". Written as a number because Starlette renamed its constant for it.
HTTP_413_TOO_LARGE = 413

# Reading a file is pure computing, and Python runs only one such thread at a time anyway.
# Letting one upload read at a time keeps the rest of the API quick when several arrive together.
_one_file_at_a_time = threading.Lock()

MAX_FILE_BYTES = IngestSettings().max_file_bytes
# The file plus the multipart wrapping around it (boundaries, the part's headers).
MAX_REQUEST_BYTES = MAX_FILE_BYTES + 64 * 1024


def embed_after_upload(bind: Engine, brand_id: int) -> None:
    """Background task: embed the new past posts so RAG can use them (#47/#48).

    Runs after the response is sent. A failure only means no examples yet; retry with
    `python -m app.cli embed-posts <brand_id>`.
    """
    from app.services.embedding_service import (
        embed_missing_past_posts,  # loads the Gemini client
    )

    try:
        with Session(bind) as session:
            count = embed_missing_past_posts(session, brand_id)
        logger.info("Embedded %s past posts for brand %s", count, brand_id)
    except Exception:
        logger.exception("Embedding past posts for brand %s failed", brand_id)


def _too_large(exc: IngestFileError) -> HTTPException:
    return HTTPException(HTTP_413_TOO_LARGE, detail={"code": exc.code, "message": exc.message})


class _SizeLimitedRequest(Request):
    """A request that stops reading its body once it is larger than an upload may be."""

    async def stream(self):
        received = 0
        async for chunk in super().stream():
            received += len(chunk)
            if received > MAX_REQUEST_BYTES:
                raise _too_large(file_too_large(MAX_FILE_BYTES))
            yield chunk


class _SizeLimitedRoute(APIRoute):
    """FastAPI reads the whole request body before it runs a route or even its login check.
    So the size limit sits here, on the stream itself: an oversized upload is refused while
    it arrives, whoever sends it, instead of first being stored in full."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def limited_handler(request: Request):
            return await handler(_SizeLimitedRequest(request.scope, request.receive))

        return limited_handler


router = APIRouter(prefix="/brands", tags=["ingest"], route_class=_SizeLimitedRoute)

# A file can have thousands of skipped rows; the screen only needs the first ones.
# The per-reason counts in `skipped` always cover the whole file.
MAX_ISSUES_RETURNED = 200
LEAST_INTERESTING = "already_uploaded"


class SkippedCounts(BaseModel):
    empty_text: int = 0
    too_long: int = 0
    extra_cells: int = 0
    duplicate: int = 0
    already_uploaded: int = 0


class IngestResult(BaseModel):
    file_format: FileFormat
    total_rows: int = Field(description="Data rows found in the file. Blank lines are not counted.")
    inserted: int = Field(description="Rows saved as the brand's past posts.")
    skipped: SkippedCounts = Field(description="Rows that were not saved, per reason.")
    issues: list[RowIssue] = Field(
        description=f"The skipped rows, at most {MAX_ISSUES_RETURNED}. Rows the brand already has come last."
    )
    issues_truncated: bool = Field(
        description="True when the file has more skipped rows than `issues` lists."
    )
    rejected: bool = Field(
        description="Only with strict=true: a row had a blocking issue, so nothing was saved."
    )


@router.post(
    "/{brand_id}/ingest/csv",
    responses={
        400: {"description": "The file can't be used. `detail` is `{code, message}`."},
        413: {"description": "The file is too large. Same `detail`, with code `file_too_large`."},
    },
)
def upload_past_posts(
    brand_id: int,
    user: CurrentUser,
    session: SessionDep,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(description="CSV or Excel (.xlsx) file with a column named `text`."),
    strict: bool = Query(
        default=False,
        description="Save nothing if any row has a blocking issue: a post that is too long, "
        "or a CSV row that a comma split into too many cells.",
    ),
) -> IngestResult:
    """Upload the brand's past posts from a CSV or Excel (.xlsx) file. Owner (or admin) only.

    The file needs a column named `text`; the other columns are kept with each post.
    Rows with empty text, rows repeated in the file and posts the brand already has are
    skipped, so uploading the same file again adds nothing.

    Limits: 5 MB, 5000 posts per file, 5000 characters per post.
    """
    brand = _get_brand_for_member(brand_id, user, session)
    if not _is_owner(user, brand):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Only the brand owner can upload past posts.")

    settings = IngestSettings(reject_on_errors=strict)
    data = file.file.read(settings.max_file_bytes + 1)
    user_id = user.id
    # Reading a large file takes a second or two of pure computing. The checks above opened a
    # transaction; ending it here gives the database connection back for that time.
    session.commit()
    try:
        with _one_file_at_a_time:
            parsed = parse_file(data, file.filename, settings)
    except IngestFileError as exc:
        if exc.code == "file_too_large":
            raise _too_large(exc) from exc
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail={"code": exc.code, "message": exc.message}
        ) from exc

    # Hold the brand's row until the commit, so two uploads for one brand run one after the other.
    # Otherwise both could miss each other's rows and save the same posts twice.
    # key_share=True is Postgres's FOR NO KEY UPDATE: it makes a second upload wait, but does not
    # block others from adding rows that point at the brand (a new post, a banned word).
    brand_row = select(Brand.id).where(Brand.id == brand_id).with_for_update(key_share=True)
    if session.exec(brand_row).first() is None:  # deleted while the file was being read
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Brand not found.")
    # shortcut: compares against every post text the brand has; fine for the thousands we expect.
    existing_texts = session.exec(select(PastPost.text).where(PastPost.brand_id == brand_id)).all()
    report = check_rows(parsed, settings, existing_texts=existing_texts)

    # One commit, so a file is saved whole or not at all.
    session.add_all(
        PastPost(brand_id=brand_id, text=row.text, source_row=row.row_number, extra_fields=row.metadata)
        for row in report.rows_to_insert
    )
    session.commit()

    inserted = len(report.rows_to_insert)
    if inserted:
        background_tasks.add_task(embed_after_upload, session.get_bind(), brand_id)
    # Uploading a growing export again skips most of its rows as already uploaded. Those go last
    # (the sort is stable, so each group keeps its row order), where the cut cannot hide a real problem.
    issues = sorted(report.issues, key=lambda issue: issue.code == LEAST_INTERESTING)
    logger.info(
        "User %s uploaded past posts for brand %s: %s rows, %s saved",
        user_id,
        brand_id,
        report.total_rows,
        inserted,
    )
    return IngestResult(
        file_format=report.file_format,
        total_rows=report.total_rows,
        inserted=inserted,
        skipped=SkippedCounts(**Counter(issue.code for issue in report.issues)),
        issues=issues[:MAX_ISSUES_RETURNED],
        issues_truncated=len(issues) > MAX_ISSUES_RETURNED,
        rejected=report.rejected,
    )
