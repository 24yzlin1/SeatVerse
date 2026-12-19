"""Run the report's five ten-user HTTP races against a single seat."""

import sqlite3
from contextlib import closing

from scripts._report import EVENT_ID, accounts, check, report_server
from scripts.concurrency_test import run

ROUNDS = 5
SEAT_ID = 1


def main() -> None:
    users = accounts()
    check("独立账号数", len({user.email for user in users}), 10)
    print("**五轮十人同座竞争实验**\n")
    print("| 轮次 | HTTP 200 | 预约成功 | 业务冲突 409 | 有效占用 | 新增票据 | 清理后累计取消 |")
    print("|---:|---:|---:|---:|---:|---:|---:|")
    with report_server() as (base_url, database):
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
            for number in range(1, ROUNDS + 1):
                # run checks the successful receipt and owner before cancelling it.
                result = run(base_url, users, database, EVENT_ID, SEAT_ID, cleanup=True)
                requests = result["http200"]
                success = result["success"]
                conflicts = result["conflicts"]
                active = result["activeOccupancy"]
                tickets = result["tickets"]
                check(
                    f"第 {number} 轮请求和出票",
                    (requests, success, conflicts, active, tickets),
                    (10, 1, 9, 1, 1),
                )

                # Cancellation frees the seat but must preserve all previous records.
                bookings, cancelled, history = db.execute(
                    "SELECT COUNT(*), COUNT(*) FILTER (WHERE b.status='cancelled'), "
                    "COUNT(t.id) FROM bookings b LEFT JOIN tickets t ON b.id=t.booking_id "
                    "WHERE b.event_id=?", (EVENT_ID,),
                ).fetchone()
                check(
                    f"第 {number} 轮清理后历史",
                    (bookings, cancelled, history),
                    (number, number, number),
                )
                print(
                    f"| {number} | {requests} | {success} | {conflicts} | "
                    f"{active} | {tickets} | {cancelled} |"
                )


if __name__ == "__main__":
    main()
