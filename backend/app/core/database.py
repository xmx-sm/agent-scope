"""数据库连接与建表。"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import text

from app.core.config import settings


class Base(DeclarativeBase):
    pass


engine_options: dict = {"echo": False, "pool_pre_ping": True}
if settings.database_url.startswith("postgresql"):
    engine_options.update(
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_recycle=settings.db_pool_recycle,
    )
engine = create_async_engine(settings.database_url, **engine_options)
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def init_db() -> None:
    """导入全部模型并建表（存量表不会自动补列，新增列需手工 ALTER）。"""
    from app import models  # noqa: F401  确保模型注册到 Base.metadata

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # create_all 不会给存量表补列：这里做已知列的幂等迁移
        if conn.dialect.name == "postgresql":
            await conn.execute(
                text("ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar VARCHAR(500)")
            )
            await conn.execute(
                text(
                    "ALTER TABLE users ADD COLUMN IF NOT EXISTS "
                    "token_version INTEGER NOT NULL DEFAULT 0"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE menus ADD COLUMN IF NOT EXISTS "
                    "leader_only BOOLEAN NOT NULL DEFAULT FALSE"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE user_tool_permissions ADD COLUMN IF NOT EXISTS "
                    "require_approval BOOLEAN NOT NULL DEFAULT FALSE"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE user_tool_permissions ADD COLUMN IF NOT EXISTS "
                    "approval_status VARCHAR(20) NOT NULL DEFAULT 'approved'"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE user_agent_configs ADD COLUMN IF NOT EXISTS "
                    "think BOOLEAN NOT NULL DEFAULT FALSE"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE user_agent_configs ADD COLUMN IF NOT EXISTS "
                    "thinking_budget INTEGER NOT NULL DEFAULT 0"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE user_agent_configs ADD COLUMN IF NOT EXISTS "
                    "reasoning_effort VARCHAR(20) NOT NULL DEFAULT 'medium'"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE agent_messages ADD COLUMN IF NOT EXISTS "
                    "cache_input_tokens INTEGER NOT NULL DEFAULT 0"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE agent_messages ADD COLUMN IF NOT EXISTS "
                    "attachments TEXT NOT NULL DEFAULT '[]'"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE user_agent_configs ADD COLUMN IF NOT EXISTS "
                    "memory_enabled BOOLEAN NOT NULL DEFAULT FALSE"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE user_agent_configs ADD COLUMN IF NOT EXISTS "
                    "memory_configured BOOLEAN NOT NULL DEFAULT FALSE"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE vector_documents ADD COLUMN IF NOT EXISTS "
                    "parse_requested BOOLEAN NOT NULL DEFAULT FALSE"
                )
            )
            for column, ddl in (
                ("auto_parse", "BOOLEAN NOT NULL DEFAULT FALSE"),
                ("parse_interval", "INTEGER NOT NULL DEFAULT 300"),
                ("last_scan_at", "TIMESTAMPTZ"),
            ):
                await conn.execute(
                    text(
                        f"ALTER TABLE vector_libraries ADD COLUMN IF NOT EXISTS "
                        f"{column} {ddl}"
                    )
                )
            for column, ddl in (
                ("origin", "VARCHAR(20)"),
                ("super_agent_id", "VARCHAR(36)"),
                ("super_agent_member_id", "VARCHAR(36)"),
                ("parent_conversation_id", "VARCHAR(36)"),
                ("roundtable_id", "VARCHAR(36)"),
                ("roundtable_state", "TEXT NOT NULL DEFAULT '{}'"),
            ):
                await conn.execute(
                    text(
                        f"ALTER TABLE agent_conversations ADD COLUMN IF NOT EXISTS "
                        f"{column} {ddl}"
                    )
                )
            for column, ddl in (
                ("speaker", "VARCHAR(100)"),
                ("speaker_member_id", "VARCHAR(36)"),
            ):
                await conn.execute(
                    text(
                        f"ALTER TABLE agent_messages ADD COLUMN IF NOT EXISTS "
                        f"{column} {ddl}"
                    )
                )
            await conn.execute(
                text(
                    "ALTER TABLE user_subagents ADD COLUMN IF NOT EXISTS "
                    "llm_config TEXT NOT NULL DEFAULT '{}'"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE user_subagents ADD COLUMN IF NOT EXISTS "
                    "memory_enabled BOOLEAN NOT NULL DEFAULT TRUE"
                )
            )
            for column, ddl in (
                ("tags", "TEXT NOT NULL DEFAULT '[]'"),
                ("use_count", "INTEGER NOT NULL DEFAULT 0"),
                ("last_used_at", "TIMESTAMPTZ"),
                ("ephemeral", "BOOLEAN NOT NULL DEFAULT FALSE"),
                ("expires_at", "TIMESTAMPTZ"),
            ):
                await conn.execute(
                    text(
                        f"ALTER TABLE user_subagents ADD COLUMN IF NOT EXISTS "
                        f"{column} {ddl}"
                    )
                )
            for table in (
                "user_subagents",
                "user_agent_configs",
                "user_tool_configs",
                "user_scheduled_jobs",
                "a2a_peers",
                "user_skills",
                "user_mcps",
                "vector_libraries",
            ):
                await conn.execute(
                    text(
                        f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS "
                        "source VARCHAR(20) NOT NULL DEFAULT 'user'"
                    )
                )
            await conn.execute(
                text(
                    "ALTER TABLE a2a_peers ADD COLUMN IF NOT EXISTS "
                    "protocol_config TEXT NOT NULL DEFAULT '{}'"
                )
            )
            for column, ddl in (
                ("relay", "VARCHAR(10) NOT NULL DEFAULT 'mention'"),
                ("auto_start", "BOOLEAN NOT NULL DEFAULT FALSE"),
                ("workspace_enabled", "BOOLEAN NOT NULL DEFAULT FALSE"),
                ("workspace_path", "VARCHAR(1000) NOT NULL DEFAULT ''"),
            ):
                await conn.execute(
                    text(
                        f"ALTER TABLE roundtable_configs ADD COLUMN IF NOT EXISTS "
                        f"{column} {ddl}"
                    )
                )
            for column, ddl in (
                ("model_source", "VARCHAR(10) NOT NULL DEFAULT 'own'"),
                ("preset_id", "VARCHAR(36)"),
                ("tools_enabled", "BOOLEAN NOT NULL DEFAULT FALSE"),
                ("allowed_tools", "TEXT NOT NULL DEFAULT '[]'"),
            ):
                await conn.execute(
                    text(
                        f"ALTER TABLE roundtable_members ADD COLUMN IF NOT EXISTS "
                        f"{column} {ddl}"
                    )
                )


async def close_db() -> None:
    await engine.dispose()
