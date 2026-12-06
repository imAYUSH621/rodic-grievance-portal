from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from helpdesk.models import FollowUp, Queue, Ticket

from sla import engine
from sla.models import GrievanceProfile, Holiday

HOLIDAYS = [
    ("2026-01-26", "Republic Day"),
    ("2026-08-15", "Independence Day"),
    ("2026-10-02", "Gandhi Jayanti"),
    ("2026-12-25", "Christmas"),
    ("2027-01-26", "Republic Day"),
]


class Command(BaseCommand):
    help = "Load sample queues, users, holidays and grievances for the demo."

    def handle(self, *args, **opts):
        User = get_user_model()
        admin, _ = User.objects.get_or_create(
            username="admin",
            defaults={"is_staff": True, "is_superuser": True,
                      "email": "admin@rodic-demo.local"})
        admin.set_password("rodic1234")
        admin.is_staff = admin.is_superuser = True
        admin.save()

        queue, _ = Queue.objects.get_or_create(
            slug="grievances",
            defaults={"title": "Contractor Grievances",
                      "allow_public_submission": True,
                      "email_address": "grievance@rodic-demo.local"})

        for d, name in HOLIDAYS:
            Holiday.objects.get_or_create(date=d, defaults={"name": name})

        if Ticket.objects.exists():
            self.stdout.write("tickets already present, skipping sample tickets")
            return

        now = timezone.now()

        def make(title, desc, email, days_ago, status=1, level="L1"):
            t = Ticket.objects.create(
                title=title, queue=queue, description=desc,
                submitter_email=email, priority=3, status=status)
            backdated = now - timedelta(days=days_ago)
            Ticket.objects.filter(pk=t.pk).update(created=backdated)
            profile = GrievanceProfile.objects.get(ticket=t)
            engine._reset_clock(profile, backdated)
            profile.level = level
            profile.save()
            return t

        # Fresh grievance, everything within SLA.
        make("Delay in RA bill payment for NH-31 package 4",
             "Running account bill no. 7 submitted 40 days ago is still unpaid.",
             "contractor1@example.com", 1)

        # Should breach L1 resolution SLA (7 working days) and auto-escalate.
        t2 = make("Material quality issue - substandard aggregate supplied",
                  "Aggregate delivered at site failed the flakiness test twice.",
                  "contractor2@example.com", 30)

        # One sitting in Awaiting contractor -> clock must be frozen.
        t3 = make("Clarification needed on price adjustment clause 10C",
                  "Need certified invoices before we can process the claim.",
                  "contractor3@example.com", 20, status=6)

        # Duplicate of ticket 2 (fires the fuzzy detector for new submissions).
        make("Substandard aggregate at NH-31 site - repeat complaint",
             "Aggregate at the batching plant failed flakiness again, same lot.",
             "contractor2@example.com", 2)

        FollowUp.objects.create(
            ticket=t2, title="Site visit done",
            comment="Visited batching plant, sampled lot 42.", public=True)
        FollowUp.objects.create(
            ticket=t2, title="Internal review",
            comment="INTERNAL: contractor has a history of poor lots; "
                    "keep this note hidden from them.", public=False)
        FollowUp.objects.create(
            ticket=t3, title="Asked for invoices",
            comment="Please upload certified invoices.", public=True)

        engine.run_escalation_pass()
        self.stdout.write(self.style.SUCCESS(
            "seed done. admin login: admin / rodic1234"))
