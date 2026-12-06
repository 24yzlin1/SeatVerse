"""用例 1：空库从 migrate + seed 初始化后，数据量与 14 张表完整（含迁移注册表）。"""

import sqlite3
from datetime import datetime
from pathlib import Path

import pytest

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
    "event_lotteries",
    "lottery_winners",
    "schema_migrations",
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
    """重复执行迁移不报错；注册表与磁盘上的迁移文件一致且只登记一次。"""
    from app.repos.database import _MIGRATIONS_DIRECTORY, run_migrations

    expected_filenames = {path.name for path in _MIGRATIONS_DIRECTORY.glob("*.sql")}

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

        # The registry mirrors the files on disk exactly, with one row per file
        # even though `run_migrations` ran twice.
        rows = connection.execute(
            "SELECT filename, applied_at FROM schema_migrations"
        ).fetchall()
        registered = {str(row[0]) for row in rows}
        assert registered == expected_filenames
        assert len(rows) == len(expected_filenames)

        for filename, applied_at in rows:
            name = str(filename)
            assert name.endswith(".sql"), name
            assert name[:3].isdigit(), name
            parsed = datetime.fromisoformat(str(applied_at))
            assert parsed.tzinfo is not None, applied_at
    finally:
        connection.close()


def test_run_migrations_registers_new_files_and_skips_applied(
    database_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """新迁移按文件名顺序执行并登记；已登记的文件即使内容变化也不再执行。"""
    import app.repos.database as database

    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "000_a.sql").write_text(
        "CREATE TABLE IF NOT EXISTS m_a (id INTEGER PRIMARY KEY, note TEXT NOT NULL DEFAULT '');",
        encoding="utf-8",
    )
    # Depends on the previous file: proves files run in filename order.
    (migrations / "001_b.sql").write_text(
        "INSERT INTO m_a (id, note) VALUES (1, 'from 001');",
        encoding="utf-8",
    )
    monkeypatch.setattr(database, "_MIGRATIONS_DIRECTORY", migrations)

    database.run_migrations()
    first_count = _registry_row_count(database_path)
    registered = _registered_filenames(database_path)
    assert {"000_a.sql", "001_b.sql"} <= registered

    connection = sqlite3.connect(database_path)
    try:
        table_names = {
            str(row[0])
            for row in connection.execute("SELECT name FROM sqlite_master")
        }
        notes = [str(row[0]) for row in connection.execute("SELECT note FROM m_a")]
    finally:
        connection.close()
    assert "m_a" in table_names
    assert notes == ["from 001"], "001_b must run after 000_a"

    # Make the first migration destructive; a rerun must skip it entirely.
    (migrations / "000_a.sql").write_text("DROP TABLE m_a;", encoding="utf-8")
    database.run_migrations()

    connection = sqlite3.connect(database_path)
    try:
        table_names = {
            str(row[0])
            for row in connection.execute("SELECT name FROM sqlite_master")
        }
    finally:
        connection.close()

    assert "m_a" in table_names, "an already-registered migration must not re-run"
    assert _registry_row_count(database_path) == first_count


def _registry_row_count(database_path: Path) -> int:
    connection = sqlite3.connect(database_path)
    try:
        row = connection.execute(
            "SELECT COUNT(*) FROM schema_migrations"
        ).fetchone()
        assert row is not None
        return int(row[0])
    finally:
        connection.close()


def _registered_filenames(database_path: Path) -> set[str]:
    connection = sqlite3.connect(database_path)
    try:
        return {
            str(row[0])
            for row in connection.execute("SELECT filename FROM schema_migrations")
        }
    finally:
        connection.close()
