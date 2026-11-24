from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django_ratelimit.decorators import ratelimit

from apps.businesses import plan as plan_views
from apps.core import views as core_views
from apps.public import views as public_views
from apps.public.urls import platform_patterns

admin.site.login = ratelimit(key="ip", rate="20/h", method="POST", block=True)(admin.site.login)
admin.site.site_header = "Administración técnica de Vuelvo"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", public_views.health, name="health"),
    path("cron/", core_views.cron, name="cron"),
    path("pagos/wompi/eventos/", plan_views.wompi_events, name="wompi_events"),
    path("cuenta/", include("apps.accounts.urls")),
    path("app/", include("apps.analytics.urls")),
    path("app/", include("apps.businesses.urls")),
    path("app/", include("apps.programs.urls")),
    path("app/", include("apps.stamps.urls")),
    path("app/", include("apps.members.urls_app")),
    path("", include("apps.members.urls")),
    path("wallet/apple/", include("apps.wallet_apple.urls")),
    path("wallet/google/", include("apps.wallet_google.urls")),
    path("plataforma/", include(platform_patterns)),
    path("", include("apps.public.urls")),
]

handler404 = "apps.public.views.error_404"
handler500 = "apps.public.views.error_500"
handler403 = "apps.public.views.error_403"

if settings.DEBUG:
    from django.conf.urls.static import static

    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
elif getattr(settings, "MEDIA_BACKEND", "") == "db":
    from django.urls import re_path

    urlpatterns += [re_path(r"^media/(?P<path>.+)$", core_views.media, name="media")]
elif getattr(settings, "SERVE_MEDIA", False):
    # Production without S3/R2: serve uploaded logos and stamp strips from a Railway volume.
    from django.urls import re_path
    from django.views.static import serve

    urlpatterns += [
        re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    ]
