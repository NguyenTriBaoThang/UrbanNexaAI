from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import DateTime
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

APP_TIMEZONE_NAME = "Asia/Ho_Chi_Minh"
APP_TIMEZONE = ZoneInfo(APP_TIMEZONE_NAME)


def to_local_datetime(value: datetime | None, tz_name: str = APP_TIMEZONE_NAME) -> datetime | None:
    """Convert an aware or naive UTC timestamp to the configured local timezone."""
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(ZoneInfo(tz_name))


def local_today(reference: datetime | None = None, tz_name: str = APP_TIMEZONE_NAME) -> date:
    """Return the calendar date in ``Asia/Ho_Chi_Minh`` (or the given timezone)."""
    current = reference or datetime.now(timezone.utc)
    localized = to_local_datetime(current, tz_name=tz_name)
    assert localized is not None
    return localized.date()


class UTCDateTime(TypeDecorator[datetime]):
    """Store aware timestamps as UTC and restore UTC tzinfo on SQLite reads.

    SQLite's ``DATETIME`` has no timezone storage, so SQLAlchemy otherwise drops
    the offset without converting the clock time first. PostgreSQL keeps the
    timezone-aware value, but normalizing at this boundary keeps both backends
    consistent.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            value = value.replace(tzinfo=timezone.utc)
        normalized = value.astimezone(timezone.utc)
        if dialect.name == "sqlite":
            return normalized.replace(tzinfo=None)
        return normalized

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
