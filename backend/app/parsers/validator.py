from __future__ import annotations

import hashlib
import io
import mimetypes
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings
from app.core.exceptions import ValidationAppError

ALLOWED_EXTENSIONS: dict[str, set[str]] = {
    "pdf": {"application/pdf"},
    "docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
    "doc": {"application/msword", "application/x-ole-storage", "application/octet-stream"},
    "txt": {"text/plain", "application/octet-stream"},
    "md": {"text/markdown", "text/x-markdown", "text/plain", "application/octet-stream"},
    "html": {"text/html", "application/xhtml+xml", "text/plain"},
    "csv": {"text/csv", "application/csv", "text/plain", "application/vnd.ms-excel"},
    "xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/zip",
        "application/octet-stream",
    },
    "pptx": {
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/zip",
        "application/octet-stream",
    },
    "json": {"application/json", "text/json", "text/plain"},
    "xml": {"application/xml", "text/xml", "text/plain"},
}

EXT_TO_CANONICAL_MIME: dict[str, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "doc": "application/msword",
    "txt": "text/plain",
    "md": "text/markdown",
    "html": "text/html",
    "csv": "text/csv",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "json": "application/json",
    "xml": "application/xml",
}

_DISALLOWED_SIGNATURES: list[tuple[bytes, str]] = [
    (b"MZ", "Windows PE executable header detected"),
    (b"\x7fELF", "Linux ELF executable header detected"),
    (b"\xca\xfe\xba\xbe", "Mach-O binary header detected"),
    (b"\xfe\xed\xfa", "Mach-O binary header detected"),
]


@dataclass
class ValidatedUpload:
    sanitized_filename: str
    extension: str
    mime_type: str
    size_bytes: int
    sha256_hash: str


def sanitize_filename(filename: str) -> str:
    # Strip any path traversal components and control characters
    base = filename.replace("\\", "/").split("/")[-1]
    base = re.sub(r"[\x00-\x1f\x7f<>:\"|?*]", "_", base).strip()
    if not base or base in {".", ".."}:
        raise ValidationAppError("Invalid filename", code="invalid_filename")
    return base[:240]


def detect_extension_and_mime(filename: str, claimed_mime: str | None, data: bytes) -> tuple[str, str]:
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext == "htm":
        ext = "html"
    if ext == "markdown":
        ext = "md"

    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationAppError(
            f"Unsupported file extension '.{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
            code="unsupported_file_type",
        )

    for sig, reason in _DISALLOWED_SIGNATURES:
        if data.startswith(sig):
            raise ValidationAppError(
                f"Rejected unsafe file upload: {reason}",
                code="malicious_file_detected",
            )

    # Strict magic-byte validation for binary formats
    if ext == "pdf" and not data.lstrip()[:5].startswith(b"%PDF-"):
        raise ValidationAppError(
            "File claims to be PDF but lacks valid %PDF- magic header",
            code="invalid_file_signature",
        )

    if ext in {"docx", "xlsx", "pptx"}:
        if not data.startswith(b"PK\x03\x04"):
            raise ValidationAppError(
                f"File claims to be .{ext} but is not a valid OOXML ZIP archive",
                code="invalid_file_signature",
            )
        _check_zip_bomb(data)

    if ext == "doc":
        is_ole = data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
        is_rtf = data.lstrip().startswith(b"{\\rtf")
        is_text = b"\x00" not in data[:1024]
        if not (is_ole or is_rtf or is_text):
            raise ValidationAppError(
                "File claims to be .doc but lacks valid OLE/RTF/text signature",
                code="invalid_file_signature",
            )

    if ext == "xml":
        sample = data[:4096].decode("utf-8", errors="ignore").lower()
        if "<!entity" in sample or "<!doctype" in sample:
            # Verify via defusedxml strictly inside validator
            import defusedxml.ElementTree as DefusedET
            try:
                DefusedET.fromstring(data)
            except Exception as exc:
                raise ValidationAppError(
                    f"Unsafe or malformed XML rejected (XXE/entity guard): {exc}",
                    code="unsafe_xml_rejected",
                ) from exc

    detected = claimed_mime or mimetypes.guess_type(filename)[0] or EXT_TO_CANONICAL_MIME[ext]
    detected_base = detected.split(";")[0].strip().lower()
    if detected_base not in ALLOWED_EXTENSIONS[ext] and ext in {"pdf", "docx", "xlsx", "pptx"}:
        # Allow generic octet-stream only if magic bytes passed
        if detected_base != "application/octet-stream":
            raise ValidationAppError(
                f"MIME type '{detected_base}' does not match extension '.{ext}'",
                code="mime_mismatch",
            )

    return ext, EXT_TO_CANONICAL_MIME[ext]


def _check_zip_bomb(data: bytes) -> None:
    max_ratio = get_settings().max_zip_expansion_ratio
    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            compressed = max(len(data), 1)
            uncompressed = sum(info.file_size for info in zf.infolist())
            if uncompressed / compressed > max_ratio and uncompressed > 10 * 1024 * 1024:
                raise ValidationAppError(
                    f"ZIP archive expansion ratio exceeds safety limit ({max_ratio}x)",
                    code="zip_bomb_detected",
                )
            for info in zf.infolist():
                if ".." in info.filename or info.filename.startswith("/"):
                    raise ValidationAppError(
                        "ZIP archive contains unsafe path traversal entry",
                        code="malicious_archive",
                    )
    except zipfile.BadZipFile as exc:
        raise ValidationAppError("Corrupted OOXML archive", code="corrupt_archive") from exc


def validate_upload(filename: str, data: bytes, claimed_mime: str | None = None) -> ValidatedUpload:
    if not data:
        raise ValidationAppError("Uploaded file is empty", code="empty_file")
    max_bytes = get_settings().max_upload_size_bytes
    if len(data) > max_bytes:
        raise ValidationAppError(
            f"File size ({len(data)} bytes) exceeds maximum allowed ({max_bytes} bytes)",
            code="file_too_large",
        )
    if ".." in filename or filename.startswith("/") or filename.startswith("\\"):
        raise ValidationAppError(
            "Filename contains disallowed path traversal sequence",
            code="path_traversal_detected",
        )
    sanitized = sanitize_filename(filename)
    ext, canonical_mime = detect_extension_and_mime(sanitized, claimed_mime, data)
    digest = hashlib.sha256(data).hexdigest()
    return ValidatedUpload(
        sanitized_filename=sanitized,
        extension=ext,
        mime_type=canonical_mime,
        size_bytes=len(data),
        sha256_hash=digest,
    )
