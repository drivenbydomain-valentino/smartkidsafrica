from django.urls import path
from . import views

app_name = "cbt"

urlpatterns = [
    path("", views.cbt_home, name="home"),
    path("exam/<int:paper_id>/", views.take_exam, name="take_exam"),
    path("attempt/<int:attempt_id>/sync/", views.sync_progress, name="sync_progress"),
    path("attempt/<int:attempt_id>/submit/", views.submit_exam, name="submit_exam"),
    path("attempt/<int:attempt_id>/diagnostic/", views.ai_diagnostic, name="ai_diagnostic"),
]