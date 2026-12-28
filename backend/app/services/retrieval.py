"""RAG retrieval (#50) and the few-shot block for the Creator prompt (#51).

    rag_context = build_rag_context(session, brand_id, brief)   # "" if the brand has no vectors
    run_text_post_pipeline(brief, brand_info, rag_context=rag_context)
"""

from __future__ import annotations

import logging
import math
from typing import Any

from pydantic import BaseModel
from sqlmodel import Session, select

from app.models import PastPost, PostEmbedding
from app.services.embedding_service import embed_query

logger = logging.getLogger(__name__)

DEFAULT_K = 5
# ~600 tokens of examples: enough to show the voice without crowding the prompt.
MAX_CONTEXT_CHARS = 2400
MAX_POST_CHARS = 600


class RetrievedPost(BaseModel):
    id: int
    text: str
    distance: float  # cosine distance: 0 = same direction, 2 = opposite


def _cosine_distance(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norms = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return 1.0 - dot / norms if norms else 1.0


def retrieve_top_k(
    session: Session, brand_id: int, query_vector: list[float], k: int = DEFAULT_K
) -> list[RetrievedPost]:
    """The brand's k past posts closest to the query vector, closest first."""
    base = (
        select(PastPost.id, PastPost.text)
        .join(PostEmbedding, PostEmbedding.past_post_id == PastPost.id)
        .where(PastPost.brand_id == brand_id)
    )
    if session.get_bind().dialect.name == "postgresql":
        distance = PostEmbedding.embedding.cosine_distance(query_vector)  # pgvector's <=>
        rows = session.exec(base.add_columns(distance).order_by(distance, PastPost.id).limit(k)).all()
        return [RetrievedPost(id=i, text=t, distance=float(d)) for i, t, d in rows]

    # shortcut: SQLite (unit tests) has no vector operators, so rank in Python; fine for test-sized data only.
    rows = session.exec(base.add_columns(PostEmbedding.embedding)).all()
    ranked = sorted(
        (RetrievedPost(id=i, text=t, distance=_cosine_distance(list(v), query_vector)) for i, t, v in rows),
        key=lambda p: (p.distance, p.id),
    )
    return ranked[:k]


def format_few_shot(posts: list[RetrievedPost], max_chars: int = MAX_CONTEXT_CHARS) -> str:
    """Numbered examples for the prompt, never longer than max_chars."""
    blocks: list[str] = []
    used = 0
    for number, post in enumerate(posts, start=1):
        text = " ".join(post.text.split())
        if len(text) > MAX_POST_CHARS:
            text = text[: MAX_POST_CHARS - 1] + "…"
        block = f"{number}. {text}"
        separator = 2 if blocks else 0  # the "\n\n" between blocks
        if used + separator + len(block) > max_chars:
            break
        blocks.append(block)
        used += separator + len(block)
    return "\n\n".join(blocks)


def build_rag_context(
    session: Session, brand_id: int, brief: str, *, k: int = DEFAULT_K, embedder: Any | None = None
) -> str:
    """Few-shot block of the brand's most similar past posts, or "" if it has none embedded."""
    has_vectors = session.exec(
        select(PostEmbedding.past_post_id)
        .join(PastPost, PastPost.id == PostEmbedding.past_post_id)
        .where(PastPost.brand_id == brand_id)
        .limit(1)
    ).first()
    if has_vectors is None:
        return ""  # skip the Gemini call: nothing to compare against
    posts = retrieve_top_k(session, brand_id, embed_query(brief, embedder=embedder), k)
    logger.info("RAG brand=%s past_post_ids=%s", brand_id, [p.id for p in posts])
    return format_few_shot(posts)
