import asyncio
import math
from collections.abc import AsyncGenerator
from contextlib import aclosing

from anyio import CancelScope
from starlette.concurrency import run_in_threadpool

from app.core.ai import (
    AI_TIMEOUT_MESSAGE,
    chat_completion as _chat_completion,
    ensure_daily_quota,
    record_ai_call,
    stream_chat_completion,
    timeout_seconds,
)
from app.core.common import AppError
from app.repos.events import find_event_by_id
from app.types.ai import ChatMessage, ChatResponse
from app.types.authentication import Identity

_SUGGESTIONS = ("怎么退票？", "几点开始？", "场馆在哪里？")
_STREAM_TIMEOUT_MARGIN_SECONDS = 5


def chat_completion(messages: list[dict[str, str]]) -> str:
    """Delegate to the single model entry point in `app/core/ai.py`.

    All provider access lives in `app/core/ai.py`; this wrapper only keeps the
    chat use case readable. It degrades to a 503 `AppError` when no model is
    configured, which `chat` surfaces unchanged.
    """
    return _chat_completion(messages)


def build_event_context(event_id: int | None) -> str:
    """拼装活动的上下文，严禁包含邮箱、票号等隐私"""
    if event_id is None:
        return "用户正在浏览平台，没有指定具体活动。"
        
    event = find_event_by_id(event_id)
    if event is None:
        return "未找到相关活动信息。"
        
    # 获取评分等基础信息（如果需要的话，可以在这里查）
    context = (
        f"当前活动标题：{event.event.title}\n"
        f"活动描述：{event.event.description}\n"
        f"开始时间：{event.event.start_time}\n"
        f"结束时间：{event.event.end_time}\n"
        f"举办场馆：{event.venue_name}\n"
        f"活动状态：{event.event.status}\n"
    )
    return context


def _prepare_chat(
    identity: Identity, event_id: int | None, messages: list[ChatMessage],
) -> list[dict[str, str]]:
    # 1. 检查最后一条消息必须是用户发的
    if messages[-1].role != "user":
        raise AppError(400, "The last message must be from the user")

    # 2. 共享每日 AI 限额（与选座推荐共用），在拼上下文与调模型之前校验
    ensure_daily_quota(identity.user_id)

    # 3. 拼装上下文
    context_text = build_event_context(event_id)

    # 4. 构建系统提示词
    system_prompt = (
        "你是 SeatVerse 场馆预约平台的 AI 助手。请基于以下活动信息回答用户问题。\n"
        "不要编造未提供的票价或座位号。如果问题与平台或该活动无关，请礼貌拒绝。\n"
        f"【活动上下文】\n{context_text}"
    )

    # 5. 构造发给大模型的消息列表
    llm_messages: list[dict[str, str]] = [
        {"role": "system", "content": system_prompt}
    ]
    for msg in messages:
        llm_messages.append({"role": str(msg.role), "content": msg.content})
    return llm_messages


def chat(identity: Identity, event_id: int | None, messages: list[ChatMessage]) -> ChatResponse:
    llm_messages = _prepare_chat(identity, event_id, messages)
    # 6. 调用 E 写好的底层接口；失败只影响本次对话，记录一次审计并降级为 503
    try:
        reply_text = chat_completion(llm_messages)
    except AppError:
        record_ai_call(identity.user_id, "chat", event_id, ok=False)
        raise
    except Exception:
        record_ai_call(identity.user_id, "chat", event_id, ok=False)
        raise AppError(503, "AI assistant is temporarily unavailable") from None

    record_ai_call(identity.user_id, "chat", event_id, ok=True)

    # 7. 返回给前端
    return ChatResponse(
        reply=reply_text,
        suggestions=list(_SUGGESTIONS),
    )


def chat_stream(
    identity: Identity, event_id: int | None, messages: list[ChatMessage],
) -> AsyncGenerator[dict[str, object]]:
    # Validate and check the quota before sending response headers.
    llm_messages = _prepare_chat(identity, event_id, messages)
    return _stream_reply(identity, event_id, llm_messages)


async def _stream_reply(
    identity: Identity, event_id: int | None, messages: list[dict[str, str]],
) -> AsyncGenerator[dict[str, object]]:
    wait_seconds = timeout_seconds()
    yield {
        "type": "start",
        "idleTimeoutMs": math.ceil((wait_seconds + _STREAM_TIMEOUT_MARGIN_SECONDS) * 1000),
    }

    has_text = False
    complete = False
    error: AppError | None = None
    try:
        async with aclosing(stream_chat_completion(messages, wait_seconds)) as chunks:
            while True:
                # Apply the same deadline to connection setup and the wait between events.
                async with asyncio.timeout(wait_seconds):
                    text = await anext(chunks, None)
                if text is None:
                    break
                if text:
                    has_text = has_text or bool(text.strip())
                    yield {"type": "delta", "text": text}
                else:
                    yield {"type": "progress"}
        if not has_text:
            raise AppError(503, "AI assistant is temporarily unavailable")
        complete = True
    except TimeoutError:
        error = AppError(504, AI_TIMEOUT_MESSAGE)
    except AppError as exc:
        error = exc
    finally:
        with CancelScope(shield=True):
            await run_in_threadpool(
                record_ai_call, identity.user_id, "chat", event_id, ok=complete,
            )

    if error is None:
        yield {"type": "done", "suggestions": list(_SUGGESTIONS)}
    else:
        yield {"type": "error", "code": error.code, "message": error.message}
