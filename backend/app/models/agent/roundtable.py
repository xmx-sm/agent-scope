"""圆桌论坛配置、成员与可复用模型预设模型。"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.common import new_id, utc_now


class ModelPreset(Base):
    """可复用的模型预设（供应商 + 模型 + 参数），供圆桌成员等处引用。"""

    __tablename__ = "model_presets"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_model_preset_user_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    provider: Mapped[str] = mapped_column(String(60), nullable=False, default="openai-compatible")
    base_url: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    api_key: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    model: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    temperature: Mapped[float] = mapped_column(Float, nullable=False, default=0.7)
    max_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=4096)
    context_window: Mapped[int] = mapped_column(Integer, nullable=False, default=131072)
    stream: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    think: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    thinking_budget: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reasoning_effort: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class RoundtableConfig(Base):
    __tablename__ = "roundtable_configs"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_roundtable_user_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False, default="圆桌论坛")
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_rounds: Mapped[int] = mapped_column(Integer, nullable=False, default=8)  # 0 = 无限
    relay: Mapped[str] = mapped_column(String(10), nullable=False, default="mention")  # mention | order
    auto_start: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)  # 进入即由主持人开场
    moderator_member_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    workspace_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    workspace_path: Mapped[str] = mapped_column(String(1000), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class RoundtableMember(Base):
    __tablename__ = "roundtable_members"
    __table_args__ = (UniqueConstraint("roundtable_id", "name", name="uq_roundtable_member_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    roundtable_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("roundtable_configs.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    llm_config: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    color: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    model_source: Mapped[str] = mapped_column(String(10), nullable=False, default="own")  # system|own|custom|preset
    preset_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    tools_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    allowed_tools: Mapped[str] = mapped_column(Text, nullable=False, default="[]")  # JSON: ["group:tool", ...] 或 ["group"]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
