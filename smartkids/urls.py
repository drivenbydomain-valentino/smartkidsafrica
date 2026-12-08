from pathlib import Path
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path
from smarttech import views as smarttech_views


def pwa_manifest(request):
    manifest_path = Path(settings.BASE_DIR) / "static" / "cbt" / "manifest.json"
    return HttpResponse(
        manifest_path.read_text(encoding="utf-8"),
        content_type="application/manifest+json",
    )


def pwa_sw(request):
    sw_path = Path(settings.BASE_DIR) / "static" / "cbt" / "sw.js"
    response = HttpResponse(
        sw_path.read_text(encoding="utf-8"),
        content_type="application/javascript",
    )
    response["Service-Worker-Allowed"] = "/cbt/"
    return response


urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('club.urls')),
    path("cbt/", include("cbt.urls")),
    path("erp/", include("erp.urls")),
    path("favicon.ico", smarttech_views.smarttech_favicon, name="favicon"),
    path("manifest.json", smarttech_views.smarttech_manifest, name="manifest"),
    path("sw.js", smarttech_views.smarttech_service_worker, name="service_worker"),
    path("smarttech/", include("smarttech.urls", namespace="smarttech")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)