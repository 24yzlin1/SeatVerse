import json
from collections.abc import AsyncIterator
from contextlib import aclosing

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.core.ai_assistant import chat as chat_core
from app.core.ai_assistant import chat_stream as chat_stream_core
from app.core.seat_recommendation import recommend_seats as recommend_seats_core
from app.scope.authentication import require_identity
from app.scope.common import ok
from app.types.ai import (
    ChatRequest,
    ChatResponse,
    SeatRecommendationRequest,
    SeatRecommendationResponse,
)
from app.types.authentication import Identity
from app.types.common import ResponsePayload

router = APIRouter(prefix="/ai", tags=["ai"])


@router.post("/chat")
def chat_with_assistant(
    body: ChatRequest,
    identity: Identity = Depends(require_identity),
) -> ResponsePayload[ChatResponse]:
    return ok(chat_core(identity, body.event_id, body.messages))


@router.post("/chat/stream")
def stream_chat_with_assistant(
    body: ChatRequest,
    identity: Identity = Depends(require_identity),
) -> StreamingResponse:
    events = chat_stream_core(identity, body.event_id, body.messages)

    async def encode() -> AsyncIterator[str]:
        async with aclosing(events):
            async for event in events:
                yield json.dumps(event, ensure_ascii=False) + "\n"

    return StreamingResponse(
        encode(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.post("/seat-recommendation")
def seat_recommendation(
    body: SeatRecommendationRequest,
    identity: Identity = Depends(require_identity),
) -> ResponsePayload[SeatRecommendationResponse]:
    return ok(recommend_seats_core(identity, body))
