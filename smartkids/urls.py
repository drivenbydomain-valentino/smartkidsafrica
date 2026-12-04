from pathlib import Path
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path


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
    path('accounts/', include('django.contrib.auth.urls')),
    path("manifest.json", pwa_manifest, name="pwa_manifest"),
    path("sw.js", pwa_sw, name="pwa_sw"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)