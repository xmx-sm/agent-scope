"""可复用模型预设 CRUD（供圆桌成员等处引用）。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import ApiError
from app.models import ModelPreset
from app.utils.mask import SENTINEL, mask_secret

_FIELDS = (
    "provider", "base_url", "api_key", "model", "temperature", "max_tokens",
    "context_window", "stream", "think", "thinking_budget", "reasoning_effort",
)


def _dict(row: ModelPreset) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "provider": row.provider,
        "base_url": row.base_url,
        "api_key": mask_secret(row.api_key) if row.api_key else "",
        "model": row.model,
        "temperature": row.temperature,
        "max_tokens": row.max_tokens,
        "context_window": row.context_window,
        "stream": row.stream,
        "think": row.think,
        "thinking_budget": row.thinking_budget,
        "reasoning_effort": row.reasoning_effort,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


async def async_list(params: dict) -> list[dict]:
    session: AsyncSession = params["session"]
    rows = (
        await session.execute(
            select(ModelPreset)
            .where(ModelPreset.user_id == params["user_id"])
            .order_by(ModelPreset.created_at)
        )
    ).scalars().all()
    return [_dict(row) for row in rows]


async def async_get(params: dict) -> dict | None:
    session: AsyncSession = params["session"]
    row = await _get(session, params["user_id"], params.get("preset_id"))
    return _dict(row) if row else None


async def _get(session: AsyncSession, user_id: str, preset_id: str | None) -> ModelPreset | None:
    if not preset_id:
        return None
    row = await session.get(ModelPreset, preset_id)
    if row is None or row.user_id != user_id:
        return None
    return row


async def async_save(params: dict) -> dict:
    session: AsyncSession = params["session"]
    user_id = params["user_id"]
    data: dict = params["data"]
    name = str(data.get("name") or "").strip()
    if not name:
        raise ApiError("预设名称不能为空")
    model = str(data.get("model") or "").strip()
    base_url = str(data.get("base_url") or "").strip()
    if not model:
        raise ApiError("预设模型不能为空")
    if not base_url:
        raise ApiError("预设 API 地址不能为空")

    row = await _get(session, user_id, data.get("id"))
    if data.get("id") and row is None:
        raise ApiError("模型预设不存在", code=404)
    if row is None:
        dup = (
            await session.execute(
                select(ModelPreset).where(
                    ModelPreset.user_id == user_id, ModelPreset.name == name
                )
            )
        ).scalar_one_or_none()
        if dup:
            raise ApiError(f"模型预设「{name}」已存在")
        row = ModelPreset(user_id=user_id, name=name)
        session.add(row)
        await session.flush()
    row.name = name[:100]
    row.description = str(data.get("description") or "")[:500]
    for key in _FIELDS:
        if key not in data:
            continue
        value = data[key]
        if key == "api_key" and value == SENTINEL:
            continue
        setattr(row, key, value)
    row.provider = str(row.provider or "openai-compatible")[:60]
    row.base_url = str(row.base_url or "").strip()[:500]
    row.model = str(row.model or "").strip()[:120]
    row.reasoning_effort = str(row.reasoning_effort or "medium")[:20]
    await session.commit()
    await session.refresh(row)
    return _dict(row)


async def async_delete(params: dict) -> None:
    session: AsyncSession = params["session"]
    row = await _get(session, params["user_id"], params.get("preset_id"))
    if row is None:
        raise ApiError("模型预设不存在", code=404)
    await session.delete(row)
    await session.commit()
