from django.core.management.base import BaseCommand
from sla import engine


class Command(BaseCommand):
    help = "One escalation sweep (breach check + escalation). Idempotent."

    def handle(self, *args, **opts):
        result = engine.run_escalation_pass()
        self.stdout.write(f"pass done: {result}")
