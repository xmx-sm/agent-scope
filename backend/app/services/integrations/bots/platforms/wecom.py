"""企业微信机器人适配器。消息格式映射已实现；验签（AES）与长连接需接入企微官方 SDK。"""

import json

from app.services.integrations.bots.platforms.base import BaseAdapter
from app.services.integrations.bots.platforms.webhook import NormalizedEvent


class WeComAdapter(BaseAdapter):
    platform = "wecom"

    def parse(self, raw_body: bytes) -> NormalizedEvent:
        payload = json.loads(raw_body.decode("utf-8"))
        return NormalizedEvent(
            event_id=str(payload.get("MsgId") or payload.get("msgid") or "")[:128],
            sender_id=str(payload.get("FromUserName") or payload.get("from") or "")[:128],
            chat_id=str(payload.get("ChatId") or payload.get("chatid") or payload.get("FromUserName") or "")[:128],
            chat_type="group" if payload.get("ChatId") or payload.get("chatid") else "private",
            text=str(payload.get("Content") or payload.get("content") or "").strip()[:4000],
        )
