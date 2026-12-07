"""圆桌论坛配置、成员与角色解析。"""

from __future__ import annotations

import json

from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import ApiError
from app.models import AgentMessage, RoundtableConfig, RoundtableMember, User
from app.services.agent.config.user_config import async_effective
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
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "system_prompt": row.system_prompt,
        "llm_config": llm,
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
        "moderator_member_id": cfg.moderator_member_id,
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
    cfg.name = name
    cfg.description = str(data.get("description") or "")[:500]
    cfg.max_rounds = max(1, min(int(data.get("max_rounds") or 8), 50))
    if "enabled" in data:
        cfg.enabled = bool(data["enabled"])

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


async def async_delete(params: dict) -> None:
    session: AsyncSession = params["session"]
    cfg = await _get_cfg(session, params["user_id"], params.get("roundtable_id"))
    if cfg is None:
        raise ApiError("圆桌论坛不存在", code=404)
    await session.execute(
        sql_delete(RoundtableMember).where(RoundtableMember.roundtable_id == cfg.id)
    )
    await session.delete(cfg)
    await session.commit()


async def async_enabled(params: dict) -> dict | None:
    session: AsyncSession = params["session"]
    cfg = await _get_cfg(session, params["user_id"], params.get("roundtable_id"))
    if cfg is None or not cfg.enabled:
        return None
    members = await _members(session, cfg.id)
    if not any(row.is_active for row in members):
        return None
    return await _cfg_dict(session, cfg)


async def async_resolve_member(params: dict) -> dict | None:
    """返回成员 + 覆盖到用户配置上的 llm/prompt，以及可 @ 的名单。"""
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
    base = await async_effective({"session": session, "user": user})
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
            "moderator_member_id": cfg.moderator_member_id,
            "member_id": member.id,
            "member_name": member.name,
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
