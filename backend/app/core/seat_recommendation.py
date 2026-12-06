"""Rule-based contiguous seat recommendation.

Pipeline for `POST /api/ai/seat-recommendation` (docs/contracts/api.md §4.6):

1. the rules engine reads the event's *real* available seats, groups them by
   row and keeps contiguous runs of at least `count` seats;
2. each candidate block is scored by the preferences and the best three are
   kept;
3. the model may only re-order those three blocks and write the reason; a
   missing/invalid model response degrades to the rules-first block
   (`source = "rules"`).

The model never sees or produces seat numbers, so it can never recommend a
seat outside current inventory.
"""

from collections.abc import Sequence
from datetime import datetime, timezone

from app.core.ai import (
    ensure_daily_quota,
    rank_seats_with_llm,
    record_ai_call,
)
from app.core.common import AppError
from app.repos.events import find_event_by_id
from app.repos.seats import list_available_seats, list_seats_by_venue
from app.types.ai import (
    AISource,
    SeatBlock,
    SeatPreferences,
    SeatRecommendationRequest,
    SeatRecommendationResponse,
)
from app.types.authentication import Identity
from app.types.bookings import SeatBrief
from app.types.events import EventRow
from app.types.seats import AvailableSeatRow

_MIN_COUNT = 1
_MAX_COUNT = 6
_MAX_NOTE_LENGTH = 100
_MAX_CANDIDATES = 3
_PREFERENCE_KEYS = ("nearFront", "aisle", "together", "avoidEdges")

_NO_ADJACENT_MESSAGE = (
    "No adjacent seats are available for the requested party size"
)


def _parse_preferences(raw: dict[str, object] | None) -> SeatPreferences:
    """Resolve raw preferences to defaults, rejecting malformed input with 400."""
    if raw is None:
        return SeatPreferences()

    unknown = set(raw.keys()) - set(_PREFERENCE_KEYS)
    if unknown:
        raise AppError(400, "Invalid seat preferences")

    resolved: dict[str, bool] = {}
    for key in _PREFERENCE_KEYS:
        if key not in raw:
            continue
        value = raw[key]
        if not isinstance(value, bool):
            raise AppError(400, "Invalid seat preferences")
        resolved[key] = value

    return SeatPreferences(
        near_front=resolved.get("nearFront", False),
        aisle=resolved.get("aisle", False),
        together=resolved.get("together", True),
        avoid_edges=resolved.get("avoidEdges", True),
    )


def _parse_event_time(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise AppError(500, "Event time format is invalid") from None
    if parsed.tzinfo is None:
        raise AppError(500, "Event time is missing timezone information")
    return parsed


def _ensure_event_recommendable(event: EventRow) -> None:
    """Only a published, not-yet-ended event can be recommended for (409 otherwise)."""
    if event.status == "draft":
        raise AppError(409, "Event is not published yet; booking is not allowed")
    if event.status == "closed":
        raise AppError(409, "Event has stopped taking bookings")
    if event.status == "cancelled":
        raise AppError(409, "Event is cancelled")
    if datetime.now(timezone.utc) >= _parse_event_time(event.end_time):
        raise AppError(409, "Event has ended")


def _group_by_row(
    seats: Sequence[AvailableSeatRow],
) -> dict[int, list[AvailableSeatRow]]:
    grouped: dict[int, list[AvailableSeatRow]] = {}
    for seat in seats:
        grouped.setdefault(seat.row_number, []).append(seat)
    for row_seats in grouped.values():
        row_seats.sort(key=lambda seat: seat.seat_number)
    return grouped


def _contiguous_runs(
    row_seats: Sequence[AvailableSeatRow],
) -> list[list[AvailableSeatRow]]:
    runs: list[list[AvailableSeatRow]] = []
    current: list[AvailableSeatRow] = []
    for seat in row_seats:
        if current and seat.seat_number == current[-1].seat_number + 1:
            current.append(seat)
        else:
            if current:
                runs.append(current)
            current = [seat]
    if current:
        runs.append(current)
    return runs


def _score_block(
    block: SeatBlock,
    preferences: SeatPreferences,
    row_count: int,
    min_column: int,
    max_column: int,
) -> float:
    score = 0.0
    touches_edge = (
        block.start_number <= min_column or block.end_number >= max_column
    )
    if preferences.near_front:
        score += (row_count - block.row) * 5.0
    if preferences.aisle:
        if touches_edge:
            score += 3.0
    else:
        center = (min_column + max_column) / 2
        block_center = (block.start_number + block.end_number) / 2
        score -= abs(block_center - center)
        if preferences.avoid_edges and touches_edge:
            score -= 5.0
    return score


def _build_reason(
    block: SeatBlock,
    preferences: SeatPreferences,
    row_count: int,
    min_column: int,
    max_column: int,
) -> str:
    center = (min_column + max_column) / 2
    block_center = (block.start_number + block.end_number) / 2
    parts: list[str] = []
    if preferences.near_front and block.row <= max(1, row_count // 3):
        parts.append("靠近舞台")
    if preferences.aisle and (
        block.start_number <= min_column or block.end_number >= max_column
    ):
        parts.append("靠过道")
    if abs(block_center - center) <= 1:
        parts.append("位于全场中部")
    if preferences.avoid_edges and not preferences.aisle:
        parts.append("避开边角")
    tail = "、".join(parts) if parts else "满足你的选座偏好"
    return f"第{block.row}排 {block.start_number}—{block.end_number}号连座，{tail}。"[:80]


def build_candidate_blocks(
    available: Sequence[AvailableSeatRow],
    count: int,
    preferences: SeatPreferences,
    row_count: int,
    min_column: int,
    max_column: int,
) -> list[SeatBlock]:
    """Top contiguous blocks, best first; empty when no block of `count` exists."""
    grouped = _group_by_row(available)
    scored: list[tuple[float, SeatBlock]] = []
    for row_number in sorted(grouped):
        for run in _contiguous_runs(grouped[row_number]):
            if len(run) < count:
                continue
            for start in range(0, len(run) - count + 1):
                window = run[start : start + count]
                if preferences.avoid_edges and not preferences.aisle:
                    if any(seat.seat_type != "standard" for seat in window):
                        continue
                block = SeatBlock(
                    seat_ids=tuple(seat.seat_id for seat in window),
                    row=row_number,
                    start_number=window[0].seat_number,
                    end_number=window[-1].seat_number,
                    rule_reason="",
                )
                score = _score_block(
                    block, preferences, row_count, min_column, max_column
                )
                scored.append((score, block))

    scored.sort(key=lambda item: (-item[0], item[1].row, item[1].start_number))
    top = [block for _, block in scored[:_MAX_CANDIDATES]]
    return [
        SeatBlock(
            seat_ids=block.seat_ids,
            row=block.row,
            start_number=block.start_number,
            end_number=block.end_number,
            rule_reason=_build_reason(
                block, preferences, row_count, min_column, max_column
            ),
        )
        for block in top
    ]


def _seat_briefs(
    seat_ids: Sequence[int], available: Sequence[AvailableSeatRow]
) -> list[SeatBrief]:
    lookup = {seat.seat_id: seat for seat in available}
    briefs: list[SeatBrief] = []
    for seat_id in seat_ids:
        seat = lookup[seat_id]
        briefs.append(
            SeatBrief(
                id=seat.seat_id,
                row=seat.row_number,
                number=seat.seat_number,
                label=f"Row {seat.row_number} Seat {seat.seat_number}",
                seatType=seat.seat_type,
            )
        )
    return briefs


def recommend_seats(
    identity: Identity, request: SeatRecommendationRequest
) -> SeatRecommendationResponse:
    if request.count < _MIN_COUNT or request.count > _MAX_COUNT:
        raise AppError(400, "Seat count must be between 1 and 6")

    note: str | None = request.note.strip() if request.note is not None else None
    if note is not None and len(note) > _MAX_NOTE_LENGTH:
        raise AppError(400, "Note must be at most 100 characters")
    if note == "":
        note = None

    preferences = _parse_preferences(request.preferences)

    event = find_event_by_id(request.event_id)
    if event is None:
        raise AppError(404, "Event not found")
    _ensure_event_recommendable(event.event)

    # Shared daily limit with chat; checked before any inventory/model work.
    ensure_daily_quota(identity.user_id)

    venue_seats = list_seats_by_venue(event.event.venue_id)
    available = list_available_seats(request.event_id)
    blocks: list[SeatBlock] = []
    if venue_seats:
        row_count = max(seat.row_number for seat in venue_seats)
        min_column = min(seat.seat_number for seat in venue_seats)
        max_column = max(seat.seat_number for seat in venue_seats)
        blocks = build_candidate_blocks(
            available,
            request.count,
            preferences,
            row_count,
            min_column,
            max_column,
        )

    if not blocks:
        record_ai_call(
            identity.user_id, "seat_recommendation", request.event_id, ok=False
        )
        raise AppError(409, _NO_ADJACENT_MESSAGE)

    ranking = rank_seats_with_llm(blocks, preferences, note)
    if ranking is not None:
        index, reason = ranking
        chosen = blocks[index]
        source: AISource = "llm"
    else:
        chosen = blocks[0]
        reason = chosen.rule_reason
        source = "rules"

    record_ai_call(
        identity.user_id, "seat_recommendation", request.event_id, ok=True
    )

    return SeatRecommendationResponse(
        seatIds=list(chosen.seat_ids),
        seats=_seat_briefs(chosen.seat_ids, available),
        reason=reason,
        source=source,
    )
