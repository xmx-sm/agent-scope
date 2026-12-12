"""钉钉机器人适配器。回调消息格式映射已实现；验签与 Stream 长连接需接入钉钉官方 SDK/签名。"""

import json

from app.services.integrations.bots.platforms.base import BaseAdapter
from app.services.integrations.bots.platforms.webhook import NormalizedEvent


class DingTalkAdapter(BaseAdapter):
    platform = "dingtalk"

    def parse(self, raw_body: bytes) -> NormalizedEvent:
        payload = json.loads(raw_body.decode("utf-8"))
        conv_type = str(payload.get("conversationType") or "1")
        return NormalizedEvent(
            event_id=str(payload.get("msgId") or "")[:128],
            sender_id=str(payload.get("senderId") or payload.get("senderStaffId") or "")[:128],
            chat_id=str(payload.get("conversationId") or "")[:128],
            chat_type="group" if conv_type == "2" else "private",
            text=str((payload.get("text") or {}).get("content") or "").strip()[:4000],
        )

    def render(self, reply: str, conversation_id: str) -> dict:
        return {"msgtype": "text", "text": {"content": reply}}
