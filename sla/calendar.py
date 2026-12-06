"""Rodic business-calendar math.

Rules (from the assignment brief):
- SLA is counted in working days, not calendar days.
- Sundays are skipped. 2nd and 4th Saturdays are skipped. Other Saturdays work.
- Days in the Holiday table are skipped.
- Working window is 09:00-18:00 (assumption: office hours).
- Anything after 18:00 counts from the next working day.

All functions are pure and timezone-aware so they can be unit tested hard.
"""
from datetime import datetime, time, timedelta

from django.conf import settings
from django.utils import timezone

WORK_START = time(settings.RODIC_SLA["WORK_START_HOUR"], 0)
WORK_END = time(settings.RODIC_SLA["WORK_END_HOUR"], 0)
WORK_DAY_SECONDS = (
    settings.RODIC_SLA["WORK_END_HOUR"] - settings.RODIC_SLA["WORK_START_HOUR"]
) * 3600


def nth_weekday_of_month(d):
    """1st, 2nd, 3rd... occurrence of this weekday within the month."""
    return (d.day - 1) // 7 + 1


def is_working_day(d, holidays=frozenset()):
    if d in holidays:
        return False
    wd = d.weekday()
    if wd == 6:  # Sunday
        return False
    if wd == 5:  # Saturday: 2nd and 4th are off
        return nth_weekday_of_month(d) not in (2, 4)
    return True


def work_window(d):
    """(start, end) aware datetimes of the working window on date d."""
    return (
        timezone.make_aware(datetime.combine(d, WORK_START)),
        timezone.make_aware(datetime.combine(d, WORK_END)),
    )


def normalize_start(ts, holidays=frozenset()):
    """The moment the SLA clock starts for something created at `ts`.

    Before the window on a working day -> window start same day.
    After the window or on a non-working day -> window start next working day.
    """
    ts = timezone.localtime(ts)
    d = ts.date()
    while True:
        if is_working_day(d, holidays):
            start, end = work_window(d)
            if ts < start:
                return start
            if start <= ts < end:
                return ts
        d += timedelta(days=1)
        ts = timezone.make_aware(datetime.combine(d, WORK_START)) - timedelta(microseconds=1)


def _overlap_seconds(a_start, a_end, b_start, b_end):
    lo, hi = max(a_start, b_start), min(a_end, b_end)
    return max(0.0, (hi - lo).total_seconds())


def _closed_pauses(pauses, until):
    for p_start, p_end in pauses:
        yield p_start, p_end if p_end is not None else until


def working_seconds_between(a, b, pauses=(), holidays=frozenset()):
    """Working seconds in [a, b], excluding pause intervals."""
    if b <= a:
        return 0.0
    a, b = timezone.localtime(a), timezone.localtime(b)
    total = 0.0
    d = a.date()
    while d <= b.date():
        if is_working_day(d, holidays):
            w_start, w_end = work_window(d)
            total += _overlap_seconds(a, b, w_start, w_end)
        d += timedelta(days=1)
    for p_start, p_end in _closed_pauses(pauses, b):
        total -= working_seconds_between_raw(p_start, p_end, a, b, holidays)
    return max(0.0, total)


def working_seconds_between_raw(p_start, p_end, a, b, holidays):
    """Pause seconds that fall inside both [p_start, p_end] and the working windows of [a, b]."""
    lo, hi = max(p_start, a), min(p_end, b)
    if hi <= lo:
        return 0.0
    lo, hi = timezone.localtime(lo), timezone.localtime(hi)
    total = 0.0
    d = lo.date()
    while d <= hi.date():
        if is_working_day(d, holidays):
            w_start, w_end = work_window(d)
            total += _overlap_seconds(lo, hi, w_start, w_end)
        d += timedelta(days=1)
    return total


def add_working_seconds(start, seconds, pauses=(), holidays=frozenset()):
    """The wall-clock moment when `seconds` working seconds after `start` elapse.

    Pause intervals shift the result forward (the clock freezes while paused).
    """
    remaining = seconds
    start = timezone.localtime(start)
    d = start.date()
    cur = start
    while True:
        if is_working_day(d, holidays):
            w_start, w_end = work_window(d)
            if cur < w_start:
                cur = w_start
            if cur < w_end:
                avail = (w_end - cur).total_seconds()
                for p_start, p_end in _closed_pauses(pauses, w_end):
                    if p_end > cur:
                        avail -= _overlap_seconds(max(p_start, cur), p_end, cur, w_end)
                if remaining <= avail:
                    return cur + timedelta(seconds=remaining)
                remaining -= avail
        d += timedelta(days=1)
        cur = timezone.make_aware(datetime.combine(d, WORK_START))


def working_days_elapsed(a, b, pauses=(), holidays=frozenset()):
    return working_seconds_between(a, b, pauses, holidays) / WORK_DAY_SECONDS
