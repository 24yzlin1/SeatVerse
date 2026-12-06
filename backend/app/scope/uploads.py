"""HTTP entry point for image uploads (`POST /api/uploads`).

Login required, no role distinction. The route only reads the multipart stream
and delegates validation/storage to `app/core/uploads.py`; it never touches the
filesystem itself.
"""

from fastapi import APIRouter, Depends, File, UploadFile

from app.core.uploads import read_upload_bytes, store_upload
from app.scope.authentication import require_identity
from app.scope.common import ok
from app.types.authentication import Identity
from app.types.common import ResponsePayload
from app.types.uploads import UploadPayload

router = APIRouter(prefix="/uploads", tags=["uploads"])


@router.post("")
def upload(
    file: UploadFile = File(...),
    identity: Identity = Depends(require_identity),
) -> ResponsePayload[UploadPayload]:
    contents = read_upload_bytes(file.file)
    return ok(store_upload(contents, file.content_type))
