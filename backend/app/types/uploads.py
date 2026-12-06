"""Type definitions for `POST /api/uploads`.

See docs/contracts/api.md §4.1 for the endpoint contract.
"""

from pydantic import BaseModel


class UploadPayload(BaseModel):
    """Payload of `POST /api/uploads`.

    `url` is a site-relative path (always starts with `/api/uploads/`) usable
    directly as an `<img src>`; the client must not prepend a host or another
    `/api`.
    """

    url: str
