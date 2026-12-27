import stat
import subprocess
from contextlib import contextmanager
from pathlib import PurePosixPath
from uuid import uuid4
from xml.etree import ElementTree
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile

from django.db import transaction
from django.core.exceptions import ValidationError
from rest_framework import serializers

from apps.attachments.validation import MIME_TYPES, extension, safe_download_name, valid_media, validate_file
from config.malware import scan_upload

from .models import TicketAttachment


MIB = 1024 * 1024
EXTRA_TYPES = {
    ".m4a": "audio/mp4",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".zip": "application/zip",
}
FILE_TYPES = MIME_TYPES | EXTRA_TYPES
FILE_LIMITS = {
    suffix: (10 if mime.startswith(("audio/", "video/")) or suffix == ".zip" else 8) * MIB
    for suffix, mime in FILE_TYPES.items()
}
MAX_FILES = 4
ARCHIVE_SUFFIXES = {".txt", ".csv", ".jpg", ".jpeg", ".png", ".webp", ".pdf", ".wav", ".mp3", ".m4a", ".mp4", ".webm"}
OFFICE_TYPES = {
    ".docx": ("/word/document.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"),
    ".xlsx": ("/xl/workbook.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"),
}


def read_xml(archive, name):
    payload = archive.read(name)
    if len(payload) > 2 * MIB or b"<!DOCTYPE" in payload.upper() or b"\x00" in payload:
        raise ValueError("Unsafe XML metadata.")
    return ElementTree.fromstring(payload)


def validate_archive(upload, suffix):
    if upload.read(4) != b"PK\x03\x04":
        return False
    upload.seek(0)
    with ZipFile(upload) as archive:
        files = archive.infolist()
        if not files or len(files) > 200 or sum(item.file_size for item in files) > 40 * MIB:
            return False
        names = set()
        for item in files:
            clean = item.filename.rstrip("/")
            parts = clean.casefold().split("/")
            normalized = "/".join(parts)
            if (
                any(not part or part in {".", ".."} or part.endswith((".", " ")) for part in parts)
                or "\\" in clean or ":" in clean or "\x00" in item.orig_filename
                or normalized in names or stat.S_ISLNK(item.external_attr >> 16)
                or item.flag_bits & 1 or item.compress_type not in {ZIP_DEFLATED, ZIP_STORED}
            ):
                return False
            names.add(normalized)
            if item.is_dir():
                continue
            if suffix == ".zip" and extension(clean) not in ARCHIVE_SUFFIXES:
                return False
            if suffix == ".zip":
                with archive.open(item) as entry:
                    prefix = entry.read(32)
                if prefix.startswith((b"MZ", b"\x7fELF", b"#!", b"PK\x03\x04")):
                    return False
            if suffix != ".zip" and (
                any(part in {"activex", "embeddings"} or "vbaproject" in part for part in parts)
                or PurePosixPath(clean).suffix.lower() not in {".rels", ".xml", ".jpg", ".jpeg", ".png", ".webp", ".gif"}
            ):
                return False
        if archive.testzip() is not None:
            return False
        if suffix in OFFICE_TYPES:
            expected_part, expected_type = OFFICE_TYPES[suffix]
            if expected_part[1:] not in archive.namelist():
                return False
            types = read_xml(archive, "[Content_Types].xml")
            if not any(
                node.attrib.get("PartName") == expected_part and node.attrib.get("ContentType") == expected_type
                for node in types
            ):
                return False
            for name in archive.namelist():
                if name.lower().endswith(".rels") and any(
                    node.attrib.get("TargetMode", "").casefold() == "external" for node in read_xml(archive, name)
                ):
                    return False
    return True


def validate_ticket_file(upload):
    suffix = extension(upload.name)
    if suffix not in FILE_TYPES:
        raise ValidationError("This file extension is not allowed.", code="invalid_extension")
    if not 0 < upload.size <= FILE_LIMITS[suffix]:
        raise ValidationError("The file is empty or exceeds its size limit.", code="invalid_size")
    if suffix in MIME_TYPES:
        return validate_file(upload, max_bytes=FILE_LIMITS[suffix])
    try:
        if suffix == ".m4a":
            valid = valid_media(upload, suffix, spec=("audio/mp4", "mov", "audio"))
        else:
            valid = validate_archive(upload, suffix)
    except (OSError, ValueError, BadZipFile, ElementTree.ParseError, KeyError, RuntimeError, subprocess.SubprocessError):
        valid = False
    finally:
        upload.seek(0)
    if not valid:
        raise ValidationError("File content does not match an allowed format.", code="invalid_content")
    scan_upload(upload)
    return FILE_TYPES[suffix]


def validate_attachments(uploads):
    if len(uploads) > MAX_FILES:
        raise serializers.ValidationError("Too many attachments.", code="too_many_files")
    for upload in uploads:
        try:
            upload.detected_mime_type = validate_ticket_file(upload)
        except ValidationError as error:
            raise serializers.ValidationError(error.message, code=error.code) from error
    return uploads


def save_attachments(message, uploads, stored):
    for upload in uploads:
        suffix = extension(upload.name)
        attachment = TicketAttachment(
            message=message, original_name=safe_download_name(upload.name),
            content_type=upload.detected_mime_type, size_bytes=upload.size,
        )
        attachment.file.save(uuid4().hex + suffix, upload, save=False)
        stored.append(attachment.file)
        attachment.save()


@contextmanager
def ticket_transaction():
    stored = []
    try:
        with transaction.atomic():
            yield stored
    except Exception:
        for file in stored:
            file.storage.delete(file.name)
        raise
