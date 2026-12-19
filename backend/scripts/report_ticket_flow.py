"""Reproduce report table 5 with HTTP requests and read-only SQLite checks."""

import sqlite3
from contextlib import closing

from pydantic import ValidationError

from app.types.bookings import BookingPublic, CancelBookingPayload
from app.types.tickets import RosterSummaryPublic, TicketPublic
from scripts._report import EVENT_ID, book, check, login, report_server, request


def main() -> None:
    with report_server() as (base_url, database):
        user = login(base_url)
        organizer = login(base_url, organizer=True)
        bookings: dict[int, BookingPublic] = {}
        verified: dict[int, str] = {}
        cancelled_at: str | None = None

        def snapshot(label: str) -> str:
            response = request(base_url, f"/events/{EVENT_ID}/roster-summary", organizer.token)
            roster = RosterSummaryPublic.model_validate(response.payload, strict=True)
            with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                available, sold, total = db.execute(
                    "SELECT SUM(status='available'), SUM(status='sold'), COUNT(*) "
                    "FROM event_seats WHERE event_id=?", (EVENT_ID,),
                ).fetchone()
                tickets, checked = db.execute(
                    "SELECT COUNT(*), COUNT(t.verified_at) FROM tickets t "
                    "JOIN bookings b ON b.id=t.booking_id WHERE b.event_id=?", (EVENT_ID,),
                ).fetchone()
                for seat, booking in bookings.items():
                    cancelled = cancelled_at if seat == 2 else None
                    stamp = verified.get(seat)
                    status = "cancelled" if cancelled else "used" if stamp else "reserved"
                    row = db.execute(
                        "SELECT b.status, b.cancelled_at, bs.is_active, es.status, "
                        "t.verified_at, t.verified_by FROM bookings b "
                        "JOIN tickets t ON t.booking_id=b.id "
                        "JOIN booking_seats bs ON bs.booking_id=b.id AND bs.event_id=b.event_id "
                        "JOIN event_seats es ON es.event_id=b.event_id AND es.seat_id=bs.seat_id "
                        "WHERE b.event_id=? AND b.user_id=? AND b.id=? "
                        "AND bs.seat_id=? AND t.ticket_code=?",
                        (EVENT_ID, user.user.id, booking.id, seat, booking.ticketCode),
                    ).fetchall()
                    expected = (
                        status, cancelled, int(not cancelled), "available" if cancelled else "sold",
                        stamp, organizer.user.id if stamp else None,
                    )
                    check(f"{label}，{seat} 号座", row, [expected])
            occupied = len(bookings) - int(cancelled_at is not None)
            counts = (roster.reserved, roster.checkedIn, roster.cancelled, available, sold, checked)
            check(f"{label}，总量", (roster.total, tickets, total), (len(bookings), len(bookings), 120))
            check(label, counts, (
                occupied - len(verified), len(verified), int(cancelled_at is not None),
                120 - occupied, occupied, len(verified),
            ))
            return f"| {label} | " + " | ".join(map(str, counts)) + " |"

        rows = [snapshot(f"初始化第 {EVENT_ID} 场活动")]
        for item in book(base_url, user.token, [1, 2, 3]):
            seat = item.seats[0]
            check("场次、排号与座号", (item.event.id, seat.row, seat.number), (EVENT_ID, 1, seat.id))
            bookings[seat.id] = item
        rows.append(snapshot("同一账号预约第 1 排 1、2、3 号"))

        result = request(base_url, f"/bookings/{bookings[2].id}/cancel", user.token, {})
        cancellation = CancelBookingPayload.model_validate(result.payload, strict=True)
        check("取消的预约", cancellation.id, bookings[2].id)
        cancelled_at = cancellation.cancelledAt
        rows.append(snapshot("取消 2 号座的预约"))

        def verify(seat_id: int, expected: int = 200) -> None:
            booking = bookings[seat_id]
            result = request(
                base_url, "/tickets/verify", organizer.token,
                {"ticketCode": booking.ticketCode}, expected=expected,
            )
            if expected == 409:
                check(f"{seat_id} 号座拒验时无成功回执", result.payload, None)
                return
            try:
                ticket = TicketPublic.model_validate(result.payload, strict=True)
            except ValidationError:
                raise RuntimeError(f"{seat_id} 号座核验回执格式错误") from None
            check(f"{seat_id} 号座核验回执", (
                ticket.bookingId, ticket.ticketCode == booking.ticketCode, ticket.status,
                ticket.verifiedBy, [s.id for s in ticket.seats],
            ), (booking.id, True, "used", organizer.user.id, [seat_id]))
            if not ticket.verifiedAt:
                raise RuntimeError(f"{seat_id} 号座缺少核验时间")
            verified[seat_id] = ticket.verifiedAt

        verify(1)
        snapshot("核验 1 号票")
        verify(3)
        rows.append(snapshot("先后核验 1、3 号票"))
        verify(1, expected=409)
        snapshot("重验 1 号票")
        verify(2, expected=409)
        rows.append(snapshot("重验 1 号票，再验已取消的 2 号票"))

    print("**表 5　一次预约三座后逐票取消与核验的实测结果**\n")
    print("| 操作完成后 | 待参加（单） | 已签到（单） | 已取消（单） | 空闲（座） | 已占（座） | 已核验（票） |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    print(*rows, sep="\n")


if __name__ == "__main__":
    main()
