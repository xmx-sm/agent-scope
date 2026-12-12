"""公司/部门级机器人：管理权威、身份绑定、成员校验与发送者解析。

权限隔离核心：公司/部门 bot 收到消息后映射到发送者本人，以其权限执行，
且发送者必须是该 bot 所属公司/部门的成员。
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import ApiError
from app.models import BotIdentityMap, Department, Tenant, User, UserBot
from app.services.integrations.bots.service import _public
from app.utils.secret_box import encrypt_secret
import secrets


def _can_manage(user: User, bot: UserBot | None, scope_type: str, scope_id: str | None) -> bool:
    """仅公司管理员（本公司）或平台超管可管理公司/部门 bot。"""
    if user.is_platform_admin:
        return True
    if not user.tenant_id:
        return False
    # 公司管理员：在本公司内拥有 tenant.org 权限（路由层已校验），这里校验归属
    if scope_type == "tenant":
        return scope_id == user.tenant_id
    if scope_type == "department":
        return bot is not None and bot.tenant_id == user.tenant_id
    return False


async def async_create_scoped(params: dict) -> dict:
    """创建公司/部门 bot。参数：session / user / data。

    平台超管必须显式指定 tenant_id（为哪家公司创建）；公司管理员固定为本公司。
    """
    session: AsyncSession = params["session"]
    user: User = params["user"]
    data: dict = params["data"]
    scope_type = str(data.get("scope_type") or "tenant")
    if scope_type not in ("tenant", "department"):
        raise ApiError("scope_type 只支持 tenant/department")

    if user.is_platform_admin:
        tenant_id = str(data.get("tenant_id") or "").strip()
        if not tenant_id:
            raise ApiError("请选择机器人所属公司")
        tenant = await session.get(Tenant, tenant_id)
        if tenant is None:
            raise ApiError("公司不存在", code=404)
        if not tenant.is_active:
            raise ApiError("该公司已停用", code=400)
    else:
        if not user.tenant_id:
            raise ApiError("当前账号未归属公司", code=403)
        tenant_id = user.tenant_id

    if scope_type == "tenant":
        scope_id = tenant_id
    else:
        scope_id = data.get("scope_id")
        dept = await session.get(Department, scope_id)
        if dept is None:
            raise ApiError("部门不存在", code=404)
        if dept.tenant_id != tenant_id:
            raise ApiError("部门不属于所选公司", code=403)

    name = str(data.get("name") or "").strip()
    if not name:
        raise ApiError("机器人名称不能为空")
    mode = str(data.get("mode") or "callback")
    if mode not in ("callback", "stream"):
        raise ApiError("mode 只支持 callback/stream")
    secret = secrets.token_urlsafe(32)
    row = UserBot(
        user_id=user.id,
        tenant_id=tenant_id,
        name=name[:100],
        platform=str(data.get("platform") or "webhook"),
        scope_type=scope_type,
        scope_id=scope_id,
        mode=mode,
        credential_ciphertext=encrypt_secret(secret),
        config_json="{}",
        enabled=True,
        tools_enabled=bool(data.get("tools_enabled", False)),
        timeout_seconds=int(data.get("timeout_seconds") or 120),
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return _public(row, secret)


async def async_list_scoped(params: dict) -> list[dict]:
    """列出当前用户可管理的公司/部门 bot。参数：session / user。"""
    session: AsyncSession = params["session"]
    user: User = params["user"]
    stmt = select(UserBot).where(UserBot.scope_type.in_(("tenant", "department")))
    if not user.is_platform_admin:
        stmt = stmt.where(UserBot.tenant_id == user.tenant_id)
    rows = (await session.execute(stmt.order_by(UserBot.created_at.desc()))).scalars().all()
    tenant_ids = {r.tenant_id for r in rows if r.tenant_id}
    tenant_names: dict[str, str] = {}
    if tenant_ids:
        tenant_names = dict(
            (await session.execute(select(Tenant.id, Tenant.name).where(Tenant.id.in_(tenant_ids)))).all()
        )
    return [
        {
            **_public(r),
            "scope_type": r.scope_type,
            "scope_id": r.scope_id,
            "mode": r.mode,
            "tenant_id": r.tenant_id,
            "tenant_name": tenant_names.get(r.tenant_id or "", ""),
        }
        for r in rows
    ]


async def _get_scoped(session: AsyncSession, user: User, bot_id: str) -> UserBot:
    bot = await session.get(UserBot, bot_id)
    if bot is None or bot.scope_type not in ("tenant", "department"):
        raise ApiError("机器人不存在", code=404)
    if not _can_manage(user, bot, bot.scope_type, bot.scope_id):
        raise ApiError("无权管理该机器人", code=403)
    return bot


async def async_update_scoped(params: dict) -> dict:
    session: AsyncSession = params["session"]
    bot = await _get_scoped(session, params["user"], params["bot_id"])
    data: dict = params["data"]
    if "name" in data and data["name"]:
        bot.name = str(data["name"]).strip()[:100]
    if "enabled" in data:
        bot.enabled = bool(data["enabled"])
    if "tools_enabled" in data:
        bot.tools_enabled = bool(data["tools_enabled"])
    if "mode" in data and data["mode"] in ("callback", "stream"):
        bot.mode = data["mode"]
    await session.commit()
    await session.refresh(bot)
    return {**_public(bot), "scope_type": bot.scope_type, "scope_id": bot.scope_id, "mode": bot.mode}


async def async_delete_scoped(params: dict) -> None:
    session: AsyncSession = params["session"]
    bot = await _get_scoped(session, params["user"], params["bot_id"])
    await session.delete(bot)
    await session.commit()


async def async_bind_identity(params: dict) -> dict:
    """绑定 IM 发送者到平台用户（须为 bot 所属公司成员）。参数：session / user / bot_id / im_sender_id / user_id。"""
    session: AsyncSession = params["session"]
    bot = await _get_scoped(session, params["user"], params["bot_id"])
    target = await session.get(User, params["user_id"])
    if target is None or not target.is_active:
        raise ApiError("目标用户不存在", code=404)
    if not await _is_member(session, bot, target):
        raise ApiError("目标用户不是该机器人所属公司/部门的成员", code=403)
    im_sender_id = str(params["im_sender_id"]).strip()
    if not im_sender_id:
        raise ApiError("IM 发送者标识不能为空")
    row = (
        await session.execute(
            select(BotIdentityMap).where(
                BotIdentityMap.bot_id == bot.id, BotIdentityMap.im_sender_id == im_sender_id
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = BotIdentityMap(bot_id=bot.id, im_sender_id=im_sender_id, user_id=target.id, tenant_id=bot.tenant_id)
        session.add(row)
    else:
        row.user_id = target.id
    await session.commit()
    return {"bot_id": bot.id, "im_sender_id": im_sender_id, "user_id": target.id}


async def async_list_identities(params: dict) -> list[dict]:
    session: AsyncSession = params["session"]
    bot = await _get_scoped(session, params["user"], params["bot_id"])
    rows = (
        await session.execute(
            select(BotIdentityMap, User).join(User, User.id == BotIdentityMap.user_id).where(BotIdentityMap.bot_id == bot.id)
        )
    ).all()
    return [
        {"id": m.id, "im_sender_id": m.im_sender_id, "user_id": u.id, "username": u.username, "nickname": u.nickname}
        for m, u in rows
    ]


async def async_unbind_identity(params: dict) -> None:
    session: AsyncSession = params["session"]
    bot = await _get_scoped(session, params["user"], params["bot_id"])
    row = await session.get(BotIdentityMap, params["identity_id"])
    if row is None or row.bot_id != bot.id:
        raise ApiError("绑定不存在", code=404)
    await session.delete(row)
    await session.commit()


async def _is_member(session: AsyncSession, bot: UserBot, user: User) -> bool:
    if bot.scope_type == "tenant":
        return user.tenant_id == bot.scope_id
    if bot.scope_type == "department":
        return user.tenant_id == bot.tenant_id and user.department_id == bot.scope_id
    return user.id == bot.user_id


async def async_resolve_sender(params: dict) -> User:
    """把 IM 发送者解析为平台用户并校验成员资格（权限隔离核心）。

    参数：session / bot / im_sender_id。未绑定或非成员抛 403。
    """
    session: AsyncSession = params["session"]
    bot: UserBot = params["bot"]
    if bot.scope_type == "user":
        owner = await session.get(User, bot.user_id)
        if owner is None or not owner.is_active:
            raise ApiError("机器人所属账号不可用", code=403)
        return owner
    mapping = (
        await session.execute(
            select(BotIdentityMap).where(
                BotIdentityMap.bot_id == bot.id,
                BotIdentityMap.im_sender_id == str(params["im_sender_id"]),
            )
        )
    ).scalar_one_or_none()
    if mapping is None:
        raise ApiError("该 IM 账号未绑定平台用户，请联系管理员绑定", code=403)
    user = await session.get(User, mapping.user_id)
    if user is None or not user.is_active:
        raise ApiError("绑定的平台用户不可用", code=403)
    if not await _is_member(session, bot, user):
        raise ApiError("绑定的用户已不是该机器人所属公司/部门成员", code=403)
    return user