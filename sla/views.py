import csv

from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from helpdesk.models import FollowUp, Ticket

from . import engine
from .models import EscalationLog, GrievanceProfile, SLAEvent


def healthz(request):
    return JsonResponse({"ok": True})


@staff_member_required
def dashboard(request):
    now = timezone.now()
    buckets = engine.ageing_buckets(now)
    profiles = (GrievanceProfile.objects.select_related("ticket")
                .filter(ticket__status__in=(1, 2, 6)))
    rows = []
    for p in profiles:
        days = engine.elapsed_working_days(p, now)
        paused = p.pauses.filter(ended_at__isnull=True).exists()
        rows.append({
            "profile": p,
            "days": round(days, 1),
            # a frozen clock cannot breach - suppress flags while paused
            "ack_breached": not paused and engine.breached(p, now, "ack"),
            "resolve_breached": not paused and engine.breached(p, now, "resolve"),
            "paused": paused,
        })
    rows.sort(key=lambda r: -r["days"])
    escalations = EscalationLog.objects.select_related(
        "profile__ticket").order_by("-at")[:20]
    return render(request, "sla/dashboard.html", {
        "buckets": buckets, "rows": rows, "escalations": escalations,
        "bucket_counts": {k: len(v) for k, v in buckets.items()},
    })


@staff_member_required
def audit_trail(request):
    events = (SLAEvent.objects.select_related("profile__ticket")
              .order_by("-at")[:500])
    return render(request, "sla/audit.html", {"events": events})


@staff_member_required
def export_csv(request):
    """Staff export. Contains ticket fields and SLA state only. Follow-up
    text is never included, so internal notes cannot leak through exports."""
    resp = HttpResponse(content_type="text/csv")
    resp["Content-Disposition"] = 'attachment; filename="grievances.csv"'
    w = csv.writer(resp)
    w.writerow(["ticket_id", "title", "level", "status", "priority",
                "submitter_email", "created", "ack_due", "resolve_due",
                "acknowledged_at", "resolved_at", "possible_duplicate_of",
                "duplicate_score"])
    for p in GrievanceProfile.objects.select_related("ticket").all():
        t = p.ticket
        w.writerow([t.id, t.title, p.level, t.get_status_display(), t.priority,
                    t.submitter_email, t.created, p.ack_due, p.resolve_due,
                    p.acknowledged_at, p.resolved_at,
                    p.possible_duplicate_of_id, p.duplicate_score])
    return resp


def contractor_ticket_json(request, ticket_id):
    """Contractor-facing ticket view: requires the submitter's email as the
    shared secret (same trust model as django-helpdesk's public view).
    NEVER returns internal (non-public) notes."""
    ticket = get_object_or_404(Ticket, pk=ticket_id)
    email = request.GET.get("email", "").strip().lower()
    if not email or email != (ticket.submitter_email or "").lower():
        return JsonResponse({"error": "verification failed"}, status=403)
    followups = [
        {"date": f.date, "title": f.title, "comment": f.comment}
        for f in FollowUp.objects.filter(ticket=ticket, public=True)
    ]
    return JsonResponse({
        "id": ticket.id,
        "title": ticket.title,
        "status": ticket.get_status_display(),
        "created": ticket.created,
        "followups": followups,
    })
