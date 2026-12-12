"""长连接机器人独立进程池：超管可控启停/重启/全停 + 运行信息。

每个 stream bot 一个独立子进程（stream_worker），supervisor 在主进程内管理 Popen，
运行状态落 bot_workers 表（pid/status/心跳/消息数），跨重启可 reconcile。
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import ApiError
from app.models import BotWorker, UserBot

_BACKEND_ROOT = Path(__file__).resolve().parents[4]
_procs: dict[str, subprocess.Popen] = {}


def _alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


async def _get_stream_bot(session: AsyncSession, bot_id: str) -> UserBot:
    bot = await session.get(UserBot, bot_id)
    if bot is None:
        raise ApiError("机器人不存在", code=404)
    if bot.mode != "stream":
        raise ApiError("仅长连接（stream）机器人需要进程管理", code=400)
    return bot


async def _upsert_worker(session: AsyncSession, bot_id: str, **fields) -> BotWorker:
    row = await session.get(BotWorker, bot_id)
    if row is None:
        row = BotWorker(bot_id=bot_id)
        session.add(row)
    for k, v in fields.items():
        setattr(row, k, v)
    row.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(row)
    return row


async def async_start(params: dict) -> dict:
    """启动某 stream bot 的独立进程。参数：session / bot_id。"""
    session: AsyncSession = params["session"]
    bot = await _get_stream_bot(session, params["bot_id"])
    existing = _procs.get(bot.id)
    if existing is not None and existing.poll() is None:
        raise ApiError("该机器人进程已在运行", code=409)
    proc = subprocess.Popen(
        [sys.executable, "-m", "app.services.integrations.bots.stream_worker", "--bot-id", bot.id],
        cwd=str(_BACKEND_ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    _procs[bot.id] = proc
    row = await _upsert_worker(
        session, bot.id, pid=proc.pid, status="running",
        started_at=datetime.now(timezone.utc), stopped_at=None, last_error="", node=os.uname().nodename,
    )
    return _public_worker(row, bot)


async def async_stop(params: dict) -> dict:
    session: AsyncSession = params["session"]
    bot = await _get_stream_bot(session, params["bot_id"])
    proc = _procs.get(bot.id)
    row = await session.get(BotWorker, bot.id)
    pid = proc.pid if proc else (row.pid if row else None)
    if proc is not None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        _procs.pop(bot.id, None)
    elif _alive(pid):
        try:
            os.kill(pid, 15)
        except OSError:
            pass
    row = await _upsert_worker(
        session, bot.id, status="stopped", pid=None, stopped_at=datetime.now(timezone.utc)
    )
    return _public_worker(row, bot)


async def async_restart(params: dict) -> dict:
    await async_stop(params)
    return await async_start(params)


async def async_shutdown_all(params: dict) -> dict:
    session: AsyncSession = params["session"]
    rows = (await session.execute(select(BotWorker).where(BotWorker.status == "running"))).scalars().all()
    stopped = 0
    for row in rows:
        try:
            await async_stop({"session": session, "bot_id": row.bot_id})
            stopped += 1
        except ApiError:
            pass
    return {"stopped": stopped}


def _public_worker(row: BotWorker, bot: UserBot | None = None) -> dict:
    alive = _alive(row.pid)
    status = row.status
    if status == "running" and not alive:
        status = "error"
    return {
        "bot_id": row.bot_id,
        "bot_name": bot.name if bot else None,
        "platform": bot.platform if bot else None,
        "pid": row.pid,
        "status": status,
        "alive": alive,
        "node": row.node,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "stopped_at": row.stopped_at.isoformat() if row.stopped_at else None,
        "last_error": row.last_error,
        "restart_count": row.restart_count,
        "messages_processed": row.messages_processed,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


async def async_list_workers(params: dict) -> list[dict]:
    """列出所有 stream bot 进程运行信息（reconcile 存活态）。参数：session。"""
    session: AsyncSession = params["session"]
    rows = (
        await session.execute(
            select(BotWorker, UserBot).join(UserBot, UserBot.id == BotWorker.bot_id)
        )
    ).all()
    result = []
    for row, bot in rows:
        if row.status == "running" and not _alive(row.pid):
            row.status = "error"
            row.last_error = row.last_error or "进程已退出"
            await session.commit()
        result.append(_public_worker(row, bot))
    return result