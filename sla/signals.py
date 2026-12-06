from django.db.models.signals import post_save
from django.dispatch import receiver

from helpdesk.models import Ticket

from . import engine


@receiver(post_save, sender=Ticket)
def ticket_saved(sender, instance, created, **kwargs):
    # Skip during fixture loading / migrations.
    if kwargs.get("raw"):
        return
    from .models import GrievanceProfile
    profile = GrievanceProfile.objects.filter(ticket=instance).first()
    if profile is None:
        profile = engine.register_ticket(instance)
        from django.conf import settings as djsettings
        from .dedupe import find_duplicates
        match, score = find_duplicates(instance, djsettings.HELPDESK_TICKET_OPEN_STATUSES)
        if match is not None:
            profile.possible_duplicate_of = match
            profile.duplicate_score = score
            profile.save(update_fields=["possible_duplicate_of", "duplicate_score"])
            engine._notify(instance, "status", f"dupflag-{instance.id}",
                           note="possible duplicate", of=match.id, score=score)
    else:
        engine.sync_pause_state(profile)
        if instance.status == 3 and profile.resolved_at is None:  # Resolved
            engine.resolve(profile)
