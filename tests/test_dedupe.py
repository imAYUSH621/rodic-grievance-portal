import pytest

from sla.models import GrievanceProfile

from .conftest import make_ticket


@pytest.mark.django_db
def test_near_duplicate_flagged(queue, holidays):
    make_ticket(queue, title="Delay in RA bill payment for NH-31 package 4")
    dup = make_ticket(queue,
                      title="RA bill payment delayed - NH-31 package 4",
                      email="other@example.com")
    p = GrievanceProfile.objects.get(ticket=dup)
    assert p.possible_duplicate_of_id is not None
    assert p.duplicate_score >= 85


@pytest.mark.django_db
def test_distinct_grievance_not_flagged(queue, holidays):
    make_ticket(queue, title="Delay in RA bill payment for NH-31 package 4")
    other = make_ticket(queue,
                        title="Water supply disrupted at labour camp site")
    p = GrievanceProfile.objects.get(ticket=other)
    assert p.possible_duplicate_of_id is None
