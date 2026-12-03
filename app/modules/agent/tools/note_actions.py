"""随记受控写工具：修改已有便签 / 笔记。

边界由代码强制，不依赖提示词：
- user_id 从 RunnableConfig 注入，模型不可填；查询与写入都带 user_id 过滤，只能改自己的、未软删的随记；
- 只接受白名单字段（标题 / 摘要 / 正文 / 便签底色 / 置顶），`extra=forbid`，不接受 note_type、sort、user_id；
- 至少传一个要改的字段；只有标题 / 摘要 / 正文变化才触发向量重算（复用 notes service 的统一落库逻辑）；
- 笔记底色固定，传 color 直接拒绝；没有实际变化时返回 no_change，避免模型循环重复调用。
"""
from __future__ import annotations

from typing import Literal

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.exceptions import AppError
from app.modules.notes import service as notes_service
from app.modules.notes.models import (
    NOTE_COLORS,
    NOTE_TYPE_LABELS,
    NOTE_TYPE_STICKY,
    SUMMARY_MAX_LEN,
    TITLE_MAX_LEN,
)
from database import SessionLocal

CONTENT_MAX_LEN = 200_000
EDITABLE_FIELDS = ("title", "summary", "content", "color", "pinned")
FIELD_LABELS = {
    "title": "标题",
    "summary": "摘要",
    "content": "正文",
    "color": "底色",
    "pinned": "置顶",
}


class UpdateNoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_id: int = Field(ge=1, description="要修改的随记 id，先用 get_notes 查到")
    title: str | None = Field(default=None, max_length=TITLE_MAX_LEN, description="新标题，可空")
    summary: str | None = Field(default=None, max_length=SUMMARY_MAX_LEN,
                                description="新摘要，可空；传空串表示清空")
    content: str | None = Field(default=None, max_length=CONTENT_MAX_LEN,
                                description="新正文（Markdown 源码），可空；传空串表示清空")
    color: Literal[tuple(NOTE_COLORS)] | None = Field(
        default=None, description="便签底色，仅便签可改；笔记固定 paper"
    )
    pinned: bool | None = Field(default=None, description="是否置顶")

    @model_validator(mode="after")
    def _require_change(self) -> "UpdateNoteIn":
        if not (set(EDITABLE_FIELDS) & self.model_fields_set):
            raise ValueError("除 note_id 外至少提供一个要修改的字段")
        return self


def _user_id(config: RunnableConfig | None) -> int:
    uid = (config or {}).get("configurable", {}).get("user_id")
    if not uid:
        raise AppError(400, "缺少用户身份，无法修改随记")
    return uid


def update_note(db, user_id: int, payload: UpdateNoteIn) -> dict:
    """受控写核心逻辑：先校验归属与类型，再复用 notes service 的 update_note 落库。"""
    current = notes_service.get_note(db, user_id, payload.note_id)
    sent = sorted(field for field in payload.model_fields_set if field in EDITABLE_FIELDS)
    if "color" in sent and current["note_type"] != NOTE_TYPE_STICKY:
        raise AppError(400, "笔记底色固定，不能修改")

    desired = {
        "title": payload.title,
        "summary": payload.summary,
        "content": payload.content,
        "color": payload.color,
        "pinned": payload.pinned,
    }
    changed = []
    for field in sent:
        before = current.get(field)
        after = desired[field]
        if field == "title" and after is not None:
            after = after.strip()
        if field == "summary" and after == "":
            after = None
        if before != after:
            changed.append(field)

    label = NOTE_TYPE_LABELS.get(current["note_type"], "随记")
    title = (payload.title.strip() if payload.title is not None else current["title"]) or "无标题"
    if not changed:
        return {
            "ok": True,
            "status": "no_change",
            "note_id": current["id"],
            "note_type": current["note_type"],
            "title": current["title"],
            "changed": [],
            "summary": f"这条{label}已经是这个内容，未做改动。",
        }

    updated = notes_service.update_note(db, user_id, payload.note_id, payload)
    return {
        "ok": True,
        "status": "updated",
        "note_id": updated["id"],
        "note_type": updated["note_type"],
        "title": updated["title"],
        "summary_text": updated["summary"],
        "color": updated["color"],
        "pinned": updated["pinned"],
        "updated_at": updated["updated_at"],
        "changed": changed,
        "summary": (
            f"已修改{label}《{title}》的"
            + "、".join(FIELD_LABELS[field] for field in changed)
            + "。"
        ),
    }


async def _update_note(
    note_id: int,
    title: str | None = None,
    summary: str | None = None,
    content: str | None = None,
    color: str | None = None,
    pinned: bool | None = None,
    config: RunnableConfig = None,
) -> dict:
    user_id = _user_id(config)
    fields = {
        key: value
        for key, value in {
            "title": title,
            "summary": summary,
            "content": content,
            "color": color,
            "pinned": pinned,
        }.items()
        if value is not None
    }
    payload = UpdateNoteIn(note_id=note_id, **fields)
    with SessionLocal() as db:
        return update_note(db, user_id, payload)


update_note_tool = StructuredTool.from_function(
    coroutine=_update_note,
    name="update_note",
    description=(
        "修改用户已有的一条便签或笔记。先用 get_notes 拿到 note_id，再只传需要改的字段："
        "title / summary / content / color（仅便签）/ pinned。"
        "传空串表示清空摘要或正文；不要传 note_type、sort 或用户 id。"
        "仅在用户明确要求修改随记后调用，不要擅自改写用户的原文。"
    ),
    args_schema=UpdateNoteIn,
)
