from app.core.common import AppError
from app.repos.events import find_event_by_id
from app.types.ai import ChatMessage, ChatResponse
from app.types.authentication import Identity


def chat_completion(messages: list[dict[str, str]]) -> str:
    """Temporary stand-in until E-04 lands app/core/ai.py.

    Keeps the route's 503 degradation contract without referencing an
    undefined symbol. Replace the body with the real client and delete this
    comment in the same change.
    """
    raise AppError(503, "AI assistant is temporarily unavailable")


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


def chat(identity: Identity, event_id: int | None, messages: list[ChatMessage]) -> ChatResponse:
    # 1. 检查最后一条消息必须是用户发的
    if messages[-1].role != "user":
        raise AppError(400, "The last message must be from the user")

    # 2. 拼装上下文
    context_text = build_event_context(event_id)

    # 3. 构建系统提示词
    system_prompt = (
        "你是 SeatVerse 场馆预约平台的 AI 助手。请基于以下活动信息回答用户问题。\n"
        "不要编造未提供的票价或座位号。如果问题与平台或该活动无关，请礼貌拒绝。\n"
        f"【活动上下文】\n{context_text}"
    )

    # 4. 构造发给大模型的消息列表
    llm_messages: list[dict[str, str]] = [
        {"role": "system", "content": system_prompt}
    ]
    for msg in messages:
        llm_messages.append({"role": str(msg.role), "content": msg.content})

    # 5. 调用 E 写好的底层接口
    try:
        reply_text = chat_completion(llm_messages)
    except AppError:
        raise
    except Exception:
        raise AppError(503, "AI assistant is temporarily unavailable") from None

    # 6. 返回给前端
    return ChatResponse(
        reply=reply_text,
        suggestions=["怎么退票？", "几点开始？", "场馆在哪里？"] # 快捷问题
    )