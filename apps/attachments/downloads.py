from django.http import FileResponse
from rest_framework.exceptions import NotFound


def private_file(file, name, mime_type, *, attachment):
    if not file:
        raise NotFound()
    try:
        handle = file.open("rb")
    except FileNotFoundError as exc:
        raise NotFound() from exc
    response = FileResponse(handle, filename=name, content_type=mime_type, as_attachment=attachment)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response
