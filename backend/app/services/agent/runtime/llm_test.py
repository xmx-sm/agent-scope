"""模型连通性测试：用与真实对话相同的引擎发一句话，确认模型能否正常应答。"""

from __future__ import annotations

import asyncio
import time

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import ApiError
from app.models import ModelPreset, User
from app.services.agent.config.user_config import async_effective, async_system_defaults
from app.utils.mask import SENTINEL

_CONFIG_KEYS = (
    "provider", "base_url", "api_key", "model", "temperature", "max_tokens",
    "context_window", "stream", "think", "thinking_budget", "reasoning_effort",
)


def _preset_cfg(preset: ModelPreset) -> dict:
    return {
        "provider": preset.provider or "openai-compatible",
        "base_url": preset.base_url or "",
        "api_key": preset.api_key or "",
        "model": preset.model or "",
        "temperature": preset.temperature,
        "max_tokens": preset.max_tokens,
        "context_window": preset.context_window,
        "stream": True,
        "think": preset.think,
        "thinking_budget": preset.thinking_budget,
        "reasoning_effort": preset.reasoning_effort or "medium",
    }


async def _resolve_config(session: AsyncSession, user: User, data: dict) -> dict:
    source = str(data.get("model_source") or "own")
    if source == "system":
        cfg = await async_system_defaults({"session": session})
        cfg.pop("system_prompt", None)
        return cfg
    if source == "preset":
        preset = await session.get(ModelPreset, data.get("preset_id") or "")
        if preset is None or preset.user_id != user.id:
            raise ApiError("模型预设不存在")
        return _preset_cfg(preset)
    cfg = await async_effective({"session": session, "user": user})
    if source == "custom":
        for key in _CONFIG_KEYS:
            if key not in data:
                continue
            value = data[key]
            if value in (None, ""):
                continue
            if key == "api_key" and value == SENTINEL:
                continue
            cfg[key] = value
        if not str(cfg.get("api_key") or ""):
            cfg["api_key"] = str((await async_effective({"session": session, "user": user})).get("api_key") or "")
    return cfg


async def _one_turn(llm: dict, system_prompt: str, prompt: str, timeout: int) -> str:
    from agentscope.event import TextBlockDeltaEvent
    from agentscope.message import UserMsg
    from agentscope.tool import Toolkit

    from scope.agent.builder import async_get_agent
    from scope.agent.runtime import AgentRuntime

    result = await async_get_agent({
        "llm": llm,
        "agent": {
            "name": "tester",
            "system_prompt": system_prompt or "你是连通性测试助手，收到后请用一句话简洁回应。",
            "toolkit": Toolkit(tools=[], tool_groups=[]),
        },
    })
    if result.get("code") != 200:
        raise ApiError(result.get("message") or "模型初始化失败")
    runtime = AgentRuntime(result["data"]["agent"], default_approval="allow")

    parts: list[str] = []

    async def collect() -> str:
        async for evt in runtime.reply_stream(UserMsg("user", prompt)):
            if isinstance(evt, TextBlockDeltaEvent) and evt.delta:
                parts.append(evt.delta)
        return "".join(parts)

    return await asyncio.wait_for(collect(), timeout=timeout)


async def async_test_chat(params: dict) -> dict:
    """发送一次最小对话，返回模型应答或明确错误。

    参数：session / user / data（model_source、可选内联模型字段、preset_id、prompt、timeout）
    """
    session: AsyncSession = params["session"]
    user: User = params["user"]
    data: dict = params.get("data") or {}

    from app.services.agent.conversation.chat import _llm_from_config

    cfg = await _resolve_config(session, user, data)
    try:
        llm = _llm_from_config({**cfg, "stream": True})
    except ValueError as exc:
        raise ApiError(str(exc))

    prompt = str(data.get("prompt") or "").strip() or "连通性测试：请只用一句话回复 OK。"
    timeout = max(5, min(int(data.get("timeout") or 60), 180))

    started = time.monotonic()
    try:
        reply = await _one_turn(llm, str(cfg.get("system_prompt") or ""), prompt, timeout)
    except asyncio.TimeoutError:
        raise ApiError(f"测试超时（>{timeout}s），请检查模型地址与网络")
    except ApiError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise ApiError(f"对话失败：{type(exc).__name__}: {exc}")
    elapsed = int((time.monotonic() - started) * 1000)
    reply = reply.strip()
    if not reply:
        raise ApiError("模型返回空内容，可能不支持该调用方式或被拒答")
    return {
        "ok": True,
        "model": cfg.get("model"),
        "elapsed_ms": elapsed,
        "reply": reply[:500],
    }
