from django.urls import path

from . import plan, views

app_name = "businesses"

urlpatterns = [
    path("bienvenida/", views.onboarding, name="onboarding"),
    path("negocio/", views.settings_view, name="settings"),
    path("plan/", plan.plan, name="plan"),
    path("plan/pagar/", plan.pay_wompi, name="pay_wompi"),
    path("plan/pago/", plan.pay_return, name="pay_return"),
    path("equipo/", views.team, name="team"),
    path("equipo/<uuid:membership_id>/quitar/", views.remove_access, name="remove_access"),
    path("equipo/invitacion/<uuid:invite_id>/cancelar/", views.cancel_invite, name="cancel_invite"),
    path("cambiar/<uuid:business_id>/", views.switch_business, name="switch"),
]
