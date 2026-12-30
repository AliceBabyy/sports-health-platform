"""AI Agent schemas：会话创建/重命名、消息发送入参、技能管理入参。"""
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.modules.agent.models import TITLE_MAX_CHARS
from config import settings


def _normalize_images(images: list[int]) -> list[int]:
    """图片按 file_id 去重保序，并校验张数上限（归属与用途在 service 层查库校验）。"""
    cleaned: list[int] = []
    for file_id in images or []:
        if file_id <= 0:
            raise ValueError("图片参数不合法")
        if file_id not in cleaned:
            cleaned.append(file_id)
    if len(cleaned) > settings.agent_max_images:
        raise ValueError(f"最多附带 {settings.agent_max_images} 张图片")
    return cleaned


class _MessageImagesMixin(BaseModel):
    """会话消息的公共字段：文字可为空，images 为 /file/upload(purpose=chat_image) 返回的 file_id 列表。"""

    content: str = Field(default="", max_length=settings.agent_max_input_chars)
    images: list[int] = Field(default_factory=list)

    @field_validator("content")
    @classmethod
    def _strip_content(cls, value: str) -> str:
        return (value or "").strip()

    @field_validator("images")
    @classmethod
    def _clean_images(cls, value: list[int]) -> list[int]:
        return _normalize_images(value)

    @model_validator(mode="after")
    def _require_content_or_images(self):
        if not self.content and not self.images:
            raise ValueError("请输入内容或附带至少一张图片")
        return self


class ConversationIn(BaseModel):
    model_name: str | None = Field(default=None, max_length=64)
    persona_id: int | None = Field(default=None, ge=1)


class ConversationRenameIn(BaseModel):
    title: str = Field(min_length=1, max_length=TITLE_MAX_CHARS)


class ConversationPinIn(BaseModel):
    pinned: bool


class MessageIn(_MessageImagesMixin):
    client_msg_id: str = Field(min_length=1, max_length=64)
    model_name: str | None = Field(default=None, max_length=64)
    # 仅当本会话停在 ask_user 等待回答时有效：跳过该问题，按已有信息继续
    skip_ask: bool = False
    # 本轮的联网开关：只对本次生成生效，默认不联网
    web_search: bool = False


class AskUpdateIn(BaseModel):
    """回改本轮某一道已回答的中途提问：只替换该题的工具结果，不新增用户消息。"""
    ask_index: int = Field(ge=1, le=20)
    answer: str = Field(min_length=1, max_length=settings.agent_max_input_chars)


class RegenerateIn(BaseModel):
    client_msg_id: str = Field(min_length=1, max_length=64)
    model_name: str | None = Field(default=None, max_length=64)
    web_search: bool = False


class ContinueIn(BaseModel):
    """继续生成：最近一轮被用户中断时，从已输出的片段接着写。"""
    client_msg_id: str = Field(min_length=1, max_length=64)
    model_name: str | None = Field(default=None, max_length=64)
    web_search: bool = False


class EditIn(_MessageImagesMixin):
    """覆盖式编辑某条用户提问：原位换文案，其后内容全部作废并重新生成。

    `message_id` 为空时改最近一条（兼容首轮交互）；传了就按该条 HumanMessage 定位，
    可编辑任意历史轮次。`images` 是编辑后该条消息附带的完整图片列表（空表示去掉图片）。
    """
    client_msg_id: str = Field(min_length=1, max_length=64)
    message_id: str | None = Field(default=None, max_length=64)
    model_name: str | None = Field(default=None, max_length=64)
    web_search: bool = False


class SkillIn(BaseModel):
    name: str = Field(min_length=1, max_length=48)
    key: str = Field(min_length=1, max_length=48)
    slash_alias: str | None = Field(default=None, max_length=24)
    description: str = Field(default="", max_length=200)
    category: str = Field(default="custom", max_length=16)
    kind: Literal["prompt"] = "prompt"
    definition: dict[str, Any]


class SkillStatusIn(BaseModel):
    status: Literal["active", "disabled", "archived"]


class SkillTestIn(BaseModel):
    args: dict[str, Any] = Field(default_factory=dict)


class SkillValidateIn(BaseModel):
    kind: Literal["prompt"] | None = None
    definition: dict[str, Any] | None = None


class PersonaIn(BaseModel):
    name: str = Field(min_length=1, max_length=48)
    key: str = Field(min_length=1, max_length=48)
    description: str = Field(default="", max_length=200)
    definition: dict[str, Any]


class PersonaStatusIn(BaseModel):
    status: Literal["active", "disabled"]
