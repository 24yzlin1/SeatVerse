"""用例 1：空库从 migrate + seed 初始化后，数据量与 10 张表完整。"""

import sqlite3
from pathlib import Path

EXPECTED_TABLES = {
    "users",
    "venues",
    "seats",
    "events",
    "event_seats",
    "bookings",
    "booking_seats",
    "tickets",
    "event_ratings",
    "ai_interactions",
    "event_comments",

}


def _count(connection: sqlite3.Connection, table: str) -> int:
    row = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
    assert row is not None
    return int(row[0])


def test_empty_database_initialization(database_path: Path) -> None:
    connection = sqlite3.connect(database_path)
    try:
        tables = {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        assert tables == EXPECTED_TABLES

        assert _count(connection, "users") == 11
        assert _count(connection, "venues") == 1
        assert _count(connection, "seats") == 120
        assert _count(connection, "events") == 4
        assert _count(connection, "event_seats") == 360
        assert _count(connection, "bookings") == 0
        assert _count(connection, "booking_seats") == 0
        assert _count(connection, "tickets") == 0

        roles = dict(
            connection.execute("SELECT role, COUNT(*) FROM users GROUP BY role")
        )
        assert roles == {"organizer": 1, "user": 10}

        per_event = dict(
            connection.execute(
                "SELECT event_id, COUNT(*) FROM event_seats GROUP BY event_id"
            )
        )
        assert per_event == {1: 120, 2: 120, 3: 120}

        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        connection.close()


def test_run_migrations_is_idempotent(database_path: Path) -> None:
    """重复执行迁移不报错，且 P2 新列只补一次。"""
    from app.repos.database import run_migrations

    run_migrations()
    run_migrations()

    connection = sqlite3.connect(database_path)
    try:
        user_columns = {
            str(row[1])
            for row in connection.execute("PRAGMA table_info(users)")
        }
        event_columns = {
            str(row[1])
            for row in connection.execute("PRAGMA table_info(events)")
        }
        tables = {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        assert "avatar_url" in user_columns
        assert "cover_url" in event_columns
        assert "logo_url" in event_columns
        assert "event_ratings" in tables
    finally:
        connection.close()
