"""Europe/Paris wall clock and French formatting, through zoneinfo like ``r4t_rules``.

The IANA database comes from the system or, on Windows, from the ``tzdata`` package listed
in ``src/r4t_notify/requirements.txt``. A missing database fails loudly: no offset is
guessed.
"""

from datetime import UTC, date, datetime
from functools import cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PARIS_TIMEZONE = "Europe/Paris"
_DAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_MONTHS = (
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
)


@cache
def paris_zone() -> ZoneInfo:
    try:
        return ZoneInfo(PARIS_TIMEZONE)
    except ZoneInfoNotFoundError as exc:
        raise RuntimeError(
            "Fuseau Europe/Paris introuvable : installer tzdata (src/r4t_notify/requirements.txt)"
        ) from exc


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


def to_paris(value: datetime) -> datetime:
    return require_aware(value).astimezone(paris_zone())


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
