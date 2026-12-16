from datetime import date

import pytest

from r4t_rules import CalendarNotCovered, CalendarUnconfigured, WorkingCalendar, default_policy
from r4t_rules.calendar import easter_sunday


@pytest.mark.parametrize("year, easter", [
    (2024, date(2024, 3, 31)), (2025, date(2025, 4, 20)), (2026, date(2026, 4, 5)),
    (2027, date(2027, 3, 28)), (2028, date(2028, 4, 16)),
])
def test_easter_reference_dates(year, easter):
    assert easter_sunday(year) == easter


def test_working_days_follow_weekdays_and_holidays():
    calendar = default_policy().calendar
    assert calendar.is_working_day(date(2026, 12, 24))
    assert not calendar.is_working_day(date(2026, 12, 25))
    assert not calendar.is_working_day(date(2026, 12, 26))
    assert not calendar.is_working_day(date(2027, 5, 17))
    assert calendar.next_working_day(date(2026, 12, 24)) == date(2026, 12, 28)
    assert calendar.add_working_days(date(2026, 12, 31), 1) == date(2027, 1, 4)
    assert calendar.add_working_days(date(2026, 12, 23), 0) == date(2026, 12, 23)


def test_working_days_between_is_signed_and_excludes_the_start():
    calendar = default_policy().calendar
    assert calendar.working_days_between(date(2027, 1, 6), date(2027, 1, 8)) == 2
    assert calendar.working_days_between(date(2027, 1, 8), date(2027, 1, 6)) == -2
    assert calendar.working_days_between(date(2026, 12, 24), date(2026, 12, 27)) == 0
    assert calendar.working_days_between(date(2026, 12, 24), date(2026, 12, 24)) == 0


def test_uncovered_or_unconfigured_calendar_is_never_guessed():
    calendar = default_policy().calendar
    with pytest.raises(CalendarNotCovered) as error:
        calendar.add_working_days(date(2028, 12, 28), 3)
    assert error.value.year == 2029
    with pytest.raises(CalendarNotCovered):
        calendar.is_working_day(date(2025, 12, 31))
    unconfigured = WorkingCalendar(False, "Europe/Paris", frozenset(), frozenset())
    with pytest.raises(CalendarUnconfigured):
        unconfigured.is_working_day(date(2026, 12, 14))
