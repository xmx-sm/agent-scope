"""圆桌论坛多智能体编排：自动 @ 点名 / 手动顺序接力、无限轮数、主持人汇总、成员工具与工作区。"""

from __future__ import annotations

import json
import re
from typing import AsyncGenerator

from app.core.database import AsyncSessionLocal
from app.models import AgentConversation, RoundtableConfig, User
from app.services.agent.collaboration.roundtable import (
    _load,
    _members,
    async_resolve_member,
)

MAX_SAME_SPEAKER = 3
_NAME_TOKEN = re.compile(r"[@＠]\s*([^\s,，。.、;；:：!！?？()（）【】\[\]]+)")


def _extract_mentions(text: str, roster_names: list[str], exclude: str) -> list[dict]:
    """工具调用失败时的兜底：从发言正文里按 @成员名 识别点名对象。"""
    if not text:
        return []
    found: list[dict] = []
    seen: set[str] = set()
    for match in _NAME_TOKEN.finditer(text):
        token = match.group(1).strip()
        hit = next((n for n in roster_names if n and (n == token or n in token or token in n)), None)
        if hit and hit != exclude and hit not in seen:
            seen.add(hit)
            found.append({"name": hit, "focus": ""})
    return found


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def build_mention_tool(roster: list[dict], sink: list[dict]) -> list:
    """点名工具：成员通过调用 mention_agent 指定下一位发言者（结构化 @，非正文正则）。"""
    from agentscope.tool import FunctionTool, ToolGroup

    names = [str(r.get("name") or "") for r in roster if r.get("name")]
    roster_text = "、".join(
        f"{r.get('name')}（{r.get('description') or ''}）" for r in roster if r.get("name")
    )

    async def mention_agent(**kwargs) -> dict:
        data = dict(kwargs.get("args") or {}) if isinstance(kwargs.get("args"), dict) else {}
        for key, value in kwargs.items():
            if key != "args":
                data.setdefault(key, value)
        target = str(data.get("name") or "").strip()
        focus = str(data.get("focus") or "").strip()
        if not target:
            return {"code": 400, "data": None, "message": "[圆桌] name 不能为空"}
        matched = next((n for n in names if n == target), None) or next(
            (n for n in names if target in n or n in target), None
        )
        if matched is None:
            return {"code": 400, "data": None,
                    "message": f"[圆桌] 没有成员「{target}」，可点名：{roster_text or '（未配置）'}"}
        sink.append({"name": matched, "focus": focus})
        return {"code": 200, "data": {"mentioned": matched}, "message": f"已点名 @{matched}"}

    tool = FunctionTool(
        mention_agent,
        name="mention_agent",
        description=(
            "点名下一位圆桌成员发言。当需要其他成员回应、补充或评审你的观点时调用；"
            "一轮最多点名一位。可用成员：" + (roster_text or "（未配置）")
        ),
        input_schema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "被点名成员的名称"},
                "focus": {"type": "string", "description": "希望对方回应/补充的具体要点"},
            },
            "required": ["name"],
            "additionalProperties": True,
        },
        is_concurrency_safe=False,
    )
    return [
        ToolGroup(
            name="roundtable",
            description="圆桌点名协作：@ 其他成员接力发言",
            instructions="发言结尾如需他人接棒，调用 mention_agent 点名一位成员；不需要则结束本轮。",
            tools=[tool],
        )
    ]


def _round_directive(member_name: str, focus: str) -> str:
    head = f"[圆桌接力] 现在轮到你（{member_name}）发言。"
    if focus:
        head += f"上一位希望你重点回应：{focus}"
    tail = (
        "发言结尾判断是否需他人接棒：需要时既调用 mention_agent(name, focus) 点名一位名单内成员，"
        f"也在正文里用 @成员名 明确写出你要点名的对象（万一工具调用解析失败，系统会按正文 @ 识别）；"
        f"不需要接棒则不要点名；不要点名你自己「{member_name}」。"
    )
    return f"{head} 请承接上文、推进议题，避免重复已说过的内容（同一成员整场最多发言 {MAX_SAME_SPEAKER} 次）。{tail}"


def _order_directive(member_name: str) -> str:
    return (
        f"[圆桌·顺序] 现在按既定顺序轮到你（{member_name}）发言。"
        "请承接上文、从你的角色视角推进议题，避免重复已说过的内容；"
        "如认为讨论已充分可在结尾说明，但不要点名成员。"
    )


def _summarize_directive(moderator_name: str) -> str:
    return (
        f"[圆桌·汇总] 你是主持人{('「' + moderator_name + '」') if moderator_name else ''}。"
        "请基于以上完整讨论产出结构化项目成果，包含："
        "1) 方案概述；2) 关键结论与分歧；3) 成员分工（谁负责什么）；4) 交付清单；5) 下一步行动与待办。"
        "用清晰的 Markdown 输出，不要再点名成员。"
    )


def _pick_next(state: dict, active_names: set[str]) -> tuple[str, str] | None:
    """从 pending 队列取下一个可发言者（校验在册 + 未超发言上限），返回 (name, focus)。"""
    pending = state.get("pending") or []
    counts = state.get("counts") or {}
    while pending:
        item = pending.pop(0)
        name = str(item.get("name") or "")
        focus = str(item.get("focus") or "")
        if name not in active_names:
            continue
        if int(counts.get(name) or 0) >= MAX_SAME_SPEAKER:
            continue
        state["pending"] = pending
        return name, focus
    state["pending"] = pending
    return None


async def _forward(frame: str, speaker: str, member_id: str, rnd: int) -> str | None:
    """内层单帧加发言人标记透传；done 帧吞掉返回 None。"""
    if not frame.strip():
        return None
    event, data = "", {}
    for line in frame.split("\n"):
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            try:
                data = json.loads(line[5:].strip())
            except (ValueError, TypeError):
                data = {}
    if not event or event == "done":
        return None
    data["speaker"] = speaker
    data["speaker_member_id"] = member_id
    data["round"] = rnd
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


_CURRENT_ROUND = [0]


async def _run_speaker_turn(
    *, user_id, conversation_id, content, attachment_ids, member_cfg,
    speaker, speaker_member_id, roster, first_round, source,
    tools_enabled=True, allowed_tools=None, workspace="", inject_mention=False,
) -> AsyncGenerator[object, None]:
    """驱动一位成员发言，透传带发言人标记的事件；产出 (kind, payload)。kind 为 final/abort。"""
    from app.services.agent.conversation.chat import async_stream_chat

    mentions: list[dict] = []
    payload = {
        "user_id": user_id,
        "conversation_id": conversation_id,
        "content": content,
        "attachment_ids": attachment_ids,
        "member_override": member_cfg,
        "speaker": speaker,
        "speaker_member_id": speaker_member_id,
        "extra_tool_groups": build_mention_tool(roster, mentions) if inject_mention else [],
        "save_user_message": first_round,
        "require_roundtable": True,
        "tools_enabled": tools_enabled,
        "toolkit_workspace": workspace or None,
        "toolkit_tool_filter": list(allowed_tools or []) if tools_enabled else None,
        "source": source,
        "include_final_content": True,
    }
    async for frame in async_stream_chat(payload):
        if frame.startswith("event: error"):
            yield "abort", frame
            return
        if frame.startswith("event: done"):
            final = ""
            try:
                final = json.loads(frame.split("data:", 1)[1].strip()).get("content", "")
            except (ValueError, TypeError):
                final = ""
            yield "final", {"final": final, "mentions": mentions}
            return
        relabeled = await _forward(frame, speaker, speaker_member_id, _CURRENT_ROUND[0])
        if relabeled:
            yield "frame", relabeled


async def async_stream_roundtable(params: dict) -> AsyncGenerator[str, None]:
    """圆桌生成器：可被 stream_manager 托管；首轮开桌，断点/分步/手动收尾均可续跑。"""
    user_id = params["user_id"]
    conversation_id = params["conversation_id"]
    content = params.get("content") or ""
    attachment_ids = params.get("attachment_ids") or []
    mode = str(params.get("mode") or "auto")
    max_rounds_override = params.get("max_rounds")
    source = str(params.get("source") or "web")

    async with AsyncSessionLocal() as session:
        user = await session.get(User, user_id)
        conv = await session.get(AgentConversation, conversation_id)
        if user is None or conv is None or conv.user_id != user_id:
            yield _sse("error", {"error": "会话不存在"})
            return
        if conv.origin != "roundtable" or not conv.roundtable_id:
            yield _sse("error", {"error": "该会话不是圆桌会话"})
            return
        cfg = await session.get(RoundtableConfig, conv.roundtable_id)
        if cfg is None or not cfg.enabled:
            yield _sse("error", {"error": "圆桌论坛未启用"})
            return
        members = [row for row in await _members(session, cfg.id) if row.is_active]
        if not members:
            yield _sse("error", {"error": "圆桌论坛没有可用成员"})
            return
        roster = [{"name": r.name, "description": r.description} for r in members]
        by_name = {r.name: r for r in members}
        by_id = {r.id: r for r in members}
        active_names = set(by_name)
        relay = cfg.relay or "mention"
        override_rounds = max_rounds_override if max_rounds_override is not None else None
        max_rounds = int(override_rounds if override_rounds is not None else (cfg.max_rounds or 0))

        auto = bool(params.get("auto_start"))
        opener = (by_id.get(cfg.moderator_member_id) if cfg.moderator_member_id else None) or members[0]
        state = _load(conv.roundtable_state)
        if not state.get("phase"):
            state = {
                "phase": "discuss", "topic": content, "topic_saved": False,
                "pending": ([{"name": opener.name, "focus": ""}] if relay == "mention" else []),
                "rounds_used": 0, "counts": {}, "mode": mode, "relay": relay,
                "order_cursor": (members.index(opener) if (relay == "order" and auto) else 0),
                "auto_start": auto, "summarized": False,
            }
            conv.roundtable_state = json.dumps(state, ensure_ascii=False)
            await session.commit()
        else:
            state.setdefault("mode", mode)
            state.setdefault("relay", relay)
            mode = state.get("mode") or mode
        topic = state.get("topic") or content

    error_streak = 0
    while True:
        async with AsyncSessionLocal() as session:
            conv = await session.get(AgentConversation, conversation_id)
            state = _load(conv.roundtable_state)
            phase = state.get("phase")
            relay = state.get("relay") or cfg.relay or "mention"

            if phase == "done":
                yield _sse("roundtable_done", {"conversation_id": conversation_id})
                return

            if phase == "summarizing":
                moderator = by_id.get(cfg.moderator_member_id or "") or members[0]
                resolve = await async_resolve_member(
                    {"session": session, "user": user, "roundtable_id": cfg.id,
                     "member_id": moderator.id}
                )
                rt_ctx = resolve["roundtable"] if resolve else {}
                member_cfg = resolve["config"] if resolve else {}
                speaker_label = f"{moderator.name}（汇总）"
                rnd = int(state.get("rounds_used") or 0) + 1
                _CURRENT_ROUND[0] = rnd
                conv.roundtable_state = json.dumps(state, ensure_ascii=False)
                await session.commit()
                yield _sse("round_start", {
                    "speaker": speaker_label, "speaker_member_id": moderator.id,
                    "round": rnd, "color": moderator.color, "total": max_rounds,
                    "mode": mode, "relay": relay, "summary": True,
                })
                async for kind, payload in _run_speaker_turn(
                    user_id=user_id, conversation_id=conversation_id,
                    content=_summarize_directive(moderator.name), attachment_ids=[],
                    member_cfg=member_cfg, speaker=speaker_label,
                    speaker_member_id=moderator.id, roster=roster, first_round=False,
                    source=source, tools_enabled=bool(rt_ctx.get("tools_enabled")),
                    allowed_tools=rt_ctx.get("allowed_tools"),
                    workspace=rt_ctx.get("workspace") or "", inject_mention=False,
                ):
                    if kind == "abort":
                        yield payload
                        return
                    if kind == "frame":
                        yield payload
                state["phase"] = "done"
                state["summarized"] = True
                conv.roundtable_state = json.dumps(state, ensure_ascii=False)
                await session.commit()
                yield _sse("round_end", {"speaker": speaker_label, "round": rnd,
                                          "mentioned": [], "summary": True})
                yield _sse("roundtable_done", {"conversation_id": conversation_id})
                return

            # phase == discuss
            rounds_used = int(state.get("rounds_used") or 0)
            if max_rounds and rounds_used >= max_rounds:
                state["phase"] = "summarizing" if cfg.moderator_member_id else "done"
                conv.roundtable_state = json.dumps(state, ensure_ascii=False)
                await session.commit()
                continue

            if relay == "order":
                cursor = int(state.get("order_cursor") or 0)
                name = members[cursor % len(members)].name
                focus = ""
                state["order_cursor"] = cursor + 1
                inject_mention = False
                directive = _order_directive(name)
            else:
                if not state.get("pending"):
                    state["phase"] = "summarizing" if cfg.moderator_member_id else "done"
                    conv.roundtable_state = json.dumps(state, ensure_ascii=False)
                    await session.commit()
                    continue
                picked = _pick_next(state, active_names)
                if picked is None:
                    state["phase"] = "summarizing" if cfg.moderator_member_id else "done"
                    conv.roundtable_state = json.dumps(state, ensure_ascii=False)
                    await session.commit()
                    continue
                name, focus = picked
                inject_mention = True
                directive = _round_directive(name, focus)

            member = by_name[name]
            resolve = await async_resolve_member(
                {"session": session, "user": user, "roundtable_id": cfg.id,
                 "member_id": member.id}
            )
            if resolve is None:
                conv.roundtable_state = json.dumps(state, ensure_ascii=False)
                await session.commit()
                continue
            member_cfg = resolve["config"]
            rt_ctx = resolve["roundtable"]
            rnd = rounds_used + 1
            _CURRENT_ROUND[0] = rnd
            first_round = not state.get("topic_saved")
            turn_content = topic if first_round else directive
            conv.roundtable_state = json.dumps(state, ensure_ascii=False)
            await session.commit()

        yield _sse("round_start", {
            "speaker": name, "speaker_member_id": member.id, "round": rnd,
            "color": member.color, "total": max_rounds, "mode": mode,
            "relay": relay, "summary": False,
        })
        mentions: list[dict] = []
        final_text = ""
        turn_error_msg = ""
        async for kind, payload in _run_speaker_turn(
            user_id=user_id, conversation_id=conversation_id, content=turn_content,
            attachment_ids=attachment_ids if first_round else [], member_cfg=member_cfg,
            speaker=name, speaker_member_id=member.id, roster=roster,
            first_round=first_round, source=source,
            tools_enabled=bool(rt_ctx.get("tools_enabled")),
            allowed_tools=rt_ctx.get("allowed_tools"),
            workspace=rt_ctx.get("workspace") or "", inject_mention=inject_mention,
        ):
            if kind == "abort":
                try:
                    turn_error_msg = json.loads(payload.split("data:", 1)[1].strip()).get("error", "")
                except (ValueError, TypeError, IndexError):
                    turn_error_msg = "发言失败"
                break
            if kind == "final":
                mentions = payload["mentions"]
                final_text = payload.get("final", "") or ""
            elif kind == "frame":
                yield payload

        if turn_error_msg:
            # 单个成员本轮失败：内联提示后继续，不打断整场
            yield _sse("text_delta", {
                "text": f"（{name} 本轮发言失败：{turn_error_msg}）",
                "speaker": name, "speaker_member_id": member.id, "round": rnd,
            })
            error_streak += 1
            if error_streak >= len(members) + 2:
                yield _sse("error", {
                    "error": "多位成员连续发言失败，已停止本场圆桌。请用“测试该模型”检查各成员模型配置。"
                })
                return
        else:
            error_streak = 0
            # 点名工具未被成功调用时，按正文 @成员名 兜底识别
            if relay == "mention" and not mentions:
                mentions = _extract_mentions(final_text, [r["name"] for r in roster], exclude=name)

        async with AsyncSessionLocal() as session:
            conv = await session.get(AgentConversation, conversation_id)
            state = _load(conv.roundtable_state)
            state["topic_saved"] = True
            state["rounds_used"] = int(state.get("rounds_used") or 0) + 1
            counts = state.setdefault("counts", {})
            counts[name] = int(counts.get(name) or 0) + 1
            if relay == "mention":
                new_pending = []
                for item in mentions:
                    target = item.get("name")
                    if not target or target not in active_names or target == name:
                        continue
                    new_pending.append({"name": target, "focus": item.get("focus", "")})
                if new_pending:
                    state["pending"] = (state.get("pending") or []) + new_pending
            conv.roundtable_state = json.dumps(state, ensure_ascii=False)
            await session.commit()

        yield _sse("round_end", {"speaker": name, "round": rnd,
                                 "mentioned": [m.get("name") for m in mentions]})

        if mode == "step":
            yield _sse("round_wait", {"conversation_id": conversation_id,
                                       "rounds_used": int(state.get("rounds_used") or 0)})
            return
