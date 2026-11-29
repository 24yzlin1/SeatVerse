from pydantic import BaseModel, ConfigDict, Field


class CommentRow(BaseModel):
    id: int
    event_id: int
    user_id: int
    content: str
    created_at: str


class CommentUser(BaseModel):
    id: int
    name: str
    avatar_url: str = Field(default="", alias="avatarUrl")


class CommentPublic(BaseModel):
    id: int
    content: str
    created_at: str = Field(..., alias="createdAt")
    user: CommentUser


class CreateCommentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(..., min_length=1, max_length=500)