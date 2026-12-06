from fastapi import APIRouter, Depends

from app.core.ai_assistant import chat as chat_core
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


@router.post("/seat-recommendation")
def seat_recommendation(
    body: SeatRecommendationRequest,
    identity: Identity = Depends(require_identity),
) -> ResponsePayload[SeatRecommendationResponse]:
    return ok(recommend_seats_core(identity, body))
