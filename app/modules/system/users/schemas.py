"""系统用户管理：管理员查看、筛选、新建、编辑、启停、重置密码与删除用户账号的入参模型。"""
from pydantic import BaseModel, ConfigDict, Field


class UserCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(default="", max_length=64)
    password: str = Field(default="", max_length=128)
    display_name: str = Field(default="", max_length=64)
    gender: str | None = Field(default=None, max_length=8)
    age: int | None = None
    role: str = Field(default="普通用户", max_length=8)
    status: str = Field(default="启用", max_length=8)


class UserUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(default="", max_length=64)
    gender: str | None = Field(default=None, max_length=8)
    age: int | None = None
    role: str = Field(default="普通用户", max_length=8)
    status: str = Field(default="启用", max_length=8)


class UserStatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = Field(default="", max_length=8)


class ResetPasswordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(default="", max_length=128)