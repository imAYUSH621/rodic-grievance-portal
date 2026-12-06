import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from helpdesk.models import FollowUp

from .conftest import make_ticket

PRIVATE_TEXT = "INTERNAL-SECRET-NOTE-7f3a9c"


@pytest.fixture
def ticket_with_notes(queue, holidays):
    t = make_ticket(queue, email="contractor@example.com")
    FollowUp.objects.create(ticket=t, title="Public reply",
                            comment="We are looking into it.", public=True)
    FollowUp.objects.create(ticket=t, title="Internal note",
                            comment=PRIVATE_TEXT, public=False)
    return t


@pytest.mark.django_db
class TestContractorNeverSeesInternalNotes:
    def test_contractor_json_hides_private_notes(self, ticket_with_notes):
        t = ticket_with_notes
        c = Client()
        resp = c.get(f"/api/ticket/{t.id}.json?email=contractor@example.com")
        assert resp.status_code == 200
        body = resp.content.decode()
        assert "We are looking into it" in body
        assert PRIVATE_TEXT not in body
        assert "Internal note" not in body

    def test_contractor_json_requires_email_match(self, ticket_with_notes):
        t = ticket_with_notes
        c = Client()
        assert c.get(f"/api/ticket/{t.id}.json?email=wrong@example.com").status_code == 403
        assert c.get(f"/api/ticket/{t.id}.json").status_code == 403

    def test_public_helpdesk_view_hides_private_notes(self, ticket_with_notes):
        # django-helpdesk's own public ticket view must also stay clean.
        t = ticket_with_notes
        c = Client()
        resp = c.get("/helpdesk/view/", {"ticket": t.ticket_for_url,
                                         "email": "contractor@example.com"})
        body = resp.content.decode()
        assert resp.status_code == 200
        assert PRIVATE_TEXT not in body

    def test_export_csv_has_no_followup_text(self, ticket_with_notes):
        User = get_user_model()
        staff = User.objects.create_user("s", password="x", is_staff=True)
        c = Client()
        c.force_login(staff)
        resp = c.get("/export/tickets.csv")
        body = resp.content.decode()
        assert resp.status_code == 200
        assert PRIVATE_TEXT not in body
        assert "We are looking into it" not in body

    def test_staff_pages_require_login(self, ticket_with_notes):
        c = Client()
        assert c.get("/dashboard/").status_code == 302
        assert c.get("/audit/").status_code == 302
        assert c.get("/export/tickets.csv").status_code == 302
