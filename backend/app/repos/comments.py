import sqlite3
from collections.abc import Sequence
from app.repos.database import (
    fetch_all_rows,
    fetch_one_row,
    get_connection,
    read_integer,
    read_text,
)
from app.types.comments import CommentRow


def _row_to_comment(row: sqlite3.Row) -> CommentRow:
    return CommentRow(
        id=read_integer(row, "id"),
        event_id=read_integer(row, "event_id"),
        user_id=read_integer(row, "user_id"),
        content=read_text(row, "content"),
        created_at=read_text(row, "created_at"),
    )


def insert_comment(event_id: int, user_id: int, content: str, created_at: str) -> int:
    connection = get_connection()
    try:
        cursor = connection.execute(
            "INSERT INTO event_comments (event_id, user_id, content, created_at) "
            "VALUES (?, ?, ?, ?)",
            (event_id, user_id, content, created_at),
        )
        connection.commit()
        last_row_id = cursor.lastrowid
    finally:
        connection.close()
    if last_row_id is None:
        raise RuntimeError("Failed to obtain inserted comment id")
    return last_row_id


def list_comments(event_id: int, limit: int, offset: int) -> tuple[list[sqlite3.Row], int]:
    connection = get_connection()
    try:
        total_row = fetch_one_row(
            connection,
            "SELECT COUNT(*) AS total FROM event_comments WHERE event_id = ?",
            (event_id,),
        )
        rows = fetch_all_rows(
            connection,
            "SELECT c.id, c.content, c.created_at, u.id AS user_id, u.name AS user_name, u.avatar_url "
            "FROM event_comments c "
            "JOIN users u ON u.id = c.user_id "
            "WHERE c.event_id = ? "
            "ORDER BY c.created_at DESC, c.id DESC LIMIT ? OFFSET ?",
            (event_id, limit, offset),
        )
        total = 0 if total_row is None else read_integer(total_row, "total")
        return rows, total
    finally:
        connection.close()


def find_comment(comment_id: int) -> CommentRow | None:
    connection = get_connection()
    try:
        row = fetch_one_row(
            connection,
            "SELECT id, event_id, user_id, content, created_at "
            "FROM event_comments WHERE id = ?",
            (comment_id,),
        )
    finally:
        connection.close()
    return None if row is None else _row_to_comment(row)


def delete_comment(comment_id: int) -> None:
    connection = get_connection()
    try:
        connection.execute("DELETE FROM event_comments WHERE id = ?", (comment_id,))
        connection.commit()
    finally:
        connection.close()