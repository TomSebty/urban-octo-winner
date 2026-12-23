"""RAG: embeddings (#43, #47), retrieve_top_k (#50) and the few-shot block (#51). No Gemini."""

import pytest
from sqlalchemy import event
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, func, select

from app.models import Brand, PastPost, PostEmbedding, User
from app.schemas.auth import Role
from app.services import embedding_service
from app.services.embedding_service import embed_missing_past_posts, embed_texts
from app.services.retrieval import (
    MAX_POST_CHARS,
    RetrievedPost,
    build_rag_context,
    format_few_shot,
    retrieve_top_k,
)


@pytest.fixture
def session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def make_brand(session, name="Cafe Dana") -> Brand:
    owner = User(email=f"{name}@example.com".replace(" ", ""), hashed_password="x", role=Role.OWNER)
    session.add(owner)
    session.commit()
    brand = Brand(name=name, owner_user_id=owner.id)
    session.add(brand)
    session.commit()
    session.refresh(brand)
    return brand


class FakeEmbedder:
    """Maps known words to fixed 3-d vectors; records each batch it was sent."""

    VECTORS = {"bread": [1.0, 0.0, 0.0], "cake": [0.0, 1.0, 0.0], "coffee": [0.0, 0.0, 1.0]}

    def __init__(self):
        self.batches = []

    def embed_documents(self, texts, task_type=None, batch_size=None):
        self.batches.append((list(texts), task_type))
        return [next((v for w, v in self.VECTORS.items() if w in t), [0.5, 0.5, 0.0]) for t in texts]


def add_post(session, brand, text, vector=None) -> PastPost:
    post = PastPost(brand_id=brand.id, text=text)
    session.add(post)
    session.commit()
    if vector is not None:
        session.add(PostEmbedding(past_post_id=post.id, embedding=vector))
        session.commit()
    session.refresh(post)
    return post


# --- #47 embedding service ---


def test_embed_missing_past_posts_embeds_each_post_once(session):
    brand = make_brand(session)
    other = make_brand(session, "Other")
    add_post(session, brand, "Fresh bread")
    add_post(session, brand, "Chocolate cake")
    add_post(session, other, "Not mine")
    embedder = FakeEmbedder()

    assert embed_missing_past_posts(session, brand.id, embedder=embedder) == 2
    # DoD: after embedding, the brand's vector count matches its posts.
    count = session.exec(
        select(func.count()).select_from(PostEmbedding).join(PastPost).where(PastPost.brand_id == brand.id)
    ).one()
    assert count == 2
    assert embedder.batches == [(["Fresh bread", "Chocolate cake"], "RETRIEVAL_DOCUMENT")]
    # Running again finds nothing new.
    assert embed_missing_past_posts(session, brand.id, embedder=embedder) == 0


def test_embed_texts_sends_batches_of_100(monkeypatch):
    embedder = FakeEmbedder()
    vectors = embed_texts([f"post {i}" for i in range(250)], task_type="RETRIEVAL_DOCUMENT", embedder=embedder)
    assert len(vectors) == 250
    assert [len(texts) for texts, _ in embedder.batches] == [100, 100, 50]


def test_embed_texts_backs_off_on_rate_limit(monkeypatch):
    sleeps = []
    monkeypatch.setattr(embedding_service.time, "sleep", sleeps.append)

    class FlakyEmbedder(FakeEmbedder):
        calls = 0

        def embed_documents(self, texts, **kwargs):
            self.calls += 1
            if self.calls <= 2:
                raise RuntimeError("429 RESOURCE_EXHAUSTED")
            return super().embed_documents(texts, **kwargs)

    assert embed_texts(["bread"], task_type="RETRIEVAL_QUERY", embedder=FlakyEmbedder()) == [[1.0, 0.0, 0.0]]
    assert sleeps == [1, 2]


def test_embed_texts_does_not_retry_other_errors(monkeypatch):
    monkeypatch.setattr(embedding_service.time, "sleep", lambda s: pytest.fail("should not sleep"))

    class Broken(FakeEmbedder):
        def embed_documents(self, texts, **kwargs):
            raise ValueError("bad request")

    with pytest.raises(ValueError):
        embed_texts(["x"], task_type="RETRIEVAL_QUERY", embedder=Broken())


def test_deleting_a_past_post_deletes_its_vector(session):
    brand = make_brand(session)
    post = add_post(session, brand, "Fresh bread", [1.0, 0.0, 0.0])
    session.delete(post)
    session.commit()
    assert session.exec(select(PostEmbedding)).all() == []


# --- #50 retrieve_top_k ---


def test_retrieve_top_k_orders_by_cosine_distance_within_the_brand(session):
    brand = make_brand(session)
    other = make_brand(session, "Other")
    bread = add_post(session, brand, "bread", [1.0, 0.0, 0.0])
    mostly_bread = add_post(session, brand, "mostly bread", [0.9, 0.1, 0.0])
    cake = add_post(session, brand, "cake", [0.0, 1.0, 0.0])
    add_post(session, brand, "no vector yet")
    add_post(session, other, "other brand bread", [1.0, 0.0, 0.0])

    results = retrieve_top_k(session, brand.id, [1.0, 0.0, 0.0], k=5)

    assert [r.id for r in results] == [bread.id, mostly_bread.id, cake.id]
    assert results[0].distance == pytest.approx(0.0)
    assert results[2].distance == pytest.approx(1.0)
    assert [r.id for r in retrieve_top_k(session, brand.id, [1.0, 0.0, 0.0], k=1)] == [bread.id]


# --- #51 few-shot block ---


def test_format_few_shot_numbers_examples():
    posts = [RetrievedPost(id=1, text="Fresh  bread\nat 7", distance=0.1), RetrievedPost(id=2, text="Cake", distance=0.2)]
    assert format_few_shot(posts) == "1. Fresh bread at 7\n\n2. Cake"


def test_format_few_shot_stays_under_the_char_limit():
    posts = [RetrievedPost(id=i, text="x" * 2000, distance=0.1) for i in range(10)]
    block = format_few_shot(posts, max_chars=1300)
    assert len(block) <= 1300
    # Each example is cut to MAX_POST_CHARS, so two fit and the third would not.
    assert block.count("…") == 2
    assert len(block.split("\n\n")[0]) == len("1. ") + MAX_POST_CHARS
    assert format_few_shot([]) == ""


def test_build_rag_context_skips_gemini_when_brand_has_no_vectors(session):
    brand = make_brand(session)
    add_post(session, brand, "bread")  # not embedded yet

    class NoCalls:
        def embed_documents(self, *args, **kwargs):
            pytest.fail("should not call Gemini")

    assert build_rag_context(session, brand.id, "bread", embedder=NoCalls()) == ""


def test_build_rag_context_returns_closest_posts_first(session):
    brand = make_brand(session)
    embedder = FakeEmbedder()
    for text in ["Chocolate cake today", "Fresh bread at 7", "Coffee is on"]:
        add_post(session, brand, text)
    embed_missing_past_posts(session, brand.id, embedder=embedder)

    block = build_rag_context(session, brand.id, "Friday bread", k=2, embedder=embedder)

    assert block.startswith("1. Fresh bread at 7")
    assert block.count("\n\n") == 1  # k=2 examples
    assert embedder.batches[-1] == (["Friday bread"], "RETRIEVAL_QUERY")
