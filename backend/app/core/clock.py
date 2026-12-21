from datetime import UTC, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def now() -> datetime:
    """The current time. Call it as clock.now(), so tests can replace it."""
    return datetime.now(UTC)
