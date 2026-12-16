"""French formatting helpers for user-facing explanations."""

from collections.abc import Iterable
from datetime import date, datetime, time
from decimal import Decimal

from .codes import FIELD_LABELS

_WEEKDAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def day(value: date) -> str:
    """Return e.g. 'mercredi 16/12/2026'."""
    return f"{_WEEKDAYS[value.weekday()]} {value:%d/%m/%Y}"


def clock(value: datetime | time) -> str:
    """Return 'HH:MM', or 'HH:MM:SS' when seconds matter."""
    text = f"{value:%H:%M:%S}"
    if value.microsecond:
        return f"{text},{value.microsecond:06d}"
    return text[:5] if text.endswith(":00") else text


def euros(cents: int) -> str:
    """Return e.g. '3,00 €' from integer cents."""
    whole, rest = divmod(cents, 100)
    return f"{whole:,}".replace(",", " ") + f",{rest:02d} €"


def number(value: Decimal | int | float, unit: str) -> str:
    """Return e.g. '199,5 km' with a French decimal comma."""
    text = format(Decimal(str(value)).normalize(), "f")
    return f"{text.replace('.', ',')} {unit}"


def fields(names: Iterable[str]) -> str:
    return ", ".join(FIELD_LABELS.get(name, name) for name in names)


def duration(seconds: int) -> str:
    """Return e.g. '30 h 15 min' for an elapsed time."""
    minutes = seconds // 60
    return f"{minutes // 60} h {minutes % 60:02d} min"


def percent(value: float) -> str:
    return f"{value:.2f}".replace(".", ",") + " %"


def plural(count: int, singular: str, several: str) -> str:
    """French agreement: singular for 0 and 1."""
    return f"{count} {singular if abs(count) < 2 else several}"


def sentence(parts: Iterable[str]) -> str:
    return " ".join(part for part in parts if part)
