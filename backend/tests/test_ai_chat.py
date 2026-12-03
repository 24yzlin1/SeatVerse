"""AI chat degradation contract: 401 without a session, 503 without a model."""

from fastapi.testclient import TestClient

from tests.helpers import auth_headers, login


def test_chat_requires_login(client: TestClient) -> None:
    body = client.post(
        "/api/ai/chat",
        json={"messages": [{"role": "user", "content": "几点开始？"}]},
    ).json()
    assert body["code"] == 401


def test_chat_degrades_to_503_without_model(client: TestClient) -> None:
    # E-04 replaces the stand-in with the real client; update this case then:
    # no model configured must still degrade to 503 instead of raising.
    token, _ = login(client, "user01@seatverse.local")
    body = client.post(
        "/api/ai/chat",
        headers=auth_headers(token),
        json={
            "eventId": 2,
            "messages": [{"role": "user", "content": "几点开始？"}],
        },
    ).json()
    assert body["code"] == 503
