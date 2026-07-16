from datetime import date, datetime

from django.test import override_settings

import pytest

from froide.helper.date_utils import (
    calculate_workingday_range,
    irish_august_bank_holiday,
    irish_june_bank_holiday,
    irish_may_bank_holiday,
    irish_october_bank_holiday,
    irish_st_brigids_day,
    is_holiday,
    last_weekday_of_month,
    nth_weekday_of_month,
)

IRISH_HOLIDAYS_SETTINGS = {
    "HOLIDAYS": [(1, 1), (3, 17), (12, 25), (12, 26)],
    "HOLIDAYS_WEEKENDS": True,
    "HOLIDAYS_FOR_EASTER": (1,),  # Easter Monday only
    "HOLIDAYS_DYNAMIC": [
        irish_st_brigids_day,
        irish_may_bank_holiday,
        irish_june_bank_holiday,
        irish_august_bank_holiday,
        irish_october_bank_holiday,
    ],
}


def test_nth_weekday_of_month_first_monday():
    # May 2026: 1 May is a Friday, so the first Monday is 4 May
    assert nth_weekday_of_month(2026, 5, 0, 1) == date(2026, 5, 4)


def test_last_weekday_of_month():
    # October 2026 has 31 days; 31 Oct 2026 is a Saturday, last Monday is 26 Oct
    assert last_weekday_of_month(2026, 10, 0) == date(2026, 10, 26)


def test_st_brigids_day_ordinary_year():
    # 2026: 1 Feb is a Sunday, so the holiday is the first Monday: 2 Feb
    assert irish_st_brigids_day(2026) == date(2026, 2, 2)


def test_st_brigids_day_when_feb_first_is_friday():
    # 2036: 1 Feb 2036 is a Friday -> holiday falls on 1 Feb itself, not the
    # following Monday
    assert irish_st_brigids_day(2036) == date(2036, 2, 1)


@override_settings(**IRISH_HOLIDAYS_SETTINGS)
def test_is_holiday_recognises_st_patricks_day():
    assert is_holiday(datetime(2026, 3, 17)) is True


@override_settings(**IRISH_HOLIDAYS_SETTINGS)
def test_is_holiday_recognises_may_bank_holiday():
    assert is_holiday(datetime(2026, 5, 4)) is True


@override_settings(**IRISH_HOLIDAYS_SETTINGS)
def test_is_holiday_recognises_october_bank_holiday():
    assert is_holiday(datetime(2026, 10, 26)) is True


@override_settings(**IRISH_HOLIDAYS_SETTINGS)
def test_is_holiday_false_for_an_ordinary_working_day():
    assert is_holiday(datetime(2026, 4, 8)) is False  # an ordinary Wednesday


@pytest.mark.django_db
@override_settings(**IRISH_HOLIDAYS_SETTINGS)
def test_calculate_workingday_range_skips_st_patricks_day():
    # Start Monday 9 March 2026, ask for 6 working days.
    # Working days: 10,11,12,13(Fri) -> weekend skipped -> 16,17(SKIP:
    # St. Patrick's Day) -> 18 -> 6th working day lands on 18 March.
    start = datetime(2026, 3, 9)
    due = calculate_workingday_range(start, 6)
    assert due.date() == date(2026, 3, 18)
