"""Pytest fixtures：每个用例一个独立临时数据库，绝不触碰演示库。"""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts.seed import seed_all


@pytest.fixture()
def database_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_path = tmp_path / "seatverse-test.db"
    monkeypatch.setenv("SEATVERSE_DATABASE_PATH", str(db_path))
    monkeypatch.setenv(
        "SEATVERSE_JWT_SECRET", "pytest-seatverse-secret-0123456789abcdef"
    )
    seed_all(reset=True)
    # Booking tests use event 2 as their future published activity.
    start = datetime.now(timezone.utc) + timedelta(days=1)
    with closing(sqlite3.connect(db_path)) as connection, connection:
        connection.execute(
            "UPDATE events SET start_time = ?, end_time = ? WHERE id = 2",
            (start.isoformat(), (start + timedelta(hours=2)).isoformat()),
        )
    return db_path


@pytest.fixture()
def client(database_path: Path) -> Iterator[TestClient]:
    import main

    with TestClient(main.app) as test_client:
        yield test_client
