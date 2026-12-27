"""Tests for multi-brand membership and switching the active brand (#106), with an in-memory SQLite DB."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.security import create_access_token, decode_access_token
from app.db import get_session
from app.main import app
from app.models import Brand, User, UserBrandMembership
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


def make_brand(session, name: str, owner: User) -> Brand:
    brand = Brand(name=name, owner_user_id=owner.id)
    session.add(brand)
    session.commit()
    session.refresh(brand)
    return brand


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def login_token(user: User) -> str:
    return create_access_token(user.id, user.role)


@pytest.fixture
def setup(session):
    """A creator who works for two brands of two different owners, plus a third brand they're not on."""
    owner_a = make_user(session, "a@example.com", Role.OWNER)
    owner_b = make_user(session, "b@example.com", Role.OWNER)
    creator = make_user(session, "creator@example.com", Role.CREATOR)
    bakery = make_brand(session, "Bakery", owner_a)
    cafe = make_brand(session, "Cafe", owner_b)
    other = make_brand(session, "Other", owner_b)
    session.add_all(
        [
            UserBrandMembership(user_id=creator.id, brand_id=bakery.id),
            UserBrandMembership(user_id=creator.id, brand_id=cafe.id),
        ]
    )
    session.commit()
    return {"creator": creator, "owner_b": owner_b, "bakery": bakery, "cafe": cafe, "other": other}


def test_creator_sees_all_their_brands(client, setup):
    r = client.get("/brands", headers=bearer(login_token(setup["creator"])))

    assert r.status_code == 200
    assert [b["name"] for b in r.json()] == ["Bakery", "Cafe"]


def test_no_active_brand_until_one_is_chosen(client, setup):
    r = client.get("/auth/me", headers=bearer(login_token(setup["creator"])))

    assert r.status_code == 200
    assert r.json()["active_brand_id"] is None


def test_creator_switches_between_brands(client, setup):
    token = login_token(setup["creator"])
    for brand in (setup["bakery"], setup["cafe"]):
        r = client.post(f"/brands/{brand.id}/switch", headers=bearer(token))
        assert r.status_code == 200
        token = r.json()["access_token"]

        claims = decode_access_token(token)
        assert claims["brand_id"] == brand.id
        assert claims["sub"] == str(setup["creator"].id)
        assert client.get("/auth/me", headers=bearer(token)).json()["active_brand_id"] == brand.id


def test_switched_token_still_works_on_other_routes(client, setup):
    token = client.post(
        f"/brands/{setup['bakery'].id}/switch", headers=bearer(login_token(setup["creator"]))
    ).json()["access_token"]

    assert client.get(f"/brands/{setup['cafe'].id}/profile", headers=bearer(token)).status_code == 200


def test_cannot_switch_to_brand_without_access(client, setup):
    r = client.post(f"/brands/{setup['other'].id}/switch", headers=bearer(login_token(setup["creator"])))

    assert r.status_code == 403


def test_cannot_switch_to_missing_brand(client, setup):
    r = client.post("/brands/999/switch", headers=bearer(login_token(setup["creator"])))

    assert r.status_code == 404


def test_switch_requires_login(client, setup):
    assert client.post(f"/brands/{setup['bakery'].id}/switch").status_code == 401


def test_owner_and_admin_can_switch(client, session, setup):
    admin = make_user(session, "admin@example.com", Role.ADMIN)

    r = client.post(f"/brands/{setup['other'].id}/switch", headers=bearer(login_token(setup["owner_b"])))
    assert r.status_code == 200
    r = client.post(f"/brands/{setup['bakery'].id}/switch", headers=bearer(login_token(admin)))
    assert r.status_code == 200


def test_active_brand_dropped_after_removal_from_brand(client, session, setup):
    creator, cafe = setup["creator"], setup["cafe"]
    token = client.post(f"/brands/{cafe.id}/switch", headers=bearer(login_token(creator))).json()["access_token"]

    membership = session.exec(
        select(UserBrandMembership).where(
            UserBrandMembership.user_id == creator.id, UserBrandMembership.brand_id == cafe.id
        )
    ).one()
    session.delete(membership)
    session.commit()

    assert client.get("/auth/me", headers=bearer(token)).json()["active_brand_id"] is None


# --- Brand list for the switcher (#108) ---


def test_role_is_per_brand(client, session, setup):
    # Owns "Cafe" and "Other", and is also on the team of someone else's "Bakery".
    owner_b = setup["owner_b"]
    session.add(UserBrandMembership(user_id=owner_b.id, brand_id=setup["bakery"].id))
    # A membership on their own brand must not list it twice or hide that they own it.
    session.add(UserBrandMembership(user_id=owner_b.id, brand_id=setup["cafe"].id))
    session.commit()

    r = client.get("/brands", headers=bearer(login_token(owner_b)))

    assert r.json() == [
        {"id": setup["bakery"].id, "name": "Bakery", "role": "creator"},
        {"id": setup["cafe"].id, "name": "Cafe", "role": "owner"},
        {"id": setup["other"].id, "name": "Other", "role": "owner"},
    ]


def test_brand_list_pages_do_not_overlap(client, setup):
    headers = bearer(login_token(setup["creator"]))

    def names(**params):
        return [b["name"] for b in client.get("/brands", params=params, headers=headers).json()]

    assert names(limit=1) == ["Bakery"]
    assert names(limit=1, offset=1) == ["Cafe"]
    assert names(limit=1, offset=2) == []


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}])
def test_brand_list_rejects_bad_paging(client, setup, params):
    r = client.get("/brands", params=params, headers=bearer(login_token(setup["creator"])))
    assert r.status_code == 422


def test_brand_list_requires_login(client):
    assert client.get("/brands").status_code == 401
