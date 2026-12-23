from django.urls import path

from .api import Notifications, TicketOpened, UnreadCount


urlpatterns = [
    path("", Notifications.as_view(), name="notification-list"),
    path("unread-count/", UnreadCount.as_view(), name="notification-count"),
    path("tickets/<uuid:pk>/opened/", TicketOpened.as_view(), name="notification-ticket-opened"),
]
