"""QQ 官方机器人适配器。消息格式映射已实现；验签（ed25519）与 websocket 长连接需接入 QQ 官方 SDK。"""

import json

from app.services.integrations.bots.platforms.base import BaseAdapter
from app.services.integrations.bots.platforms.webhook import NormalizedEvent


class QQAdapter(BaseAdapter):
    platform = "qq"

    def parse(self, raw_body: bytes) -> NormalizedEvent:
        payload = json.loads(raw_body.decode("utf-8"))
        d = payload.get("d") or payload
        return NormalizedEvent(
            event_id=str(d.get("id") or payload.get("id") or "")[:128],
            sender_id=str((d.get("author") or {}).get("id") or d.get("user_id") or "")[:128],
            chat_id=str(d.get("channel_id") or d.get("group_id") or d.get("user_id") or "")[:128],
            chat_type="group" if d.get("channel_id") or d.get("group_id") else "private",
            text=str(d.get("content") or "").strip()[:4000],
        )
