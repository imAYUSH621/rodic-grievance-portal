"""The Rodic SLA engine. Everything stateful lives in the DB, so the engine
survives restarts; every mutating step is keyed for idempotency."""
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from helpdesk.models import Ticket

from . import calendar as cal
from .models import (EscalationLog, GrievanceProfile, Holiday,
                     OutboxNotification, PauseInterval, SLAEvent)

AWAITING = settings.AWAITING_CONTRACTOR_STATUS
OPEN_STATUSES = settings.HELPDESK_TICKET_OPEN_STATUSES


def holiday_dates():
    return frozenset(Holiday.objects.values_list("date", flat=True))


def limits_for(level):
    return settings.RODIC_SLA["LEVELS"][level]


def _event(profile, kind, at, **details):
    SLAEvent.objects.create(profile=profile, kind=kind, at=at, details=details)


def _event_exists(profile, kind):
    return SLAEvent.objects.filter(profile=profile, kind=kind).exists()


def _notify(ticket, kind, dedup_key, **payload):
    OutboxNotification.objects.get_or_create(
        dedup_key=dedup_key,
        defaults={"ticket": ticket, "kind": kind, "payload": payload},
    )


def pauses_of(profile):
    return [(p.started_at, p.ended_at) for p in profile.pauses.all()]


@transaction.atomic
def register_ticket(ticket, level=None, now=None):
    """Attach SLA state to a freshly submitted grievance."""
    now = now or timezone.now()
    level = level or settings.RODIC_SLA["DEFAULT_LEVEL"]
    profile, created = GrievanceProfile.objects.get_or_create(
        ticket=ticket, defaults={"level": level, "clock_start": now})
    if created:
        _reset_clock(profile, now)
        _event(profile, "registered", now, level=level)
        _notify(ticket, "received", f"received-{ticket.id}",
                to=ticket.submitter_email, level=level)
    return profile


def _reset_clock(profile, at):
    """(Re)start the SLA clock from `at` using the current level's limits."""
    hol = holiday_dates()
    profile.clock_start = cal.normalize_start(at, hol)
    lim = limits_for(profile.level)
    budget_ack = lim["ack_days"] * cal.WORK_DAY_SECONDS
    budget_res = lim["resolve_days"] * cal.WORK_DAY_SECONDS
    profile.ack_due = cal.add_working_seconds(profile.clock_start, budget_ack, holidays=hol)
    profile.resolve_due = cal.add_working_seconds(profile.clock_start, budget_res, holidays=hol)
    profile.save()


def sync_pause_state(profile, now=None):
    """Open/close a PauseInterval to match the ticket's current status."""
    now = now or timezone.now()
    open_pause = profile.pauses.filter(ended_at__isnull=True).first()
    if profile.ticket.status == AWAITING and open_pause is None:
        PauseInterval.objects.create(profile=profile, started_at=now)
        _event(profile, "paused", now)
    elif profile.ticket.status != AWAITING and open_pause is not None:
        open_pause.ended_at = now
        open_pause.save()
        _event(profile, "resumed", now)


def elapsed_working_days(profile, now):
    return cal.working_days_elapsed(
        profile.clock_start, now, pauses_of(profile), holiday_dates())


def breached(profile, now, kind):
    """kind: 'ack' or 'resolve'."""
    lim = limits_for(profile.level)
    days = elapsed_working_days(profile, now)
    if kind == "ack":
        return profile.acknowledged_at is None and days > lim["ack_days"]
    return profile.resolved_at is None and days > lim["resolve_days"]


def acknowledge(profile, now=None):
    now = now or timezone.now()
    if profile.acknowledged_at is None:
        profile.acknowledged_at = now
        profile.save(update_fields=["acknowledged_at", "updated_at"])
        late = elapsed_working_days(profile, now) > limits_for(profile.level)["ack_days"]
        _event(profile, "acknowledged", now, within_sla=not late)


def resolve(profile, now=None):
    now = now or timezone.now()
    if profile.resolved_at is None:
        profile.resolved_at = now
        profile.save(update_fields=["resolved_at", "updated_at"])
        late = elapsed_working_days(profile, now) > limits_for(profile.level)["resolve_days"]
        _event(profile, "resolved", now, within_sla=not late)
        _notify(profile.ticket, "resolved", f"resolved-{profile.ticket_id}",
                to=profile.ticket.submitter_email)


def escalate(profile, reason, now=None):
    """Move one level up. Idempotent via the (profile, to_level) unique key."""
    now = now or timezone.now()
    order = settings.RODIC_SLA["LEVEL_ORDER"]
    idx = order.index(profile.level)
    if idx + 1 >= len(order):
        return None  # already at top level; breach events still recorded
    to_level = order[idx + 1]
    log, created = EscalationLog.objects.get_or_create(
        profile=profile, to_level=to_level,
        defaults={"from_level": profile.level, "reason": reason, "at": now})
    if not created:
        return None
    profile.level = to_level
    profile.acknowledged_at = None
    _reset_clock(profile, now)
    _event(profile, "escalated", now, from_level=log.from_level, to_level=to_level,
           reason=reason)
    _notify(profile.ticket, "escalated", f"escalated-{profile.ticket_id}-{to_level}",
            to_level=to_level, reason=reason)
    return log


@transaction.atomic
def run_escalation_pass(now=None):
    """One sweep over all open grievances. Safe to run any number of times."""
    now = now or timezone.now()
    escalated, breaches = 0, 0
    qs = GrievanceProfile.objects.select_related("ticket").filter(
        ticket__status__in=OPEN_STATUSES)
    for profile in qs:
        sync_pause_state(profile, now)
        if profile.ticket.status == AWAITING:
            continue  # clock frozen, nothing can breach
        if profile.resolved_at is not None:
            continue
        if breached(profile, now, "ack") and not _event_exists(profile, "ack_breach"):
            _event(profile, "ack_breach", now,
                   limit_days=limits_for(profile.level)["ack_days"])
            breaches += 1
            if escalate(profile, "acknowledgement SLA breached", now):
                escalated += 1
            continue
        if breached(profile, now, "resolve") and not _event_exists(profile, "resolve_breach"):
            _event(profile, "resolve_breach", now,
                   limit_days=limits_for(profile.level)["resolve_days"])
            breaches += 1
            if escalate(profile, "resolution SLA breached", now):
                escalated += 1
    return {"escalated": escalated, "breaches": breaches}


AGEING_BUCKETS = ((0, 2, "0-2 working days"), (2, 5, "2-5 working days"),
                  (5, 7, "5-7 working days"), (7, None, ">7 working days"))


def ageing_buckets(now=None):
    now = now or timezone.now()
    buckets = {label: [] for _, _, label in AGEING_BUCKETS}
    qs = GrievanceProfile.objects.select_related("ticket").filter(
        ticket__status__in=OPEN_STATUSES)
    for profile in qs:
        days = elapsed_working_days(profile, now)
        for lo, hi, label in AGEING_BUCKETS:
            if days >= lo and (hi is None or days < hi):
                buckets[label].append((profile, days))
                break
    return buckets
