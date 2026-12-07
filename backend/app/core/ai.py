"""The single entry point for every model call in SeatVerse.

Only this module reads the `SEATVERSE_AI_*` environment variables, performs
HTTP requests to the model provider, and applies the shared daily quota.
Business layers (`scope/*`) and the rules engine call the helpers here and must
never talk to the provider directly.

Capabilities (P2 task list C3):
- configuration: base URL + API key + model, plus timeout and daily limit;
- `chat_completion`: one synchronous call with a single retry;
- `ensure_daily_quota` / `record_ai_call`: the shared per-user daily limit used
  by both AI endpoints (seat recommendation and chat).

Degradation contract (see docs/contracts/api.md §4.5):
- when the provider is not configured, `is_enabled()` is False and
  `chat_completion` degrades to a 503 `AppError`; the seat-recommendation
  endpoint then falls back to pure rules and still returns 200, while chat
  surfaces 503;
- a timeout, transport error, malformed body or non-2xx response is retried at
  most once and then degrades the same way, so a broken provider never turns
  into a 500.
"""

import json
import math
import os
from collections.abc import AsyncGenerator, Sequence
from datetime import datetime, timezone
from typing import cast

import httpx

from app.core.common import AppError
from app.repos.ai import (
    AIInteractionKind,
    count_today,
    record_interaction,
)
from app.types.ai import SeatBlock, SeatPreferences

_DEFAULT_TIMEOUT_SECONDS = 20.0
_DEFAULT_DAILY_LIMIT = 30
_MAX_ATTEMPTS = 2
_AI_UNAVAILABLE_MESSAGE = "AI assistant is temporarily unavailable"
AI_TIMEOUT_MESSAGE = "AI assistant request timed out"
_DAILY_LIMIT_MESSAGE = "Daily AI usage limit reached"

_SEAT_RANK_SYSTEM_PROMPT = (
    "你是座位推荐排序助手。用户已给出若干“同排连续可选座位块”，"
    "你只能在这些块中选择一个并说明理由，禁止编造或改动座位号。"
    '只输出 JSON：{"index": <块下标, 从 0 开始>, "reason": "<不超过80字的中文理由>"}。'
)


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def is_enabled() -> bool:
    """True only when base URL, API key and model are all configured."""
    return bool(
        _env("SEATVERSE_AI_BASE_URL")
        and _env("SEATVERSE_AI_API_KEY")
        and _env("SEATVERSE_AI_MODEL")
    )


def timeout_seconds() -> float:
    raw = _env("SEATVERSE_AI_TIMEOUT_SECONDS")
    if not raw:
        return _DEFAULT_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError:
        return _DEFAULT_TIMEOUT_SECONDS
    return value if math.isfinite(value) and value > 0 else _DEFAULT_TIMEOUT_SECONDS


def daily_limit() -> int:
    raw = _env("SEATVERSE_AI_DAILY_LIMIT")
    if not raw:
        return _DEFAULT_DAILY_LIMIT
    try:
        value = int(raw)
    except ValueError:
        return _DEFAULT_DAILY_LIMIT
    return value if value > 0 else _DEFAULT_DAILY_LIMIT


def _day_start_iso() -> str:
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()


def ensure_daily_quota(user_id: int) -> None:
    """Raise 429 when the user has reached the shared daily AI limit.

    The limit counts both AI kinds (see `repos/ai.py`), so seat recommendation
    and chat consume the same budget. Called before doing any model work.
    """
    if count_today(user_id, _day_start_iso()) >= daily_limit():
        raise AppError(429, _DAILY_LIMIT_MESSAGE)


def record_ai_call(
    user_id: int,
    kind: AIInteractionKind,
    event_id: int | None,
    *,
    ok: bool,
) -> None:
    """Append one audit row for an accepted AI call (used by the daily quota)."""
    record_interaction(
        user_id, kind, event_id, datetime.now(timezone.utc).isoformat(), ok=ok
    )


def _extract_content(raw: object) -> str:
    """Pull `choices[0].message.content` out of an OpenAI-compatible response."""
    if not isinstance(raw, dict):
        raise ValueError("Model response is not a JSON object")
    body = cast(dict[str, object], raw)
    choices = body.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("Model response has no choices")
    choice_list = cast(list[object], choices)
    first = choice_list[0]
    if not isinstance(first, dict):
        raise ValueError("Model choice is not a JSON object")
    choice = cast(dict[str, object], first)
    message = choice.get("message")
    if not isinstance(message, dict):
        raise ValueError("Model choice has no message")
    message_body = cast(dict[str, object], message)
    content = message_body.get("content")
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Model message has no text content")
    return content


def _provider_request(
    messages: Sequence[dict[str, str]],
    *,
    temperature: float,
    json_mode: bool,
) -> tuple[str, dict[str, str], dict[str, object]]:
    if not is_enabled():
        raise AppError(503, _AI_UNAVAILABLE_MESSAGE)

    base_url = _env("SEATVERSE_AI_BASE_URL").rstrip("/")
    payload: dict[str, object] = {
        "model": _env("SEATVERSE_AI_MODEL"),
        "messages": list(messages),
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = {
        "Authorization": f"Bearer {_env('SEATVERSE_AI_API_KEY')}",
        "Content-Type": "application/json",
    }
    return f"{base_url}/chat/completions", headers, payload


def chat_completion(
    messages: Sequence[dict[str, str]],
    *,
    temperature: float = 0.2,
    json_mode: bool = False,
) -> str:
    """Return a complete provider reply, retrying a transient failure once."""
    url, headers, payload = _provider_request(
        messages, temperature=temperature, json_mode=json_mode,
    )

    last_error: Exception | None = None
    for _ in range(_MAX_ATTEMPTS):
        try:
            with httpx.Client(timeout=timeout_seconds()) as client:
                response = client.post(url, json=payload, headers=headers)
            if 400 <= response.status_code < 500:
                # Authentication / bad request: retrying cannot help.
                raise AppError(503, _AI_UNAVAILABLE_MESSAGE)
            if response.status_code >= 500:
                last_error = RuntimeError(
                    f"Model provider returned {response.status_code}"
                )
                continue
            raw: object = response.json()
            return _extract_content(raw)
        except AppError:
            raise
        except httpx.HTTPError as error:
            last_error = error
            continue
        except ValueError as error:
            last_error = error
            continue

    raise AppError(503, _AI_UNAVAILABLE_MESSAGE) from last_error


def _stream_text(raw: object) -> str:
    if not isinstance(raw, dict):
        raise ValueError("Model stream event is not an object")
    choices = cast(dict[str, object], raw).get("choices")
    if not isinstance(choices, list):
        raise ValueError("Model stream event has no choices")
    if not choices:
        return ""
    first = cast(list[object], choices)[0]
    if not isinstance(first, dict):
        raise ValueError("Model stream choice is not an object")
    delta = cast(dict[str, object], first).get("delta")
    if not isinstance(delta, dict):
        return ""
    text = cast(dict[str, object], delta).get("content")
    return text if isinstance(text, str) else ""


async def stream_chat_completion(
    messages: Sequence[dict[str, str]], wait_seconds: float,
) -> AsyncGenerator[str]:
    """Stream visible text, yielding an empty string for model progress."""
    url, headers, payload = _provider_request(messages, temperature=0.2, json_mode=False)
    payload["stream"] = True
    headers["Accept"] = "text/event-stream"
    try:
        async with httpx.AsyncClient(timeout=wait_seconds) as client:
            async with client.stream("POST", url, json=payload, headers=headers) as response:
                response.raise_for_status()
                media_type = response.headers.get("content-type", "").partition(";")[0]
                if media_type == "application/json":
                    # Some compatible providers return a complete reply even with stream enabled.
                    await response.aread()
                    yield _extract_content(response.json())
                    return
                data: list[str] = []
                async for line in response.aiter_lines():
                    if line.startswith("data:"):
                        data.append(line[5:].removeprefix(" "))
                    elif not line and data:
                        event = "\n".join(data)
                        data.clear()
                        if event == "[DONE]":
                            return
                        yield _stream_text(json.loads(event))
                raise ValueError("Model stream ended before its completion marker")
    except httpx.TimeoutException as error:
        raise AppError(504, AI_TIMEOUT_MESSAGE) from error
    except (httpx.HTTPError, ValueError) as error:
        raise AppError(503, _AI_UNAVAILABLE_MESSAGE) from error


def rank_seats_with_llm(
    blocks: Sequence[SeatBlock],
    preferences: SeatPreferences,
    note: str | None,
) -> tuple[int, str] | None:
    """Let the model order candidate blocks and write the reason.

    Returns `(index, reason)` when the model picks a valid block and its reason
    passes validation; otherwise returns None so the caller falls back to the
    rules-first block (`source = "rules"`). The model never sees or outputs
    seat numbers, only the block index.
    """
    if not is_enabled() or not blocks:
        return None

    lines = [
        f"{index}: 第{block.row}排 {block.start_number}—{block.end_number}号"
        for index, block in enumerate(blocks)
    ]
    preference_bits: list[str] = []
    if preferences.near_front:
        preference_bits.append("偏好前排")
    if preferences.aisle:
        preference_bits.append("偏好靠过道")
    if preferences.avoid_edges:
        preference_bits.append("避开边角")
    preference_text = "、".join(preference_bits) if preference_bits else "无特殊偏好"
    user_prompt = (
        "候选座位块（下标: 描述）：\n"
        + "\n".join(lines)
        + f"\n用户偏好：{preference_text}"
    )
    if note:
        user_prompt += f"\n用户备注：{note}"
    user_prompt += "\n请只返回 JSON。"

    try:
        content = chat_completion(
            [
                {"role": "system", "content": _SEAT_RANK_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
            json_mode=True,
        )
        parsed: object = json.loads(content)
        if not isinstance(parsed, dict):
            return None
        parsed_body = cast(dict[str, object], parsed)
        index = parsed_body.get("index")
        reason = parsed_body.get("reason")
        if not isinstance(index, int) or isinstance(index, bool):
            return None
        if index < 0 or index >= len(blocks):
            return None
        if not isinstance(reason, str) or not reason.strip():
            return None
        return index, reason.strip()[:80]
    except Exception:
        # Any provider/parse failure degrades to the rules-first block instead
        # of surfacing a 500, so the endpoint still returns 200 with source="rules".
        return None
