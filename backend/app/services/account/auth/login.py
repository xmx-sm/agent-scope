"""登录业务：身份认证 + 租户选择（identity-first，支持一号多企业）。"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import ApiError
from app.core.security import (
    create_selection_token,
    decode_selection_token,
    verify_password,
)
from app.models import Identity, Tenant, User
from app.services.account.auth.rate_limit import async_rate_limit
from app.services.account.auth.token import async_issue_tokens
from app.services.config.service import async_get_config
from app.services.account.user.common import async_find_identity
from app.utils.rate_limiter import rate_limiter


async def _memberships(session: AsyncSession, identity_id: str) -> list[User]:
    rows = (
        await session.execute(
            select(User).where(User.identity_id == identity_id, User.is_active.is_(True))
        )
    ).scalars().all()
    return list(rows)


async def _tenant_label(session: AsyncSession, user: User) -> dict:
    name = "平台运营"
    if user.tenant_id:
        tenant = await session.get(Tenant, user.tenant_id)
        name = tenant.name if tenant else user.tenant_id
    return {
        "user_id": user.id,
        "tenant_id": user.tenant_id,
        "tenant_name": name,
        "role": user.role,
        "nickname": user.nickname,
        "is_platform_admin": user.is_platform_admin,
    }


async def async_login(params: dict) -> dict:
    """账号密码认证身份；单企业直登，多企业返回选择凭证。

    参数：session / account / password / ip
    """
    session: AsyncSession = params["session"]
    account: str = params["account"]
    password: str = params["password"]
    ip: str = params["ip"]

    key = f"rl:login:{account.strip().lower()}:{ip}"
    await async_rate_limit(
        {
            "session": session,
            "key": key,
            "max_key": "login_max_attempts",
            "window_key": "login_window_seconds",
            "max_default": 10,
            "window_default": 900,
        }
    )

    identity = await async_find_identity({"session": session, "account": account})
    if identity is None or not verify_password(password, identity.password_hash):
        raise ApiError("账号或密码错误", code=401)
    if not identity.is_active:
        raise ApiError("账号已被禁用", code=403)

    members = await _memberships(session, identity.id)
    maintenance = bool(
        await async_get_config(
            {"session": session, "key": "maintenance_mode", "default": False}
        )
    )
    if maintenance:
        members = [m for m in members if m.is_platform_admin]
    if not members:
        raise ApiError("账号无可用的企业成员" if not maintenance else "系统维护中，请稍后再试",
                       code=403 if not maintenance else 503)

    await rate_limiter.clear(key)
    if len(members) == 1:
        return await async_issue_tokens({"session": session, "user": members[0]})

    return {
        "need_select": True,
        "selection_token": create_selection_token(identity.id),
        "tenants": [await _tenant_label(session, m) for m in members],
    }


async def async_select_tenant(params: dict) -> dict:
    """选定租户成员并签发令牌。参数：session / selection_token / tenant_id。"""
    session: AsyncSession = params["session"]
    identity_id = decode_selection_token(str(params.get("selection_token") or ""))
    if not identity_id:
        raise ApiError("选择凭证无效或已过期，请重新登录", code=401)
    identity = await session.get(Identity, identity_id)
    if identity is None or not identity.is_active:
        raise ApiError("账号不可用", code=403)
    tenant_id = params.get("tenant_id") or None
    stmt = select(User).where(User.identity_id == identity_id, User.is_active.is_(True))
    stmt = stmt.where(User.tenant_id.is_(None) if tenant_id is None else User.tenant_id == tenant_id)
    user = (await session.execute(stmt)).scalars().first()
    if user is None:
        raise ApiError("未找到该企业的成员身份", code=403)
    return await async_issue_tokens({"session": session, "user": user})