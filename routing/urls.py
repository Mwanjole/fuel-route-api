from django.urls import path
from django.views.generic import RedirectView

from . import views

urlpatterns = [
    path("api/route/", views.RouteView.as_view(), name="route"),
    path("map/", views.map_page, name="map"),
    path("", RedirectView.as_view(pattern_name="map", query_string=True)),
]
