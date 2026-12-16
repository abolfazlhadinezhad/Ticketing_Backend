from urllib.parse import urlsplit, urlunsplit

from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_next_link(self):
        return self.relative(super().get_next_link())

    def get_previous_link(self):
        return self.relative(super().get_previous_link())

    @staticmethod
    def relative(link):
        if link:
            parts = urlsplit(link)
            return urlunsplit(("", "", parts.path, parts.query, ""))
