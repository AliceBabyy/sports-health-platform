"""随记 schemas：新增 / 编辑入参、便签排序入参。

标题、摘要、正文长度与类型在这里校验；`user_id`、`deleted_at` 不接受外部传入。
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.notes.models import (
    NOTE_COLORS,
    NOTE_COLOR_PAPER,
    NOTE_TYPES,
    NOTE_TYPE_NOTE,
    SUMMARY_MAX_LEN,
    TITLE_MAX_LEN,
)


class NoteIn(BaseModel):
    """新增 / 编辑随记。type 决定是便签还是笔记；笔记标题必填，便签可空。"""

    model_config = ConfigDict(extra="forbid")

    note_type: Literal[tuple(NOTE_TYPES)] = NOTE_TYPE_NOTE  # type: ignore[valid-type]
    title: str | None = Field(default=None, max_length=TITLE_MAX_LEN)
    summary: str | None = Field(default=None, max_length=SUMMARY_MAX_LEN)
    content: str = Field(default="", max_length=200_000)
    color: Literal[tuple(NOTE_COLORS)] = NOTE_COLOR_PAPER  # type: ignore[valid-type]
    pinned: bool = False
    sort: int | None = Field(default=None, ge=-99_999, le=99_999)

    @field_validator("title", "summary")
    @classmethod
    def _strip_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()

    @field_validator("content")
    @classmethod
    def _strip_content(cls, value: str) -> str:
        return value or ""


class NoteSortIn(BaseModel):
    """便签拖拽排序：按 ids 顺序写 1..N。"""

    model_config = ConfigDict(extra="forbid")

    ids: list[int] = Field(min_length=1, max_length=200)
