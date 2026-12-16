from django.urls import path

from .api import Assignees, Sections, Subsections, Systems


urlpatterns = [
    path("systems/", Systems.as_view(), name="catalog-systems"),
    path("sections/", Sections.as_view(), name="catalog-sections"),
    path("subsections/", Subsections.as_view(), name="catalog-subsections"),
    path("assignees/", Assignees.as_view(), name="catalog-assignees"),
]
