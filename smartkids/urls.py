from pathlib import Path

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.urls import include, path
from django.views.decorators.cache import never_cache
from smarttech import views as smarttech_views

try:
    from django.contrib.auth.decorators import login_not_required
except ImportError:
    def login_not_required(view_func):
        return view_func


@login_not_required
def pwa_manifest(request):
    manifest_path = Path(settings.BASE_DIR) / "templates" / "manifest.json"
    if not manifest_path.exists():
        raise Http404("Manifest not found")
    response = HttpResponse(
        manifest_path.read_text(encoding="utf-8"),
        content_type="application/manifest+json; charset=utf-8",
    )
    response["Cache-Control"] = "public, max-age=3600"
    return response


@login_not_required
@never_cache
def pwa_sw(request):
    sw_path = Path(settings.BASE_DIR) / "templates" / "sw.js"
    if not sw_path.exists():
        raise Http404("Service worker not found")
    response = HttpResponse(
        sw_path.read_text(encoding="utf-8"),
        content_type="application/javascript; charset=utf-8",
    )
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


@login_not_required
@never_cache
def offline_view(request):
    response = render(request, "offline.html")
    response["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("club.urls")),
    path("cbt/", include("cbt.urls")),
    path("erp/", include("erp.urls")),
    path("favicon.ico", smarttech_views.smarttech_favicon, name="favicon"),
    path("manifest.json", pwa_manifest, name="manifest"),
    path("sw.js", pwa_sw, name="service_worker"),
    path("offline/", offline_view, name="offline"),
    path("smarttech/", include("smarttech.urls", namespace="smarttech")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)