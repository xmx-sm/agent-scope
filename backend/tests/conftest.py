"""测试全局环境：确保运行时引擎跟随各测试设置的 DATABASE_URL（SQLite），

不被 backend/.env 的 DB_APP_URL（生产应用角色）泄漏覆盖，避免测试连到真实库。
"""

import os

os.environ["DB_APP_URL"] = ""
# 测试强制 Redis 不可达：stream_manager / 限流走进程内回退，保证确定性与隔离。
os.environ["REDIS_HOST"] = "127.0.0.1"
os.environ["REDIS_PORT"] = "1"