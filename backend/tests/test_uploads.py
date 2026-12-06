"""`POST /api/uploads` and the `/api/uploads/{filename}` static serving.

Uploads are stored in the fixed `backend/.db/uploads` directory (the same
directory the static mount serves), so the autouse fixture deletes only the
files created by each test.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.uploads import MAX_UPLOAD_BYTES, uploads_directory
from tests.helpers import auth_headers, login

_PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
_WEBP_BYTES = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 8


@pytest.fixture(autouse=True)
def _clean_uploads() -> Iterator[None]:
    directory = uploads_directory()
    directory.mkdir(parents=True, exist_ok=True)
    before = set(directory.iterdir())
    yield
    for item in directory.iterdir():
        if item.is_file() and item not in before:
            item.unlink()


def _login(client: TestClient) -> str:
    token, _ = login(client, "user01@seatverse.local")
    return token


def test_upload_requires_login(client: TestClient) -> None:
    body = client.post(
        "/api/uploads",
        files={"file": ("photo.png", _PNG_BYTES, "image/png")},
    ).json()
    assert body["code"] == 401
    assert body["payload"] is None


def test_upload_returns_url_stores_file_and_serves_it(client: TestClient) -> None:
    token = _login(client)
    body = client.post(
        "/api/uploads",
        headers=auth_headers(token),
        files={"file": ("My Photo.PNG", _PNG_BYTES, "image/png")},
    ).json()

    assert body["code"] == 200
    url = body["payload"]["url"]
    assert isinstance(url, str)
    assert url.startswith("/api/uploads/") and url.endswith(".png")

    filename = url.rsplit("/", 1)[-1]
    assert filename != "My Photo.PNG", "the client filename must not be reused"
    stored = uploads_directory() / filename
    assert stored.read_bytes() == _PNG_BYTES

    served = client.get(url)
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/png"
    assert "max-age" in served.headers.get("cache-control", "")
    assert served.content == _PNG_BYTES


def test_upload_ignores_client_supplied_filename(client: TestClient) -> None:
    token = _login(client)
    body = client.post(
        "/api/uploads",
        headers=auth_headers(token),
        files={"file": ("../../../evil.exe", _PNG_BYTES, "image/png")},
    ).json()

    assert body["code"] == 200
    filename = body["payload"]["url"].rsplit("/", 1)[-1]
    assert filename.endswith(".png")
    assert ".." not in filename and "/" not in filename and "\\" not in filename
    assert (uploads_directory() / filename).exists()


def test_upload_accepts_content_type_with_parameters(client: TestClient) -> None:
    token = _login(client)
    body = client.post(
        "/api/uploads",
        headers=auth_headers(token),
        files={"file": ("p.png", _PNG_BYTES, "image/png; charset=binary")},
    ).json()
    assert body["code"] == 200
    assert body["payload"]["url"].endswith(".png")


def test_upload_serves_webp_with_correct_type(client: TestClient) -> None:
    token = _login(client)
    body = client.post(
        "/api/uploads",
        headers=auth_headers(token),
        files={"file": ("p.webp", _WEBP_BYTES, "image/webp")},
    ).json()
    assert body["code"] == 200
    served = client.get(body["payload"]["url"])
    assert served.status_code == 200
    assert served.headers["content-type"] == "image/webp"


def test_upload_rejects_unsupported_type(client: TestClient) -> None:
    token = _login(client)
    body = client.post(
        "/api/uploads",
        headers=auth_headers(token),
        files={"file": ("notes.txt", b"plain text", "text/plain")},
    ).json()
    assert body["code"] == 400
    assert body["payload"] is None
    assert "Unsupported image type" in body["message"]


def test_upload_rejects_empty_file(client: TestClient) -> None:
    token = _login(client)
    body = client.post(
        "/api/uploads",
        headers=auth_headers(token),
        files={"file": ("empty.png", b"", "image/png")},
    ).json()
    assert body["code"] == 400
    assert body["message"] == "Image file is empty"


def test_upload_rejects_oversized_file(client: TestClient) -> None:
    token = _login(client)
    oversized = b"\x00" * (MAX_UPLOAD_BYTES + 1)
    body = client.post(
        "/api/uploads",
        headers=auth_headers(token),
        files={"file": ("big.png", oversized, "image/png")},
    ).json()
    assert body["code"] == 400
    assert body["message"] == "Image must be at most 2 MiB"


def test_upload_rejects_missing_file_field(client: TestClient) -> None:
    token = _login(client)
    body = client.post("/api/uploads", headers=auth_headers(token)).json()
    assert body["code"] == 400
    assert body["payload"] is None


def test_static_upload_is_publicly_readable(client: TestClient) -> None:
    # GET /api/uploads/{filename} needs no authentication.
    token = _login(client)
    body = client.post(
        "/api/uploads",
        headers=auth_headers(token),
        files={"file": ("p.png", _PNG_BYTES, "image/png")},
    ).json()
    assert client.get(body["payload"]["url"]).status_code == 200


def test_static_missing_file_returns_404(client: TestClient) -> None:
    response = client.get("/api/uploads/does-not-exist.png")
    assert response.status_code == 404


def test_static_blocks_path_traversal(client: TestClient) -> None:
    for path in (
        "/api/uploads/..%2Fdata.db",
        "/api/uploads/%2e%2e%2f%2e%2e%2fdata.db",
        "/api/uploads/../../data.db",
    ):
        response = client.get(path)
        assert response.status_code != 200, path
