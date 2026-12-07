"""圆桌论坛请求模型。"""

from pydantic import BaseModel, Field


class RoundtableSaveIn(BaseModel):
    id: str | None = None
    name: str = "圆桌论坛"
    description: str = ""
    enabled: bool = False
    max_rounds: int = 8
    moderator_member_id: str | None = None
    members: list[dict] = Field(default_factory=list)


class RoundtableConversationIn(BaseModel):
    roundtable_id: str
    title: str | None = None


class RoundtableStreamIn(BaseModel):
    conversation_id: str
    content: str = Field(min_length=1, max_length=100000)
    attachment_ids: list[str] = Field(default_factory=list)
    max_rounds: int | None = None
    mode: str = "auto"  # auto / step
