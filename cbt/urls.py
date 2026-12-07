from django.urls import path
from . import views

app_name = "cbt"

urlpatterns = [
    path("", views.cbt_dashboard_view, name="cbt_dashboard"),
    path("subscribe/", views.cbt_subscribe_view, name="cbt_subscribe"),
    path("paper/<int:paper_id>/", views.cbt_paper_start_view, name="cbt_paper_start"),
]