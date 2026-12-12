"""长连接机器人独立进程入口：python -m app.services.integrations.bots.stream_worker --bot-id X。

由 supervisor 以子进程拉起。加载 bot 配置 → 适配器 stream 循环 → 解析发送者本人 →
跑 Agent → 回复 → 更新 bot_workers 运行统计。真实 IM 协议由各平台适配器实现（需对应 SDK/凭据）。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.tenancy import set_context
from app.models import BotIdentityMap, BotWorker, UserBot
from app.services.integrations.bots.platforms import _get_adapter
from app.utils.secret_box import decrypt_secret

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [stream_worker] %(message)s")
logger = logging.getLogger("stream_worker")


async def _mark(bot_id: str, **fields) -> None:
    set_context(None, True)
    async with AsyncSessionLocal() as session:
        row = await session.get(BotWorker, bot_id)
        if row is None:
            row = BotWorker(bot_id=bot_id)
            session.add(row)
        for k, v in fields.items():
            setattr(row, k, v)
        row.updated_at = datetime.now(timezone.utc)
        await session.commit()


async def _handle_message(bot: UserBot, adapter, credential: str, config: dict, msg: dict) -> None:
    from app.services.agent.conversation.chat import async_run_turn
    from app.services.integrations.bots.scoped import async_resolve_sender
    from app.services.integrations.bots.webhook import _resolve_conversation

    set_context(None, True)
    async with AsyncSessionLocal() as session:
        user = await async_resolve_sender(
            {"session": session, "bot": bot, "im_sender_id": msg.get("sender_id", "")}
        )
        uid, tid = user.id, user.tenant_id
    set_context(tid, False)
    conversation_key = f"{bot.id}:{msg.get('chat_type','')}:{msg.get('chat_id','')}:{msg.get('sender_id','')}"
    import hashlib
    key = hashlib.sha256(conversation_key.encode()).hexdigest()
    conversation_id = await _resolve_conversation(
        {"bot_id": bot.id, "owner_id": uid, "conversation_key": key,
         "text": msg.get("text", ""), "now": datetime.now(timezone.utc)}
    )
    reply = await async_run_turn(
        {"user_id": uid, "conversation_id": conversation_id, "content": msg.get("text", ""),
         "tools_enabled": bot.tools_enabled, "source": "bot"}
    )
    await adapter.send_reply(bot, credential, config, msg, str(reply or ""))
    set_context(None, True)
    async with AsyncSessionLocal() as session:
        row = await session.get(BotWorker, bot.id)
        if row is not None:
            row.messages_processed = (row.messages_processed or 0) + 1
            row.updated_at = datetime.now(timezone.utc)
            await session.commit()


async def _run(bot_id: str) -> None:
    set_context(None, True)
    async with AsyncSessionLocal() as session:
        bot = await session.get(UserBot, bot_id)
        if bot is None or not bot.enabled:
            await _mark(bot_id, status="stopped", last_error="机器人不存在或已停用")
            return
        platform = bot.platform
        config = json.loads(bot.config_json or "{}")
        credential = decrypt_secret(bot.credential_ciphertext)
    adapter = _get_adapter(platform)
    await _mark(bot_id, status="running", last_error="")
    logger.info("bot %s (%s) stream 启动", bot_id, platform)
    try:
        async for msg in adapter.stream_messages(bot, credential, config):
            try:
                await _handle_message(bot, adapter, credential, config, msg)
            except Exception as exc:  # noqa: BLE001
                logger.warning("处理消息失败：%s", exc)
    except NotImplementedError as exc:
        await _mark(bot_id, status="error", last_error=str(exc))
        logger.error("平台 %s 长连接未实现：%s", platform, exc)
    except asyncio.CancelledError:
        await _mark(bot_id, status="stopped")
        raise
    except Exception as exc:  # noqa: BLE001
        await _mark(bot_id, status="error", last_error=str(exc)[:1000])
        logger.exception("stream 异常")
    else:
        await _mark(bot_id, status="stopped")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bot-id", required=True)
    args = parser.parse_args()
    try:
        asyncio.run(_run(args.bot_id))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()