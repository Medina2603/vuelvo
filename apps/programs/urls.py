from django.urls import path

from . import views

app_name = "programs"

urlpatterns = [
    path("tarjeta/", views.editor, name="editor"),
    path("tarjeta/preview-strip.png", views.preview_strip, name="preview_strip"),
    path("publicar/", views.publish, name="publish"),
    path("publicar/poster-<str:size>.pdf", views.poster_download, name="poster"),
    path("publicar/redes.png", views.social_download, name="social"),
    path("publicar/qr.<str:fmt>", views.qr_download, name="qr"),
]
