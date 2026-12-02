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
        path("clientes/", platform.clients, name="clients"),
        path("clientes/nuevo/", platform.new_client, name="new"),
        path("clientes/<uuid:business_id>/", platform.business_detail, name="business"),
        path("clientes/<uuid:business_id>/activar/", platform.toggle_business, name="toggle"),
        path("clientes/<uuid:business_id>/google/", platform.google_sync, name="google_sync"),
        path("solicitudes/", platform.leads, name="leads"),
        path("solicitudes/<uuid:lead_id>/estado/", platform.lead_status, name="lead_status"),
        path("pagos/", platform.payments, name="payments"),
        path("pagos/<uuid:payment_id>/", platform.payment_edit, name="payment_edit"),
    ],
    "platform",
)
