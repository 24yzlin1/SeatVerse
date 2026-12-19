"""在 backend 目录执行 python -m scripts.report_seat_layouts，复核图 5 与表 6。"""

import sqlite3
from contextlib import closing
from itertools import groupby
from pathlib import Path

from app.types.ai import SeatRecommendationResponse
from scripts._report import EVENT_ID, book, check, login, report_server, request

type Seats = dict[tuple[int, int], int]  # (排号, 座号) -> 座位 ID

LAYOUTS: tuple[tuple[str, tuple[int, ...], list[int]], ...] = (
    ("全场空闲", (), [120, 110, 100, 90, 80, 70]),
    ("甲组，每排占 6、7 号", (6, 7), [100, 80, 60, 40, 20, 0]),
    ("乙组，每排占 4、8 号", (4, 8), [100, 70, 40, 10, 0, 0]),
)


def available_seats(database: Path) -> Seats:
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute(
            "SELECT s.row_number, s.seat_number, s.id FROM seats s "
            "JOIN event_seats e ON e.seat_id = s.id "
            "WHERE e.event_id = ? AND e.status = 'available'",
            (EVENT_ID,),
        )
        return {(int(row), int(number)): int(seat_id) for row, number, seat_id in rows}


def row_segments(seats: Seats) -> str:
    """三种布局都要求十排的连续空段分布一致，表 6 取其中一排。"""
    segments: set[tuple[int, ...]] = set()
    for row in range(1, 11):
        free = ((row, number) in seats for number in range(1, 13))
        segments.add(tuple(len(list(run)) for available, run in groupby(free) if available))
    check("各排空段分布种类", len(segments), 1)
    return "、".join(map(str, segments.pop()))


def recommend(
    base_url: str, token: str, seats: Seats, count: int, label: str,
) -> tuple[int, int, str]:
    # 独立枚举所有起点，不调用推荐服务的排序与截断逻辑。
    starts = {
        (row, number) for row, number in seats
        if all((row, number + i) in seats for i in range(count))
    }
    reply = request(
        base_url, "/ai/seat-recommendation", token,
        {"eventId": EVENT_ID, "count": count}, expected=200 if starts else 409,
    )
    if not starts:
        check(label, reply.message, "No adjacent seats are available for the requested party size")
        check(label, reply.payload, None)
        return 0, reply.code, "无满足条件的五人连座" if count == 5 else "无满足条件的连座"

    result = SeatRecommendationResponse.model_validate(reply.payload)
    check(label, result.source, "rules")
    check(label, len(result.seats), count)
    row, start = result.seats[0].row, result.seats[0].number
    check(label, (row, start) in starts, True)
    positions = [(row, start + i) for i in range(count)]
    check(label, [(s.row, s.number) for s in result.seats], positions)
    check(label, result.seat_ids, [seats[pos] for pos in positions])
    check(label, [s.id for s in result.seats], result.seat_ids)
    if count == 5:
        check(label, (row, start), (1, 4) if len(seats) == 120 else (1, 1))
    if count == 2 and len(seats) == 120:
        check(label, (row, start), (1, 6))
    numbers = str(start) if count == 1 else f"{start} 至 {start + count - 1}"
    return len(starts), reply.code, f"第 {row} 排 {numbers} 号"


def main() -> None:
    table_six: list[str] = []
    print("**图 5 数据　不同占座布局的候选数与规则推荐实测结果**\n")
    print("| 布局 | 空座数 | 同行人数 | 全场候选数 | 业务码 | 规则推荐结果 |")
    print("|---|---:|---:|---:|---:|---|")
    for name, occupied, expected in LAYOUTS:
        with report_server() as (base_url, database):
            owner = login(base_url, index=0)
            visitor = login(base_url, index=1)
            check("占座与推荐账号独立", owner.user.id != visitor.user.id, True)
            initial = available_seats(database)
            check("初始场馆", set(initial), {(r, n) for r in range(1, 11) for n in range(1, 13)})
            if occupied:
                ids = sorted(s for (_, n), s in initial.items() if n in occupied)
                book(base_url, owner.token, ids)
            seats = available_seats(database)
            check(name, seats, {pos: s for pos, s in initial.items() if pos[1] not in occupied})
            for count, target in enumerate(expected, start=1):
                label = f"{name}，{count} 人"
                candidates, code, response = recommend(base_url, visitor.token, seats, count, label)
                check(label + "候选数", candidates, target)
                print(f"| {name} | {len(seats)} | {count} | {candidates} | {code} | {response} |")
                if count == 5:
                    table_six.append(
                        f"| {name} | {len(seats)} | {row_segments(seats)} | "
                        f"{candidates} 组 | {code} | {response} |"
                    )
            check(name + "推荐后余座不变", available_seats(database), seats)

    print("\n**表 6　五人连座的候选数量与推荐接口响应**\n")
    print("| 布局 | 空座数 | 每排连续空段长度 | 全场五人候选 | 业务码 | 规则推荐结果 |")
    print("|---|---:|---|---:|---:|---|")
    print(*table_six, sep="\n")


if __name__ == "__main__":
    main()
