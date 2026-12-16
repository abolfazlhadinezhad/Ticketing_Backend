from django.urls import path

from .api import MarkAllRead, MarkRead, Notifications, UnreadCount


urlpatterns = [
    path("", Notifications.as_view(), name="notification-list"),
    path("unread-count/", UnreadCount.as_view(), name="notification-count"),
    path("read-all/", MarkAllRead.as_view(), name="notification-read-all"),
    path("<uuid:pk>/read/", MarkRead.as_view(), name="notification-read"),
]
