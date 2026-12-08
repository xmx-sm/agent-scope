"""子智能体工具只能收缩的回归测试。"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agentscope.tool import FunctionTool, Toolkit  # noqa: E402

from scope.agent.subagents import build_subagent_toolkit, resolve_tools  # noqa: E402


async def _demo_tool() -> str:
    """演示工具。"""
    return "ok"


def _parent() -> tuple[Toolkit, FunctionTool]:
    tool = FunctionTool(_demo_tool, name="demo_tool")
    return Toolkit(tools=[tool]), tool


def test_resolve_tools_rejects_unknown_tool_when_parent_given():
    parent, _ = _parent()
    with pytest.raises(ValueError, match="只能收缩"):
        resolve_tools(["not_in_parent"], parent_toolkit=parent)


def test_resolve_tools_reuses_parent_tool_object():
    parent, tool = _parent()
    resolved = resolve_tools(["demo_tool"], parent_toolkit=parent)
    assert resolved == [tool]
    assert resolved[0] is tool


def test_build_subagent_toolkit_keeps_parent_wrapper():
    parent, tool = _parent()
    toolkit = build_subagent_toolkit(
        {"tools": ["demo_tool"], "mode": "auto"}, parent_toolkit=parent
    )
    built = [item for group in toolkit.tool_groups for item in group.tools]
    assert [item.name for item in built] == ["demo_tool"]
    assert built[0] is tool


def test_authoring_tools_cannot_be_granted_to_subagents():
    from app.services.agent.resources.subagents import catalog_tool_names

    names = catalog_tool_names()
    for tool in (
        "subagent_create",
        "subagent_delete",
        "credential_model",
        "credential_email",
        "automation_create",
        "automation_run",
        "a2a_peer_save",
        "a2a_peer_delete",
        "mcp_save",
        "skill_create",
        "knowledge_library",
    ):
        assert tool not in names


def test_subagent_spec_carries_memory_when_enabled():
    from app.models.agent.resources import UserSubagent
    from app.services.agent.resources.subagents import _spec_from_row

    row = UserSubagent(
        id="sid",
        user_id="uid",
        name="researcher",
        description="",
        system_prompt="你是研究员",
        tools="[]",
        mode="auto",
        source="user",
        memory_enabled=True,
        tags='["research"]',
        ephemeral=True,
    )
    spec = _spec_from_row(row, set(), {}, memory_enabled=True)
    assert spec["memory_enabled"] is True
    assert spec["tags"] == ["research"]
    assert spec["ephemeral"] is True
    assert spec["memory"]["path"].endswith("/subagents/sid/memory")
    assert spec["memory"]["create_dir"] is True
    row.memory_enabled = False
    off = _spec_from_row(row, set(), {}, memory_enabled=True)
    assert off["memory_enabled"] is False
    assert "memory" not in off


def test_scope_tool_supports_dict_and_kwargs_entries():
    from app.services.agent.runtime.toolkit import _scope_tool

    async def dict_entry(data):
        return {"code": 200, "data": data, "message": "ok"}

    async def kwargs_entry(**kwargs):
        return {"code": 200, "data": kwargs, "message": "ok"}

    dict_tool = _scope_tool(dict_entry, "dict_tool", "dict", "uid")
    kwargs_tool = _scope_tool(kwargs_entry, "kwargs_tool", "kwargs", "uid")

    import asyncio

    dict_result = asyncio.run(dict_tool._func(function="x", foo="bar"))
    kwargs_result = asyncio.run(kwargs_tool._func(function="x", foo="bar"))
    assert dict_result["code"] == 200
    assert dict_result["data"]["function"] == "x"
    assert dict_result["data"]["user_id"] == "uid"
    assert kwargs_result["data"]["function"] == "x"

    listed = _scope_tool(
        dict_entry, "listed_tool", "listed", "uid",
        functions=["allowed"], param_hint="常用参数：foo",
    )
    assert "allowed" in listed.description
    unknown = asyncio.run(listed._func(function="bad"))
    assert unknown["code"] == 400
    assert "allowed" in unknown["message"]


def test_self_service_groups_only_include_enabled_tools():
    from app.services.agent.resources.self_service_tools import (
        build_a2a_config_group,
        build_automation_group,
        build_credential_group,
    )

    credential = build_credential_group(
        {"user_id": "u", "tools": {"credential_view", "credential_model"}}
    )
    assert [tool.name for tool in credential[0].tools] == [
        "credential_view",
        "credential_model",
    ]

    automation = build_automation_group(
        {"user_id": "u", "tools": {"automation_list", "automation_create"}}
    )
    assert [tool.name for tool in automation[0].tools] == [
        "automation_list",
        "automation_create",
    ]
    a2a = build_a2a_config_group(
        {"user_id": "u", "tools": {"a2a_peer_list", "a2a_peer_save"}}
    )
    assert [tool.name for tool in a2a[0].tools] == [
        "a2a_peer_list",
        "a2a_peer_save",
    ]
    assert build_credential_group({"user_id": "u", "tools": set()}) == []


def test_platform_groups_only_include_enabled_tools():
    from app.services.agent.resources.platform_tools import (
        build_knowledge_group,
        build_mcp_config_group,
        build_skill_config_group,
    )

    mcp = build_mcp_config_group(
        {"user_id": "u", "tools": {"mcp_list", "mcp_save"}}
    )
    assert [tool.name for tool in mcp[0].tools] == ["mcp_list", "mcp_save"]

    skills = build_skill_config_group(
        {"user_id": "u", "tools": {"skill_list", "skill_create", "skill_delete"}}
    )
    assert [tool.name for tool in skills[0].tools] == [
        "skill_list",
        "skill_create",
        "skill_delete",
    ]

    knowledge = build_knowledge_group(
        {"user_id": "u", "tools": {"knowledge_library", "knowledge_document"}}
    )
    assert [tool.name for tool in knowledge[0].tools] == [
        "knowledge_library",
        "knowledge_document",
    ]
    assert build_mcp_config_group({"user_id": "u", "tools": set()}) == []
