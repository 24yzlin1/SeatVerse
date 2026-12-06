"""Type definitions for the AI endpoints (`/ai/*`).

Conventions match the rest of the backend:
- JSON keys are camelCase (via pydantic aliases);
- `*Public` / request models are what the scope layer exchanges with the frontend;
- `SeatBlock` is an internal carrier produced by the rules engine and consumed
  by the LLM ranking step, never serialized to the client.

See docs/contracts/api.md §4.6 for the seat-recommendation contract.
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.types.bookings import SeatBrief

AISource = Literal["llm", "rules"]


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "assistant"]
    content: str = Field(..., max_length=500)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: int | None = Field(default=None, alias="eventId")
    messages: list[ChatMessage] = Field(..., min_length=1, max_length=10)


class ChatResponse(BaseModel):
    reply: str
    suggestions: list[str] = []


@dataclass(frozen=True)
class SeatPreferences:
    """Resolved preferences with the documented defaults applied (api.md §4.6)."""

    near_front: bool = False
    aisle: bool = False
    together: bool = True
    avoid_edges: bool = True


class SeatRecommendationRequest(BaseModel):
    """Body of `POST /api/ai/seat-recommendation`.

    `count` and `note` are validated in the core layer (not via pydantic
    constraints) so the exact contract messages can be returned. `preferences`
    is kept as a raw mapping and parsed there for the same reason.
    """

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    event_id: int = Field(..., alias="eventId")
    count: int
    preferences: dict[str, object] | None = None
    note: str | None = None


class SeatRecommendationResponse(BaseModel):
    """Payload of `POST /api/ai/seat-recommendation`.

    `seat_ids` and `seats` have exactly `count` entries and are all currently
    available seats from the same contiguous block.
    """

    seat_ids: list[int] = Field(..., alias="seatIds")
    seats: list[SeatBrief]
    reason: str
    source: AISource


@dataclass(frozen=True)
class SeatBlock:
    """One contiguous available block of `count` seats in a single row.

    Produced by the rules engine; the LLM only orders these blocks and writes a
    reason, so the model can never invent a seat number.
    """

    seat_ids: tuple[int, ...]
    row: int
    start_number: int
    end_number: int
    rule_reason: str
