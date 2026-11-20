from django.urls import path

from . import views

app_name = "members"

urlpatterns = [
    path("u/<slug:slug>/", views.join, name="join"),
    path("u/<slug:slug>/listo/<uuid:serial>/", views.done, name="done"),
    path("u/<slug:slug>/privacidad/", views.privacy, name="privacy"),
    path("u/<slug:slug>/recuperar/", views.recover, name="recover"),
    path("u/<slug:slug>/entrar/", views.enter, name="enter"),
    path("c/<uuid:serial>/", views.card, name="card"),
    path("c/<uuid:serial>/manifest.json", views.card_manifest, name="card_manifest"),
    path("c/<uuid:serial>/icono.png", views.card_icon, name="card_icon"),
    path("c/sw.js", views.service_worker, name="sw"),
]
