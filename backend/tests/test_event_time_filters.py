"""Regression: event end times must be compared as absolute instants.

Seed data stores events with a ``+08:00`` offset while the ``ended`` filter and
the rating guard receive a UTC ``now``; comparing the ISO strings directly
misfiles activities that ended less than the offset apart from now.
"""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.core.ratings import rate_event
from app.repos.events import find_events
from app.types.authentication import Identity

# 2026-11-29T08:19:00Z: ten minutes before the fixed "now" used below.
_ENDED_PLUS_08 = "2026-11-29T16:19:00+08:00"
# 2026-11-29T09:30:00Z: one hour after the fixed "now" used below.
_FUTURE_PLUS_08 = "2026-11-29T17:30:00+08:00"
_NOW_ISO = "2026-11-29T08:29:26+00:00"


def _insert_event(
    database_path: Path, title: str, start_time: str, end_time: str
) -> int:
    connection = sqlite3.connect(database_path)
    try:
        cursor = connection.execute(
            "INSERT INTO events (title, description, start_time, end_time, "
            "organizer_id, venue_id, status, created_at) "
            "VALUES (?, '', ?, ?, 1, 1, 'published', ?)",
            (title, start_time, end_time, _NOW_ISO),
        )
        connection.commit()
        event_id = cursor.lastrowid
    finally:
        connection.close()
    assert event_id is not None
    return event_id


def _find_event_ids(
    ended: bool,
) -> list[int]:
    return [
        row.event.id
        for row in find_events(None, [], ended, None, _NOW_ISO, 100, 0)
    ]


def test_ended_filter_compares_absolute_time(database_path: Path) -> None:
    ended_id = _insert_event(
        database_path, "TZ ended", "2026-11-29T13:00:00+08:00", _ENDED_PLUS_08
    )
    future_id = _insert_event(
        database_path, "TZ future", "2026-11-29T17:00:00+08:00", _FUTURE_PLUS_08
    )

    active_ids = _find_event_ids(ended=False)
    ended_ids = _find_event_ids(ended=True)

    assert ended_id not in active_ids
    assert ended_id in ended_ids
    assert future_id in active_ids
    assert future_id not in ended_ids


def test_rate_event_uses_absolute_time(
    database_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    event_id = _insert_event(
        database_path, "TZ rating", "2026-11-29T13:00:00+08:00", _ENDED_PLUS_08
    )
    connection = sqlite3.connect(database_path)
    try:
        user_row = connection.execute(
            "SELECT id FROM users WHERE email = ?", ("user01@seatverse.local",)
        ).fetchone()
        assert user_row is not None
        user_id = int(user_row[0])
        connection.execute(
            "INSERT INTO bookings (event_id, user_id, status, created_at) "
            "VALUES (?, ?, 'reserved', ?)",
            (event_id, user_id, _NOW_ISO),
        )
        connection.commit()
    finally:
        connection.close()

    class _FixedDatetime(datetime):
        @classmethod
        def now(cls, tz: timezone | None = None) -> datetime:
            return datetime(2026, 11, 29, 8, 29, 26, tzinfo=timezone.utc)

    monkeypatch.setattr("app.core.ratings.datetime", _FixedDatetime)

    summary = rate_event(Identity(user_id=user_id, role="user"), event_id, 5)

    assert summary.count == 1
    assert summary.my_score == 5
