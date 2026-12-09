from django.urls import path
from . import views as smarttech_views
from . import views

app_name = "smarttech"

urlpatterns = [
    path("", smarttech_views.smarttech_dashboard, name="dashboard"),
    path("courses/", views.smarttech_dashboard, name="courses"),
    path("sandbox/", smarttech_views.sandbox_runner, name="sandbox"),
    path("sandbox/<slug:slug>/", smarttech_views.sandbox_runner, name="sandbox_track"),
    path("sandbox/<slug:slug>/<int:lesson_id>/", smarttech_views.sandbox_runner, name="sandbox_lesson"),
    path("lessons/<int:lesson_id>/submit/", smarttech_views.submit_lesson_code, name="submit_lesson_code"),
    path("courses/<slug:slug>/", smarttech_views.course_detail, name="course_detail"),
    path("courses/<slug:slug>/enroll/", smarttech_views.enroll_track, name="enroll_track"),
    path("pricing/", smarttech_views.smarttech_pricing, name="pricing"),
    path("favicon.ico", smarttech_views.smarttech_favicon, name="favicon"),
    path("manifest.json", smarttech_views.smarttech_manifest, name="manifest"),
    path("sw.js", smarttech_views.smarttech_service_worker, name="service_worker"),
]
