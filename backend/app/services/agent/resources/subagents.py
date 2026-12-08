"""用户子智能体管理。"""

import json
import shutil
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import ApiError
from app.core.tools import all_items
from app.models import User, UserSubagent
from app.services.access.tools.evaluate import async_tool_view
from app.services.agent.config.user_config import async_effective
from app.services.agent.runtime.scope_bridge import ROOT
from app.utils.mask import SENTINEL, mask_secret

_SYSTEM_TOOLS = frozenset({
    "subagent_create", "subagent_delete",
    "credential_view", "credential_model", "credential_email", "credential_reset",
    "automation_list", "automation_create", "automation_toggle",
    "automation_run", "automation_delete",
    "a2a_peer_list", "a2a_peer_save", "a2a_peer_delete",
})
_ALLOWED = {item["tool"] for item in all_items()} - _SYSTEM_TOOLS
LLM_FIELDS = (
    "provider", "base_url", "api_key", "model", "temperature", "max_tokens",
    "context_window", "stream", "think", "thinking_budget", "reasoning_effort",
)
# 单个用户最多可创建的子智能体数量（含 AI 自动创建），防止无限膨胀。
MAX_SUBAGENTS = 50


def catalog_tool_names() -> set[str]:
    """返回工具目录中所有可配置给子智能体的工具名。"""
    return set(_ALLOWED)


def shrink_tool_names(requested, allowed) -> list[str]:
    """按允许集合收缩工具名；只保留交集，顺序去重。"""
    allow = set(allowed or ())
    result: list[str] = []
    seen: set[str] = set()
    for item in requested or []:
        name = str(item or "").strip()
        if not name or name in seen or name not in allow:
            continue
        seen.add(name)
        result.append(name)
    return result


def _load(raw) -> dict:
    """解析 JSON 对象；非法内容返回空对象。"""
    try:
        data = json.loads(raw or "{}")
        return data if isinstance(data, dict) else {}
    except (ValueError, TypeError):
        return {}


def _clean_llm(raw) -> dict:
    """只保留模型相关字段，去掉空值。"""
    if not isinstance(raw, dict):
        return {}
    return {
        key: value for key, value in raw.items()
        if key in LLM_FIELDS and value not in (None, "")
    }


def _public(row: UserSubagent) -> dict:
    """内部辅助函数：_public。
    参数：row。
    """
    llm = _load(row.llm_config)
    if llm.get("api_key"):
        llm["api_key"] = mask_secret(llm["api_key"])
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "system_prompt": row.system_prompt,
        "llm_config": llm,
        "tools": json.loads(row.tools or "[]"),
        "mode": row.mode,
        "is_active": row.is_active,
        "memory_enabled": (
            row.memory_enabled if row.memory_enabled is not None else True
        ),
        "source": row.source or "user",
    }


async def async_list(params: dict) -> list[dict]:
    """列出用户子智能体。

        参数：session / user。
        """
    session: AsyncSession = params["session"]
    user: User = params["user"]
    rows = (
        await session.execute(
            select(UserSubagent).where(UserSubagent.user_id == user.id).order_by(UserSubagent.name)
        )
    ).scalars().all()
    return [_public(row) for row in rows]


async def async_save(params: dict) -> dict:
    """新建或更新子智能体。

        参数：session / user / data。
        """
    session: AsyncSession = params["session"]
    user: User = params["user"]
    data: dict = params["data"]
    name = str(data.get("name") or "").strip()
    if not name:
        raise ApiError("子智能体名称不能为空")
    if not str(data.get("system_prompt") or "").strip():
        raise ApiError("子智能体必须填写系统提示词")
    tools = [str(item) for item in (data.get("tools") or []) if str(item) in _ALLOWED]
    row = None
    if data.get("id"):
        row = await session.get(UserSubagent, data["id"])
        if row is None or row.user_id != user.id:
            raise ApiError("子智能体不存在", code=404)
    else:
        row = (
            await session.execute(
                select(UserSubagent).where(
                    UserSubagent.user_id == user.id, UserSubagent.name == name
                )
            )
        ).scalar_one_or_none()
    if row is None:
        total = (
            await session.execute(
                select(UserSubagent.id).where(UserSubagent.user_id == user.id)
            )
        ).scalars().all()
        if len(total) >= MAX_SUBAGENTS:
            raise ApiError(f"子智能体数量已达上限（{MAX_SUBAGENTS}），请先删除不用的")
        row = UserSubagent(user_id=user.id, name=name)
        row.source = "ai" if str(data.get("source") or "") == "ai" else "user"
        session.add(row)
    row.name = name
    row.description = str(data.get("description") or "")[:500]
    row.system_prompt = str(data.get("system_prompt") or "")
    if "llm_config" in data:
        incoming = data.get("llm_config") or {}
        if not incoming:
            # 前端提交空对象表示清空模型覆盖，回落到个人 Agent 配置
            row.llm_config = "{}"
        else:
            previous = _load(row.llm_config)
            merged = dict(previous)
            for key in LLM_FIELDS:
                if key not in incoming:
                    continue
                value = incoming[key]
                if key == "api_key" and (value == SENTINEL or value == ""):
                    continue
                merged[key] = value
            row.llm_config = json.dumps(merged, ensure_ascii=False)
    row.tools = json.dumps(tools, ensure_ascii=False)
    row.mode = str(data.get("mode") or "auto")
    row.is_active = bool(data.get("is_active", True))
    if "memory_enabled" in data:
        row.memory_enabled = bool(data.get("memory_enabled"))
    await session.commit()
    await session.refresh(row)
    return _public(row)


async def async_delete(params: dict) -> None:
    """删除子智能体。

        参数：session / user / subagent_id。
        """
    session: AsyncSession = params["session"]
    user: User = params["user"]
    row = await session.get(UserSubagent, params["subagent_id"])
    if row is None or row.user_id != user.id:
        raise ApiError("子智能体不存在", code=404)
    memory_dir = (
        Path(ROOT)
        / "backend"
        / "uploads"
        / "agents"
        / f"user_{user.id}"
        / "subagents"
        / row.id
    )
    await session.delete(row)
    await session.commit()
    # 删除子智能体时一并释放其长期记忆目录，避免残留占用。
    if memory_dir.is_dir():
        shutil.rmtree(memory_dir, ignore_errors=True)


def _spec_from_row(
    row: UserSubagent,
    enabled: set[str],
    base_llm: dict,
    memory_enabled: bool = False,
) -> dict:
    """把数据库行转换为 scope 委派 spec；工具按当前有效权限收缩。"""
    tools = shrink_tool_names(json.loads(row.tools or "[]"), enabled)
    overrides = _clean_llm(_load(row.llm_config))
    row_memory = row.memory_enabled if row.memory_enabled is not None else True
    memory_on = bool(memory_enabled and row_memory)
    spec = {
        "name": row.name,
        "description": row.description,
        "system_prompt": row.system_prompt,
        "tools": tools,
        "mode": row.mode,
        "source": row.source or "user",
        "memory_enabled": memory_on,
    }
    # 子智能体长期记忆：每个子智能体独立目录，跨委派与跨会话保留。
    if memory_on:
        memory_path = (
            Path(ROOT)
            / "backend"
            / "uploads"
            / "agents"
            / f"user_{row.user_id}"
            / "subagents"
            / row.id
            / "memory"
        )
        spec["memory"] = {
            "enabled": True,
            "type": "file",
            "path": str(memory_path),
            "create_dir": True,
            "tools": {"enabled": True},
        }
    # 子智能体配置了模型覆盖时，与个人 Agent 配置合并；未配置则交给 default_llm。
    if overrides:
        spec["llm"] = {**base_llm, **overrides}
    return spec


async def async_specs(params: dict) -> list[dict]:
    """返回可用于 scope 委派的 spec 列表，工具按用户有效权限过滤。"""
    session: AsyncSession = params["session"]
    user: User = params["user"]
    rows = (
        await session.execute(
            select(UserSubagent).where(
                UserSubagent.user_id == user.id, UserSubagent.is_active.is_(True)
            )
        )
    ).scalars().all()
    if not rows:
        return []
    view = await async_tool_view({"session": session, "user": user})
    enabled = {
        tool["name"]
        for group in view["groups"]
        for tool in group["tools"]
        if tool["enabled"]
    }
    base = await async_effective({"session": session, "user": user})
    base_llm = {
        key: base.get(key) for key in LLM_FIELDS
        if base.get(key) not in (None, "")
    }
    return [
        _spec_from_row(
            row, enabled, base_llm, bool(base.get("memory_enabled"))
        )
        for row in rows
    ]
