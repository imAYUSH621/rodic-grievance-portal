from django.urls import path

from . import views

urlpatterns = [
    path("dashboard/", views.dashboard, name="sla-dashboard"),
    path("audit/", views.audit_trail, name="sla-audit"),
    path("export/tickets.csv", views.export_csv, name="sla-export"),
    path("api/ticket/<int:ticket_id>.json", views.contractor_ticket_json,
         name="sla-contractor-json"),
    path("healthz/", views.healthz, name="sla-healthz"),
]
