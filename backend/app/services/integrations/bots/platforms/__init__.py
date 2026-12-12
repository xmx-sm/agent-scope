"""机器人平台适配器。"""

from app.services.integrations.bots.platforms.webhook import WebhookAdapter
from app.services.integrations.bots.platforms.dingtalk import DingTalkAdapter
from app.services.integrations.bots.platforms.wecom import WeComAdapter
from app.services.integrations.bots.platforms.qq import QQAdapter

_ADAPTERS = {
    "webhook": WebhookAdapter,
    "dingtalk": DingTalkAdapter,
    "wecom": WeComAdapter,
    "qq": QQAdapter,
}


def _get_adapter(platform: str):
    """返回指定平台的适配器。"""
    adapter = _ADAPTERS.get(platform)
    if adapter is None:
        raise ValueError(f"暂不支持平台 {platform}")
    return adapter()
