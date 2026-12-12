"""认证请求模型。"""

from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    username: str = Field(min_length=2, max_length=50)
    nickname: str | None = Field(default=None, max_length=100)
    password: str = Field(min_length=6, max_length=64)
    email: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    tenant_name: str | None = Field(default=None, max_length=120)


class LoginIn(BaseModel):
    account: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=64)


class LoginSelectIn(BaseModel):
    selection_token: str
    tenant_id: str | None = None


class RefreshIn(BaseModel):
    refresh_token: str


class ChangePasswordIn(BaseModel):
    old_password: str
    new_password: str = Field(min_length=6, max_length=64)
