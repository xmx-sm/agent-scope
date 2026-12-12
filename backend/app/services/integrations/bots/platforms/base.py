"""机器人适配器基类：回调（verify/parse/render）+ 长连接（stream_messages/send_reply）。

真实 IM 平台的签名算法与长连接 SDK 为集成点：子类实现具体协议。
未实现的方法抛 NotImplementedError，worker/路由据此给出明确提示。
"""

from __future__ import annotations

from typing import AsyncGenerator

from app.services.integrations.bots.platforms.webhook import NormalizedEvent, VerifiedRequest


class BaseAdapter:
    platform = "base"

    def verify(self, raw_body: bytes, headers, secret: str) -> VerifiedRequest:
        raise NotImplementedError(f"{self.platform} 回调验签需接入官方签名算法")

    def parse(self, raw_body: bytes) -> NormalizedEvent:
        raise NotImplementedError(f"{self.platform} 回调消息解析需接入官方协议")

    def render(self, reply: str, conversation_id: str) -> dict:
        return {"reply": reply, "conversation_id": conversation_id}

    async def stream_messages(self, bot, credential: str, config: dict) -> AsyncGenerator[dict, None]:
        raise NotImplementedError(f"{self.platform} 长连接需安装官方 SDK 并配置凭据")
        yield {}  # pragma: no cover

    async def send_reply(self, bot, credential: str, config: dict, msg: dict, reply: str) -> None:
        raise NotImplementedError(f"{self.platform} 主动回复需接入官方发送 API")