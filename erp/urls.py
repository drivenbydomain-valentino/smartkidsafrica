from django.urls import path
from . import views

app_name = "erp"

urlpatterns = [
    path("simulators/", views.financial_simulators, name="financial_simulators"),
    path("simulators/subscribe/", views.subscribe_finance_class, name="subscribe_finance_class"),
    path("simulators/subscribe/reset/", views.reset_finance_subscription, name="reset_finance_subscription"),
    path("sandbox/", views.smarttech_sandbox, name="smarttech_sandbox"),
    path("students/import/", views.bulk_import_students, name="bulk_import_students"),
    path("report-card/", views.parent_report_card, name="parent_report_card"),
]