"""Tests for the notification stub (#121)."""

import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.models import ContentPost, User
from app.schemas.auth import Role
from app.services.notifications import (
    LogNotificationService,
    NotificationsDep,
    get_notification_service,
)


def _post_and_owner() -> tuple[ContentPost, User]:
    post = ContentPost(id=7, brand_id=1, title="New coffee")
    owner = User(id=3, email="dana@example.com", hashed_password="x", role=Role.OWNER)
    return post, owner


def test_post_submitted_logs_the_post_and_owner_email(caplog):
    post, owner = _post_and_owner()

    with caplog.at_level(logging.INFO, logger="app.services.notifications"):
        LogNotificationService().post_submitted(post, owner)

    [record] = caplog.records
    assert record.levelno == logging.INFO
    assert record.getMessage() == "Post 7 submitted for approval; notify owner dana@example.com"


def test_default_service_is_the_log_service():
    assert isinstance(get_notification_service(), LogNotificationService)


class _FakeNotifications:
    def __init__(self):
        self.calls = []

    def post_submitted(self, post, owner):
        self.calls.append((post.id, owner.email))


def test_routes_can_swap_the_service_in_tests():
    # A tiny app with one route that uses the dependency, like #86's submit route will.
    app = FastAPI()

    @app.post("/notify")
    def notify(notifications: NotificationsDep) -> None:
        notifications.post_submitted(*_post_and_owner())

    fake = _FakeNotifications()
    app.dependency_overrides[get_notification_service] = lambda: fake

    response = TestClient(app).post("/notify")

    assert response.status_code == 200
    assert fake.calls == [(7, "dana@example.com")]


def test_app_info_logs_are_printed_by_the_server():
    import app.main  # noqa: F401  (importing it sets up logging)

    app_logger = logging.getLogger("app")
    assert app_logger.handlers
    assert app_logger.isEnabledFor(logging.INFO)
