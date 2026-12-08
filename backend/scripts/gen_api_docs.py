"""根据 OpenAPI 与冒烟测试报告生成接口参考文档。

运行：
    cd backend
    ../.venv/bin/python scripts/gen_api_docs.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app  # noqa: E402

DOC = Path(__file__).resolve().parents[1] / "doc"
REPORT = DOC / "api_smoke_report.json"
OUT = DOC / "接口参考.md"


def resolve(schema: dict, root: dict, seen: set[str] | None = None) -> dict:
    if not isinstance(schema, dict):
        return {}
    if "$ref" in schema:
        name = schema["$ref"].rsplit("/", 1)[-1]
        seen = seen or set()
        if name in seen:
            return {"type": "object"}
        seen.add(name)
        return resolve(
            root.get("components", {}).get("schemas", {}).get(name, {}), root, seen
        )
    for key in ("allOf", "oneOf", "anyOf"):
        if schema.get(key):
            return resolve(schema[key][0], root, seen)
    return schema


def type_name(schema: dict, root: dict) -> str:
    schema = resolve(schema, root)
    if "enum" in schema:
        return "enum(" + ", ".join(str(x) for x in schema["enum"]) + ")"
    typ = schema.get("type")
    if typ == "array":
        item = type_name(schema.get("items") or {}, root)
        return f"array<{item}>"
    if typ:
        return str(typ)
    if "properties" in schema:
        return "object"
    return "any"


def field_rows(schema: dict, root: dict, prefix: str = "") -> list[str]:
    schema = resolve(schema, root)
    if schema.get("type") == "array":
        return field_rows(schema.get("items") or {}, root, prefix + "[]")
    props = schema.get("properties") or {}
    if not props:
        return []
    required = set(schema.get("required") or [])
    rows = []
    for name, sub in props.items():
        raw = resolve(sub, root)
        key = f"{prefix}.{name}" if prefix else name
        rows.append(
            "| `{}` | {} | {} | {} |".format(
                key,
                type_name(raw, root),
                "是" if name in required else "否",
                str(raw.get("description") or "").replace("|", "\\|"),
            )
        )
        if raw.get("type") == "object" and raw.get("properties"):
            rows.extend(field_rows(raw, root, key))
        elif raw.get("type") == "array":
            item = resolve(raw.get("items") or {}, root)
            if item.get("type") == "object" and item.get("properties"):
                rows.extend(field_rows(item, root, key + "[]"))
    return rows


def json_example(schema: dict, root: dict, seen: set[str] | None = None):
    schema = resolve(schema, root, seen)
    if "enum" in schema and schema["enum"]:
        return schema["enum"][0]
    if "default" in schema:
        return schema["default"]
    typ = schema.get("type")
    if typ == "object" or "properties" in schema:
        required = set(schema.get("required") or [])
        out = {}
        for name, sub in (schema.get("properties") or {}).items():
            if name in required:
                out[name] = json_example(sub, root, seen)
        return out
    if typ == "array":
        return []
    if typ in ("integer", "number"):
        return 0
    if typ == "boolean":
        return False
    return "string"


def main() -> None:
    schema = app.openapi()
    report = []
    if REPORT.is_file():
        report = json.loads(REPORT.read_text(encoding="utf-8"))
    observed = {(item["method"], item["path"]): item for item in report}

    lines = [
        "# 接口参考",
        "",
        "> 本文件由 `backend/scripts/gen_api_docs.py` 根据 OpenAPI 与 `api_smoke_report.json` 生成。",
        "> 接口实现或参数变更后，请先运行 `python scripts/api_smoke.py`，再重新生成本文件。",
        "",
        "## 统一约定",
        "",
        "- 基础前缀：`/api`",
        "- 鉴权：`Authorization: Bearer <access_token>`",
        "- 响应信封：`{\"code\": 200, \"data\": ..., \"msg\": \"success\"}`",
        "- HTTP 状态码与业务 `code` 一致（400/401/403/404/409/429/503）",
        "- 文档中的「观测结果」来自隔离 SQLite 环境的冒烟测试，只代表字段形状，不代表真实业务数据",
        "",
        "## 接口列表",
        "",
    ]

    grouped: dict[str, list[tuple[str, str, dict]]] = {}
    for path, item in schema.get("paths", {}).items():
        for method, op in item.items():
            if method not in ("get", "post", "put", "patch", "delete"):
                continue
            tag = (op.get("tags") or ["未分组"])[0]
            grouped.setdefault(tag, []).append((method.upper(), path, op))

    for tag in sorted(grouped):
        lines.extend([f"## {tag}", ""])
        for method, path, op in sorted(grouped[tag], key=lambda x: (x[1], x[0])):
            lines.extend([
                f"### {method} {path}",
                "",
                op.get("summary") or "",
                "",
                f"- 鉴权：{'需要登录' if op.get('security') else '公开'}",
            ])
            params = op.get("parameters") or []
            path_params = [p for p in params if p.get("in") == "path"]
            query_params = [p for p in params if p.get("in") == "query"]
            if path_params:
                lines.extend(["", "路径参数：", "", "| 参数 | 类型 | 必填 | 说明 |", "|---|---|---|---|"])
                for param in path_params:
                    sub = resolve(param.get("schema") or {}, schema)
                    lines.append(
                        f"| `{param['name']}` | {type_name(sub, schema)} | 是 | "
                        f"{str(param.get('description') or '').replace('|', '\\|')} |"
                    )
            if query_params:
                lines.extend(["", "查询参数：", "", "| 参数 | 类型 | 必填 | 说明 |", "|---|---|---|---|"])
                for param in query_params:
                    sub = resolve(param.get("schema") or {}, schema)
                    lines.append(
                        f"| `{param['name']}` | {type_name(sub, schema)} | "
                        f"{'是' if param.get('required') else '否'} | "
                        f"{str(param.get('description') or '').replace('|', '\\|')} |"
                    )
            content = (op.get("requestBody") or {}).get("content") or {}
            if "application/json" in content:
                body_schema = content["application/json"].get("schema") or {}
                rows = field_rows(body_schema, schema)
                lines.extend(["", "请求体：", ""])
                if rows:
                    lines.extend(["| 字段 | 类型 | 必填 | 说明 |", "|---|---|---|---|"])
                    lines.extend(rows)
                else:
                    lines.append("无固定字段。")
                lines.extend(["", "请求示例：", "", "```json"])
                lines.append(json.dumps(json_example(body_schema, schema), ensure_ascii=False, indent=2))
                lines.extend(["```"])
            elif content:
                lines.extend(["", "请求体：`multipart/form-data` 或二进制上传。"])

            lines.extend([
                "",
                "响应：统一信封 `{code, data, msg}`；`data` 形状如下。",
                "",
            ])
            item_observed = observed.get((method, path))
            if item_observed is None:
                lines.append("未在冒烟测试中调用。")
            elif item_observed.get("status") == "skipped":
                lines.append(f"冒烟测试跳过：{item_observed.get('reason')}。")
            else:
                lines.append(
                    f"- 观测 HTTP：`{item_observed.get('status_code')}`，业务 `code`：`{item_observed.get('code')}`"
                )
                data = item_observed.get("data") or {}
                if data.get("type") == "object":
                    keys = ", ".join(f"`{k}`" for k in data.get("keys", [])) or "空对象"
                    lines.append(f"- `data` 字段：{keys}")
                elif data.get("type") == "array":
                    keys = ", ".join(f"`{k}`" for k in data.get("item_keys", [])) or "标量数组"
                    lines.append(
                        f"- `data` 数组，长度 `{data.get('length')}`；元素字段：{keys}"
                    )
                else:
                    lines.append(f"- `data` 类型：`{data.get('type')}`")
                if item_observed.get("msg"):
                    lines.append(f"- 观测 `msg`：`{item_observed['msg']}`")
            lines.append("")

    OUT.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print(f"生成 {OUT}，接口 {sum(len(v) for v in grouped.values())} 个")


if __name__ == "__main__":
    main()
