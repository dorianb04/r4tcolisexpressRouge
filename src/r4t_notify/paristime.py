"""Europe/Paris wall clock and French formatting, without tzdata (absent on Windows).

France applies the EU summer-time rule (directive 2000/84/EC): UTC+2 from the last Sunday
of March at 01:00 UTC to the last Sunday of October at 01:00 UTC, UTC+1 otherwise.
"""

from datetime import UTC, date, datetime, time, timedelta, timezone

CET = timezone(timedelta(hours=1), "CET")
CEST = timezone(timedelta(hours=2), "CEST")
_DAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_MONTHS = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)


def require_aware(value, name: str = "datetime") -> datetime:
    """Return the instant in UTC; naive datetimes are refused to avoid any guess."""
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError(f"{name} must be a timezone-aware datetime")
    return value.astimezone(UTC)


def as_utc(value, name: str = "datetime") -> datetime:
    """Adapter helper: the parcel demonstrator stores naive UTC values and ISO strings."""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"{name} is not an ISO 8601 datetime") from exc
    if isinstance(value, datetime) and value.utcoffset() is None:
        value = value.replace(tzinfo=UTC)
    return require_aware(value, name)


def _last_sunday(year: int, month: int) -> date:
    following = date(year + month // 12, month % 12 + 1, 1)
    last = following - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - 6) % 7)


def to_paris(value: datetime) -> datetime:
    instant = require_aware(value)
    summer_start = datetime.combine(_last_sunday(instant.year, 3), time(1), UTC)
    summer_end = datetime.combine(_last_sunday(instant.year, 10), time(1), UTC)
    return instant.astimezone(CEST if summer_start <= instant < summer_end else CET)


def paris_date(value: datetime) -> date:
    return to_paris(value).date()


def format_date_fr(value: date) -> str:
    if isinstance(value, datetime) or not isinstance(value, date):
        raise TypeError("A calendar date is required")
    day = "1er" if value.day == 1 else str(value.day)
    return f"{_DAYS[value.weekday()]} {day} {_MONTHS[value.month - 1]} {value.year}"


def format_time_fr(value: datetime) -> str:
    local = to_paris(value)
    return f"{local.hour} h {local.minute:02d}"


def format_datetime_fr(value: datetime) -> str:
    return f"{format_date_fr(paris_date(value))} à {format_time_fr(value)}"
