from datetime import timedelta

import pytest
from django.utils import timezone

from sla import engine
from sla.models import (EscalationLog, GrievanceProfile, OutboxNotification,
                        SLAEvent)

from .conftest import make_ticket


@pytest.mark.django_db
class TestRegistration:
    def test_register_sets_business_dues(self, queue, holidays):
        t = make_ticket(queue)
        p = GrievanceProfile.objects.get(ticket=t)
        assert p.level == "L1"
        assert p.ack_due and p.resolve_due and p.ack_due < p.resolve_due

    def test_received_notification_queued_once(self, queue, holidays):
        t = make_ticket(queue)
        engine.register_ticket(t)  # second call must not duplicate
        assert OutboxNotification.objects.filter(
            dedup_key=f"received-{t.id}").count() == 1


@pytest.mark.django_db
class TestEscalation:
    def test_old_ticket_escalates_L1_to_L2(self, queue, holidays):
        t = make_ticket(queue, days_ago=30)
        engine.run_escalation_pass()
        p = GrievanceProfile.objects.get(ticket=t)
        assert p.level == "L2"
        assert EscalationLog.objects.filter(profile=p).count() == 1

    def test_idempotent_under_repeated_runs(self, queue, holidays):
        t = make_ticket(queue, days_ago=30)
        engine.run_escalation_pass()
        engine.run_escalation_pass()
        engine.run_escalation_pass()
        p = GrievanceProfile.objects.get(ticket=t)
        assert EscalationLog.objects.filter(profile=p).count() == 1
        assert OutboxNotification.objects.filter(
            dedup_key=f"escalated-{t.id}-L2").count() == 1
        assert SLAEvent.objects.filter(profile=p, kind="escalated").count() == 1

    def test_restart_safety_state_survives(self, queue, holidays):
        # "restart" = brand new engine invocation against the same DB.
        t = make_ticket(queue, days_ago=30)
        engine.run_escalation_pass()
        first = list(EscalationLog.objects.values_list("to_level", flat=True))
        engine.run_escalation_pass()  # post-restart run
        second = list(EscalationLog.objects.values_list("to_level", flat=True))
        assert first == second == ["L2"]


@pytest.mark.django_db
class TestPauseOnAwaitingContractor:
    def test_no_escalation_while_awaiting(self, queue, holidays):
        t = make_ticket(queue, days_ago=30, status=6)  # Awaiting contractor
        engine.run_escalation_pass()
        p = GrievanceProfile.objects.get(ticket=t)
        assert p.level == "L1"
        assert EscalationLog.objects.count() == 0
        assert p.pauses.filter(ended_at__isnull=True).exists()

    def test_resume_then_escalation_fires(self, queue, holidays):
        t = make_ticket(queue, days_ago=30, status=6)
        engine.run_escalation_pass()
        t.status = 1
        t.save()  # signal closes the pause
        engine.run_escalation_pass()
        p = GrievanceProfile.objects.get(ticket=t)
        assert p.pauses.filter(ended_at__isnull=False).exists()
        assert p.level == "L2"

    def test_pause_time_not_counted(self, queue, holidays):
        t = make_ticket(queue, days_ago=3, status=6)
        engine.run_escalation_pass()  # opens the pause now
        p = GrievanceProfile.objects.get(ticket=t)
        now = timezone.now()
        before = engine.elapsed_working_days(p, now)
        after = engine.elapsed_working_days(p, now + timedelta(days=2))
        assert after == pytest.approx(before, abs=0.01)


@pytest.mark.django_db
class TestAgeing:
    def test_buckets(self, queue, holidays):
        make_ticket(queue, title="fresh", days_ago=1)
        make_ticket(queue, title="mid", days_ago=4)
        make_ticket(queue, title="old", days_ago=6)
        make_ticket(queue, title="ancient", days_ago=40)
        buckets = engine.ageing_buckets()
        counts = {k: len(v) for k, v in buckets.items()}
        assert counts == {"0-2 working days": 1, "2-5 working days": 1,
                          "5-7 working days": 1, ">7 working days": 1}
