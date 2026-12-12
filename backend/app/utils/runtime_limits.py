"""动态并发名额：Redis 全局计数（跨 worker 共享），Redis 不可用时回退进程内。

限制只影响新准入，不终止存量任务。计数 key 带 TTL 兜底，worker 崩溃时名额最终释放。
"""

import asyncio
from contextlib import asynccontextmanager

from app.core.deps import ApiError
from app.utils.redis_util import async_get_redis_client
from app.utils.runtime_config import async_get_runtime_config

_active: dict[str, int] = {}
_lock = asyncio.Lock()
_SLOT_TTL = 1800

_ACQUIRE_LUA = """
local cur = tonumber(redis.call('GET', KEYS[1]) or '0')
if cur >= tonumber(ARGV[1]) then return -1 end
cur = redis.call('INCR', KEYS[1])
redis.call('EXPIRE', KEYS[1], ARGV[2])
return cur
"""

_RELEASE_LUA = """
local cur = tonumber(redis.call('GET', KEYS[1]) or '0')
if cur <= 1 then redis.call('DEL', KEYS[1]) return 0 end
return redis.call('DECR', KEYS[1])
"""


def _slot_key(name: str) -> str:
    return f"rt:slot:{name}"


async def acquire_runtime_slot(name: str, config_key: str, default: int, message: str) -> None:
    config = await async_get_runtime_config()
    limit = max(1, int(config.get(config_key, default)))
    redis = await async_get_redis_client()
    if redis is not None:
        result = await redis.eval(_ACQUIRE_LUA, 1, _slot_key(name), limit, _SLOT_TTL)
        if int(result) == -1:
            raise ApiError(message, code=429)
        return
    async with _lock:
        if _active.get(name, 0) >= limit:
            raise ApiError(message, code=429)
        _active[name] = _active.get(name, 0) + 1


def release_runtime_slot(name: str) -> None:
    # Redis 路径异步释放：调度到事件循环，不阻塞调用方（生成器 finally 同步调用）。
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop is not None:
        loop.create_task(_async_release(name))
    else:
        _local_release(name)


async def _async_release(name: str) -> None:
    redis = await async_get_redis_client()
    if redis is not None:
        await redis.eval(_RELEASE_LUA, 1, _slot_key(name))
        return
    _local_release(name)


def _local_release(name: str) -> None:
    current = _active.get(name, 0)
    if current <= 1:
        _active.pop(name, None)
    else:
        _active[name] = current - 1


@asynccontextmanager
async def runtime_slot(name: str, config_key: str, default: int, message: str):
    await acquire_runtime_slot(name, config_key, default, message)
    try:
        yield
    finally:
        release_runtime_slot(name)