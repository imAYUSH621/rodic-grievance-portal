import uuid

from django.conf import settings
from django.db import models


class Holiday(models.Model):
    date = models.DateField(unique=True)
    name = models.CharField(max_length=120)

    def __str__(self):
        return f"{self.date} {self.name}"


class GrievanceProfile(models.Model):
    """SLA state for one helpdesk ticket."""

    LEVEL_CHOICES = (("L1", "Level 1"), ("L2", "Level 2"), ("L3", "Level 3"))

    ticket = models.OneToOneField(
        "helpdesk.Ticket", on_delete=models.CASCADE, related_name="grievance"
    )
    level = models.CharField(max_length=2, choices=LEVEL_CHOICES,
                             default=settings.RODIC_SLA["DEFAULT_LEVEL"])
    clock_start = models.DateTimeField(help_text="Normalized SLA start (business calendar).")
    ack_due = models.DateTimeField(null=True, blank=True)
    resolve_due = models.DateTimeField(null=True, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    possible_duplicate_of = models.ForeignKey(
        "helpdesk.Ticket", null=True, blank=True, on_delete=models.SET_NULL,
        related_name="duplicate_candidates",
    )
    duplicate_score = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Grievance #{self.ticket_id} [{self.level}]"


class PauseInterval(models.Model):
    """One span of the SLA clock being frozen (status = Awaiting contractor)."""

    profile = models.ForeignKey(GrievanceProfile, on_delete=models.CASCADE,
                                related_name="pauses")
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)


class EscalationLog(models.Model):
    """One row per escalation hop. The unique constraint is what makes the
    escalation engine idempotent: re-running it can never double-escalate."""

    profile = models.ForeignKey(GrievanceProfile, on_delete=models.CASCADE,
                                related_name="escalations")
    from_level = models.CharField(max_length=2)
    to_level = models.CharField(max_length=2)
    reason = models.CharField(max_length=200)
    at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["profile", "to_level"],
                                    name="unique_escalation_per_level")
        ]


class SLAEvent(models.Model):
    """Append-only audit trail for everything the SLA engine does."""

    KINDS = (
        ("registered", "Registered"),
        ("ack_breach", "Acknowledgement SLA breached"),
        ("resolve_breach", "Resolution SLA breached"),
        ("paused", "Clock paused (awaiting contractor)"),
        ("resumed", "Clock resumed"),
        ("escalated", "Escalated"),
        ("acknowledged", "Acknowledged"),
        ("resolved", "Resolved"),
    )

    profile = models.ForeignKey(GrievanceProfile, on_delete=models.CASCADE,
                                related_name="events")
    kind = models.CharField(max_length=20, choices=KINDS)
    at = models.DateTimeField()
    details = models.JSONField(default=dict, blank=True)


class OutboxNotification(models.Model):
    """Transactional outbox: notifications are rows first, sends second.

    dedup_key keeps repeated engine runs from queueing the same message twice.
    """

    KINDS = (
        ("received", "Grievance received"),
        ("escalated", "Grievance escalated"),
        ("status", "Status changed"),
        ("resolved", "Grievance resolved"),
    )

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ticket = models.ForeignKey("helpdesk.Ticket", on_delete=models.CASCADE,
                               related_name="outbox_notifications")
    kind = models.CharField(max_length=20, choices=KINDS)
    payload = models.JSONField(default=dict, blank=True)
    dedup_key = models.CharField(max_length=200, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
