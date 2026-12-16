from django.urls import path

from .views import FAQCategoryList, FAQPostDetail, FAQPostList


urlpatterns = [
    path("categories/", FAQCategoryList.as_view(), name="faq-categories"),
    path("posts/", FAQPostList.as_view(), name="faq-posts"),
    path("posts/featured/", FAQPostList.as_view(featured_only=True), name="faq-featured"),
    path("posts/<str:slug>/", FAQPostDetail.as_view(), name="faq-post"),
]
