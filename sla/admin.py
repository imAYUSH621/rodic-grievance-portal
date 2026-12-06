from django.contrib import admin

from .models import (EscalationLog, GrievanceProfile, Holiday,
                     OutboxNotification, PauseInterval, SLAEvent)

admin.site.register(Holiday)
admin.site.register(GrievanceProfile)
admin.site.register(PauseInterval)
admin.site.register(EscalationLog)
admin.site.register(SLAEvent)
admin.site.register(OutboxNotification)
