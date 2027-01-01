"""Small datetime helpers shared by the routes."""

from datetime import datetime, timezone


def as_utc(value: datetime | None) -> datetime | None:
    """The same moment in UTC, with its timezone attached.

    Postgres returns timezone-aware values, but SQLite (tests, local runs) drops
    the timezone. A time with no timezone is read as UTC, because that is how we
    store it. Then the JSON always ends in "+00:00" and the browser shows the right hour.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
