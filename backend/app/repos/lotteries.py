"""Database access for the organizer lottery (P2 task B5).

All functions take the caller's connection: `draw` must write the winner rows
and flip `status` in one transaction, so the core layer owns the connection
lifecycle and commits (same convention as tickets/bookings).

Eligibility is by user, not by booking: after A1 a user may hold several
bookings for one event, but they must only occupy one draw slot.
"""

import sqlite3

from app.repos.database import (
    DatabaseConnection,
    fetch_all_rows,
    fetch_one_row,
    read_integer,
    read_optional_integer,
    read_optional_text,
    read_text,
)
from app.types.lotteries import (
    EligibleUserRow,
    LotteryRow,
    LotteryStatus,
    LotteryWinnerRow,
)


def _read_status(value: str) -> LotteryStatus:
    if value == "open":
        return "open"
    if value == "drawn":
        return "drawn"
    raise ValueError(f"Unknown lottery status: {value!r}")


def _row_to_lottery(row: sqlite3.Row) -> LotteryRow:
    return LotteryRow(
        id=read_integer(row, "id"),
        event_id=read_integer(row, "event_id"),
        title=read_text(row, "title"),
        prize=read_text(row, "prize"),
        winners_count=read_integer(row, "winners_count"),
        status=_read_status(read_text(row, "status")),
        created_at=read_text(row, "created_at"),
        drawn_at=read_optional_text(row, "drawn_at"),
    )


def find_lottery_by_event(
    connection: DatabaseConnection, event_id: int
) -> LotteryRow | None:
    row = fetch_one_row(
        connection,
        "SELECT id, event_id, title, prize, winners_count, status, "
        "created_at, drawn_at FROM event_lotteries WHERE event_id = ?",
        (event_id,),
    )
    return None if row is None else _row_to_lottery(row)


def insert_lottery(
    connection: DatabaseConnection,
    event_id: int,
    title: str,
    prize: str,
    winners_count: int,
    created_at: str,
) -> int:
    cursor = connection.execute(
        "INSERT INTO event_lotteries "
        "(event_id, title, prize, winners_count, status, created_at, drawn_at) "
        "VALUES (?, ?, ?, ?, 'open', ?, NULL)",
        (event_id, title, prize, winners_count, created_at),
    )
    last_row_id = cursor.lastrowid
    if last_row_id is None:
        raise RuntimeError("Failed to obtain inserted lottery id")
    return last_row_id


def update_lottery(
    connection: DatabaseConnection,
    lottery_id: int,
    title: str,
    prize: str,
    winners_count: int,
) -> None:
    connection.execute(
        "UPDATE event_lotteries SET title = ?, prize = ?, winners_count = ? "
        "WHERE id = ? AND status = 'open'",
        (title, prize, winners_count, lottery_id),
    )


def count_eligible_users(connection: DatabaseConnection, event_id: int) -> int:
    row = fetch_one_row(
        connection,
        "SELECT COUNT(DISTINCT b.user_id) AS total FROM bookings b "
        "WHERE b.event_id = ? AND b.status IN ('reserved','used')",
        (event_id,),
    )
    if row is None:
        return 0
    return read_integer(row, "total")


def list_eligible_users(
    connection: DatabaseConnection, event_id: int
) -> list[EligibleUserRow]:
    """One row per distinct user; `booking_id` is their lowest active booking."""
    rows = fetch_all_rows(
        connection,
        "SELECT b.user_id AS user_id, MIN(b.id) AS booking_id "
        "FROM bookings b "
        "WHERE b.event_id = ? AND b.status IN ('reserved','used') "
        "GROUP BY b.user_id "
        "ORDER BY booking_id ASC",
        (event_id,),
    )
    return [
        EligibleUserRow(
            user_id=read_integer(row, "user_id"),
            booking_id=read_integer(row, "booking_id"),
        )
        for row in rows
    ]


def insert_winner(
    connection: DatabaseConnection,
    lottery_id: int,
    user_id: int,
    booking_id: int,
    drawn_at: str,
) -> None:
    connection.execute(
        "INSERT INTO lottery_winners "
        "(lottery_id, user_id, booking_id, drawn_at) VALUES (?, ?, ?, ?)",
        (lottery_id, user_id, booking_id, drawn_at),
    )


def mark_drawn(
    connection: DatabaseConnection, lottery_id: int, drawn_at: str
) -> bool:
    """Conditional update so two concurrent draw requests cannot both win."""
    cursor = connection.execute(
        "UPDATE event_lotteries SET status = 'drawn', drawn_at = ? "
        "WHERE id = ? AND status = 'open'",
        (drawn_at, lottery_id),
    )
    return cursor.rowcount == 1


def list_winners(
    connection: DatabaseConnection, lottery_id: int
) -> list[LotteryWinnerRow]:
    rows = fetch_all_rows(
        connection,
        "SELECT w.user_id AS user_id, u.name AS user_name, w.drawn_at AS drawn_at, "
        "(SELECT s.row_number FROM booking_seats bs "
        "  JOIN seats s ON s.id = bs.seat_id "
        "  WHERE bs.booking_id = w.booking_id AND bs.is_active = 1 "
        "  ORDER BY s.row_number ASC, s.seat_number ASC LIMIT 1) AS row_number, "
        "(SELECT s.seat_number FROM booking_seats bs "
        "  JOIN seats s ON s.id = bs.seat_id "
        "  WHERE bs.booking_id = w.booking_id AND bs.is_active = 1 "
        "  ORDER BY s.row_number ASC, s.seat_number ASC LIMIT 1) AS seat_number "
        "FROM lottery_winners w "
        "JOIN users u ON u.id = w.user_id "
        "WHERE w.lottery_id = ? "
        "ORDER BY w.id ASC",
        (lottery_id,),
    )
    return [
        LotteryWinnerRow(
            user_id=read_integer(row, "user_id"),
            user_name=read_text(row, "user_name"),
            row_number=read_optional_integer(row, "row_number"),
            seat_number=read_optional_integer(row, "seat_number"),
            drawn_at=read_text(row, "drawn_at"),
        )
        for row in rows
    ]
