"""Duplicate grievance detection: fuzzy title/description match against
other currently open grievances. Runs at submission time."""
from rapidfuzz import fuzz

from helpdesk.models import Ticket

THRESHOLD = 85.0


def _text(ticket):
    # Titles carry the dedupe signal; long free-text descriptions dilute it.
    return (ticket.title or "").strip()


def find_duplicates(ticket, open_statuses):
    """Best matching open ticket + score, or (None, 0)."""
    haystack = (Ticket.objects.filter(status__in=open_statuses)
                .exclude(pk=ticket.pk).order_by("-created")[:200])
    best, best_score = None, 0.0
    needle = _text(ticket)
    if not needle:
        return None, 0.0
    for other in haystack:
        score = fuzz.token_set_ratio(needle, _text(other))
        if score > best_score:
            best, best_score = other, score
    if best_score >= THRESHOLD:
        return best, best_score
    return None, best_score
