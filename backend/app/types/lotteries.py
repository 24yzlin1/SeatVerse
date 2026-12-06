"""Types for the organizer lottery (P2 task B5).

Tables: `event_lotteries` and `lottery_winners` (004_p2_lottery.sql).
Contract: docs/contracts/api.md (P2) §4.8-§4.10.

The lottery is per event and by user: after A1 (one seat = one booking) a user
may have several bookings for the same event, but they only occupy one slot in
the draw. `lottery_winners.booking_id` stores the representative booking used
to display a seat label; it is not part of the public response.
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

LotteryStatus = Literal["open", "drawn"]


@dataclass(frozen=True)
class LotteryRow:
    """A row of `event_lotteries`."""

    id: int
    event_id: int
    title: str
    prize: str
    winners_count: int
    status: LotteryStatus
    created_at: str
    drawn_at: str | None


@dataclass(frozen=True)
class EligibleUserRow:
    """One distinct eligible participant; `booking_id` is the lowest booking."""

    user_id: int
    booking_id: int


@dataclass(frozen=True)
class LotteryWinnerRow:
    """A winner joined with the display name and the seat of the booking."""

    user_id: int
    user_name: str
    row_number: int | None
    seat_number: int | None
    drawn_at: str


class LotteryWinnerPublic(BaseModel):
    userId: int
    userName: str
    seatLabel: str | None
    drawnAt: str


class EventLotteryPublic(BaseModel):
    """Response of GET/PUT /events/{id}/lottery and POST .../lottery/draw."""

    id: int
    eventId: int
    title: str
    prize: str
    winnersCount: int
    status: LotteryStatus
    createdAt: str
    drawnAt: str | None
    # Only returned when the requester owns the event; public reads get null.
    eligibleCount: int | None
    winners: list[LotteryWinnerPublic]


class SaveLotteryRequest(BaseModel):
    """Body of PUT /events/{id}/lottery; trimmed and length-checked in core."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., max_length=50)
    prize: str = Field(..., max_length=100)
    winnersCount: int = Field(..., ge=1, le=50)
