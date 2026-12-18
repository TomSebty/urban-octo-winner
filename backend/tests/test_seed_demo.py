"""The demo seed (#120) can run twice without duplicating anything."""

from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, func, select

from app.models import ContentPost, User, UserBrandMembership
from scripts.seed_demo import seed


def test_seed_twice_is_safe():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        first = seed(session)
        second = seed(session)
        assert first.id == second.id
        count = lambda model: session.exec(select(func.count()).select_from(model)).one()
        assert (count(User), count(UserBrandMembership), count(ContentPost)) == (2, 1, 3)
