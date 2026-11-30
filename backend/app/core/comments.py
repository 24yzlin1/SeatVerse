from app.repos.database import read_integer, read_text
from datetime import datetime, timezone
from app.core.common import AppError
from app.repos.comments import (
    insert_comment,
    list_comments as list_comments_repo,
    find_comment,
    delete_comment as delete_comment_repo,
)
from app.repos.events import find_event_by_id
from app.types.authentication import Identity
from app.types.comments import CommentPublic, CommentUser


def create_comment(identity: Identity, event_id: int, content: str) -> None:
    row = find_event_by_id(event_id)
    if row is None:
        raise AppError(404, "Event not found")
        
    created_at = datetime.now(timezone.utc).isoformat()
    insert_comment(event_id, identity.user_id, content, created_at)


def list_comments(event_id: int, page: int, page_size: int) -> tuple[list[CommentPublic], int]:
    offset = (page - 1) * page_size
    rows, total = list_comments_repo(event_id, page_size, offset)
    
    items = [
        CommentPublic(
            id=read_integer(row, "id"),
            content=read_text(row, "content"),
            createdAt=read_text(row, "created_at"),
            user=CommentUser(
                id=read_integer(row, "user_id"),
                name=read_text(row, "user_name"),
                avatarUrl=read_text(row, "avatar_url"),
            )
        )
        for row in rows
    ]
    return items, total


def delete_comment(identity: Identity, comment_id: int) -> None:
    comment = find_comment(comment_id)
    if comment is None:
        raise AppError(404, "Comment not found")
        
    event = find_event_by_id(comment.event_id)
    if event is None:
        raise AppError(404, "Event not found")

    # 权限：评论作者本人，或者该活动的主办方
    if comment.user_id != identity.user_id and event.event.organizer_id != identity.user_id:
        raise AppError(403, "You can only delete your own comments")

    delete_comment_repo(comment_id)