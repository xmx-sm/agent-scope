"""深度接口压测：soak / spike / write burst。

运行：
    DATABASE_URL=... ../.venv/bin/python scripts/api_deep_stress.py

若 DATABASE_URL 未设置，会回退到临时 SQLite。建议用独立 PostgreSQL 测试库，
避免压测写入真实业务库。
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
PORT = 18098
BASE = f"http://{HOST}:{PORT}"

READS = [
    "/api/health",
    "/api/auth/me",
    "/api/tools/mine",
    "/api/agent/config",
    "/api/agent/conversations",
    "/api/agent/subagents",
    "/api/agent/scheduled-jobs",
    "/api/agent/knowledge/libraries",
    "/api/agent/a2a/peers",
    "/api/agent/mcps",
    "/api/agent/skills",
    "/api/agent/memory",
]

SCENARIOS = [
    {
        "name": "soak_100_45s",
        "phases": [(100, 45.0)],
        "write_ratio": 0.15,
    },
    {
        "name": "spike_50_150_300",
        "phases": [(50, 5.0), (150, 10.0), (300, 10.0), (50, 5.0)],
        "write_ratio": 0.15,
    },
    {
        "name": "write_burst_80_15s",
        "phases": [(80, 15.0)],
        "write_ratio": 1.0,
    },
]


def _database_url() -> str:
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    tmp = tempfile.NamedTemporaryFile(prefix="agent_scope_deep_", suffix=".db", delete=False)
    tmp.close()
    return f"sqlite+aiosqlite:///{tmp.name}"


def _start_server(db_url: str) -> subprocess.Popen:
    env = dict(os.environ)
    env.update(
        {
            "DATABASE_URL": db_url,
            "RATE_LIMIT_ENABLED": "false",
            "SEED_DEMO_USERS": "false",
            "HOST": HOST,
            "PORT": str(PORT),
            "PYTHONPATH": str(ROOT),
        }
    )
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            HOST,
            "--port",
            str(PORT),
            "--log-level",
            "warning",
        ],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _rss_mb(pid: int) -> float:
    try:
        import psutil

        return round(psutil.Process(pid).memory_info().rss / 1024 / 1024, 2)
    except Exception:  # noqa: BLE001
        return 0.0


def _wait_health(timeout: float = 60.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if httpx.get(f"{BASE}/api/health", timeout=1.0).status_code == 200:
                return
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.2)
    raise RuntimeError("后端未在限定时间内启动")


async def _login(client: httpx.AsyncClient) -> dict[str, str]:
    from app.core.config import settings

    response = await client.post(
        "/api/auth/login",
        json={
            "account": settings.seed_admin_username,
            "password": settings.seed_admin_password,
        },
    )
    response.raise_for_status()
    return {"Authorization": f"Bearer {response.json()['data']['access_token']}"}


async def _prepare(client: httpx.AsyncClient, headers: dict[str, str]) -> None:
    await client.post(
        "/api/agent/subagents",
        json={
            "name": "stress_agent",
            "description": "深度压测",
            "system_prompt": "你是深度压测助手",
            "tools": [],
        },
        headers=headers,
    )


async def _read(client, headers, path):
    return await client.get(path, headers=headers)


async def _write(client, headers, worker_id: int):
    if random.random() < 0.5:
        return await client.post(
            "/api/agent/subagents",
            json={
                "name": "stress_agent",
                "description": "深度压测",
                "system_prompt": "你是深度压测助手",
                "tools": [],
                "tags": ["stress"],
            },
            headers=headers,
        )
    content = "# deep stress\n" + ("x" * 8192)
    return await client.put(
        f"/api/agent/memory/files/stress_{worker_id}.md",
        json={"content": content},
        headers=headers,
    )


async def _run_phase(
    level: int,
    duration: float,
    write_ratio: float,
    server_pid: int,
) -> dict[str, Any]:
    latencies: list[float] = []
    statuses: dict[int, int] = {}
    errors: list[str] = []
    stop = time.perf_counter() + duration
    counter = {"value": 0}
    peak_rss = {"value": _rss_mb(server_pid)}

    async with httpx.AsyncClient(
        base_url=BASE,
        timeout=30.0,
        limits=httpx.Limits(max_connections=2000, keepalive_expiry=2.0),
    ) as client:
        headers = await _login(client)
        await _prepare(client, headers)

        async def monitor():
            while time.perf_counter() < stop:
                peak_rss["value"] = max(peak_rss["value"], _rss_mb(server_pid))
                await asyncio.sleep(0.5)

        async def worker(worker_id: int) -> None:
            while time.perf_counter() < stop:
                counter["value"] += 1
                start = time.perf_counter()
                try:
                    if random.random() < write_ratio:
                        response = await _write(client, headers, worker_id)
                    else:
                        path = READS[(counter["value"] + worker_id) % len(READS)]
                        response = await _read(client, headers, path)
                    latencies.append((time.perf_counter() - start) * 1000)
                    statuses[response.status_code] = statuses.get(response.status_code, 0) + 1
                    if response.status_code >= 500:
                        errors.append(f"{response.request.method} {response.request.url.path} -> {response.status_code}")
                except Exception as exc:  # noqa: BLE001
                    latencies.append((time.perf_counter() - start) * 1000)
                    errors.append(f"{type(exc).__name__}: {exc}")

        monitor_task = asyncio.create_task(monitor())
        await asyncio.gather(*(worker(i) for i in range(level)))
        monitor_task.cancel()
        await asyncio.gather(monitor_task, return_exceptions=True)

    total = sum(statuses.values()) + len(errors)
    ok = statuses.get(200, 0)
    sorted_lat = sorted(latencies)

    def pct(p: float) -> float:
        if not sorted_lat:
            return 0.0
        return round(sorted_lat[min(len(sorted_lat) - 1, int(len(sorted_lat) * p))], 2)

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
            "p50": pct(0.50),
            "p95": pct(0.95),
            "p99": pct(0.99),
            "max": round(sorted_lat[-1], 2) if sorted_lat else 0,
        },
        "peak_rss_mb": peak_rss["value"],
    }


def main() -> None:
    db_url = _database_url()
    server = _start_server(db_url)
    scenarios: list[dict[str, Any]] = []
    try:
        _wait_health()
        rss_start = _rss_mb(server.pid)
        for scenario in SCENARIOS:
            phases = []
            for level, duration in scenario["phases"]:
                phases.append(
                    asyncio.run(
                        _run_phase(
                            level, duration, scenario["write_ratio"], server.pid
                        )
                    )
                )
            scenarios.append(
                {
                    "name": scenario["name"],
                    "phases": phases,
                    "unstable": any(
                        phase["transport_errors"]
                        or any(int(code) >= 500 for code in phase["status_counts"])
                        or phase["success_rate"] < 99.5
                        for phase in phases
                    ),
                }
            )
        rss_end = _rss_mb(server.pid)
    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()

    report = {
        "database": "postgresql" if db_url.startswith("postgresql") else "sqlite",
        "rss_start_mb": rss_start,
        "rss_end_mb": rss_end,
        "rss_delta_mb": round(rss_end - rss_start, 2),
        "scenarios": scenarios,
        "unstable": any(item["unstable"] for item in scenarios),
    }
    out = ROOT / "doc" / "api_deep_stress_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# 深度接口压力测试报告",
        "",
        f"- 数据库：{report['database']}",
        f"- 服务 RSS：{rss_start} MB → {rss_end} MB（变化 {report['rss_delta_mb']} MB）",
        "",
        "| 场景 | 并发 | 时长 | 写比例 | 请求数 | RPS | 成功率 | 4xx | 5xx | 传输异常 | P50 | P95 | P99 | Max |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for scenario in scenarios:
        for phase in scenario["phases"]:
            counts = phase["status_counts"]
            lines.append(
                f"| {scenario['name']} | {phase['concurrency']} | {phase['duration_seconds']}s | "
                f"{int(phase['write_ratio'] * 100)}% | {phase['requests']} | {phase['rps']} | "
                f"{phase['success_rate']}% | "
                f"{sum(v for k, v in counts.items() if k.startswith('4'))} | "
                f"{sum(v for k, v in counts.items() if k.startswith('5'))} | "
                f"{phase['transport_errors']} | {phase['latency_ms']['p50']} | "
                f"{phase['latency_ms']['p95']} | {phase['latency_ms']['p99']} | "
                f"{phase['latency_ms']['max']} |"
            )
    lines.extend(["", f"结论：{'不稳定' if report['unstable'] else '稳定'}", ""])
    (ROOT / "doc" / "深度压力测试报告.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["unstable"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
