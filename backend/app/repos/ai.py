"""Database access for AI call auditing and the shared daily quota.

Contains only SQL and row mapping, with no business judgment:
- `ai_interactions` records one row per accepted AI call (seat recommendation
  or chat), see `migrations/002_p2_ai.sql`.

The quota is shared by both AI endpoints (docs/contracts/api.md §4.6), so
`count_today` intentionally ignores `kind` when counting.
"""

from typing import Literal

from app.repos.database import (
    fetch_one_row,
    get_connection,
    read_integer,
)

AIInteractionKind = Literal["seat_recommendation", "chat"]


def count_today(user_id: int, since_iso: str) -> int:
    """Number of AI calls this user made since ``since_iso`` (start of the day).

    Counts both kinds, because the daily limit is shared by seat recommendation
    and chat.
    """
    connection = get_connection()
    try:
        row = fetch_one_row(
            connection,
            "SELECT COUNT(*) AS total FROM ai_interactions "
            "WHERE user_id = ? AND created_at >= ?",
            (user_id, since_iso),
        )
    finally:
        connection.close()
    return 0 if row is None else read_integer(row, "total")


def record_interaction(
    user_id: int,
    kind: AIInteractionKind,
    event_id: int | None,
    created_at: str,
    ok: bool,
) -> int:
    connection = get_connection()
    try:
        cursor = connection.execute(
            "INSERT INTO ai_interactions (user_id, kind, event_id, created_at, ok) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, kind, event_id, created_at, 1 if ok else 0),
        )
        connection.commit()
        last_row_id = cursor.lastrowid
    finally:
        connection.close()
    if last_row_id is None:
        raise RuntimeError("Failed to obtain inserted ai_interactions id")
    return last_row_id
