"""接口压力测试：隔离 SQLite + 本地 uvicorn，输出稳定性报告。

运行：
    cd backend
    ../.venv/bin/python scripts/api_stress.py

说明：
- 只访问本地临时实例，不连接真实 PostgreSQL / Redis / 外部服务；
- 以读接口为主，加入少量幂等写接口（子智能体 upsert、记忆文件覆盖写）；
- 统计 2xx 比例、4xx/5xx、传输异常与 P50/P95/P99 延迟。
"""

from __future__ import annotations

import asyncio
import json
import os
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
PORT = 8099
BASE = f"http://{HOST}:{PORT}"
LEVELS = (10, 30, 60, 100)
DURATION = 8.0


def _start_server(db_path: Path) -> subprocess.Popen:
    env = dict(os.environ)
    env.update(
        {
            "DATABASE_URL": f"sqlite+aiosqlite:///{db_path}",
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


def _wait_health(timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            response = httpx.get(f"{BASE}/api/health", timeout=1.0)
            if response.status_code == 200:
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
    token = response.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def _prepare(client: httpx.AsyncClient, headers: dict[str, str]) -> None:
    await client.post(
        "/api/agent/subagents",
        json={
            "name": "stress_agent",
            "description": "压力测试",
            "system_prompt": "你是压力测试助手",
            "tools": [],
        },
        headers=headers,
    )
    await client.put(
        "/api/agent/memory/files/stress.md",
        json={"content": "# stress\n"},
        headers=headers,
    )


REQUESTS: list[tuple[str, str, dict[str, Any] | None, dict[str, Any] | None]] = [
    ("GET", "/api/health", None, None),
    ("GET", "/api/auth/me", None, None),
    ("GET", "/api/tools/mine", None, None),
    ("GET", "/api/agent/config", None, None),
    ("GET", "/api/agent/conversations", None, None),
    ("GET", "/api/agent/subagents", None, None),
    ("GET", "/api/agent/scheduled-jobs", None, None),
    ("GET", "/api/agent/knowledge/libraries", None, None),
    ("GET", "/api/agent/a2a/peers", None, None),
    ("GET", "/api/agent/mcps", None, None),
    ("GET", "/api/agent/skills", None, None),
    ("GET", "/api/agent/memory", None, None),
    (
        "POST",
        "/api/agent/subagents",
        {
            "name": "stress_agent",
            "description": "压力测试",
            "system_prompt": "你是压力测试助手",
            "tools": [],
        },
        None,
    ),
    ("PUT", "/api/agent/memory/files/stress.md", {"content": "# stress\n"}, None),
]


def _select(index: int):
    return REQUESTS[index % len(REQUESTS)]


async def _run_level(level: int) -> dict[str, Any]:
    semaphore = asyncio.Semaphore(level)
    latencies: list[float] = []
    statuses: dict[int, int] = {}
    errors: list[str] = []
    stop = time.perf_counter() + DURATION
    counter = {"value": 0}

    async with httpx.AsyncClient(base_url=BASE, timeout=20.0) as client:
        headers = await _login(client)
        await _prepare(client, headers)

        async def worker(worker_id: int) -> None:
            while time.perf_counter() < stop:
                async with semaphore:
                    index = counter["value"]
                    counter["value"] += 1
                method, path, body, _ = _select(index + worker_id)
                start = time.perf_counter()
                try:
                    response = await client.request(
                        method, path, json=body, headers=headers
                    )
                    latencies.append((time.perf_counter() - start) * 1000)
                    statuses[response.status_code] = statuses.get(response.status_code, 0) + 1
                    if response.status_code >= 500:
                        errors.append(f"{method} {path} -> {response.status_code}")
                except Exception as exc:  # noqa: BLE001
                    latencies.append((time.perf_counter() - start) * 1000)
                    errors.append(f"{method} {path} -> {type(exc).__name__}: {exc}")

        await asyncio.gather(*(worker(i) for i in range(level)))

    total = sum(statuses.values()) + len(errors)
    ok = statuses.get(200, 0)
    sorted_lat = sorted(latencies)

    def percentile(p: float) -> float:
        if not sorted_lat:
            return 0.0
        index = min(len(sorted_lat) - 1, int(len(sorted_lat) * p))
        return round(sorted_lat[index], 2)

    return {
        "concurrency": level,
        "duration_seconds": DURATION,
        "requests": total,
        "success": ok,
        "success_rate": round(ok / total * 100, 2) if total else 0,
        "status_counts": {str(k): v for k, v in sorted(statuses.items())},
        "transport_errors": len(errors),
        "error_samples": errors[:10],
        "latency_ms": {
            "avg": round(statistics.mean(sorted_lat), 2) if sorted_lat else 0,
            "p50": percentile(0.50),
            "p95": percentile(0.95),
            "p99": percentile(0.99),
            "max": round(sorted_lat[-1], 2) if sorted_lat else 0,
        },
    }


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="agent_scope_stress_") as tmp:
        db_path = Path(tmp) / "stress.db"
        server = _start_server(db_path)
        try:
            _wait_health()
            results = [asyncio.run(_run_level(level)) for level in LEVELS]
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()

    report = {
        "base_url": BASE,
        "levels": results,
        "unstable": any(
            item["transport_errors"]
            or any(int(code) >= 500 for code in item["status_counts"])
            or item["success_rate"] < 99.9
            for item in results
        ),
    }
    out = ROOT / "doc" / "api_stress_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# 接口压力测试报告",
        "",
        "- 环境：隔离 SQLite + 本地 uvicorn",
        "- 每档持续时间：8 秒",
        "- 接口：健康检查、鉴权、工具权限、Agent 配置、会话、子智能体、定时任务、知识库、A2A、MCP、Skills、记忆，以及少量幂等写",
        "",
        "| 并发 | 请求数 | 成功率 | 2xx | 4xx | 5xx | 传输异常 | P50(ms) | P95(ms) | P99(ms) | Max(ms) |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for item in results:
        counts = item["status_counts"]
        line = (
            f"| {item['concurrency']} | {item['requests']} | {item['success_rate']}% | "
            f"{counts.get('200', 0)} | "
            f"{sum(v for k, v in counts.items() if k.startswith('4'))} | "
            f"{sum(v for k, v in counts.items() if k.startswith('5'))} | "
            f"{item['transport_errors']} | {item['latency_ms']['p50']} | "
            f"{item['latency_ms']['p95']} | {item['latency_ms']['p99']} | "
            f"{item['latency_ms']['max']} |"
        )
        lines.append(line)
    lines.extend(["", f"结论：{'不稳定' if report['unstable'] else '稳定'}", ""])
    (ROOT / "doc" / "压力测试报告.md").write_text("\n".join(lines), encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["unstable"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
