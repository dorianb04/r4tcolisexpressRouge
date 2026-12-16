"""Working-day arithmetic driven by the policy calendar (SLA v1.0, article 5)."""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo


class CalendarError(ValueError):
    """The policy calendar cannot answer: never guess a working day."""


class CalendarUnconfigured(CalendarError):
    def __init__(self):
        super().__init__("Calendrier des jours ouvrés non configuré : aucun jour n'est extrapolé.")


class CalendarNotCovered(CalendarError):
    def __init__(self, year: int):
        self.year = year
        super().__init__(
            f"Calendrier des jours ouvrés non couvert pour l'année {year} : "
            "aucun jour férié n'est extrapolé."
        )


@dataclass(frozen=True)
class WorkingCalendar:
    """Explicit calendar data; a year is covered only if the policy lists its holidays."""

    configured: bool
    timezone_name: str
    working_weekdays: frozenset[int]
    holidays: frozenset[date]
    covered_years: frozenset[int] = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, "covered_years", frozenset(day.year for day in self.holidays))

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone_name)

    def _check(self, day: date) -> None:
        if not self.configured:
            raise CalendarUnconfigured()
        if day.year not in self.covered_years:
            raise CalendarNotCovered(day.year)

    def is_working_day(self, day: date) -> bool:
        self._check(day)
        return day.isoweekday() in self.working_weekdays and day not in self.holidays

    def next_working_day(self, day: date) -> date:
        """First working day strictly after ``day``."""
        current = day + timedelta(days=1)
        while not self.is_working_day(current):
            current += timedelta(days=1)
        return current

    def add_working_days(self, day: date, count: int, *, skip=None) -> date:
        """The ``count``-th working day strictly after ``day``; ``skip`` days are not counted."""
        if type(count) is not int or count < 0:
            raise ValueError("Nombre de jours ouvrés : entier positif ou nul attendu.")
        current, counted = day, 0
        while counted < count:
            current += timedelta(days=1)
            if self.is_working_day(current) and not (skip and skip(current)):
                counted += 1
        return current

    def working_days_between(self, start: date, end: date) -> int:
        """Working days in (start, end], negative when ``end`` precedes ``start``."""
        if end < start:
            return -self.working_days_between(end, start)
        count, current = 0, start
        while current < end:
            current += timedelta(days=1)
            if self.is_working_day(current):
                count += 1
        return count


def to_local(moment: datetime, tz: ZoneInfo) -> tuple[datetime, bool]:
    """Aware local datetime; a naive value is read as local wall time (HYP-006)."""
    if not isinstance(moment, datetime):
        raise TypeError("Date-heure attendue.")
    if moment.tzinfo is None or moment.utcoffset() is None:
        return moment.replace(tzinfo=tz), True
    return moment.astimezone(tz), False


def local_day(value: date | datetime, tz: ZoneInfo) -> tuple[date, bool]:
    """Local calendar date of a fact; a plain date is already a local date."""
    if isinstance(value, datetime):
        moment, naive = to_local(value, tz)
        return moment.date(), naive
    if isinstance(value, date):
        return value, False
    raise TypeError("Date ou date-heure attendue.")


def easter_sunday(year: int) -> date:
    """Gregorian Easter Sunday (anonymous algorithm, Meeus/Jones/Butcher)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    shift = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * shift) // 451
    month, day = divmod(h + shift - 7 * m + 114, 31)
    return date(year, month, day + 1)


def french_public_holidays(year: int) -> tuple[date, ...]:
    """Metropolitan French public holidays (Code du travail, art. L3133-1), Whit Monday included.

    Reference generator used only by tests to check the explicit list of the policy: the engine
    never computes holidays at run time (NFR-009).
    """
    easter = easter_sunday(year)
    return tuple(sorted((
        date(year, 1, 1),
        easter + timedelta(days=1),
        date(year, 5, 1),
        date(year, 5, 8),
        easter + timedelta(days=39),
        easter + timedelta(days=50),
        date(year, 7, 14),
        date(year, 8, 15),
        date(year, 11, 1),
        date(year, 11, 11),
        date(year, 12, 25),
    )))
