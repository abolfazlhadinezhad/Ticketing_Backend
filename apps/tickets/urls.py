from django.urls import path

from .feedback import Feedback, Reopen
from .replies import ReplyDetail, ReplyList

from .api import (
    Assign, AvailableAssignees, ChangePriority, ChangeStatus, Details, Download,
    FilterOptions, History, MessageReads, Messages, Overview, TicketList, Transfer, UploadOptions,
)


urlpatterns = [
    path("", TicketList.as_view(), name="ticket-list"),
    path("upload-options/", UploadOptions.as_view(), name="ticket-upload-options"),
    path("filter-options/", FilterOptions.as_view(), name="ticket-filter-options"),
    path("overview/", Overview.as_view(), name="ticket-overview"),
    path("saved-replies/", ReplyList.as_view(), name="saved-reply-list"),
    path("saved-replies/<uuid:pk>/", ReplyDetail.as_view(), name="saved-reply-detail"),
    path("<uuid:pk>/", Details.as_view(), name="ticket-detail"),
    path("<uuid:pk>/messages/", Messages.as_view(), name="ticket-messages"),
    path("<uuid:pk>/messages/read/", MessageReads.as_view(), name="ticket-message-reads"),
    path("<uuid:pk>/history/", History.as_view(), name="ticket-history"),
    path("<uuid:pk>/status/", ChangeStatus.as_view(), name="ticket-status"),
    path("<uuid:pk>/priority/", ChangePriority.as_view(), name="ticket-priority"),
    path("<uuid:pk>/assignment/", Assign.as_view(), name="ticket-assignment"),
    path("<uuid:pk>/assignees/", AvailableAssignees.as_view(), name="ticket-assignees"),
    path("<uuid:pk>/transfer/", Transfer.as_view(), name="ticket-transfer"),
    path("<uuid:pk>/feedback/", Feedback.as_view(), name="ticket-feedback"),
    path("<uuid:pk>/reopen/", Reopen.as_view(), name="ticket-reopen"),
    path("<uuid:pk>/attachments/<uuid:attachment>/download/", Download.as_view(), name="ticket-download"),
]
