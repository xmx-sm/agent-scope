"""用户通用工具：清洗、唯一性校验、登录标识查询。"""

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import ApiError
from app.models import Identity, User


def clean_optional(params: dict) -> str | None:
    """清理可选字符串：去空格，空串转 None。参数：value。"""
    value = params.get("value")
    if value is None:
        return None
    value = str(value).strip()
    return value or None


async def async_assert_unique(params: dict) -> None:
    """校验登录名/邮箱在全局身份级唯一

    参数：session / username / email / exclude_id（成员 id，排除其身份）
    """
    session: AsyncSession = params["session"]
    username = params.get("username")
    email = params.get("email")
    exclude_id = params.get("exclude_id")
    exclude_identity = None
    if exclude_id:
        u = await session.get(User, exclude_id)
        exclude_identity = u.identity_id if u else None
    for column, value, label in (
        (Identity.login_name, username, "用户名"),
        (Identity.email, email, "邮箱"),
    ):
        if not value:
            continue
        stmt = select(Identity.id).where(column == value)
        if exclude_identity:
            stmt = stmt.where(Identity.id != exclude_identity)
        if (await session.execute(stmt)).first():
            raise ApiError(f"该{label}已被使用")


async def async_find_by_identifier(params: dict) -> User | None:
    """按账号/邮箱/手机号/昵称查找用户

    参数：session / account
    """
    session: AsyncSession = params["session"]
    account = str(params["account"]).strip()
    return (
        await session.execute(
            select(User).where(
                or_(
                    User.username == account,
                    User.nickname == account,
                    User.email == account,
                    User.phone == account,
                )
            )
        )
    ).scalars().first()


async def async_find_identity(params: dict) -> Identity | None:
    """按登录名/邮箱查找全局身份。参数：session / account。"""
    session: AsyncSession = params["session"]
    account = str(params["account"]).strip()
    return (
        await session.execute(
            select(Identity).where(
                or_(Identity.login_name == account, Identity.email == account)
            )
        )
    ).scalars().first()
