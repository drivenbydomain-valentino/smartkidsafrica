# erp/urls.py
from django.urls import path
from . import views

app_name = "erp"

urlpatterns = [
    path("import-students/", views.bulk_import_students, name="bulk_import_students"),
    path("report-card/", views.parent_report_card, name="parent_report_card"),
    path("simulators/", views.financial_simulators, name="financial_simulators"),
    path("sandbox/", views.smarttech_sandbox, name="smarttech_sandbox"),
]