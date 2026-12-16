from django.urls import path

from .api import Assign, ChangePriority, ChangeStatus, Details, History, Messages, TicketList, Transfer


urlpatterns = [
    path("", TicketList.as_view(), name="ticket-list"),
    path("<uuid:pk>/", Details.as_view(), name="ticket-detail"),
    path("<uuid:pk>/messages/", Messages.as_view(), name="ticket-messages"),
    path("<uuid:pk>/history/", History.as_view(), name="ticket-history"),
    path("<uuid:pk>/status/", ChangeStatus.as_view(), name="ticket-status"),
    path("<uuid:pk>/priority/", ChangePriority.as_view(), name="ticket-priority"),
    path("<uuid:pk>/assignment/", Assign.as_view(), name="ticket-assignment"),
    path("<uuid:pk>/transfer/", Transfer.as_view(), name="ticket-transfer"),
]
