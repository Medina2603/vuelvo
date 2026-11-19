from django.urls import path

from . import api, views

app_name = "stamps"

urlpatterns = [
    path("escanear/", views.scanner, name="scanner"),
    path("api/scan/lookup", api.LookupView.as_view(), name="api_lookup"),
    path("api/scan/stamp", api.StampView.as_view(), name="api_stamp"),
    path("api/scan/redeem", api.RedeemView.as_view(), name="api_redeem"),
    path("api/scan/search", api.SearchView.as_view(), name="api_search"),
    path("api/scan/enroll", api.EnrollView.as_view(), name="api_enroll"),
]
