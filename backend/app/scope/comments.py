from fastapi import APIRouter, Depends
from app.core.common import AppError
from app.core.comments import (
    create_comment as create_comment_core,
    list_comments as list_comments_core,
    delete_comment as delete_comment_core,
)
from app.scope.authentication import require_identity
from app.scope.common import ok
from app.types.authentication import Identity
from app.types.common import ResponsePayload
from app.types.comments import CreateCommentRequest, CommentPublic

router = APIRouter(prefix="/events", tags=["comments"])


@router.get("/{event_id}/comments")
def list_comments(
    event_id: int,
    page: int = 1,
    pageSize: int = 20,
) -> ResponsePayload[dict[str, object]]:
    if event_id < 1:
        raise AppError(400, "Event id must be a positive integer")
    if page < 1 or pageSize < 1:
        raise AppError(400, "Invalid pagination")
    
    items, total = list_comments_core(event_id, page, pageSize)
    return ok({"items": items, "total": total, "page": page, "pageSize": pageSize})


@router.post("/{event_id}/comments")
def create_comment(
    event_id: int,
    body: CreateCommentRequest,
    identity: Identity = Depends(require_identity),
) -> ResponsePayload[None]:
    if event_id < 1:
        raise AppError(400, "Event id must be a positive integer")
    create_comment_core(identity, event_id, body.content.strip())
    return ok(None)


@router.delete("/comments/{comment_id}")
def delete_comment(
    comment_id: int,
    identity: Identity = Depends(require_identity),
) -> ResponsePayload[None]:
    if comment_id < 1:
        raise AppError(400, "Comment id must be a positive integer")
    delete_comment_core(identity, comment_id)
    return ok(None)