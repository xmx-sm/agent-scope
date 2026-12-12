"""圆桌论坛配置、成员与角色解析。"""

from __future__ import annotations

import json
import os
import shutil

from sqlalchemy import delete as sql_delete
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import ApiError
from app.models import (
    AgentConversation,
    AgentMessage,
    ModelPreset,
    RoundtableConfig,
    RoundtableMember,
    User,
)
from app.services.agent.config.user_config import async_effective, async_system_defaults
from app.services.agent.runtime.scope_bridge import WORKSPACE_ROOT, roundtable_workspace
from app.utils.mask import SENTINEL, mask_secret

MAX_MEMBERS = 20
LLM_FIELDS = (
    "provider", "base_url", "api_key", "model", "temperature", "max_tokens",
    "context_window", "stream", "think", "thinking_budget", "reasoning_effort",
)


def _load(raw: str | None) -> dict:
    try:
        data = json.loads(raw or "{}")
        return data if isinstance(data, dict) else {}
    except (ValueError, TypeError):
        return {}


def _member_dict(row: RoundtableMember) -> dict:
    llm = _load(row.llm_config)
    if llm.get("api_key"):
        llm["api_key"] = mask_secret(llm["api_key"])
    try:
        allowed = json.loads(row.allowed_tools or "[]")
        allowed = allowed if isinstance(allowed, list) else []
    except (ValueError, TypeError):
        allowed = []
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "system_prompt": row.system_prompt,
        "llm_config": llm,
        "model_source": row.model_source or "own",
        "preset_id": row.preset_id,
        "tools_enabled": bool(row.tools_enabled),
        "allowed_tools": allowed,
        "color": row.color,
        "sort_order": row.sort_order,
        "is_active": row.is_active,
    }


async def _cfg_dict(session: AsyncSession, cfg: RoundtableConfig) -> dict:
    rows = (
        await session.execute(
            select(RoundtableMember)
            .where(RoundtableMember.roundtable_id == cfg.id)
            .order_by(RoundtableMember.sort_order, RoundtableMember.created_at)
        )
    ).scalars().all()
    return {
        "id": cfg.id,
        "name": cfg.name,
        "description": cfg.description,
        "enabled": cfg.enabled,
        "max_rounds": cfg.max_rounds,
        "relay": cfg.relay or "mention",
        "auto_start": bool(cfg.auto_start),
        "moderator_member_id": cfg.moderator_member_id,
        "workspace_enabled": bool(cfg.workspace_enabled),
        "workspace_path": cfg.workspace_path or "",
        "members": [_member_dict(row) for row in rows],
        "created_at": cfg.created_at.isoformat() if cfg.created_at else None,
        "updated_at": cfg.updated_at.isoformat() if cfg.updated_at else None,
    }


async def _get_cfg(
    session: AsyncSession, user_id: str, roundtable_id: str | None = None
) -> RoundtableConfig | None:
    stmt = select(RoundtableConfig).where(RoundtableConfig.user_id == user_id)
    if roundtable_id:
        stmt = stmt.where(RoundtableConfig.id == roundtable_id)
    return (
        await session.execute(stmt.order_by(RoundtableConfig.created_at).limit(1))
    ).scalar_one_or_none()


async def _members(session: AsyncSession, roundtable_id: str) -> list[RoundtableMember]:
    return list(
        (
            await session.execute(
                select(RoundtableMember)
                .where(RoundtableMember.roundtable_id == roundtable_id)
                .order_by(RoundtableMember.sort_order, RoundtableMember.created_at)
            )
        ).scalars().all()
    )


async def async_list(params: dict) -> list[dict]:
    session: AsyncSession = params["session"]
    rows = (
        await session.execute(
            select(RoundtableConfig)
            .where(RoundtableConfig.user_id == params["user_id"])
            .order_by(RoundtableConfig.created_at)
        )
    ).scalars().all()
    return [await _cfg_dict(session, row) for row in rows]


async def async_get(params: dict) -> dict | None:
    session: AsyncSession = params["session"]
    cfg = await _get_cfg(session, params["user_id"], params.get("roundtable_id"))
    return await _cfg_dict(session, cfg) if cfg else None


async def async_save(params: dict) -> dict:
    session: AsyncSession = params["session"]
    user_id = params["user_id"]
    data: dict = params["data"]
    name = str(data.get("name") or "").strip() or "圆桌论坛"
    members = data.get("members") or []
    if len(members) > MAX_MEMBERS:
        raise ApiError(f"成员最多 {MAX_MEMBERS} 个")
    if not members:
        raise ApiError("至少需要配置一个成员")
    used_names: set[str] = set()
    for item in members:
        member_name = str(item.get("name") or "").strip()
        if not member_name:
            raise ApiError("成员名称不能为空")
        if not str(item.get("system_prompt") or "").strip():
            raise ApiError(f"成员「{member_name}」提示词不能为空")
        if member_name in used_names:
            raise ApiError(f"成员名称「{member_name}」重复")
        used_names.add(member_name)

    cfg = await _get_cfg(session, user_id, data.get("id"))
    if data.get("id") and cfg is None:
        raise ApiError("圆桌论坛不存在", code=404)
    if cfg is None:
        dup = (
            await session.execute(
                select(RoundtableConfig).where(
                    RoundtableConfig.user_id == user_id, RoundtableConfig.name == name
                )
            )
        ).scalar_one_or_none()
        if dup:
            raise ApiError(f"圆桌论坛「{name}」已存在")
        cfg = RoundtableConfig(user_id=user_id, name=name)
        session.add(cfg)
        await session.flush()
    old_ws = cfg.workspace_path or "" if cfg.id else ""
    cfg.name = name
    cfg.description = str(data.get("description") or "")[:500]
    raw_rounds = int(data.get("max_rounds") if data.get("max_rounds") is not None else 8)
    cfg.max_rounds = 0 if raw_rounds <= 0 else max(1, min(raw_rounds, 200))
    if data.get("relay") in ("mention", "order"):
        cfg.relay = data["relay"]
    if "auto_start" in data:
        cfg.auto_start = bool(data["auto_start"])
    if "enabled" in data:
        cfg.enabled = bool(data["enabled"])

    # 圆桌单独工作区：路径 = tenant_{tid}/user_{id}/{圆桌名}；改名时尽力搬迁，启用时创建
    cfg.workspace_enabled = bool(data.get("workspace_enabled", cfg.workspace_enabled))
    from app.models import User as _User
    _owner = await session.get(_User, user_id)
    _tid = _owner.tenant_id if _owner else None
    new_ws = roundtable_workspace({"user_id": user_id, "tenant_id": _tid, "name": name})
    if old_ws and old_ws != new_ws and os.path.isdir(old_ws) and not os.path.exists(new_ws):
        try:
            os.makedirs(os.path.dirname(new_ws), exist_ok=True)
            os.replace(old_ws, new_ws)
        except OSError:
            pass  # 搬迁失败（占用/跨卷）则保留原路径，避免丢失数据
            new_ws = old_ws
    cfg.workspace_path = new_ws
    if cfg.workspace_enabled:
        os.makedirs(new_ws, exist_ok=True)

    old = {row.id: row for row in await _members(session, cfg.id)}
    keep: set[str] = set()
    for index, item in enumerate(members):
        member_name = str(item.get("name") or "").strip()
        row = old.get(item.get("id")) if item.get("id") else None
        if item.get("id") and row is None:
            raise ApiError(f"成员「{member_name}」不属于该圆桌论坛", code=404)
        if row is None:
            row = RoundtableMember(
                user_id=user_id, roundtable_id=cfg.id, name=member_name
            )
            session.add(row)
            old[row.id] = row
        row.name = member_name
        row.description = str(item.get("description") or "")[:500]
        row.system_prompt = str(item.get("system_prompt") or "")
        row.color = str(item.get("color") or "")[:20]
        source = item.get("model_source")
        if source in ("system", "own", "custom", "preset"):
            row.model_source = source
        preset_id = item.get("preset_id")
        row.preset_id = str(preset_id) if preset_id else None
        incoming = item.get("llm_config") or {}
        merged = dict(_load(row.llm_config))
        for key in LLM_FIELDS:
            if key not in incoming:
                continue
            value = incoming[key]
            if key == "api_key" and value == SENTINEL:
                continue
            merged[key] = value
        row.llm_config = json.dumps(merged, ensure_ascii=False)
        row.tools_enabled = bool(item.get("tools_enabled", row.tools_enabled or False))
        allowed = item.get("allowed_tools")
        if isinstance(allowed, list):
            row.allowed_tools = json.dumps(
                [str(x) for x in allowed if isinstance(x, (str, int, float))][:64],
                ensure_ascii=False,
            )
        row.sort_order = int(item.get("sort_order") if item.get("sort_order") is not None else index)
        row.is_active = bool(item.get("is_active", True)) if "is_active" in item else True
        keep.add(row.id)

    gone = [member_id for member_id in old if member_id not in keep]
    if gone:
        await session.execute(
            sql_delete(RoundtableMember).where(RoundtableMember.id.in_(gone))
        )
    moderator = data.get("moderator_member_id")
    if moderator and moderator in keep:
        cfg.moderator_member_id = moderator
    elif moderator in (None, "", "null"):
        cfg.moderator_member_id = None
    elif cfg.moderator_member_id and cfg.moderator_member_id not in keep:
        cfg.moderator_member_id = None
    await session.commit()
    await session.refresh(cfg)
    return await _cfg_dict(session, cfg)


def _safe_remove_workspace(user_id: str, path: str, tenant_id: str | None = None) -> None:
    """仅删除位于当前用户（公司内）目录下的圆桌工作区，防越权删除。"""
    if not path:
        return
    from app.services.agent.runtime.scope_bridge import user_root as _bridge_user_root
    user_root = os.path.realpath(str(_bridge_user_root(tenant_id, user_id)))
    target = os.path.realpath(path)
    if target == user_root or not target.startswith(user_root + os.sep):
        return
    if os.path.isdir(target):
        shutil.rmtree(target, ignore_errors=True)


async def async_delete(params: dict) -> None:
    session: AsyncSession = params["session"]
    user_id = params["user_id"]
    cfg = await _get_cfg(session, user_id, params.get("roundtable_id"))
    if cfg is None:
        raise ApiError("圆桌论坛不存在", code=404)
    workspace_path = cfg.workspace_path or ""
    await session.execute(
        sql_delete(RoundtableMember).where(RoundtableMember.roundtable_id == cfg.id)
    )
    await session.delete(cfg)
    await session.commit()
    if params.get("remove_workspace", True):
        from app.models import User as _User
        _owner = await session.get(_User, user_id)
        _safe_remove_workspace(user_id, workspace_path, _owner.tenant_id if _owner else None)


async def async_enabled(params: dict) -> dict | None:
    session: AsyncSession = params["session"]
    cfg = await _get_cfg(session, params["user_id"], params.get("roundtable_id"))
    if cfg is None or not cfg.enabled:
        return None
    members = await _members(session, cfg.id)
    if not any(row.is_active for row in members):
        return None
    return await _cfg_dict(session, cfg)


def _preset_config(preset: ModelPreset) -> dict:
    return {
        "provider": preset.provider or "openai-compatible",
        "base_url": preset.base_url or "",
        "api_key": preset.api_key or "",
        "model": preset.model or "",
        "temperature": preset.temperature,
        "max_tokens": preset.max_tokens,
        "context_window": preset.context_window,
        "stream": preset.stream,
        "think": preset.think,
        "thinking_budget": preset.thinking_budget,
        "reasoning_effort": preset.reasoning_effort or "medium",
        "source": "preset",
    }


def _allowed_list(row: RoundtableMember) -> list[str]:
    try:
        data = json.loads(row.allowed_tools or "[]")
        return [str(x) for x in data if x] if isinstance(data, list) else []
    except (ValueError, TypeError):
        return []


async def async_resolve_member(params: dict) -> dict | None:
    """返回成员 + 按 model_source 解析出的完整模型配置，以及成员工具与圆桌工作区/接力信息。"""
    session: AsyncSession = params["session"]
    user: User = params["user"]
    cfg = await _get_cfg(session, user.id, params.get("roundtable_id"))
    if cfg is None:
        return None
    members = await _members(session, cfg.id)
    member = None
    if params.get("member_id"):
        member = next((row for row in members if row.id == params["member_id"]), None)
    if member is None and params.get("member_name"):
        member = next(
            (row for row in members if row.name == params["member_name"] and row.is_active),
            None,
        )
    if member is None:
        member = next((row for row in members if row.is_active), None)
    if member is None:
        return None

    source = member.model_source or "own"
    if source == "system":
        base = await async_system_defaults({"session": session})
    elif source == "preset":
        preset = await session.get(ModelPreset, member.preset_id or "") if member.preset_id else None
        if preset is not None and preset.user_id == user.id:
            base = _preset_config(preset)
        else:
            base = await async_effective({"session": session, "user": user})
    else:  # own / custom
        base = await async_effective({"session": session, "user": user})
        if source == "custom":
            overrides = {key: value for key, value in _load(member.llm_config).items()
                         if key in LLM_FIELDS and value not in (None, "")}
            base.update(overrides)
    if member.system_prompt:
        base["system_prompt"] = member.system_prompt

    roster = [
        {
            "id": row.id, "name": row.name, "description": row.description,
            "color": row.color,
        }
        for row in members if row.is_active
    ]
    return {
        "config": base,
        "member": _member_dict(member),
        "roundtable": {
            "id": cfg.id,
            "name": cfg.name,
            "max_rounds": cfg.max_rounds,
            "relay": cfg.relay or "mention",
            "moderator_member_id": cfg.moderator_member_id,
            "workspace": cfg.workspace_path if cfg.workspace_enabled else "",
            "member_id": member.id,
            "member_name": member.name,
            "tools_enabled": bool(member.tools_enabled),
            "allowed_tools": _allowed_list(member),
        },
        "roster": roster,
    }


async def async_speaker_history(params: dict) -> list[dict]:
    """读取某会话圆桌发言记录（按时间）。"""
    session: AsyncSession = params["session"]
    rows = (
        await session.execute(
            select(AgentMessage)
            .where(AgentMessage.conversation_id == params["conversation_id"])
            .order_by(AgentMessage.created_at.asc())
        )
    ).scalars().all()
    return [
        {
            "role": row.role,
            "speaker": row.speaker,
            "speaker_member_id": row.speaker_member_id,
            "content": row.content,
        }
        for row in rows
    ]


async def async_sessions(params: dict) -> list[dict]:
    """列出某圆桌的历史会话及其接力状态（phase/轮数/发言数）。"""
    session: AsyncSession = params["session"]
    user_id = params["user_id"]
    convs = list(
        (
            await session.execute(
                select(AgentConversation)
                .where(
                    AgentConversation.user_id == user_id,
                    AgentConversation.roundtable_id == params["roundtable_id"],
                )
                .order_by(AgentConversation.updated_at.desc())
                .limit(100)
            )
        ).scalars().all()
    )
    if not convs:
        return []
    ids = [row.id for row in convs]
    rows = (
        await session.execute(
            select(
                AgentMessage.conversation_id,
                func.count(AgentMessage.id),
                func.count(func.distinct(AgentMessage.speaker)).filter(AgentMessage.speaker.isnot(None)),
            )
            .where(AgentMessage.conversation_id.in_(ids))
            .group_by(AgentMessage.conversation_id)
        )
    ).all()
    stats = {cid: (int(total or 0), int(speakers or 0)) for cid, total, speakers in rows}
    out = []
    for row in convs:
        st = _load(row.roundtable_state)
        total, speakers = stats.get(row.id, (0, 0))
        out.append({
            "id": row.id,
            "title": row.title,
            "phase": st.get("phase") or "idle",
            "rounds_used": int(st.get("rounds_used") or 0),
            "messages": total,
            "speaker_turns": speakers,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        })
    return out
