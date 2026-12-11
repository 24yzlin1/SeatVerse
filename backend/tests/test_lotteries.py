"""Lottery API regression tests (P2 task B5, owner F).

Covers the acceptance criteria from the P2 task list:
- public read returns `null` before configuration and hides `eligibleCount`;
- only the owning organizer may configure/draw (403/404);
- after A1 a user with several bookings still occupies one draw slot;
- cancelled bookings are excluded, insufficient participants are rejected;
- repeating a draw or reconfiguring a drawn lottery returns 409;
- public winner payloads contain no email / ticket code / booking id.
"""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from httpx import Client, Response

from app.core.security import issue_token
from app.types.bookings import BookingCreateResult
from app.types.common import ResponsePayload
from app.types.lotteries import EventLotteryPublic
from tests.helpers import auth_headers, book, login


def _json(response: Response) -> ResponsePayload[object]:
    return ResponsePayload[object].model_validate_json(response.content, strict=True)


def _payload(response: Response) -> object:
    body = _json(response)
    assert body.code == 200, body
    return body.payload


def _lottery(response: Response) -> EventLotteryPublic:
    return EventLotteryPublic.model_validate(_payload(response), strict=True)


def _book(
    client: Client, token: str, event_id: int, seats: list[int]
) -> BookingCreateResult:
    body = book(client, token, event_id, seats)
    assert body.get("code") == 200, body
    return BookingCreateResult.model_validate(body["payload"], strict=True)


def _expect_error(response: Response, code: int) -> None:
    body = _json(response)
    assert body.code == code, body
    assert body.payload is None


def _insert_organizer(database_path: Path, email: str, name: str) -> int:
    connection = sqlite3.connect(database_path)
    try:
        cursor = connection.execute(
            "INSERT INTO users (name, email, password_hash, role, created_at) "
            "VALUES (?, ?, 'unused', 'organizer', ?)",
            (name, email, datetime.now(timezone.utc).isoformat()),
        )
        connection.commit()
        organizer_id = cursor.lastrowid
    finally:
        connection.close()
    assert organizer_id is not None
    return int(organizer_id)


def _count(database_path: Path, sql: str, parameters: tuple[object, ...] = ()) -> int:
    connection = sqlite3.connect(database_path)
    try:
        row = connection.execute(sql, parameters).fetchone()
        assert row is not None
        return int(row[0])
    finally:
        connection.close()


def test_lottery_public_config_and_permissions(
    client: Client, database_path: Path
) -> None:
    organizer_token, _ = login(client, "organizer@seatverse.local", "Organizer123!")
    user_token, _ = login(client, "user01@seatverse.local")
    headers = auth_headers(organizer_token)

    # No lottery yet -> payload null, for guests and signed-in users alike.
    assert _payload(client.get("/api/events/2/lottery")) is None

    # Only the organizer may configure it.
    _expect_error(
        client.put(
            "/api/events/2/lottery",
            headers=auth_headers(user_token),
            json={"title": "现场抽奖", "prize": "帆布袋", "winnersCount": 1},
        ),
        403,
    )
    _expect_error(
        client.put(
            "/api/events/2/lottery",
            json={"title": "现场抽奖", "prize": "帆布袋", "winnersCount": 1},
        ),
        401,
    )

    created = _lottery(
        client.put(
            "/api/events/2/lottery",
            headers=headers,
            json={"title": "现场抽奖", "prize": "定制帆布袋 × 2", "winnersCount": 2},
        )
    )
    assert created.status == "open"
    assert created.eligibleCount == 0
    assert created.winners == []

    # Public read: same lottery, but eligibleCount is owner-only.
    public = _lottery(client.get("/api/events/2/lottery"))
    assert public.id == created.id
    assert public.eligibleCount is None

    updated = _lottery(
        client.put(
            "/api/events/2/lottery",
            headers=headers,
            json={"title": "现场抽奖（改）", "prize": "定制马克杯 × 3", "winnersCount": 3},
        )
    )
    assert updated.title == "现场抽奖（改）"
    assert updated.winnersCount == 3

    _expect_error(
        client.put(
            "/api/events/2/lottery",
            headers=headers,
            json={"title": "x", "prize": "y", "winnersCount": 0},
        ),
        400,
    )
    _expect_error(client.get("/api/events/999/lottery"), 404)
    _expect_error(
        client.put(
            "/api/events/999/lottery",
            headers=headers,
            json={"title": "x", "prize": "y", "winnersCount": 1},
        ),
        404,
    )

    other_organizer_id = _insert_organizer(
        database_path, "organizer-two@seatverse.local", "其他主办方"
    )
    other_token = issue_token(other_organizer_id, "organizer")
    _expect_error(
        client.put(
            "/api/events/2/lottery",
            headers=auth_headers(other_token),
            json={"title": "越权", "prize": "x", "winnersCount": 1},
        ),
        403,
    )
    _expect_error(
        client.post("/api/events/2/lottery/draw", headers=auth_headers(other_token)),
        403,
    )


def test_lottery_draw_deduplicates_users(
    client: Client, database_path: Path
) -> None:
    organizer_token, _ = login(client, "organizer@seatverse.local", "Organizer123!")
    user_one_token, user_one_id = login(client, "user01@seatverse.local")
    user_two_token, user_two_id = login(client, "user02@seatverse.local")
    headers = auth_headers(organizer_token)

    # Same user books two seats -> two bookings, but only one draw slot.
    first = _book(client, user_one_token, 2, [1])
    second = _book(client, user_one_token, 2, [2])
    third = _book(client, user_two_token, 2, [3])
    assert len(first.items) == 1
    assert len(second.items) == 1
    assert len(third.items) == 1

    configured = _lottery(
        client.put(
            "/api/events/2/lottery",
            headers=headers,
            json={"title": "现场抽奖", "prize": "定制帆布袋 × 2", "winnersCount": 2},
        )
    )
    assert configured.eligibleCount == 2

    drawn = _lottery(client.post("/api/events/2/lottery/draw", headers=headers))
    assert drawn.status == "drawn"
    assert drawn.drawnAt is not None
    assert len(drawn.winners) == 2
    winner_ids = {winner.userId for winner in drawn.winners}
    assert winner_ids == {user_one_id, user_two_id}
    for winner in drawn.winners:
        assert winner.seatLabel is not None
        assert winner.drawnAt == drawn.drawnAt

    # Public read: no eligibleCount, no private fields.
    raw_public = _payload(client.get("/api/events/2/lottery"))
    public = EventLotteryPublic.model_validate(raw_public, strict=True)
    assert public.eligibleCount is None
    assert len(public.winners) == 2
    serialized = str(raw_public)
    assert "email" not in serialized
    assert "ticketCode" not in serialized
    assert "bookingId" not in serialized

    assert _count(
        database_path,
        "SELECT COUNT(*) FROM lottery_winners WHERE lottery_id = ?",
        (drawn.id,),
    ) == 2
    assert _count(
        database_path,
        "SELECT COUNT(DISTINCT user_id) FROM lottery_winners WHERE lottery_id = ?",
        (drawn.id,),
    ) == 2

    # Draw is one-shot and a drawn lottery is read-only.
    _expect_error(
        client.post("/api/events/2/lottery/draw", headers=headers), 409
    )
    _expect_error(
        client.put(
            "/api/events/2/lottery",
            headers=headers,
            json={"title": "重新配置", "prize": "x", "winnersCount": 1},
        ),
        409,
    )


def test_lottery_excludes_cancelled_and_rejects_shortfall(
    client: Client, database_path: Path
) -> None:
    organizer_token, _ = login(client, "organizer@seatverse.local", "Organizer123!")
    user_one_token, _ = login(client, "user01@seatverse.local")
    user_two_token, _ = login(client, "user02@seatverse.local")
    headers = auth_headers(organizer_token)

    cancelled_booking = _book(client, user_one_token, 2, [4])
    cancel_response = client.post(
        f"/api/bookings/{cancelled_booking.items[0].id}/cancel",
        headers=auth_headers(user_one_token),
    )
    assert _json(cancel_response).code == 200
    _book(client, user_two_token, 2, [5])

    configured = _lottery(
        client.put(
            "/api/events/2/lottery",
            headers=headers,
            json={"title": "抽奖", "prize": "奖品", "winnersCount": 2},
        )
    )
    assert configured.eligibleCount == 1

    _expect_error(
        client.post("/api/events/2/lottery/draw", headers=headers), 409
    )

    # Lowering the target to the real participant count makes the draw valid.
    _lottery(
        client.put(
            "/api/events/2/lottery",
            headers=headers,
            json={"title": "抽奖", "prize": "奖品", "winnersCount": 1},
        )
    )
    drawn = _lottery(client.post("/api/events/2/lottery/draw", headers=headers))
    assert len(drawn.winners) == 1
    assert _count(database_path, "SELECT COUNT(*) FROM lottery_winners") == 1


def test_draw_without_configuration_returns_404(client: Client) -> None:
    organizer_token, _ = login(client, "organizer@seatverse.local", "Organizer123!")
    _expect_error(
        client.post(
            "/api/events/3/lottery/draw", headers=auth_headers(organizer_token)
        ),
        404,
    )
