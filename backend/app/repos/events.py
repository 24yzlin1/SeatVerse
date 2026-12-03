import sqlite3
from app.repos.database import (
    fetch_all_rows,
    fetch_one_row,
    get_connection,
    read_integer,
    read_text,
    immediate_transaction,
)
from app.types.events import ActivityStatus, EventRow, EventWithVenueRow
from app.repos.seats import initialize_event_seats

_EVENT_SELECT_COLUMNS = (
    "e.id, e.title, e.description, e.start_time, e.end_time, "
    "e.organizer_id, e.venue_id, e.status, e.created_at, "
    "e.cover_url, e.logo_url, "
    "v.name AS venue_name, v.capacity AS venue_capacity, "
    "u.name AS organizer_name, "
    "(SELECT ROUND(AVG(score), 1) FROM event_ratings r WHERE r.event_id = e.id) AS rating_average, "
    "(SELECT COUNT(*) FROM event_ratings r WHERE r.event_id = e.id) AS rating_count"
)


def _read_status(row: sqlite3.Row) -> ActivityStatus:
    value = read_text(row, "status")
    if value == "draft":
        return "draft"
    if value == "published":
        return "published"
    if value == "closed":
        return "closed"
    if value == "cancelled":
        return "cancelled"
    raise ValueError(f"Unknown event status: {value!r}")


def _row_to_event(row: sqlite3.Row) -> EventRow:
    avg_val = row["rating_average"]
    return EventRow(
        id=read_integer(row, "id"),
        title=read_text(row, "title"),
        description=read_text(row, "description"),
        start_time=read_text(row, "start_time"),
        end_time=read_text(row, "end_time"),
        organizer_id=read_integer(row, "organizer_id"),
        venue_id=read_integer(row, "venue_id"),
        status=_read_status(row),
        created_at=read_text(row, "created_at"),
        cover_url=read_text(row, "cover_url"),
        logo_url=read_text(row, "logo_url"),
        rating_average=float(avg_val) if avg_val is not None else None,
        rating_count=read_integer(row, "rating_count"),
    )


def _row_to_event_with_venue(row: sqlite3.Row) -> EventWithVenueRow:
    return EventWithVenueRow(
        event=_row_to_event(row),
        venue_name=read_text(row, "venue_name"),
        venue_capacity=read_integer(row, "venue_capacity"),
        organizer_name=read_text(row, "organizer_name"),
    )


def _escape_like_pattern(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _build_filters(
    keyword: str | None,
    statuses: list[ActivityStatus],
    ended: bool | None,
    organizer_id: int | None,
    now_iso: str,
) -> tuple[str, list[object]]:
    conditions: list[str] = []
    parameters: list[object] = []
    if statuses:
        conditions.append("e.status IN (" + ",".join("?" for _ in statuses) + ")")
        parameters.extend(statuses)
    if ended is not None:
        # Compare absolute instants: stored timestamps may carry different
        # offsets (+08:00 seed data vs +00:00 now), so comparing the raw ISO
        # strings orders them lexicographically and misfiles recent events.
        if ended:
            conditions.append("julianday(e.end_time) <= julianday(?)")
            conditions.append("e.status IN ('published','closed')")
        else:
            conditions.append("julianday(e.end_time) > julianday(?)")
        parameters.append(now_iso)
    if organizer_id is not None:
        conditions.append("e.organizer_id = ?")
        parameters.append(organizer_id)
    if keyword:
        escaped_keyword = _escape_like_pattern(keyword)
        conditions.append(
            "(e.title LIKE ? ESCAPE '\\' OR e.description LIKE ? ESCAPE '\\')"
        )
        keyword_parameter = f"%{escaped_keyword}%"
        parameters.append(keyword_parameter)
        parameters.append(keyword_parameter)
    where_clause = "" if not conditions else " WHERE " + " AND ".join(conditions)
    return where_clause, parameters


def find_events(
    keyword: str | None,
    statuses: list[ActivityStatus],
    ended: bool | None,
    organizer_id: int | None,
    now_iso: str,
    limit: int,
    offset: int,
) -> list[EventWithVenueRow]:
    where_clause, parameters = _build_filters(
        keyword, statuses, ended, organizer_id, now_iso
    )
    sql = (
        f"SELECT {_EVENT_SELECT_COLUMNS} FROM events e "
        "JOIN venues v ON v.id = e.venue_id "
        "JOIN users u ON u.id = e.organizer_id"
        f"{where_clause} "
        "ORDER BY e.start_time ASC, e.id ASC "
        "LIMIT ? OFFSET ?"
    )
    page_parameters: list[object] = [*parameters, limit, offset]
    connection = get_connection()
    try:
        rows = fetch_all_rows(connection, sql, page_parameters)
    finally:
        connection.close()
    return [_row_to_event_with_venue(row) for row in rows]


def count_events(
    keyword: str | None,
    statuses: list[ActivityStatus],
    ended: bool | None,
    organizer_id: int | None,
    now_iso: str,
) -> int:
    where_clause, parameters = _build_filters(
        keyword, statuses, ended, organizer_id, now_iso
    )
    sql = f"SELECT COUNT(*) AS total FROM events e{where_clause}"
    connection = get_connection()
    try:
        row = fetch_one_row(connection, sql, parameters)
    finally:
        connection.close()
    if row is None:
        return 0
    return read_integer(row, "total")


def find_event_by_id(event_id: int) -> EventWithVenueRow | None:
    sql = (
        f"SELECT {_EVENT_SELECT_COLUMNS} FROM events e "
        "JOIN venues v ON v.id = e.venue_id "
        "JOIN users u ON u.id = e.organizer_id "
        "WHERE e.id = ?"
    )
    connection = get_connection()
    try:
        row = fetch_one_row(connection, sql, (event_id,))
    finally:
        connection.close()
    return None if row is None else _row_to_event_with_venue(row)


def find_event_by_title(title: str) -> EventRow | None:
    connection = get_connection()
    try:
        row = fetch_one_row(
            connection,
            "SELECT id, title, description, start_time, end_time, organizer_id, "
            "venue_id, status, created_at, cover_url, logo_url "
            "FROM events WHERE title = ? ORDER BY id ASC LIMIT 1",
            (title,),
        )
    finally:
        connection.close()
    if row is None:
        return None
    return EventRow(
        id=read_integer(row, "id"),
        title=read_text(row, "title"),
        description=read_text(row, "description"),
        start_time=read_text(row, "start_time"),
        end_time=read_text(row, "end_time"),
        organizer_id=read_integer(row, "organizer_id"),
        venue_id=read_integer(row, "venue_id"),
        status=_read_status(row),
        created_at=read_text(row, "created_at"),
        cover_url=read_text(row, "cover_url"),
        logo_url=read_text(row, "logo_url"),
        rating_average=None,
        rating_count=0,
    )


def insert_event(
    title: str,
    description: str,
    start_time: str,
    end_time: str,
    organizer_id: int,
    venue_id: int,
    status: ActivityStatus,
    created_at: str,
    cover_url: str,
    logo_url: str,
) -> int:
    connection = get_connection()
    try:
        cursor = connection.execute(
            "INSERT INTO events (title, description, start_time, end_time, "
            "organizer_id, venue_id, status, created_at, cover_url, logo_url) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                title,
                description,
                start_time,
                end_time,
                organizer_id,
                venue_id,
                status,
                created_at,
                cover_url,
                logo_url,
            ),
        )
        connection.commit()
        last_row_id = cursor.lastrowid
    finally:
        connection.close()
    if last_row_id is None:
        raise RuntimeError("Failed to obtain inserted event id")
    return last_row_id


def update_event_status(
    event_id: int,
    organizer_id: int,
    expected_status: ActivityStatus,
    target_status: ActivityStatus,
) -> bool:
    connection = get_connection()
    try:
        with immediate_transaction(connection):
            cursor = connection.execute(
                "UPDATE events SET status = ? "
                "WHERE id = ? AND organizer_id = ? AND status = ?",
                (target_status, event_id, organizer_id, expected_status),
            )
            updated_row_count = cursor.rowcount
            if updated_row_count == 1 and target_status == "published":
                row = fetch_one_row(
                    connection,
                    "SELECT venue_id FROM events WHERE id = ?",
                    (event_id,),
                )
                if row is None:
                    raise RuntimeError("Published event is missing")
                initialize_event_seats(
                    connection, event_id, read_integer(row, "venue_id")
                )
    finally:
        connection.close()
    return updated_row_count == 1