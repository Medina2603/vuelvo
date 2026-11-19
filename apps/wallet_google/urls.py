from django.urls import path

from . import views

app_name = "wallet_google"

urlpatterns = [
    path("guardar/<uuid:serial>/", views.save, name="save"),
]
