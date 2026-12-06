from datetime import date, timedelta

import pytest
from django.utils import timezone


@pytest.fixture
def holidays(db):
    from sla.models import Holiday
    Holiday.objects.create(date=date(2026, 12, 25), name="Christmas")
    return Holiday


@pytest.fixture
def queue(db):
    from helpdesk.models import Queue
    return Queue.objects.create(slug="g", title="Grievances",
                                allow_public_submission=True)


def make_ticket(queue, title="Water seepage in quarter block C",
                email="c@example.com", days_ago=0, status=1):
    from helpdesk.models import Ticket
    from sla import engine
    from sla.models import GrievanceProfile
    t = Ticket.objects.create(title=title, queue=queue,
                              description="desc " + title,
                              submitter_email=email, status=status)
    if days_ago:
        backdated = timezone.now() - timedelta(days=days_ago)
        Ticket.objects.filter(pk=t.pk).update(created=backdated)
        profile = GrievanceProfile.objects.get(ticket=t)
        engine._reset_clock(profile, backdated)
    return t
