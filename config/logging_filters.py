import logging
import re

from django.conf import settings
from django.views.debug import SafeExceptionReporterFilter


CANDIDATE = re.compile(r"/[A-Za-z0-9_-]{20,}")


class SafeTicketingReporterFilter(SafeExceptionReporterFilter):
    hidden_settings = re.compile(SafeExceptionReporterFilter.hidden_settings.pattern + "|ADMIN_ENTRY_PATH", re.I)


class RedactAdminEntry(logging.Filter):
    def filter(self, record):
        path = getattr(settings, "ADMIN_ENTRY_PATH", "")

        def redact(value):
            if path:
                value = value.replace(path, "/[redacted]")
            return CANDIDATE.sub("/[redacted]", value)

        record.msg, record.args = redact(record.getMessage()), ()
        if record.exc_info:
            record.exc_text = redact(logging.Formatter().formatException(record.exc_info))
        return True
