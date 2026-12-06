"""HTTP routes for the organizer lottery (P2 task B5).

Public read: GET /events/{id}/lottery (optional token: the owner additionally
sees `eligibleCount`). Owner-only writes: PUT /events/{id}/lottery and
POST /events/{id}/lottery/draw. Ownership checks live in the core layer.
"""

from fastapi import APIRouter, Depends, Header

from app.core.common import AppError
from app.core.lotteries import (
    draw_lottery as draw_lottery_core,
    get_lottery as get_lottery_core,
    save_lottery as save_lottery_core,
)
from app.core.security import parse_token
from app.scope.authentication import require_identity
from app.scope.common import ok
from app.types.authentication import Identity, UserRole
from app.types.common import ResponsePayload
from app.types.lotteries import EventLotteryPublic, SaveLotteryRequest

router = APIRouter(prefix="/events", tags=["lotteries"])


def _optional_identity(
    authorization: str | None = Header(default=None),
) -> Identity | None:
    """Resolve the caller when a token is present; missing/invalid tokens mean guest.

    GET /events/{id}/lottery is public, so an expired token must not turn into
    a 401 and break the page; it simply drops the owner-only `eligibleCount`.
    """
    if authorization is None or not authorization.startswith("Bearer "):
        return None
    claims = parse_token(authorization[7:].strip())
    if claims is None:
        return None
    role: UserRole
    if claims.role == "user":
        role = "user"
    elif claims.role == "organizer":
        role = "organizer"
    else:
        return None
    return Identity(user_id=claims.user_id, role=role)


@router.get("/{event_id}/lottery")
def get_lottery(
    event_id: int,
    identity: Identity | None = Depends(_optional_identity),
) -> ResponsePayload[EventLotteryPublic | None]:
    if event_id < 1:
        raise AppError(400, "Event id must be a positive integer")
    return ok(get_lottery_core(identity, event_id))


@router.put("/{event_id}/lottery")
def save_lottery(
    event_id: int,
    body: SaveLotteryRequest,
    identity: Identity = Depends(require_identity),
) -> ResponsePayload[EventLotteryPublic]:
    if event_id < 1:
        raise AppError(400, "Event id must be a positive integer")
    return ok(
        save_lottery_core(
            identity,
            event_id=event_id,
            title=body.title,
            prize=body.prize,
            winners_count=body.winnersCount,
        )
    )


@router.post("/{event_id}/lottery/draw")
def draw_lottery(
    event_id: int,
    identity: Identity = Depends(require_identity),
) -> ResponsePayload[EventLotteryPublic]:
    if event_id < 1:
        raise AppError(400, "Event id must be a positive integer")
    return ok(draw_lottery_core(identity, event_id))
