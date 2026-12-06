"""Business rules for the organizer lottery (P2 task B5).

Rules (docs/contracts/api.md P2 §4.8-§4.10):
- one lottery per event, configured by the owning organizer while `open`;
- participation = bookings with status `reserved` or `used`, deduplicated by
  `user_id` (A1 means one user may hold several bookings);
- a draw picks exactly `winners_count` distinct users and flips the lottery to
  `drawn` in the same transaction; repeated draws are rejected with 409;
- only the owning organizer sees `eligibleCount`; public reads only get the
  winner names and seat labels (never emails, ticket codes or booking ids).
"""

import random
from datetime import datetime, timezone

from app.core.common import AppError
from app.repos.database import get_connection, immediate_transaction
from app.repos.lotteries import (
    count_eligible_users,
    find_lottery_by_event,
    insert_lottery,
    insert_winner,
    list_eligible_users,
    list_winners,
    mark_drawn,
    update_lottery,
)
from app.repos.tickets import find_event_organizer_id
from app.types.authentication import Identity
from app.types.lotteries import (
    EventLotteryPublic,
    LotteryRow,
    LotteryWinnerPublic,
    LotteryWinnerRow,
)

_TITLE_MAX_LENGTH = 50
_PRIZE_MAX_LENGTH = 100


def _ensure_organizer(identity: Identity, event_id: int) -> int:
    """Return the event's organizer id; 404 when missing, 403 when not the owner."""
    organizer_id = find_event_organizer_id_connection(event_id)
    if organizer_id is None:
        raise AppError(404, "Event not found")
    if organizer_id != identity.user_id:
        raise AppError(403, "Only the event organizer can manage the lottery")
    return organizer_id


def find_event_organizer_id_connection(event_id: int) -> int | None:
    connection = get_connection()
    try:
        return find_event_organizer_id(connection, event_id)
    finally:
        connection.close()


def _seat_label(row: LotteryWinnerRow) -> str | None:
    if row.row_number is None or row.seat_number is None:
        return None
    return f"{row.row_number}排{row.seat_number}号"


def _winner_public(row: LotteryWinnerRow) -> LotteryWinnerPublic:
    return LotteryWinnerPublic(
        userId=row.user_id,
        userName=row.user_name,
        seatLabel=_seat_label(row),
        drawnAt=row.drawn_at,
    )


def _to_public(
    lottery: LotteryRow,
    eligible_count: int | None,
    winners: list[LotteryWinnerRow],
) -> EventLotteryPublic:
    return EventLotteryPublic(
        id=lottery.id,
        eventId=lottery.event_id,
        title=lottery.title,
        prize=lottery.prize,
        winnersCount=lottery.winners_count,
        status=lottery.status,
        createdAt=lottery.created_at,
        drawnAt=lottery.drawn_at,
        eligibleCount=eligible_count,
        winners=[_winner_public(row) for row in winners],
    )


def get_lottery(
    identity: Identity | None, event_id: int
) -> EventLotteryPublic | None:
    """Public read; `eligibleCount` is only filled for the owning organizer."""
    connection = get_connection()
    try:
        organizer_id = find_event_organizer_id(connection, event_id)
        if organizer_id is None:
            raise AppError(404, "Event not found")
        lottery = find_lottery_by_event(connection, event_id)
        if lottery is None:
            return None
        is_owner = identity is not None and identity.user_id == organizer_id
        eligible_count = (
            count_eligible_users(connection, event_id) if is_owner else None
        )
        winners = (
            list_winners(connection, lottery.id)
            if lottery.status == "drawn"
            else []
        )
    finally:
        connection.close()
    return _to_public(lottery, eligible_count, winners)


def save_lottery(
    identity: Identity,
    event_id: int,
    title: str,
    prize: str,
    winners_count: int,
) -> EventLotteryPublic:
    normalized_title = title.strip()
    normalized_prize = prize.strip()
    if not normalized_title:
        raise AppError(400, "Lottery title is required")
    if len(normalized_title) > _TITLE_MAX_LENGTH:
        raise AppError(400, f"Lottery title must be at most {_TITLE_MAX_LENGTH} characters")
    if not normalized_prize:
        raise AppError(400, "Prize description is required")
    if len(normalized_prize) > _PRIZE_MAX_LENGTH:
        raise AppError(400, f"Prize description must be at most {_PRIZE_MAX_LENGTH} characters")
    if winners_count < 1 or winners_count > 50:
        raise AppError(400, "Winners count must be between 1 and 50")

    _ensure_organizer(identity, event_id)

    connection = get_connection()
    try:
        with immediate_transaction(connection):
            lottery = find_lottery_by_event(connection, event_id)
            if lottery is None:
                insert_lottery(
                    connection,
                    event_id=event_id,
                    title=normalized_title,
                    prize=normalized_prize,
                    winners_count=winners_count,
                    created_at=datetime.now(timezone.utc).isoformat(),
                )
            else:
                if lottery.status == "drawn":
                    raise AppError(409, "A drawn lottery cannot be reconfigured")
                update_lottery(
                    connection,
                    lottery_id=lottery.id,
                    title=normalized_title,
                    prize=normalized_prize,
                    winners_count=winners_count,
                )
    finally:
        connection.close()

    result = get_lottery(identity, event_id)
    if result is None:
        raise RuntimeError("Saved lottery not found")
    return result


def draw_lottery(identity: Identity, event_id: int) -> EventLotteryPublic:
    _ensure_organizer(identity, event_id)

    connection = get_connection()
    try:
        with immediate_transaction(connection):
            lottery = find_lottery_by_event(connection, event_id)
            if lottery is None:
                raise AppError(404, "Lottery is not configured for this event")
            if lottery.status == "drawn":
                raise AppError(409, "The lottery has already been drawn")

            eligible = list_eligible_users(connection, event_id)
            if len(eligible) < lottery.winners_count:
                raise AppError(
                    409,
                    f"Not enough participants: {len(eligible)} eligible, "
                    f"{lottery.winners_count} winners requested",
                )

            drawn_at = datetime.now(timezone.utc).isoformat()
            # Python-side sampling keeps the draw testable and guarantees the
            # distinct-user constraint before any row is written.
            winners = random.sample(eligible, lottery.winners_count)
            for winner in winners:
                insert_winner(
                    connection,
                    lottery_id=lottery.id,
                    user_id=winner.user_id,
                    booking_id=winner.booking_id,
                    drawn_at=drawn_at,
                )
            if not mark_drawn(connection, lottery.id, drawn_at):
                raise AppError(409, "The lottery was just drawn")
    finally:
        connection.close()

    result = get_lottery(identity, event_id)
    if result is None:
        raise RuntimeError("Drawn lottery not found")
    return result
