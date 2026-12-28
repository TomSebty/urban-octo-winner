"""Embedding service (#47): turn a brand's past posts into vectors with Gemini.

    count = embed_missing_past_posts(session, brand_id)   # after an upload
    vector = embed_query("Friday challah")                 # for retrieval

Pass `embedder=` (anything with `embed_documents(texts, task_type=..., batch_size=...)`)
to run without Gemini in tests.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from typing import Any, TypeVar

from langchain_google_genai import GoogleGenerativeAIEmbeddings
from sqlmodel import Session, select

from app.ai.graph.llm import call_with_timeout, gemini_timeout_sec, prefer_ipv4
from app.models import PastPost, PostEmbedding
from app.models.post_embedding import EMBEDDING_DIM

DEFAULT_EMBED_MODEL = "models/gemini-embedding-001"
BATCH_SIZE = 100  # Gemini's max texts per batch request
RATE_LIMIT_ATTEMPTS = 5

T = TypeVar("T")


def make_embedder() -> GoogleGenerativeAIEmbeddings:
    prefer_ipv4()
    return GoogleGenerativeAIEmbeddings(
        model=os.getenv("GEMINI_EMBED_MODEL", DEFAULT_EMBED_MODEL),
        api_key=os.getenv("GEMINI_API_KEY"),
        output_dimensionality=EMBEDDING_DIM,
    )


def _is_rate_limited(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "429" in text or "resource_exhausted" in text or "resource exhausted" in text


def _with_backoff(fn: Callable[[], T]) -> T:
    """Retry on Gemini rate limits (429), waiting 1s, 2s, 4s, 8s between tries."""
    for attempt in range(RATE_LIMIT_ATTEMPTS):
        try:
            return fn()
        except Exception as exc:
            if attempt == RATE_LIMIT_ATTEMPTS - 1 or not _is_rate_limited(exc):
                raise
            time.sleep(2**attempt)
    raise AssertionError("unreachable")


def embed_texts(texts: list[str], *, task_type: str, embedder: Any | None = None) -> list[list[float]]:
    """One vector per text, BATCH_SIZE texts per Gemini request."""
    embedder = embedder or make_embedder()
    vectors: list[list[float]] = []
    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start : start + BATCH_SIZE]
        vectors += _with_backoff(
            lambda: call_with_timeout(
                lambda: embedder.embed_documents(batch, task_type=task_type, batch_size=BATCH_SIZE),
                timeout=gemini_timeout_sec(),
            )
        )
    return vectors


def embed_query(text: str, *, embedder: Any | None = None) -> list[float]:
    return embed_texts([text], task_type="RETRIEVAL_QUERY", embedder=embedder)[0]


def embed_missing_past_posts(session: Session, brand_id: int, *, embedder: Any | None = None) -> int:
    """Embed the brand's past posts that have no vector yet. Returns how many were added."""
    posts = session.exec(
        select(PastPost)
        .outerjoin(PostEmbedding, PostEmbedding.past_post_id == PastPost.id)
        .where(PastPost.brand_id == brand_id, PostEmbedding.past_post_id.is_(None))
        .order_by(PastPost.id)
    ).all()
    if not posts:
        return 0
    vectors = embed_texts([p.text for p in posts], task_type="RETRIEVAL_DOCUMENT", embedder=embedder)
    session.add_all(PostEmbedding(past_post_id=p.id, embedding=v) for p, v in zip(posts, vectors, strict=True))
    session.commit()
    return len(posts)
