from datetime import date, datetime, timedelta

from django.utils import timezone

from sla import calendar as cal

# December 2026 reference:
#   Tue 1, Fri 4, Sat 5 (1st), Sun 6, Sat 12 (2nd), Sat 19 (3rd), Sat 26 (4th)
HOL = frozenset({date(2026, 12, 25)})


def aw(d, h=0, m=0):
    return timezone.make_aware(datetime.combine(d, datetime.min.time())) + timedelta(hours=h, minutes=m)


def test_sundays_off():
    assert not cal.is_working_day(date(2026, 12, 6), HOL)


def test_second_and_fourth_saturdays_off():
    assert not cal.is_working_day(date(2026, 12, 12), HOL)  # 2nd
    assert not cal.is_working_day(date(2026, 12, 26), HOL)  # 4th


def test_first_and_third_saturdays_work():
    assert cal.is_working_day(date(2026, 12, 5), HOL)
    assert cal.is_working_day(date(2026, 12, 19), HOL)


def test_holiday_off():
    assert not cal.is_working_day(date(2026, 12, 25), HOL)  # 4th Friday? no: Friday
    assert cal.is_working_day(date(2026, 12, 24), HOL)


def test_after_18_counts_from_next_working_day():
    friday_evening = aw(date(2026, 12, 4), 18, 30)
    start = cal.normalize_start(friday_evening, HOL)
    # next working day is Saturday 5 Dec (1st Saturday), 09:00
    assert (start.date(), start.hour) == (date(2026, 12, 5), 9)


def test_after_18_on_3rd_saturday_skips_to_monday():
    sat_evening = aw(date(2026, 12, 19), 19, 0)
    start = cal.normalize_start(sat_evening, HOL)
    assert (start.date(), start.hour) == (date(2026, 12, 21), 9)


def test_inside_window_starts_immediately():
    t = aw(date(2026, 12, 4), 11, 15)
    assert cal.normalize_start(t, HOL) == t


def test_working_seconds_skip_weekend():
    # Fri 11 Dec 17:00 -> Mon 14 Dec 10:00, over a 2nd-Saturday weekend:
    # Sat 12 (2nd) and Sun 13 both off -> 1h (Fri) + 1h (Mon) = 2h
    a, b = aw(date(2026, 12, 11), 17), aw(date(2026, 12, 14), 10)
    assert cal.working_seconds_between(a, b, holidays=HOL) == 2 * 3600


def test_first_saturday_counts_as_working():
    # Fri 4 Dec 17:00 -> Mon 7 Dec 10:00 crosses Sat 5 (1st, working):
    # 1h Fri + 9h Sat + 1h Mon = 11h
    a, b = aw(date(2026, 12, 4), 17), aw(date(2026, 12, 7), 10)
    assert cal.working_seconds_between(a, b, holidays=HOL) == 11 * 3600


def test_add_working_seconds_spans_non_working_days():
    # 12 working hours from Fri 4 Dec 16:00:
    # Fri 2h, Sat 5 Dec 9h, Sun off, Mon 7 Dec 1h -> ends Mon 10:00
    start = aw(date(2026, 12, 4), 16)
    end = cal.add_working_seconds(start, 12 * 3600, holidays=HOL)
    assert (end.date(), end.hour) == (date(2026, 12, 7), 10)


def test_pause_intervals_freeze_the_clock():
    a, b = aw(date(2026, 12, 4), 9), aw(date(2026, 12, 7), 18)
    full = cal.working_seconds_between(a, b, holidays=HOL)
    paused = cal.working_seconds_between(
        a, b, pauses=[(aw(date(2026, 12, 5), 9), aw(date(2026, 12, 5), 18))],
        holidays=HOL)
    assert full - paused == 9 * 3600  # the whole paused Saturday drops out
