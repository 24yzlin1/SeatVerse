from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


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