"""让 AI 在会话中自行创建 / 删除子智能体。

安全约束（只能收缩，不能放开）：

- 子智能体只能使用当前主智能体实际可用的工具，AI 无法授予自己没有的工具；
- 工具列表在写库和执行时都会与用户有效工具集取交集；
- AI 不能为子智能体指定模型 / API Key / 权限规则，只能继承主智能体的模型；
- 名称、提示词与数量均有限制，避免无限膨胀与异常输入。

创建结果会同步写入当前请求的 ``subagent_specs`` 列表，因此同一轮对话里
创建后可以立即通过 ``async_delegate_tool`` 委派。
"""

from __future__ import annotations

from typing import Any

from agentscope.tool import FunctionTool, ToolGroup
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.deps import ApiError
from app.models import User, UserSubagent
from app.services.agent.resources.subagents import (
    catalog_tool_names,
    async_delete,
    async_save,
    async_specs,
)

_MAX_NAME = 64
_MAX_DESCRIPTION = 500
_MAX_PROMPT = 20000
_VALID_MODES = ("auto", "blackbox", "transparent")


def _err(message: str) -> dict:
    return {"code": 400, "data": None, "message": f"错误：{message}"}


def _ok(data: Any = None, message: str = "success") -> dict:
    return {"code": 200, "data": data, "message": message}


def _clean_name(name: Any) -> str:
    text = str(name or "").strip()
    if not text:
        raise ValueError("name 不能为空")
    if len(text) > _MAX_NAME:
        raise ValueError(f"name 不能超过 {_MAX_NAME} 个字符")
    for bad in ("/", "\\", "..", "\n", "\r", "\t", "\x00"):
        if bad in text:
            raise ValueError(f"name 不能包含 {bad!r}")
    return text


def _clean_mode(mode: Any) -> str:
    text = str(mode or "auto").strip().lower()
    if text not in _VALID_MODES:
        raise ValueError(f"mode 必须是 {' / '.join(_VALID_MODES)}")
    return text


def _effective_allowed(allowed_tools: set[str]) -> set[str]:
    """目录内的工具名才是真正可授予的范围。"""
    return set(allowed_tools) & catalog_tool_names()


def build_subagent_authoring_group(params: dict) -> list[ToolGroup]:
    """构建 AI 子智能体管理工具组。

    参数：user_id / subagent_specs（可变列表）/ allowed_tools（当前可用工具名）。
    """
    user_id = str(params["user_id"])
    subagent_specs: list[dict] = params["subagent_specs"]
    allowed = _effective_allowed(set(params.get("allowed_tools") or ()))
    allowed_text = "、".join(sorted(allowed)) or "无"
    enabled_actions = set(params.get("actions") or ("create", "delete"))

    async def _create(
        name: str = None,
        system_prompt: str = None,
        description: str = None,
        tools: list = None,
        mode: str = None,
        memory_enabled: bool = None,
        tags: list = None,
        ephemeral: bool = None,
        ttl_seconds: int = None,
    ) -> dict:
        """创建或更新一个子智能体（同名覆盖）。

        :param name: [必填] 子智能体名称，用于后续委派
        :param system_prompt: [必填] 子智能体系统提示词
        :param description: [选填] 能力描述，主智能体据此判断何时委派
        :param tools: [选填] 工具名列表，只能从当前可用工具中选择，不能越权
        :param mode: [选填] auto / blackbox / transparent
        :param memory_enabled: [选填] 是否启用该子智能体的长期记忆（仍受全局记忆开关约束）
        :param tags: [选填] 能力标签，便于后续复用检索
        :param ephemeral: [选填] 是否为临时子智能体
        :param ttl_seconds: [选填] 临时子智能体有效期，默认 24 小时
        :return: 统一信封
        """
        try:
            clean_name = _clean_name(name)
            prompt = str(system_prompt or "").strip()
            if not prompt:
                return _err("system_prompt 不能为空")
            if len(prompt) > _MAX_PROMPT:
                return _err(f"system_prompt 不能超过 {_MAX_PROMPT} 个字符")
            desc = str(description or clean_name)[:_MAX_DESCRIPTION]
            if tools is not None and not isinstance(tools, list):
                return _err("tools 必须是工具名列表")
            requested = [str(item or "").strip() for item in (tools or [])]
            invalid = sorted({name for name in requested if name and name not in allowed})
            if invalid:
                return _err(
                    "以下工具超出当前可用范围，不能授予子智能体："
                    f"{'、'.join(invalid)}；当前可用：{allowed_text}"
                )
            selected = [name for name in requested if name in allowed]
            clean_mode = _clean_mode(mode)
        except ValueError as exc:
            return _err(str(exc))

        async with AsyncSessionLocal() as session:
            user = await session.get(User, user_id)
            if user is None:
                return _err("用户不存在或已失效")
            save_data = {
                "name": clean_name,
                "description": desc,
                "system_prompt": prompt,
                "tools": selected,
                "mode": clean_mode,
                "is_active": True,
                "source": "ai",
            }
            if memory_enabled is not None:
                save_data["memory_enabled"] = bool(memory_enabled)
            if tags is not None:
                if not isinstance(tags, list):
                    return _err("tags 必须是字符串列表")
                save_data["tags"] = [str(item) for item in tags if str(item).strip()]
            if ephemeral is not None:
                save_data["ephemeral"] = bool(ephemeral)
            if ttl_seconds is not None:
                try:
                    save_data["ttl_seconds"] = int(ttl_seconds)
                except (TypeError, ValueError):
                    return _err("ttl_seconds 必须是整数")
            try:
                await async_save(
                    {
                        "session": session,
                        "user": user,
                        "data": save_data,
                    }
                )
            except ApiError as exc:
                return _err(str(exc))
            specs = await async_specs({"session": session, "user": user})
            saved = (
                await session.execute(
                    select(UserSubagent).where(
                        UserSubagent.user_id == user_id,
                        UserSubagent.name == clean_name,
                    )
                )
            ).scalar_one_or_none()
            source = (saved.source if saved is not None else "ai") or "user"

        subagent_specs[:] = specs
        spec = next((item for item in specs if item.get("name") == clean_name), None)
        return _ok(
            {
                "name": clean_name,
                "description": desc,
                "tools": (spec or {}).get("tools") or [],
                "mode": clean_mode,
                "source": source,
                "memory_enabled": bool((spec or {}).get("memory_enabled")),
                "tags": (spec or {}).get("tags") or [],
                "ephemeral": bool((spec or {}).get("ephemeral")),
                "expires_at": (spec or {}).get("expires_at"),
            },
            f"子智能体已保存（来源：{'AI' if source == 'ai' else '用户'}）",
        )

    async def _delete(name: str = None) -> dict:
        """删除一个子智能体。

        :param name: [必填] 子智能体名称
        :return: 统一信封
        """
        try:
            clean_name = _clean_name(name)
        except ValueError as exc:
            return _err(str(exc))
        async with AsyncSessionLocal() as session:
            user = await session.get(User, user_id)
            if user is None:
                return _err("用户不存在或已失效")
            row = (
                await session.execute(
                    select(UserSubagent).where(
                        UserSubagent.user_id == user_id,
                        UserSubagent.name == clean_name,
                    )
                )
            ).scalar_one_or_none()
            if row is None:
                return _err(f"子智能体不存在: {clean_name}")
            await async_delete(
                {"session": session, "user": user, "subagent_id": row.id}
            )
            specs = await async_specs({"session": session, "user": user})

        subagent_specs[:] = specs
        return _ok({"name": clean_name}, "子智能体已删除")

    create_tool = FunctionTool(
        _create,
        name="subagent_create",
        description=(
            "创建或更新一个子智能体。子智能体在独立上下文中执行，"
            "适合把可分派的子任务交给它。工具只能从当前可用范围选择，"
            f"不能越权授予。当前可授予的工具：{allowed_text}。"
        ),
        input_schema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "子智能体名称"},
                "system_prompt": {"type": "string", "description": "系统提示词"},
                "description": {"type": "string", "description": "能力描述"},
                "tools": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "工具名列表，只能从当前可用工具中选择",
                },
                "mode": {
                    "type": "string",
                    "enum": list(_VALID_MODES),
                    "description": "执行模式",
                },
                "memory_enabled": {
                    "type": "boolean",
                    "description": "是否启用该子智能体的长期记忆（仍受全局记忆开关约束）",
                },
                "tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "能力标签，便于后续复用检索",
                },
                "ephemeral": {
                    "type": "boolean",
                    "description": "是否为临时子智能体；任务完成后应主动删除",
                },
                "ttl_seconds": {
                    "type": "integer",
                    "description": "临时子智能体有效期秒数，默认 86400",
                },
            },
            "required": ["name", "system_prompt"],
            "additionalProperties": False,
        },
        is_concurrency_safe=False,
    )
    delete_tool = FunctionTool(
        _delete,
        name="subagent_delete",
        description="删除一个已创建的子智能体。",
        input_schema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "子智能体名称"},
            },
            "required": ["name"],
            "additionalProperties": False,
        },
        is_concurrency_safe=False,
    )
    tools_list = []
    if "create" in enabled_actions:
        tools_list.append(create_tool)
    if "delete" in enabled_actions:
        tools_list.append(delete_tool)
    if not tools_list:
        return []
    return [
        ToolGroup(
            name="subagent",
            description="AI 子智能体管理：创建 / 删除",
            tools=tools_list,
        )
    ]


__all__ = ["build_subagent_authoring_group"]
