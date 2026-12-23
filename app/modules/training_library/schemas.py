"""健身动作库 schemas：新建 / 更新入参校验。

`user_id`、`source`、时间字段不接受外部传入；页面与 AI 写工具共用同一套字段边界。
管理员接口额外允许维护 `images`（官方动作图片 key 数组，最多 6 张）。
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.training_library.media import validate_key
from app.modules.training_library.models import (
    ALIAS_MAX_LEN,
    BODY_PARTS,
    CATEGORIES,
    EQUIPMENT_MAX_LEN,
    MAX_IMAGES,
    MOVEMENT_PATTERNS,
    NAME_MAX_LEN,
    TARGET_MUSCLES_MAX_LEN,
    TEXT_MAX_LEN,
)

CATEGORY_LITERAL = Literal[tuple(CATEGORIES)]  # type: ignore[valid-type]
BODY_PART_LITERAL = Literal[tuple(BODY_PARTS)]  # type: ignore[valid-type]
MOVEMENT_PATTERN_LITERAL = Literal[("", *MOVEMENT_PATTERNS)]  # type: ignore[valid-type]

_TEXT_FIELDS = (
    "name",
    "alias",
    "body_part",
    "movement_pattern",
    "target_muscles",
    "equipment",
    "steps",
    "cues",
    "common_mistakes",
    "alternatives",
    "notes",
)


def _clean_image_keys(keys: list[str]) -> list[str]:
    if len(keys) > MAX_IMAGES:
        raise ValueError(f"最多 {MAX_IMAGES} 张图片")
    cleaned: list[str] = []
    seen: set[str] = set()
    for key in keys:
        text = (key or "").strip()
        try:
            validate_key(text)
        except ValueError:
            raise ValueError("图片 key 不合法") from None
        if text in seen:
            continue
        seen.add(text)
        cleaned.append(text)
    return cleaned


class TrainingLibraryCreate(BaseModel):
    """新建动作库条目：名称、分类、部位必填，其余可空；默认启用。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=NAME_MAX_LEN, description="动作名称")
    alias: str = Field(default="", max_length=ALIAS_MAX_LEN, description="别名 / 英文名，可空")
    category: CATEGORY_LITERAL = Field(default="力量", description="分类：力量 / 有氧 / 拉伸与灵活性")
    body_part: BODY_PART_LITERAL = Field(description="主要部位")
    movement_pattern: MOVEMENT_PATTERN_LITERAL = Field(default="", description="动作模式，可空")
    target_muscles: str = Field(default="", max_length=TARGET_MUSCLES_MAX_LEN, description="目标肌群")
    equipment: str = Field(default="", max_length=EQUIPMENT_MAX_LEN, description="所需器械")
    steps: str = Field(default="", max_length=TEXT_MAX_LEN, description="动作步骤")
    cues: str = Field(default="", max_length=TEXT_MAX_LEN, description="关键要点")
    common_mistakes: str = Field(default="", max_length=TEXT_MAX_LEN, description="常见错误")
    alternatives: str = Field(default="", max_length=TEXT_MAX_LEN, description="替代方案")
    notes: str = Field(default="", max_length=TEXT_MAX_LEN, description="备注 / 适用场景")
    enabled: bool = Field(default=True, description="是否启用，默认启用")

    @field_validator(*_TEXT_FIELDS)
    @classmethod
    def _strip_text(cls, value: str) -> str:
        return (value or "").strip()


class TrainingLibraryUpdate(BaseModel):
    """更新动作库条目：只更新传入的字段，至少传一个字段。

    官方动作只接受 `enabled` / `favorited`（个人状态），其他字段由管理员接口维护。
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=NAME_MAX_LEN)
    alias: str | None = Field(default=None, max_length=ALIAS_MAX_LEN)
    category: CATEGORY_LITERAL | None = None
    body_part: BODY_PART_LITERAL | None = None
    movement_pattern: MOVEMENT_PATTERN_LITERAL | None = None
    target_muscles: str | None = Field(default=None, max_length=TARGET_MUSCLES_MAX_LEN)
    equipment: str | None = Field(default=None, max_length=EQUIPMENT_MAX_LEN)
    steps: str | None = Field(default=None, max_length=TEXT_MAX_LEN)
    cues: str | None = Field(default=None, max_length=TEXT_MAX_LEN)
    common_mistakes: str | None = Field(default=None, max_length=TEXT_MAX_LEN)
    alternatives: str | None = Field(default=None, max_length=TEXT_MAX_LEN)
    notes: str | None = Field(default=None, max_length=TEXT_MAX_LEN)
    enabled: bool | None = Field(default=None, description="是否启用（个人状态）")
    favorited: bool | None = Field(default=None, description="是否收藏（个人状态）")

    @field_validator(*_TEXT_FIELDS)
    @classmethod
    def _strip_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()

    @model_validator(mode="after")
    def _require_change(self) -> "TrainingLibraryUpdate":
        if not self.model_fields_set:
            raise ValueError("至少提供一个要修改的字段")
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} 不能为 null")
        return self


class AdminTrainingLibraryCreate(TrainingLibraryCreate):
    """管理员新建官方动作：在普通新建字段外可带图片 key 列表。"""

    images: list[str] = Field(default_factory=list, description="图片 key 列表，最多 6 张")

    @field_validator("images")
    @classmethod
    def _check_images(cls, value: list[str]) -> list[str]:
        return _clean_image_keys(value)


class AdminTrainingLibraryUpdate(TrainingLibraryUpdate):
    """管理员更新官方动作：可同时更新内容字段与图片列表。"""

    images: list[str] | None = Field(default=None, description="图片 key 列表，最多 6 张")

    @field_validator("images")
    @classmethod
    def _check_images(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return _clean_image_keys(value)