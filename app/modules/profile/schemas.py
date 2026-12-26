"""个人信息 schemas：基本资料更新 / 修改密码 / 健康档案逐题保存请求体。"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ProfileUpdateIn(BaseModel):
    display_name: str
    gender: str = ""
    age: str = ""


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str
    confirm_password: str


class AccountDeleteIn(BaseModel):
    mode: str
    current_password: str


class HealthProfileItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    set_id: str = Field(min_length=1, max_length=16, description="档案套 id")
    local_key: str = Field(
        max_length=64,
        pattern=r"^q[1-9]\d*$",
        description="套内题号 q1、q2...；页面题数不设上限",
    )
    answer: str = Field(default="", max_length=255, description="文本答案，可空")


class HealthProfileIn(BaseModel):
    """页面保存：按 (set_id, local_key) 逐题更新已存储档案，空串表示清空该题。"""

    model_config = ConfigDict(extra="forbid")

    items: list[HealthProfileItemIn] = Field(default_factory=list, max_length=200)


class HealthProfileQuestionIn(BaseModel):
    """页面新增/编辑弹窗中的一道题：问题、回答和内部排序字段一起提交。"""

    model_config = ConfigDict(extra="forbid")

    local_key: str = Field(
        max_length=64,
        pattern=r"^q[1-9]\d*$",
        description="套内题号 q1、q2...；页面题数不设上限",
    )
    aspect: str = Field(min_length=1, max_length=32, description="专项内方面")
    label: str = Field(min_length=1, max_length=48, description="问题标题")
    hint: str = Field(default="", max_length=120, description="填写提示，可空")
    placeholder: str = Field(default="", max_length=120, description="占位文案，可空")
    max_length: int = Field(default=200, ge=50, le=255, description="答案最大字数")
    answer: str = Field(default="", max_length=255, description="文本答案，可空")


class HealthProfileSetIn(BaseModel):
    """页面新增/编辑一整套专项：新增至少 1 题；编辑已有套时可为空数组（删除整套）。"""

    model_config = ConfigDict(extra="forbid")

    skill_key: str = Field(default="", max_length=64, description="专项 key；编辑已有套时可空")
    questions: list[HealthProfileQuestionIn] = Field(default_factory=list)


class HealthProfileTestIn(BaseModel):
    """开启一次档案专项测试会话：skill_key 指定专项，mode 指定首次测试或清空重测。"""

    model_config = ConfigDict(extra="forbid")

    skill_key: str = Field(min_length=1, max_length=64, description="专项 skill_key")
    mode: Literal["create", "retest"] = Field(
        default="create",
        description="create=空档案首次测试填写；retest=清空整套重新测试",
    )
