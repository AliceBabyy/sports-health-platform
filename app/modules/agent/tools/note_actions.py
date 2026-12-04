"""随记受控写工具：改元数据（update_note）与局部改正文（patch_note）。

边界由代码强制，不依赖提示词：
- user_id 从 RunnableConfig 注入，模型不可填；查询与写入都带 user_id 过滤，只能改自己的、未软删的随记；
- update_note 只收标题 / 摘要 / 便签底色 / 置顶，**不接受正文**，避免模型只看到截断正文就整篇覆盖；
- patch_note 只收语义操作（追加 / 节后插入 / 整节替换 / 唯一子串替换），偏移与标题边界由服务端计算；
- 正文修改必须带 get_notes 返回的 `updated_at` 做乐观锁，不一致 409；改前写 notes_revisions 快照。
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
from app.modules.notes.patch import PatchNoteIn
from app.modules.notes.patch import patch_note as apply_note_patch
from database import SessionLocal

EDITABLE_FIELDS = ("title", "summary", "color", "pinned")
FIELD_LABELS = {
    "title": "标题",
    "summary": "摘要",
    "color": "底色",
    "pinned": "置顶",
}


class UpdateNoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_id: int = Field(ge=1, description="要修改的随记 id，先用 get_notes 查到")
    title: str | None = Field(default=None, max_length=TITLE_MAX_LEN, description="新标题，可空")
    summary: str | None = Field(default=None, max_length=SUMMARY_MAX_LEN,
                                description="新摘要，可空；传空串表示清空")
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
        "修改用户已有随记的元数据：标题 / 摘要 / 便签底色 / 置顶。"
        "先用 get_notes 拿到 note_id，只传需要改的字段；传空串表示清空摘要。"
        "不要传正文、note_type、sort 或用户 id——改正文必须用 patch_note，避免整篇覆盖丢内容。"
        "仅在用户明确要求修改随记后调用，不要擅自改写用户的原文。"
    ),
    args_schema=UpdateNoteIn,
)


async def _patch_note(
    note_id: int,
    expected_updated_at: str,
    operations: list,
    config: RunnableConfig = None,
) -> dict:
    user_id = _user_id(config)
    payload = PatchNoteIn(
        note_id=note_id,
        expected_updated_at=expected_updated_at,
        operations=operations,
    )
    with SessionLocal() as db:
        return apply_note_patch(db, user_id, payload)


patch_note_tool = StructuredTool.from_function(
    coroutine=_patch_note,
    name="patch_note",
    description=(
        "局部修改用户已有随记的正文，不整篇覆盖。先用 get_notes 拿到 note_id 与 updated_at，"
        "把 updated_at 原样传给 expected_updated_at；operations 按顺序执行，可选："
        "replace_chunk（整块替换，chunk_id + expected_text_hash + body）、"
        "append_to_chunk（块尾追加，chunk_id + expected_text_hash + text）、"
        "append（追加到末尾）、insert_after_section（在某标题后插入新内容）、"
        "replace_section（整节替换，标题行保留）、replace_text（唯一子串替换）。"
        "块操作与文本操作不能混用；块 id/hash 用 get_note_chunks 获取，只对当前版本有效。"
        "只描述要改的部分，不要把整篇正文传进来；返回 409 表示正文或块已变，"
        "必须重新读取后再改。仅在用户明确要求修改正文后调用。"
    ),
    args_schema=PatchNoteIn,
)
