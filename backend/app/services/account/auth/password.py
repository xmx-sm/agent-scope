"""修改密码业务。"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import ApiError
from app.core.security import hash_password, verify_password
from app.models import Identity, User
from app.services.account.auth.token import (
    async_bump_token_version,
    async_revoke_refresh_tokens,
)
from app.services.config.service import async_get_config


async def async_change_password(params: dict) -> None:
    """修改密码

    参数：session / user / old_password / new_password
    """
    session: AsyncSession = params["session"]
    user: User = params["user"]
    old_password: str = params["old_password"]
    new_password: str = params["new_password"]

    if not verify_password(old_password, user.password_hash):
        raise ApiError("原密码错误")
    min_length = int(
        await async_get_config(
            {"session": session, "key": "password_min_length", "default": 6}
        )
    )
    if len(new_password) < min_length:
        raise ApiError(f"密码长度不能少于 {min_length} 位")
    new_hash = hash_password(new_password)
    if user.identity_id:
        identity = await session.get(Identity, user.identity_id)
        if identity is not None:
            identity.password_hash = new_hash
        members = (
            await session.execute(select(User).where(User.identity_id == user.identity_id))
        ).scalars().all()
        for m in members:
            m.password_hash = new_hash
            await async_revoke_refresh_tokens({"session": session, "user_id": m.id})
            await async_bump_token_version(session, m.id)
    else:
        user.password_hash = new_hash
        await async_revoke_refresh_tokens({"session": session, "user_id": user.id})
        await async_bump_token_version(session, user.id)
    await session.commit()
