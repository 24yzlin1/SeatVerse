"""Shared fixtures for the three standalone report experiments."""

import os
import secrets
import sqlite3
import time
from collections.abc import Generator
from contextlib import closing, contextmanager, redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from socket import socket
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

import uvicorn

from app.types.bookings import BookingCreateResult, BookingPublic
from scripts.concurrency_test import Account, Envelope, Login, send
from scripts.migrate import demo_organizer_credentials
from scripts.seed import load_users, seed_all

EVENT_ID = 2


def check(label: str, actual: object, expected: object) -> None:
    if actual != expected:
        raise AssertionError(f"{label}，预期 {expected!r}，实测 {actual!r}")


@contextmanager
def report_server() -> Generator[tuple[str, Path]]:
    """Serve the real app on an ephemeral loopback port using a fresh database."""
    with TemporaryDirectory(prefix="seatverse-report-") as directory:
        database = Path(directory).resolve() / "report.db"
        env = {
            "SEATVERSE_DATABASE_PATH": str(database),
            "SEATVERSE_JWT_SECRET": secrets.token_hex(32),
            "SEATVERSE_AI_API_KEY": "",
            "SEATVERSE_AI_BASE_URL": "",
            "SEATVERSE_AI_MODEL": "",
            "SEATVERSE_AI_DAILY_LIMIT": "30",
            "PYTHON_DOTENV_DISABLED": "1",
            "no_proxy": "127.0.0.1",
        }
        with patch.dict(os.environ, env), socket() as listener:
            # Seed output includes development account credentials.
            with redirect_stdout(StringIO()):
                seed_all()
            # Keep the published event bookable even after the fixed demo dates.
            start = datetime.now(timezone.utc) + timedelta(days=1)
            with closing(sqlite3.connect(database)) as db, db:
                changed = db.execute(
                    "UPDATE events SET start_time=?, end_time=? "
                    "WHERE id=? AND status='published'",
                    (start.isoformat(), (start + timedelta(hours=2)).isoformat(), EVENT_ID),
                )
                check("已发布的测试活动数量", changed.rowcount, 1)

            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
            server = uvicorn.Server(uvicorn.Config("main:app", log_level="error"))
            worker = Thread(target=server.run, args=([listener],), daemon=True)
            worker.start()
            try:
                deadline = time.monotonic() + 15
                while not server.started:
                    if not worker.is_alive() or time.monotonic() > deadline:
                        raise RuntimeError("本机实验服务启动失败或超时")
                    time.sleep(0.02)
                yield f"http://127.0.0.1:{port}/api", database
            finally:
                server.should_exit = True
                worker.join(timeout=10)
                if worker.is_alive():
                    raise RuntimeError("本机实验服务未按时退出")


def accounts() -> list[Account]:
    return [Account(email=u.email, password=u.password) for u in load_users()]


def login(base_url: str, *, organizer: bool = False, index: int = 0) -> Login:
    if organizer:
        email, password = demo_organizer_credentials()
        account = Account(email=email, password=password)
    else:
        account = accounts()[index]
    response = send(base_url, "/authentication/login", body=account.model_dump())
    check("实验账号登录业务码", response.code, 200)
    return Login.model_validate(response.payload)


def request(
    base_url: str, path: str, token: str, body: object = None, *, expected: int = 200,
) -> Envelope:
    response = send(base_url, path, token, body)
    check(f"{path} 业务码", response.code, expected)
    return response


def book(base_url: str, token: str, seat_ids: list[int]) -> list[BookingPublic]:
    response = request(base_url, "/bookings", token, {"eventId": EVENT_ID, "seatIds": seat_ids})
    items = BookingCreateResult.model_validate(response.payload).items
    check("每份预约的座位数", [len(b.seats) for b in items], [1] * len(seat_ids))
    check("回执座位", sorted(b.seats[0].id for b in items), sorted(seat_ids))
    check("不同预约编号数", len({b.id for b in items}), len(seat_ids))
    check("不同票号数", len({b.ticketCode for b in items}), len(seat_ids))
    return items
