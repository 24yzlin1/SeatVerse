"""AI base capability (P2 C3): shared daily limit and graceful degradation.

Covers the cross-endpoint contract: seat recommendation and chat consume the
same per-user daily budget, an over-limit user gets 429 from both, and a
configured-but-broken provider degrades without ever producing a 500.
"""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.repos.ai import AIInteractionKind, count_today, record_interaction
from tests.helpers import auth_headers, login


def _chat(client: TestClient, token: str, event_id: int = 2) -> dict[str, object]:
    body: dict[str, object] = client.post(
        "/api/ai/chat",
        headers=auth_headers(token),
        json={
            "eventId": event_id,
            "messages": [{"role": "user", "content": "几点开始？"}],
        },
    ).json()
    return body


def _recommend(client: TestClient, token: str, count: int = 2) -> dict[str, object]:
    body: dict[str, object] = client.post(
        "/api/ai/seat-recommendation",
        headers=auth_headers(token),
        json={"eventId": 2, "count": count},
    ).json()
    return body


def _fill_quota(user_id: int, kind: AIInteractionKind) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    for _ in range(30):
        record_interaction(user_id, kind, 2, now_iso, ok=True)


def test_seat_recommendation_rows_exhaust_chat_quota(client: TestClient) -> None:
    token, user_id = login(client, "user01@seatverse.local")
    _fill_quota(user_id, "seat_recommendation")

    chat_body = _chat(client, token)
    assert chat_body["code"] == 429
    assert chat_body["message"] == "Daily AI usage limit reached"
    assert chat_body["payload"] is None


def test_chat_rows_exhaust_seat_recommendation_quota(client: TestClient) -> None:
    token, user_id = login(client, "user02@seatverse.local")
    _fill_quota(user_id, "chat")

    rec_body = _recommend(client, token)
    assert rec_body["code"] == 429
    assert rec_body["message"] == "Daily AI usage limit reached"


def test_chat_call_is_recorded_for_the_quota(client: TestClient) -> None:
    token, user_id = login(client, "user03@seatverse.local")
    assert count_today(user_id, _today_start()) == 0

    _chat(client, token)  # no model configured -> 503, but still an audited call
    assert count_today(user_id, _today_start()) == 1


def test_chat_degrades_to_503_when_model_unreachable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SEATVERSE_AI_BASE_URL", "http://127.0.0.1:9/v1")
    monkeypatch.setenv("SEATVERSE_AI_API_KEY", "test-key")
    monkeypatch.setenv("SEATVERSE_AI_MODEL", "test-model")

    token, _ = login(client, "user04@seatverse.local")
    body = _chat(client, token)
    assert body["code"] == 503
    assert body["message"] == "AI assistant is temporarily unavailable"
    assert body["payload"] is None


def test_unconfigured_ai_leaves_other_endpoints_intact(client: TestClient) -> None:
    # With no AI env set, platform endpoints keep working (no crash at startup).
    body = client.get("/api/events?status=published&ended=false").json()
    assert body["code"] == 200
    assert isinstance(body["payload"], dict)


def _today_start() -> str:
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
