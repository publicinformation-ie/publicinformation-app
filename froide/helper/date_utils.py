import calendar
from datetime import date, datetime, timedelta
from typing import Tuple

from django.conf import settings
from django.utils import timezone
from django.utils.timesince import timeuntil

MONTHS_IN_YEAR = 12

TIME_ZERO = {"hour": 0, "minute": 0, "second": 0, "microsecond": 0}


def get_yesterday_datetime_range() -> Tuple[datetime, datetime]:
    one_day = timedelta(hours=24)
    today = timezone.localtime(timezone.now())
    start_yesterday = get_midnight(today - one_day)
    end_yesterday = start_yesterday + one_day
    return start_yesterday, end_yesterday


def get_midnight(date: datetime) -> datetime:
    return date.replace(**TIME_ZERO)


def format_seconds(seconds: int) -> str:
    now = timezone.now()
    future = now + timedelta(seconds=seconds)
    return timeuntil(future, now)


def calculate_month_range_de(date: datetime, months: int = 1) -> datetime:
    """Should calculate after German BGB Law § 130 and § 188"""

    current_tz = timezone.get_current_timezone()

    # make sure we are in our timezone
    if not isinstance(date, datetime):
        date = datetime(date.year, date.month, date.day, 23, 59, 59)

    if timezone.is_naive(date):
        date = date.replace(tzinfo=current_tz)

    date = timezone.localtime(date)

    tempdate = date
    if date.hour >= 22:  # After 22h next working day is receival
        tempdate = date + timedelta(days=1)
    # Receival only on working days
    tempdate = advance_after_holiday(tempdate)
    # § 187 (1) BGB Fristbeginn
    tempdate += timedelta(days=1)
    # § 188 BGB (2) Fristende
    # endigt im Falle des § 187 Abs. 1 mit dem Ablauf desjenigen Tages
    # der letzten Woche oder des letzten Monats, welcher durch seine
    # Benennung oder seine Zahl dem Tage entspricht, in den das Ereignis
    # oder der Zeitpunkt fällt,
    m = tempdate.month + (months % MONTHS_IN_YEAR)
    y = tempdate.year + (months // MONTHS_IN_YEAR) + ((m - 1) // MONTHS_IN_YEAR)
    m = m % MONTHS_IN_YEAR
    if m == 0:
        m = 12
    d = tempdate.day
    # § 188 BGB (3) Fristende
    last_day = calendar.monthrange(y, m)[1]
    if d > last_day:
        d = last_day
    naive_due = datetime(y, m, d, 0, 0, 0)
    # Move Fristende to after holiday.
    naive_due = advance_after_holiday(naive_due)
    # Return first day after Fristende
    naive_due += timedelta(days=1)
    return naive_due.replace(tzinfo=current_tz)


def calculate_workingday_range(date: datetime, days: int):
    one_day = timedelta(days=1)
    while days > 0:
        date += one_day
        if not is_holiday(date):
            days -= 1
    return date


def is_holiday(date: datetime) -> bool:
    if settings.HOLIDAYS_WEEKENDS:
        if date.weekday() > 4:
            return True
    if (date.month, date.day) in settings.HOLIDAYS:
        return True
    if hasattr(settings, "HOLIDAYS_FOR_EASTER") and settings.HOLIDAYS_FOR_EASTER:
        easter_sunday = calc_easter(date.year)
        easter_sunday = datetime(*easter_sunday)
        easter_holidays = [
            (easter_sunday + timedelta(days=x)).date()
            for x in settings.HOLIDAYS_FOR_EASTER
        ]
        if date.date() in easter_holidays:
            return True
    if hasattr(settings, "HOLIDAYS_DYNAMIC") and settings.HOLIDAYS_DYNAMIC:
        if any(
            calculator(date.year) == date.date()
            for calculator in settings.HOLIDAYS_DYNAMIC
        ):
            return True
    return False


def advance_after_holiday(date: datetime) -> datetime:
    one_day = timedelta(days=1)
    while is_holiday(date):
        date += one_day
    return date


# (c) Martin Diers, licensed under MIT
# taken from: http://code.activestate.com/recipes/576517-calculate-easter-western-given-a-year/
def calc_easter(year: int) -> Tuple[int, int, int]:
    "Returns Easter as a year, month, day tuple."
    a = year % 19
    b = year // 100
    c = year % 100
    d = (19 * a + b - b // 4 - ((b - (b + 8) // 25 + 1) // 3) + 15) % 30
    e = (32 + 2 * (b % 4) + 2 * (c // 4) - d - (c % 4)) % 7
    f = d + e - 7 * ((a + 11 * d + 22 * e) // 451) + 114
    month = f // 31
    day = f % 31 + 1
    return (year, month, day)


def nth_weekday_of_month(year: int, month: int, weekday: int, n: int) -> date:
    """weekday: Monday=0 .. Sunday=6. n is 1-indexed (1 = first occurrence)."""
    from datetime import date as date_cls

    first_of_month = date_cls(year, month, 1)
    first_weekday_offset = (weekday - first_of_month.weekday()) % 7
    first_occurrence = first_of_month + timedelta(days=first_weekday_offset)
    return first_occurrence + timedelta(weeks=n - 1)


def last_weekday_of_month(year: int, month: int, weekday: int) -> date:
    from datetime import date as date_cls

    if month == 12:
        first_of_next_month = date_cls(year + 1, 1, 1)
    else:
        first_of_next_month = date_cls(year, month + 1, 1)
    last_of_month = first_of_next_month - timedelta(days=1)
    offset = (last_of_month.weekday() - weekday) % 7
    return last_of_month - timedelta(days=offset)


def irish_st_brigids_day(year: int) -> date:
    from datetime import date as date_cls

    feb_first = date_cls(year, 2, 1)
    if feb_first.weekday() == 4:  # Friday
        return feb_first
    return nth_weekday_of_month(year, 2, 0, 1)


def irish_may_bank_holiday(year: int) -> date:
    return nth_weekday_of_month(year, 5, 0, 1)


def irish_june_bank_holiday(year: int) -> date:
    return nth_weekday_of_month(year, 6, 0, 1)


def irish_august_bank_holiday(year: int) -> date:
    return nth_weekday_of_month(year, 8, 0, 1)


def irish_october_bank_holiday(year: int) -> date:
    return last_weekday_of_month(year, 10, 0)


if __name__ == "__main__":
    print(calculate_month_range_de(datetime(2011, 1, 31, 17, 16), 1))
