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


def tenant_root(tenant_id: str | None) -> Path:
    """公司文件根（硬边界）。平台超管无租户时落 platform。"""
    return WORKSPACE_ROOT / f"tenant_{tenant_id or 'platform'}"


def user_root(tenant_id: str | None, user_id: str) -> Path:
    return tenant_root(tenant_id) / f"user_{user_id}"


def company_dir(tenant_id: str | None) -> Path:
    """公司共享文件目录。"""
    return tenant_root(tenant_id) / "company"


def dept_dir(tenant_id: str | None, department_id: str) -> Path:
    """部门共享文件目录。"""
    return tenant_root(tenant_id) / f"dept_{department_id}"


def user_workspace(params: dict) -> str:
    """确保并返回用户工作目录。参数：user_id / tenant_id。"""
    path = user_root(params.get("tenant_id"), params["user_id"]) / "workspace"
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def roundtable_workspace(params: dict) -> str:
    """圆桌单独工作区路径：tenant_{tid}/user_{id}/{圆桌名}（不自动创建）。

    参数：user_id / tenant_id / name。返回绝对路径字符串；名字做安全字符清洗防越权。
    """
    name = re.sub(r"[^0-9A-Za-z一-鿿._-]+", "_", str(params.get("name") or "")).strip("._-")[:60]
    if not name or name in (".", ".."):
        name = "roundtable"
    return str(user_root(params.get("tenant_id"), params["user_id"]) / name)


def migrate_user_dirs(user_tenant: dict[str, str | None]) -> int:
    """一次性把存量 user_{id} 目录迁入 tenant_{tid}/user_{id}（标记防重复，失败保留原目录）。"""
    import shutil

    marker = WORKSPACE_ROOT / ".tenant_migrated_v1"
    if marker.exists():
        return 0
    WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)
    moved = 0
    for entry in WORKSPACE_ROOT.glob("user_*"):
        if not entry.is_dir():
            continue
        uid = entry.name[len("user_"):]
        tid = user_tenant.get(uid)
        target = user_root(tid, uid)
        if target.exists():
            continue
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(entry), str(target))
            moved += 1
        except OSError:
            pass
    marker.write_text("1", encoding="utf-8")
    return moved
