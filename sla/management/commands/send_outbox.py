from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.utils import timezone

from sla.models import OutboxNotification


class Command(BaseCommand):
    help = "Deliver pending outbox notifications (console email in demo)."

    def handle(self, *args, **opts):
        pending = OutboxNotification.objects.filter(sent_at__isnull=True)
        sent = 0
        for n in pending:
            to = n.payload.get("to")
            subject = f"[Rodic Grievance] {n.kind} - ticket #{n.ticket_id}"
            body = f"Kind: {n.kind}\nPayload: {n.payload}\n"
            if to:
                send_mail(subject, body, "noreply@rodic-demo.local", [to],
                          fail_silently=True)
            else:
                self.stdout.write(f"OUTBOX {subject} :: {n.payload}")
            n.sent_at = timezone.now()
            n.save(update_fields=["sent_at"])
            sent += 1
        self.stdout.write(f"outbox: {sent} sent")
