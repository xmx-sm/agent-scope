"""scope 框架路径桥接。"""

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SCOPE_DIR = ROOT / "scope"
WORKSPACE_ROOT = ROOT / "backend" / "uploads" / "agents"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(SCOPE_DIR) not in sys.path:
    sys.path.insert(0, str(SCOPE_DIR))


def user_workspace(params: dict) -> str:
    """确保并返回用户工作目录。参数：user_id。"""
    path = WORKSPACE_ROOT / f"user_{params['user_id']}" / "workspace"
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def roundtable_workspace(params: dict) -> str:
    """圆桌单独工作区路径：uploads/agents/user_{id}/{圆桌名}（不自动创建）。

    参数：user_id / name。返回绝对路径字符串；名字做安全字符清洗防越权。
    """
    name = re.sub(r"[^0-9A-Za-z一-鿿._-]+", "_", str(params.get("name") or "")).strip("._-")[:60]
    if not name or name in (".", ".."):
        name = "roundtable"
    return str(WORKSPACE_ROOT / f"user_{params['user_id']}" / name)
