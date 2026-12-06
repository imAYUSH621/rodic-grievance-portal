import time

from django.conf import settings
from django.core.management.base import BaseCommand
from django import db

from sla import engine


class Command(BaseCommand):
    help = "Run the escalation sweep forever, every N seconds. All state is " \
           "in the DB, so killing/restarting this process loses nothing."

    def handle(self, *args, **opts):
        interval = settings.RODIC_SLA["ESCALATION_INTERVAL_SECONDS"]
        self.stdout.write(f"escalation daemon up, interval={interval}s")
        while True:
            try:
                db.close_old_connections()
                result = engine.run_escalation_pass()
                if result["escalated"] or result["breaches"]:
                    self.stdout.write(f"pass: {result}")
            except Exception as exc:  # keep the daemon alive
                self.stderr.write(f"pass failed: {exc}")
            time.sleep(interval)
