from django.urls import path

from . import platform, views

app_name = "public"

urlpatterns = [
    path("", views.landing, name="landing"),
    path("demo/", views.demo_request, name="demo"),
    path("privacidad/", views.privacy, name="privacy"),
    path("terminos/", views.terms, name="terms"),
]

platform_patterns = (
    [
        path("", platform.home, name="home"),
        path("solicitud/<uuid:lead_id>/estado/", platform.lead_status, name="lead_status"),
        path("negocio/<uuid:business_id>/", platform.business_detail, name="business"),
        path("negocio/<uuid:business_id>/activar/", platform.toggle_business, name="toggle"),
    ],
    "platform",
)
