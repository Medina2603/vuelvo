from django.urls import path

from . import views

app_name = "wallet_apple"

urlpatterns = [
    path("pass/<uuid:serial>/", views.download, name="download"),
    path("instalar/<uuid:serial>/", views.walletwallet_install, name="walletwallet_install"),
    path(
        "v1/devices/<str:device_id>/registrations/<str:pass_type_id>/<str:serial>",
        views.registration,
        name="registration",
    ),
    path(
        "v1/devices/<str:device_id>/registrations/<str:pass_type_id>",
        views.serials_for_device,
        name="serials",
    ),
    path("v1/passes/<str:pass_type_id>/<str:serial>", views.latest_pass, name="latest"),
    path("v1/log", views.log, name="log"),
]
