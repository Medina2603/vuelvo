from django.urls import path

from . import views_app

app_name = "members_app"

urlpatterns = [
    path("clientes/", views_app.member_list, name="list"),
    path("clientes/exportar.csv", views_app.member_export, name="export"),
    path("clientes/<uuid:member_id>/", views_app.member_detail, name="detail"),
    path("clientes/<uuid:member_id>/ajustar/", views_app.member_adjust, name="adjust"),
    path("clientes/<uuid:member_id>/reenviar/", views_app.member_resend, name="resend"),
    path("clientes/<uuid:member_id>/eliminar/", views_app.member_delete, name="delete"),
]
