"""File upload storage use cases (`POST /api/uploads`).

Uploaded images are written under `backend/.db/uploads/` (already ignored by git
through the `.db/` rule) and served back by the `StaticFiles` mount registered in
`main.py`. The client-supplied filename is never trusted: the extension comes
from the validated content type and the base name is a fresh random token, so an
upload cannot choose or influence the stored path (no traversal, no spurious
extensions).

Only this module touches the uploads directory; the scope layer just reads the
incoming stream and hands the bytes over.
"""

import uuid
from pathlib import Path
from typing import BinaryIO

from app.core.common import AppError
from app.types.uploads import UploadPayload

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_UPLOADS_DIRECTORY = _BACKEND_ROOT / ".db" / "uploads"
_URL_PREFIX = "/api/uploads"
MAX_UPLOAD_BYTES = 2 * 1024 * 1024
_READ_CHUNK_BYTES = 64 * 1024
_EXTENSION_BY_CONTENT_TYPE: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def uploads_directory() -> Path:
    """The fixed directory that uploads are stored in and served from."""
    return _UPLOADS_DIRECTORY


def ensure_uploads_directory() -> Path:
    """Create the uploads directory if needed and return it.

    Called before the static mount so `StaticFiles(check_dir=True)` never fails
    on a fresh checkout.
    """
    _UPLOADS_DIRECTORY.mkdir(parents=True, exist_ok=True)
    return _UPLOADS_DIRECTORY


def build_upload_url(filename: str) -> str:
    return f"{_URL_PREFIX}/{filename}"


def _normalize_content_type(content_type: str | None) -> str:
    # Browsers may append parameters (e.g. "image/png; charset=binary").
    return (content_type or "").split(";")[0].strip().lower()


def read_upload_bytes(file_object: BinaryIO) -> bytes:
    """Read a streamed upload, rejecting oversized input while reading.

    The stream is consumed in chunks and aborted as soon as it exceeds the
    limit, so a large body never has to be buffered fully in memory.
    """
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = file_object.read(_READ_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise AppError(400, "Image must be at most 2 MiB")
        chunks.append(chunk)
    return b"".join(chunks)


def store_upload(content: bytes, content_type: str | None) -> UploadPayload:
    """Validate an uploaded image and persist it under a generated name."""
    if len(content) == 0:
        raise AppError(400, "Image file is empty")

    normalized_type = _normalize_content_type(content_type)
    extension = _EXTENSION_BY_CONTENT_TYPE.get(normalized_type)
    if extension is None:
        raise AppError(
            400, "Unsupported image type; only JPEG, PNG and WebP are allowed"
        )

    if len(content) > MAX_UPLOAD_BYTES:
        raise AppError(400, "Image must be at most 2 MiB")

    directory = ensure_uploads_directory()
    filename = f"{uuid.uuid4().hex}{extension}"
    (directory / filename).write_bytes(content)
    return UploadPayload(url=build_upload_url(filename))
