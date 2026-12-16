from django.urls import path

from .answers import MyFAQAnswerList, PublishedAnswerDetail, PublishedAnswerList
from .downloads import FAQAttachmentView, FAQCoverView, FAQUploadOptions
from .views import FAQCategoryList, FAQPostDetail, FAQPostList
from .votes import FAQVoteView


urlpatterns = [
    path("categories/", FAQCategoryList.as_view(), name="faq-categories"),
    path("upload-options/", FAQUploadOptions.as_view(), name="faq-upload-options"),
    path("posts/", FAQPostList.as_view(), name="faq-posts"),
    path("posts/featured/", FAQPostList.as_view(featured_only=True), name="faq-featured"),
    path("posts/<str:slug>/", FAQPostDetail.as_view(), name="faq-post"),
    path("posts/<str:slug>/answers/", PublishedAnswerList.as_view(), name="faq-answers"),
    path("posts/<str:slug>/my-answers/", MyFAQAnswerList.as_view(), name="faq-my-answers"),
    path("posts/<str:slug>/cover/", FAQCoverView.as_view(), name="faq-cover"),
    path("answers/<uuid:pk>/", PublishedAnswerDetail.as_view(), name="faq-answer"),
    path("answers/<uuid:pk>/vote/", FAQVoteView.as_view(), name="faq-vote"),
    path("attachments/<uuid:pk>/download/", FAQAttachmentView.as_view(), name="faq-attachment"),
]
