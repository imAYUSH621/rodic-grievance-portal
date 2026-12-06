from django.apps import AppConfig


class SlaConfig(AppConfig):
    name = "sla"
    verbose_name = "Rodic SLA engine"

    def ready(self):
        from . import signals  # noqa: F401
