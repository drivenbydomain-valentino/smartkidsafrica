# smarttech/urls.py
from django.urls import path
from . import views

app_name = "smarttech"

urlpatterns = [
    path("", views.smarttech_dashboard, name="dashboard"),
    path("courses/", views.smarttech_dashboard, name="courses"),
    path("sandbox/", views.sandbox_runner, name="sandbox"),
    path("sandbox/<slug:slug>/", views.sandbox_runner, name="sandbox_track"),
    path("sandbox/<slug:slug>/<int:lesson_id>/", views.sandbox_runner, name="sandbox_lesson"),
    path("lessons/<int:lesson_id>/submit/", views.submit_lesson_code, name="submit_lesson_code"),
    path("courses/<slug:slug>/", views.course_detail, name="course_detail"),
    path("courses/<slug:slug>/enroll/", views.enroll_track, name="enroll_track"),
    path("pricing/", views.smarttech_pricing, name="pricing"),
    path("favicon.ico", views.smarttech_favicon, name="favicon"),
    path("manifest.json", views.smarttech_manifest, name="manifest"),
    path("sw.js", views.smarttech_service_worker, name="service_worker"),
]