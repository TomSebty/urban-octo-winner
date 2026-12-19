"""Notifications (#121): tell people when something happens to a post.

For now there is no email: the default service only writes an INFO log line.
Routes get the service through FastAPI, so a real email service can replace
it later without touching the routes:

    @router.post("/{post_id}/submit")
    def submit_post(..., notifications: NotificationsDep):
        ...
        notifications.post_submitted(post, owner)

In tests, swap it with `app.dependency_overrides[get_notification_service]`.
"""

import logging
from typing import Annotated, Protocol

from fastapi import Depends

from app.models import ContentPost, User

logger = logging.getLogger(__name__)


class NotificationService(Protocol):
    """What every notification service can do."""

    def post_submitted(self, post: ContentPost, owner: User) -> None:
        """A creator sent `post` for approval; tell the brand `owner`."""
        ...


class LogNotificationService:
    """The default: sends nothing, only logs what it would send."""

    def post_submitted(self, post: ContentPost, owner: User) -> None:
        logger.info("Post %s submitted for approval; notify owner %s", post.id, owner.email)


_default_service = LogNotificationService()


def get_notification_service() -> NotificationService:
    return _default_service


NotificationsDep = Annotated[NotificationService, Depends(get_notification_service)]
