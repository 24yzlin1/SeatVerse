import pytest
from fastapi.testclient import TestClient

from tests.helpers import auth_headers, login

PROFILE_PATH = "/api/authentication/me"


def test_renaming_persists_without_replacing_avatar(client: TestClient) -> None:
    token, _ = login(client, "user01@seatverse.local")
    headers = auth_headers(token)
    avatar_url = "/api/uploads/profile.png"
    avatar = client.patch(
        PROFILE_PATH, headers=headers, json={"avatarUrl": avatar_url}
    ).json()
    assert avatar["code"] == 200, avatar

    renamed = client.patch(
        PROFILE_PATH, headers=headers, json={"name": "  新用户名  "}
    ).json()
    assert renamed["code"] == 200, renamed
    assert renamed["payload"] == {**avatar["payload"], "name": "新用户名"}
    persisted = client.get(PROFILE_PATH, headers=headers).json()
    assert persisted["payload"] == renamed["payload"]

    cleared = client.patch(PROFILE_PATH, headers=headers, json={}).json()
    assert cleared["code"] == 200, cleared
    assert cleared["payload"] == {**renamed["payload"], "avatarUrl": ""}


@pytest.mark.parametrize(
    ("profile", "message"),
    [
        ({"name": "   "}, "Name is required"),
        ({"name": "名" * 51}, "Name must be at most 50 characters"),
        ({"name": "有效", "avatarUrl": "bad"}, "Invalid avatar URL"),
    ],
)
def test_invalid_profile_update_leaves_user_unchanged(
    client: TestClient, profile: dict[str, str], message: str
) -> None:
    token, _ = login(client, "user01@seatverse.local")
    headers = auth_headers(token)
    before = client.get(PROFILE_PATH, headers=headers).json()["payload"]

    response = client.patch(PROFILE_PATH, headers=headers, json=profile).json()

    assert response["code"] == 400, response
    assert response["message"] == message
    assert client.get(PROFILE_PATH, headers=headers).json()["payload"] == before


def test_renaming_requires_login(client: TestClient) -> None:
    response = client.patch(PROFILE_PATH, json={"name": "新用户名"}).json()

    assert response["code"] == 401, response
