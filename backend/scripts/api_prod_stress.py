"""生产/远端环境深度压测：x-world.site 子路径部署。

运行：
    cd backend
    STRESS_ACCOUNT=admin STRESS_PASSWORD=000000 \
      ../.venv/bin/python scripts/api_prod_stress.py

默认目标：
    API:  https://x-world.site/agent_scope/api
    前端: https://x-world.site/agent_scope/

安全策略：
- 读多写少，写压测只操作 stress_probe_* 临时资源，结束后清理；
- 任意档位出现 5xx / 传输异常立即停止后续加压；
- 不调用聊天流、TTS、模型、邮件、知识库检索等外部/长耗时接口。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import statistics
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_API = "https://x-world.site/agent_scope/api"
DEFAULT_FRONTEND = "https://x-world.site/agent_scope/"

READ_PATHS = [
    "/health",
    "/auth/me",
    "/tools/mine",
    "/agent/config",
    "/agent/conversations",
    "/agent/subagents",
    "/agent/scheduled-jobs",
    "/agent/knowledge/libraries",
    "/agent/a2a/peers",
    "/agent/mcps",
    "/agent/skills",
    "/agent/memory",
]

PROBE_AGENT = "stress_probe_auto"
PROBE_FILE = "stress_probe_auto.md"


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    index = min(len(values) - 1, int(len(values) * p))
    return round(values[index], 2)


async def _login(client: httpx.AsyncClient, account: str, password: str) -> dict[str, str]:
    response = await client.post(
        "/auth/login", json={"account": account, "password": password}
    )
    response.raise_for_status()
    token = response.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def _prepare(client: httpx.AsyncClient, headers: dict[str, str]) -> str | None:
    response = await client.post(
        "/agent/subagents",
        json={
            "name": PROBE_AGENT,
            "description": "生产压测探针，自动清理",
            "system_prompt": "压测探针",
            "tools": [],
            "tags": ["stress"],
        },
        headers=headers,
    )
    agent_id = None
    if response.status_code == 200:
        agent_id = response.json().get("data", {}).get("id")
    await client.put(
        f"/agent/memory/files/{PROBE_FILE}",
        json={"content": "# stress probe\n"},
        headers=headers,
    )
    return agent_id


async def _cleanup(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    agent_id: str | None,
) -> None:
    if agent_id:
        await client.delete(f"/agent/subagents/{agent_id}", headers=headers)
    await client.delete(f"/agent/memory/files/{PROBE_FILE}", headers=headers)


async def _run_phase(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    level: int,
    duration: float,
    write_ratio: float,
    frontend: str,
) -> dict[str, Any]:
    latencies: list[float] = []
    statuses: dict[int, int] = {}
    errors: list[str] = []
    stop = time.perf_counter() + duration
    counter = {"value": 0}

    async def worker(worker_id: int) -> None:
        while time.perf_counter() < stop:
            counter["value"] += 1
            write = random.random() < write_ratio
            start = time.perf_counter()
            try:
                if write:
                    if random.random() < 0.5:
                        response = await client.post(
                            "/agent/subagents",
                            json={
                                "name": PROBE_AGENT,
                                "description": "生产压测探针，自动清理",
                                "system_prompt": "压测探针",
                                "tools": [],
                                "tags": ["stress"],
                            },
                            headers=headers,
                        )
                    else:
                        response = await client.put(
                            f"/agent/memory/files/{PROBE_FILE}",
                            json={"content": "# stress probe\n" + ("x" * 2048)},
                            headers=headers,
                        )
                elif (counter["value"] + worker_id) % 20 == 0:
                    response = await client.get(frontend)
                else:
                    path = READ_PATHS[(counter["value"] + worker_id) % len(READ_PATHS)]
                    response = await client.get(path, headers=headers)
                latencies.append((time.perf_counter() - start) * 1000)
                statuses[response.status_code] = statuses.get(response.status_code, 0) + 1
                if response.status_code >= 500:
                    errors.append(
                        f"{response.request.method} {response.request.url.path} -> {response.status_code}"
                    )
            except Exception as exc:  # noqa: BLE001
                latencies.append((time.perf_counter() - start) * 1000)
                errors.append(f"{type(exc).__name__}: {exc}")

    await asyncio.gather(*(worker(i) for i in range(level)))
    total = sum(statuses.values()) + len(errors)
    ok = statuses.get(200, 0)
    sorted_lat = sorted(latencies)
    return {
        "concurrency": level,
        "duration_seconds": duration,
        "write_ratio": write_ratio,
        "requests": total,
        "rps": round(total / duration, 2),
        "success": ok,
        "success_rate": round(ok / total * 100, 2) if total else 0,
        "status_counts": {str(k): v for k, v in sorted(statuses.items())},
        "transport_errors": len(errors),
        "error_samples": errors[:10],
        "latency_ms": {
            "avg": round(statistics.mean(sorted_lat), 2) if sorted_lat else 0,
            "p50": _percentile(sorted_lat, 0.50),
            "p95": _percentile(sorted_lat, 0.95),
            "p99": _percentile(sorted_lat, 0.99),
            "max": round(sorted_lat[-1], 2) if sorted_lat else 0,
        },
    }


async def _run(args) -> dict[str, Any]:
    levels = [int(item) for item in args.levels.split(",") if item.strip()]
    async with httpx.AsyncClient(
        base_url=args.api.rstrip("/"),
        timeout=30.0,
        limits=httpx.Limits(max_connections=500, keepalive_expiry=2.0),
    ) as client:
        headers = await _login(client, args.account, args.password)
        agent_id = await _prepare(client, headers)
        phases: list[dict[str, Any]] = []
        try:
            for level in levels:
                phase = await _run_phase(
                    client, headers, level, args.duration, args.write_ratio, args.frontend
                )
                phases.append(phase)
                if phase["transport_errors"] or any(
                    int(code) >= 500 for code in phase["status_counts"]
                ):
                    break
            if args.write_burst > 0:
                phase = await _run_phase(
                    client, headers, args.write_burst, args.duration, 1.0, args.frontend
                )
                phases.append(phase)
        finally:
            await _cleanup(client, headers, agent_id)
    return {
        "api": args.api,
        "frontend": args.frontend,
        "levels": levels,
        "duration_seconds": args.duration,
        "write_burst_concurrency": args.write_burst,
        "phases": phases,
        "unstable": any(
            phase["transport_errors"]
            or any(int(code) >= 500 for code in phase["status_counts"])
            or phase["success_rate"] < 99.0
            for phase in phases
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default=os.environ.get("STRESS_API", DEFAULT_API))
    parser.add_argument(
        "--frontend", default=os.environ.get("STRESS_FRONTEND", DEFAULT_FRONTEND)
    )
    parser.add_argument("--account", default=os.environ.get("STRESS_ACCOUNT", "admin"))
    parser.add_argument(
        "--password", default=os.environ.get("STRESS_PASSWORD", "000000")
    )
    parser.add_argument("--levels", default="10,30,60,100,150,200")
    parser.add_argument("--duration", type=float, default=8.0)
    parser.add_argument("--write-ratio", type=float, default=0.05)
    parser.add_argument("--write-burst", type=int, default=30)
    parser.add_argument("--label", default=os.environ.get("STRESS_LABEL", ""))
    args = parser.parse_args()

    report = asyncio.run(_run(args))
    stamp = time.strftime("%Y%m%d_%H%M%S")
    label = args.label.strip()
    if not label:
        host = httpx.URL(args.api).host or "api"
        label = "mxhy" if "mxhy" in host else ("x-world" if "x-world" in host else host.split(".")[0])
    out = ROOT / "doc" / f"{label}_压力测试报告_{stamp}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# x-world.site 深度压力测试报告",
        "",
        f"- API：{report['api']}",
        f"- 前端：{report['frontend']}",
        f"- 每档时长：{report['duration_seconds']} 秒",
        f"- 写突发并发：{report['write_burst_concurrency']}",
        "",
        "| 并发 | 时长 | 写比例 | 请求数 | RPS | 成功率 | 4xx | 5xx | 传输异常 | P50 | P95 | P99 | Max |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for phase in report["phases"]:
        counts = phase["status_counts"]
        lines.append(
            f"| {phase['concurrency']} | {phase['duration_seconds']}s | "
            f"{int(phase['write_ratio'] * 100)}% | {phase['requests']} | {phase['rps']} | "
            f"{phase['success_rate']}% | "
            f"{sum(v for k, v in counts.items() if k.startswith('4'))} | "
            f"{sum(v for k, v in counts.items() if k.startswith('5'))} | "
            f"{phase['transport_errors']} | {phase['latency_ms']['p50']} | "
            f"{phase['latency_ms']['p95']} | {phase['latency_ms']['p99']} | "
            f"{phase['latency_ms']['max']} |"
        )
    lines.extend(["", f"结论：{'不稳定' if report['unstable'] else '稳定'}", ""])
    (ROOT / "doc" / f"{label}_压力测试报告_{stamp}.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["unstable"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
