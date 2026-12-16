import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.text import get_valid_filename
from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject

from config.malware import scan_upload


IMAGE_TYPES = {
    ".jpg": ("image/jpeg", "JPEG"), ".jpeg": ("image/jpeg", "JPEG"),
    ".png": ("image/png", "PNG"), ".webp": ("image/webp", "WEBP"),
}
MEDIA_TYPES = {
    ".mp3": ("audio/mpeg", "mp3", "audio"),
    ".wav": ("audio/wav", "wav", "audio"),
    ".mp4": ("video/mp4", "mov", "video"),
    ".webm": ("video/webm", "matroska", "video"),
}
MIME_TYPES = {ext: spec[0] for ext, spec in (IMAGE_TYPES | MEDIA_TYPES).items()} | {".pdf": "application/pdf"}
ACTIVE_PDF_KEYS = {"/AA", "/OpenAction", "/JS", "/JavaScript", "/Launch", "/XFA", "/RichMedia", "/EmbeddedFiles"}
ACTIVE_PDF_TYPES = {"/JavaScript", "/Launch", "/SubmitForm", "/ImportData", "/Rendition", "/EmbeddedFile", "/FileAttachment"}
MAX_IMAGE_PIXELS = 20_000_000


def extension(name):
    return Path(name).suffix.lower()


def safe_download_name(filename):
    stem = Path(filename).stem
    # Keep unicode titles but exclude punctuation and control characters from the download name.
    stem = "".join(char for char in stem if char.isalnum() or char in " _-").strip()[:100]
    return get_valid_filename(stem or "attachment") + extension(filename)


def attachment_path(instance, filename):
    return f"faq/answers/{uuid4().hex}{extension(filename)}"


def cover_path(instance, filename):
    return f"faq/covers/{uuid4().hex}{extension(filename)}"


def valid_image(upload, suffix):
    expected_format = IMAGE_TYPES[suffix][1]
    with Image.open(upload, formats=[expected_format]) as image:
        if image.width * image.height > MAX_IMAGE_PIXELS or getattr(image, "n_frames", 1) != 1:
            return False
        image.verify()
    upload.seek(0)
    with Image.open(upload, formats=[expected_format]) as image:
        image.load()
    return True


def valid_pdf(upload):
    if not upload.read(8).startswith(b"%PDF-"):
        return False
    upload.seek(0)
    document = PdfReader(upload, strict=True)
    if document.is_encrypted or not document.pages:
        return False
    queue = [document.trailer["/Root"]]
    visited = set()
    while queue:
        obj = queue.pop()
        if isinstance(obj, IndirectObject):
            key = (obj.idnum, obj.generation)
            if key in visited:
                continue
            visited.add(key)
            if len(visited) > 10_000:
                return False
            obj = obj.get_object()
        if isinstance(obj, DictionaryObject):
            if ACTIVE_PDF_KEYS.intersection(obj) or any(
                str(obj.get(field, "")) in ACTIVE_PDF_TYPES for field in ("/Type", "/Subtype", "/S")
            ):
                return False
            queue.extend(obj.values())
        elif isinstance(obj, ArrayObject):
            queue.extend(obj)
    return True


def valid_media(upload, suffix, *, spec=None):
    header = upload.read(128)
    upload.seek(0)
    if suffix == ".wav" and not (header.startswith(b"RIFF") and header[8:12] == b"WAVE"):
        return False
    if suffix in {".mp4", ".m4a"} and header[4:8] != b"ftyp":
        return False
    if suffix == ".webm" and not (header.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in header):
        return False

    _, demuxer, stream_type = spec or MEDIA_TYPES[suffix]
    stream = "a" if stream_type == "audio" else "v"
    with TemporaryDirectory(prefix="ticketing-faq-") as directory:
        path = Path(directory) / "upload"
        with path.open("wb") as target:
            shutil.copyfileobj(upload, target)
        result = subprocess.run(
            [get_ffmpeg_exe(), "-v", "error", "-xerror", "-nostdin", "-max_alloc", "33554432",
             "-protocol_whitelist", "file", "-threads", "1", "-f", demuxer, "-i", str(path),
             "-map", f"0:{stream}:0", "-threads", "1", "-filter_threads", "1",
             "-sn", "-dn", "-progress", "pipe:1", "-f", "null", "-"],
            capture_output=True, timeout=8, check=True,
        )
    return not result.stderr and bool(re.search(rb"^out_time_us=[1-9]\d*$", result.stdout, re.MULTILINE))


def validate_file(upload, *, image_only=False, max_bytes=None):
    suffix = extension(upload.name)
    if suffix not in (IMAGE_TYPES if image_only else MIME_TYPES):
        raise ValidationError("This file extension is not allowed.", code="invalid_extension")
    limit = settings.FAQ_MAX_ATTACHMENT_BYTES if max_bytes is None else max_bytes
    if not 0 < upload.size <= limit:
        raise ValidationError("This file exceeds the allowed size or is empty.", code="invalid_size")
    try:
        if suffix in IMAGE_TYPES:
            valid = valid_image(upload, suffix)
        elif suffix == ".pdf":
            valid = valid_pdf(upload)
        else:
            valid = valid_media(upload, suffix)
    except (
        UnidentifiedImageError, Image.DecompressionBombError, PyPdfError, subprocess.SubprocessError,
        OSError, ValueError, TypeError, KeyError, IndexError, EOFError, RecursionError, SyntaxError,
    ):
        valid = False
    finally:
        upload.seek(0)
    if not valid:
        raise ValidationError("File content does not match an allowed format.", code="invalid_content")
    scan_upload(upload)
    return MIME_TYPES[suffix]


def validate_cover(upload):
    validate_file(upload, image_only=True)
