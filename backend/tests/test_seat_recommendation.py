"""Seat recommendation contract: success, 400/401/404/409/429 and degradation.

Event 2 is the future, published activity seeded by `conftest` (10 rows x 12
seats, all available). No model is configured in tests, so the endpoint must
degrade to `source = "rules"` and still return 200.
"""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.repos.ai import record_interaction
from tests.helpers import auth_headers, book, login


def _recommend(
    client: TestClient,
    token: str,
    *,
    event_id: int = 2,
    count: int = 2,
    preferences: dict[str, object] | None = None,
    note: str | None = None,
) -> dict[str, object]:
    body: dict[str, object] = {
        "eventId": event_id,
        "count": count,
    }
    if preferences is not None:
        body["preferences"] = preferences
    if note is not None:
        body["note"] = note
    response: dict[str, object] = client.post(
        "/api/ai/seat-recommendation",
        headers=auth_headers(token),
        json=body,
    ).json()
    return response


def test_requires_login(client: TestClient) -> None:
    body = client.post(
        "/api/ai/seat-recommendation",
        json={"eventId": 2, "count": 2},
    ).json()
    assert body["code"] == 401


def test_recommends_contiguous_available_seats(client: TestClient) -> None:
    token, _ = login(client, "user01@seatverse.local")
    body = _recommend(client, token, count=2)

    assert body["code"] == 200
    payload = body["payload"]
    assert isinstance(payload, dict)
    assert payload["source"] == "rules"  # no model configured
    assert payload["seatIds"] == [6, 7]

    seats = payload["seats"]
    assert isinstance(seats, list) and len(seats) == 2
    rows = {seat["row"] for seat in seats}
    numbers = sorted(seat["number"] for seat in seats)
    assert len(rows) == 1, "recommended seats must share one row"
    assert numbers[1] - numbers[0] == 1, "recommended seats must be adjacent"
    assert isinstance(payload["reason"], str) and 0 < len(payload["reason"]) <= 80

    # The recommendation must not lock inventory: the seats are still bookable.
    booking = book(client, token, 2, payload["seatIds"])
    assert booking["code"] == 200


def test_near_front_preference_prefers_first_row(client: TestClient) -> None:
    token, _ = login(client, "user01@seatverse.local")
    body = _recommend(
        client,
        token,
        count=2,
        preferences={"nearFront": True, "together": True, "avoidEdges": True},
    )
    assert body["code"] == 200
    payload = body["payload"]
    assert isinstance(payload, dict)
    first_seat = payload["seats"][0]
    assert first_seat["row"] == 1


def test_degrades_to_rules_without_model(client: TestClient) -> None:
    token, _ = login(client, "user02@seatverse.local")
    body = _recommend(client, token, count=3)
    assert body["code"] == 200
    payload = body["payload"]
    assert isinstance(payload, dict)
    assert payload["source"] == "rules"
    assert len(payload["seatIds"]) == 3


def test_degrades_to_rules_when_model_unreachable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Point the client at a closed port: the call fails, and the endpoint must
    # still answer 200 from the rules engine rather than raising a 500.
    monkeypatch.setenv("SEATVERSE_AI_BASE_URL", "http://127.0.0.1:9/v1")
    monkeypatch.setenv("SEATVERSE_AI_API_KEY", "test-key")
    monkeypatch.setenv("SEATVERSE_AI_MODEL", "test-model")

    token, _ = login(client, "user02@seatverse.local")
    body = _recommend(client, token, count=2)
    assert body["code"] == 200
    payload = body["payload"]
    assert isinstance(payload, dict)
    assert payload["source"] == "rules"
    assert len(payload["seatIds"]) == 2


def test_no_adjacent_seats_returns_409(client: TestClient) -> None:
    token, _ = login(client, "user03@seatverse.local")
    # Break every row into runs shorter than 5 by booking seat 4 and 8 (1-based).
    blocking_ids = [
        (row - 1) * 12 + number for row in range(1, 11) for number in (4, 8)
    ]
    assert book(client, token, 2, blocking_ids)["code"] == 200

    body = _recommend(client, token, count=5)
    assert body["code"] == 409
    assert body["payload"] is None
    assert body["message"] == (
        "No adjacent seats are available for the requested party size"
    )


def test_daily_limit_returns_429(client: TestClient) -> None:
    token, user_id = login(client, "user04@seatverse.local")
    now_iso = datetime.now(timezone.utc).isoformat()
    for _ in range(30):
        record_interaction(user_id, "seat_recommendation", 2, now_iso, ok=True)

    body = _recommend(client, token, count=2)
    assert body["code"] == 429
    assert body["payload"] is None
    assert body["message"] == "Daily AI usage limit reached"


def test_rejects_out_of_range_count(client: TestClient) -> None:
    token, _ = login(client, "user05@seatverse.local")
    body = _recommend(client, token, count=7)
    assert body["code"] == 400
    assert body["message"] == "Seat count must be between 1 and 6"


def test_rejects_overlong_note(client: TestClient) -> None:
    token, _ = login(client, "user06@seatverse.local")
    body = _recommend(client, token, count=2, note="想" * 101)
    assert body["code"] == 400
    assert body["message"] == "Note must be at most 100 characters"


def test_rejects_invalid_preferences(client: TestClient) -> None:
    token, _ = login(client, "user07@seatverse.local")
    body = _recommend(client, token, count=2, preferences={"nearFront": "yes"})
    assert body["code"] == 400
    assert body["message"] == "Invalid seat preferences"


def test_unknown_event_returns_404(client: TestClient) -> None:
    token, _ = login(client, "user08@seatverse.local")
    body = _recommend(client, token, event_id=9999, count=2)
    assert body["code"] == 404
    assert body["message"] == "Event not found"


def test_closed_event_returns_409(client: TestClient) -> None:
    token, _ = login(client, "user09@seatverse.local")
    body = _recommend(client, token, event_id=3, count=2)
    assert body["code"] == 409
    assert body["message"] == "Event has stopped taking bookings"


def test_ended_event_returns_409(client: TestClient) -> None:
    token, _ = login(client, "user10@seatverse.local")
    body = _recommend(client, token, event_id=1, count=2)
    assert body["code"] == 409
    assert body["message"] == "Event has ended"
