"""用例 2/3/5/6：活动座位隔离、重复提交、多座回滚、取消后重订。"""

import re
import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi.testclient import TestClient

from app.repos.bookings import insert_booking, insert_booking_seat
from app.repos.database import get_connection, immediate_transaction
from app.repos.seats import mark_event_seat_sold
from app.repos.tickets import insert_ticket
from tests.helpers import auth_headers, book, login


def _scalar(
    database_path: Path, sql: str, parameters: tuple[object, ...] = ()
) -> object:
    connection = sqlite3.connect(database_path)
    try:
        row = connection.execute(sql, parameters).fetchone()
        assert row is not None
        return row[0]
    finally:
        connection.close()


def test_event_seat_isolation(client: TestClient, database_path: Path) -> None:
    token, _ = login(client, "user01@seatverse.local")
    created = book(client, token, 2, [1])
    assert created["code"] == 200, created

    assert (
        _scalar(
            database_path,
            "SELECT status FROM event_seats WHERE event_id = 2 AND seat_id = 1",
        )
        == "sold"
    )
    assert (
        _scalar(
            database_path,
            "SELECT status FROM event_seats WHERE event_id = 3 AND seat_id = 1",
        )
        == "available"
    )


def test_duplicate_submission(client: TestClient, database_path: Path) -> None:
    token, _ = login(client, "user01@seatverse.local")

    first = book(client, token, 2, [1])
    second = book(client, token, 2, [1])
    assert first["code"] == 200, first
    assert second["code"] == 409, second

    assert (
        _scalar(
            database_path,
            "SELECT COUNT(*) FROM booking_seats "
            "WHERE event_id = 2 AND seat_id = 1 AND is_active = 1",
        )
        == 1
    )
    assert _scalar(database_path, "SELECT COUNT(*) FROM tickets") == 1


def test_create_one_ticket_per_seat_and_cancel_independently(
    client: TestClient, database_path: Path
) -> None:
    user_token, _ = login(client, "user01@seatverse.local")
    organizer_token, _ = login(client, "organizer@seatverse.local", "Organizer123!")

    created = book(client, user_token, 2, [3, 1, 2])
    assert created["code"] == 200, created
    payload = created["payload"]
    assert isinstance(payload, dict)
    assert "items" in payload, "Booking creation must return a batch receipt"
    items = payload["items"]
    assert len(items) == 3
    assert len({item["id"] for item in items}) == 3
    codes = {item["ticketCode"] for item in items}
    assert len(codes) == 3
    assert all(re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{20}", code) for code in codes)
    assert all(item["status"] == "reserved" and item["event"]["id"] == 2 for item in items)
    assert all(len(item["seats"]) == 1 for item in items)
    by_seat = {item["seats"][0]["id"]: item for item in items}
    assert set(by_seat) == {1, 2, 3}
    assert _scalar(database_path, "SELECT COUNT(*) FROM tickets") == 3
    assert _scalar(database_path, "SELECT COUNT(*) FROM booking_seats WHERE event_id = 2") == 3

    user_headers = auth_headers(user_token)
    mine = client.get("/api/bookings/me?eventId=2", headers=user_headers).json()
    assert mine["code"] == 200, mine
    assert mine["payload"]["total"] == 3
    assert {item["id"] for item in mine["payload"]["items"]} == {item["id"] for item in items}

    for item in items:
        ticket = client.get(f"/api/bookings/{item['id']}/ticket", headers=user_headers).json()
        assert ticket["code"] == 200, ticket
        assert ticket["payload"]["ticketCode"] == item["ticketCode"]
        assert ticket["payload"]["seats"] == item["seats"]

    cancelled = client.post(
        f"/api/bookings/{by_seat[2]['id']}/cancel", headers=user_headers
    ).json()
    assert cancelled["code"] == 200, cancelled
    with closing(sqlite3.connect(database_path)) as connection:
        statuses = dict(connection.execute(
            "SELECT seat_id, status FROM event_seats WHERE event_id = 2 AND seat_id IN (1, 2, 3)"
        ))
    assert statuses == {1: "sold", 2: "available", 3: "sold"}

    for seat_id in (1, 3):
        checked = client.post(
            "/api/tickets/verify",
            headers=auth_headers(organizer_token),
            json={"ticketCode": by_seat[seat_id]["ticketCode"]},
        ).json()
        assert checked["code"] == 200, checked
        assert checked["payload"]["bookingId"] == by_seat[seat_id]["id"]


def test_multi_seat_rollback(client: TestClient, database_path: Path) -> None:
    token1, _ = login(client, "user01@seatverse.local")
    token2, user2_id = login(client, "user02@seatverse.local")

    first = book(client, token1, 2, [1])
    assert first["code"] == 200, first

    failed = book(client, token2, 2, [2, 1])
    assert failed["code"] == 409, failed

    assert (
        _scalar(
            database_path,
            "SELECT status FROM event_seats WHERE event_id = 2 AND seat_id = 2",
        )
        == "available"
    )
    assert (
        _scalar(
            database_path,
            "SELECT COUNT(*) FROM bookings WHERE event_id = 2 AND user_id = ?",
            (user2_id,),
        )
        == 0
    )
    assert _scalar(database_path, "SELECT COUNT(*) FROM tickets") == 1


def test_existing_multi_seat_booking_is_still_viewable_and_cancellable(
    client: TestClient, database_path: Path
) -> None:
    token, user_id = login(client, "user01@seatverse.local")
    ticket_code = "GVTEZR3MT7R6JHV4610H"
    with closing(get_connection()) as connection, immediate_transaction(connection):
        booking_id = insert_booking(connection, 2, user_id, "2026-11-21T00:00:00+00:00")
        for seat_id in (1, 2):
            assert mark_event_seat_sold(connection, 2, seat_id)
            insert_booking_seat(connection, booking_id, 2, seat_id)
        insert_ticket(connection, booking_id, ticket_code)

    headers = auth_headers(token)
    mine = client.get("/api/bookings/me?eventId=2", headers=headers).json()
    assert mine["code"] == 200, mine
    assert mine["payload"]["total"] == 1
    booking = mine["payload"]["items"][0]
    assert booking["id"] == booking_id
    assert [seat["id"] for seat in booking["seats"]] == [1, 2]

    ticket = client.get(f"/api/bookings/{booking_id}/ticket", headers=headers).json()
    assert ticket["code"] == 200, ticket
    assert ticket["payload"]["ticketCode"] == ticket_code
    assert ticket["payload"]["seats"] == booking["seats"]

    cancelled = client.post(f"/api/bookings/{booking_id}/cancel", headers=headers).json()
    assert cancelled["code"] == 200, cancelled
    assert _scalar(
        database_path,
        "SELECT COUNT(*) FROM event_seats WHERE event_id = 2 AND seat_id IN (1, 2) AND status = 'available'",
    ) == 2


def test_cancel_and_rebook(client: TestClient, database_path: Path) -> None:
    token, _ = login(client, "user01@seatverse.local")

    created = book(client, token, 2, [1])
    assert created["code"] == 200, created
    payload = created["payload"]
    assert isinstance(payload, dict)
    items = payload["items"]
    assert len(items) == 1 and len(items[0]["seats"]) == 1
    booking_id = int(items[0]["id"])

    cancelled = client.post(
        f"/api/bookings/{booking_id}/cancel", headers=auth_headers(token)
    ).json()
    assert cancelled["code"] == 200, cancelled

    mine = client.get("/api/bookings/me", headers=auth_headers(token)).json()
    assert mine["code"] == 200, mine
    assert mine["payload"]["total"] == 1
    item = mine["payload"]["items"][0]
    assert item["status"] == "cancelled"
    assert item["cancelledAt"] is not None
    assert len(item["seats"]) == 1

    assert (
        _scalar(
            database_path,
            "SELECT status FROM event_seats WHERE event_id = 2 AND seat_id = 1",
        )
        == "available"
    )

    rebooked = book(client, token, 2, [1])
    assert rebooked["code"] == 200, rebooked

    mine_after = client.get(
        "/api/bookings/me", headers=auth_headers(token)
    ).json()
    assert mine_after["payload"]["total"] == 2
