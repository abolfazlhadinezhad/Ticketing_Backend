from uuid import uuid4

from django.conf import settings

from apps.attachments.validation import extension, validate_file


def attachment_path(instance, filename):
    return f"faq/answers/{uuid4().hex}{extension(filename)}"


def cover_path(instance, filename):
    return f"faq/covers/{uuid4().hex}{extension(filename)}"


def validate_cover(upload):
    validate_file(upload, max_bytes=settings.FAQ_MAX_ATTACHMENT_BYTES, image_only=True)
