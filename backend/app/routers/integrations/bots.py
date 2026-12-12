"""机器人管理与 Webhook 路由。"""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import SuperAdmin, ok, require_permission
from app.models import User
from app.schemas.integrations.bot import BotCreateIn, BotUpdateIn
from app.services.integrations.bots import service, webhook
from app.services.integrations.bots import scoped as scoped_service
from app.services.integrations.bots import supervisor

router = APIRouter(tags=["机器人"])


@router.get("/bots")
async def list_bots(
    user=Depends(require_permission("bots.manage")),
    db: AsyncSession = Depends(get_db),
):
    """列出当前用户的机器人。"""
    return ok(await service.async_list({"session": db, "user": user}))


@router.post("/bots")
async def create_bot(
    body: BotCreateIn,
    user=Depends(require_permission("bots.manage")),
    db: AsyncSession = Depends(get_db),
):
    """创建机器人并返回一次性接入密钥。"""
    return ok(await service.async_create({"session": db, "user": user, "data": body.model_dump()}))


# ==================== 公司/部门机器人（公司管理员/超管） ====================
# 注意：/bots/scoped 必须先于 /bots/{bot_id} 注册，否则会被动态路由吞掉。


class ScopedBotIn(BaseModel):
    name: str
    platform: str = "webhook"
    scope_type: str = "tenant"
    scope_id: str | None = None
    # 平台超管创建时指定公司；公司管理员忽略此字段，固定使用本人公司
    tenant_id: str | None = None
    mode: str = "callback"
    tools_enabled: bool = False
    timeout_seconds: int = 120


@router.get("/bots/scoped")
async def list_scoped_bots(
    user: User = Depends(require_permission("tenant.org")),
    db: AsyncSession = Depends(get_db),
):
    return ok(await scoped_service.async_list_scoped({"session": db, "user": user}))


@router.post("/bots/scoped")
async def create_scoped_bot(
    body: ScopedBotIn,
    user: User = Depends(require_permission("tenant.org")),
    db: AsyncSession = Depends(get_db),
):
    return ok(await scoped_service.async_create_scoped({"session": db, "user": user, "data": body.model_dump()}), "机器人已创建")


@router.get("/bots/{bot_id}")
async def get_bot(
    bot_id: str,
    user=Depends(require_permission("bots.manage")),
    db: AsyncSession = Depends(get_db),
):
    """查看机器人详情。"""
    return ok(
        await service.async_get({"session": db, "user": user, "bot_id": bot_id})
    )


@router.patch("/bots/{bot_id}")
async def update_bot(
    bot_id: str,
    body: BotUpdateIn,
    user=Depends(require_permission("bots.manage")),
    db: AsyncSession = Depends(get_db),
):
    """更新机器人名称、启停、工具权限和超时。"""
    return ok(
        await service.async_update(
            {
                "session": db,
                "user": user,
                "bot_id": bot_id,
                "data": body.model_dump(exclude_unset=True),
            }
        )
    )


@router.delete("/bots/{bot_id}")
async def delete_bot(
    bot_id: str,
    user=Depends(require_permission("bots.manage")),
    db: AsyncSession = Depends(get_db),
):
    """删除机器人。"""
    await service.async_delete({"session": db, "user": user, "bot_id": bot_id})
    return ok(None, "机器人已删除")


@router.post("/bots/{bot_id}/rotate-secret")
async def rotate_bot_secret(
    bot_id: str,
    user=Depends(require_permission("bots.manage")),
    db: AsyncSession = Depends(get_db),
):
    """轮换机器人接入密钥。"""
    return ok(await service.async_rotate_secret({"session": db, "user": user, "bot_id": bot_id}))


@router.post("/public/bots/{bot_id}/webhook")
async def bot_webhook(bot_id: str, request: Request):
    """接收第三方机器人消息并同步返回 AI 回复。"""
    return ok(await webhook.async_handle_webhook({"request": request, "bot_id": bot_id}))


# ==================== 公司/部门机器人：更新 / 身份绑定 ====================


class ScopedBotUpdateIn(BaseModel):
    name: str | None = None
    enabled: bool | None = None
    tools_enabled: bool | None = None
    mode: str | None = None


class BindIdentityIn(BaseModel):
    im_sender_id: str
    user_id: str


@router.patch("/bots/scoped/{bot_id}")
async def update_scoped_bot(
    bot_id: str,
    body: ScopedBotUpdateIn,
    user: User = Depends(require_permission("tenant.org")),
    db: AsyncSession = Depends(get_db),
):
    return ok(
        await scoped_service.async_update_scoped(
            {"session": db, "user": user, "bot_id": bot_id, "data": body.model_dump(exclude_unset=True)}
        ),
        "机器人已更新",
    )


@router.delete("/bots/scoped/{bot_id}")
async def delete_scoped_bot(
    bot_id: str,
    user: User = Depends(require_permission("tenant.org")),
    db: AsyncSession = Depends(get_db),
):
    await scoped_service.async_delete_scoped({"session": db, "user": user, "bot_id": bot_id})
    return ok(None, "机器人已删除")


@router.get("/bots/scoped/{bot_id}/identities")
async def list_identities(
    bot_id: str,
    user: User = Depends(require_permission("tenant.org")),
    db: AsyncSession = Depends(get_db),
):
    return ok(await scoped_service.async_list_identities({"session": db, "user": user, "bot_id": bot_id}))


@router.post("/bots/scoped/{bot_id}/identities")
async def bind_identity(
    bot_id: str,
    body: BindIdentityIn,
    user: User = Depends(require_permission("tenant.org")),
    db: AsyncSession = Depends(get_db),
):
    return ok(
        await scoped_service.async_bind_identity(
            {"session": db, "user": user, "bot_id": bot_id,
             "im_sender_id": body.im_sender_id, "user_id": body.user_id}
        ),
        "已绑定",
    )


@router.delete("/bots/scoped/{bot_id}/identities/{identity_id}")
async def unbind_identity(
    bot_id: str,
    identity_id: str,
    user: User = Depends(require_permission("tenant.org")),
    db: AsyncSession = Depends(get_db),
):
    await scoped_service.async_unbind_identity(
        {"session": db, "user": user, "bot_id": bot_id, "identity_id": identity_id}
    )
    return ok(None, "已解绑")


# ==================== 长连接进程池（平台超管） ====================


@router.get("/admin/bot-workers")
async def list_bot_workers(_: SuperAdmin, db: AsyncSession = Depends(get_db)):
    return ok(await supervisor.async_list_workers({"session": db}))


@router.post("/admin/bot-workers/{bot_id}/start")
async def start_bot_worker(bot_id: str, _: SuperAdmin, db: AsyncSession = Depends(get_db)):
    return ok(await supervisor.async_start({"session": db, "bot_id": bot_id}), "进程已启动")


@router.post("/admin/bot-workers/{bot_id}/stop")
async def stop_bot_worker(bot_id: str, _: SuperAdmin, db: AsyncSession = Depends(get_db)):
    return ok(await supervisor.async_stop({"session": db, "bot_id": bot_id}), "进程已停止")


@router.post("/admin/bot-workers/{bot_id}/restart")
async def restart_bot_worker(bot_id: str, _: SuperAdmin, db: AsyncSession = Depends(get_db)):
    return ok(await supervisor.async_restart({"session": db, "bot_id": bot_id}), "进程已重启")


@router.post("/admin/bot-workers/shutdown-all")
async def shutdown_all_workers(_: SuperAdmin, db: AsyncSession = Depends(get_db)):
    return ok(await supervisor.async_shutdown_all({"session": db}), "已停止全部进程")
