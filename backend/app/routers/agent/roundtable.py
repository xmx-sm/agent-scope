"""圆桌论坛路由：配置 CRUD 与接力对话流式接口。"""

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import ApiError, CurrentUser, ok, require_permission
from app.models import User
from app.schemas import (
    RoundtableConversationIn,
    RoundtableSaveIn,
    RoundtableStreamIn,
)
from app.services.agent.conversation import conversations as conv_service
from app.services.agent.collaboration import roundtable as rt_service
from app.services.agent.runtime.stream_manager import (
    has_stream,
    resume_events,
    start_stream,
    stream_state,
)

router = APIRouter()

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
    "Connection": "keep-alive",
}


@router.get("/roundtables")
async def roundtable_list(user: CurrentUser, db: AsyncSession = Depends(get_db)):
    return ok(await rt_service.async_list({"session": db, "user_id": user.id}))


@router.get("/roundtable")
async def roundtable_get(
    user: CurrentUser, roundtable_id: str = "", db: AsyncSession = Depends(get_db)
):
    return ok(
        await rt_service.async_get(
            {"session": db, "user_id": user.id, "roundtable_id": roundtable_id or None}
        )
    )


@router.post("/roundtable")
async def roundtable_save(
    body: RoundtableSaveIn, user: CurrentUser, db: AsyncSession = Depends(get_db)
):
    return ok(
        await rt_service.async_save(
            {"session": db, "user_id": user.id, "data": body.model_dump()}
        ),
        "圆桌论坛已保存",
    )


@router.delete("/roundtable")
async def roundtable_delete(
    user: CurrentUser, roundtable_id: str = "", db: AsyncSession = Depends(get_db)
):
    await rt_service.async_delete(
        {"session": db, "user_id": user.id, "roundtable_id": roundtable_id or None}
    )
    return ok(None, "已删除")


@router.post("/roundtable/conversation")
async def roundtable_conversation(
    body: RoundtableConversationIn, user: CurrentUser, db: AsyncSession = Depends(get_db)
):
    cfg = await rt_service.async_enabled(
        {"session": db, "user_id": user.id, "roundtable_id": body.roundtable_id}
    )
    if cfg is None:
        raise ApiError("圆桌论坛未启用或没有可用成员")
    return ok(
        await conv_service.async_create_conversation(
            {
                "session": db,
                "user_id": user.id,
                "title": str(body.title or cfg["name"])[:200],
                "origin": "roundtable",
                "roundtable_id": cfg["id"],
            }
        ),
        "圆桌会话已创建",
    )


@router.post("/roundtable/stream")
async def roundtable_stream(
    body: RoundtableStreamIn, user: User = Depends(require_permission("ai.use"))
):
    if await has_stream({"conversation_id": body.conversation_id}):
        raise ApiError("该圆桌正在生成中，请使用续传或稍后重试", code=409)
    state, started = await start_stream(
        {
            "user_id": user.id,
            "conversation_id": body.conversation_id,
            "content": body.content,
            "attachment_ids": body.attachment_ids,
            "kind": "roundtable",
            "mode": body.mode,
            "max_rounds": body.max_rounds,
        }
    )
    if not started:
        raise ApiError("该圆桌正在生成中，请使用断线续传", code=409)
    return StreamingResponse(
        stream_state({"state": state}), media_type="text/event-stream", headers=SSE_HEADERS
    )


@router.post("/roundtable/continue/{conversation_id}")
async def roundtable_continue(
    conversation_id: str, user: User = Depends(require_permission("ai.use"))
):
    """分步模式下推进下一轮，或中断后继续接力。"""
    if await has_stream({"conversation_id": conversation_id}):
        raise ApiError("该圆桌正在生成中，请使用续传", code=409)
    state, started = await start_stream(
        {
            "user_id": user.id,
            "conversation_id": conversation_id,
            "content": "",
            "attachment_ids": [],
            "kind": "roundtable",
            "mode": "auto",
        }
    )
    if not started:
        raise ApiError("该圆桌正在生成中，请使用断线续传", code=409)
    return StreamingResponse(
        stream_state({"state": state}), media_type="text/event-stream", headers=SSE_HEADERS
    )


@router.get("/roundtable/resume/{conversation_id}")
async def roundtable_resume(
    conversation_id: str, user: User = Depends(require_permission("ai.use"))
):
    return StreamingResponse(
        resume_events({"user_id": user.id, "conversation_id": conversation_id}),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
