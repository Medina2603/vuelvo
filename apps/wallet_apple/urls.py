from django.urls import path

from . import views

app_name = "wallet_apple"

urlpatterns = [
    path("pass/<uuid:serial>/", views.download, name="download"),
]
