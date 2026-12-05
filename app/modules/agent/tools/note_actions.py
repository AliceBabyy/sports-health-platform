"""随记受控写工具：新建（create_note）、改元数据（update_note）与局部改正文（patch_note）。

边界由代码强制，不依赖提示词：
- user_id 从 RunnableConfig 注入，模型不可填；查询与写入都带 user_id 过滤，只能改自己的、未软删的随记；
- create_note 只负责从无到有保存，笔记必须有标题或正文（标题缺失时取正文首行），便签适合短句 / 待办；
- update_note 只收标题 / 摘要 / 便签底色 / 置顶，**不接受正文**，避免模型只看到截断正文就整篇覆盖；
- patch_note 只收语义操作（追加 / 节后插入 / 整节替换 / 唯一子串替换），偏移与标题边界由服务端计算；
- 正文修改必须带 get_notes 返回的 `updated_at` 做乐观锁，不一致 409；改前写 notes_revisions 快照。
"""
from __future__ import annotations

import re
from typing import Literal

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.exceptions import AppError
from app.modules.notes import service as notes_service
from app.modules.notes.models import (
    NOTE_COLORS,
    NOTE_COLOR_PAPER,
    NOTE_TYPE_LABELS,
    NOTE_TYPE_NOTE,
    NOTE_TYPE_STICKY,
    NOTE_TYPES,
    SUMMARY_MAX_LEN,
    TITLE_MAX_LEN,
)
from app.modules.notes.patch import PatchNoteIn
from app.modules.notes.patch import patch_note as apply_note_patch
from app.modules.notes.schemas import NoteIn
from database import SessionLocal

EDITABLE_FIELDS = ("title", "summary", "color", "pinned")
FIELD_LABELS = {
    "title": "标题",
    "summary": "摘要",
    "color": "底色",
    "pinned": "置顶",
}


class CreateNoteIn(BaseModel):
    """新建随记入参：笔记带标题 / 摘要，便签带底色；不接受 user_id / sort / 正文覆盖。"""

    model_config = ConfigDict(extra="forbid")

    note_type: Literal[tuple(NOTE_TYPES)] = Field(
        default=NOTE_TYPE_NOTE,
        description="note=长文笔记，sticky=短句便签；按用户说的类型选",
    )
    title: str | None = Field(default=None, max_length=TITLE_MAX_LEN, description="标题，可空")
    summary: str | None = Field(
        default=None, max_length=SUMMARY_MAX_LEN, description="摘要，仅笔记使用，可空"
    )
    content: str = Field(default="", max_length=200_000, description="正文，Markdown；便签可短句")
    color: Literal[tuple(NOTE_COLORS)] = Field(
        default=NOTE_COLOR_PAPER, description="便签底色，仅便签可传；笔记固定 paper"
    )
    pinned: bool = Field(default=False, description="是否置顶")

    @model_validator(mode="after")
    def _check_type_fields(self) -> "CreateNoteIn":
        if self.note_type == NOTE_TYPE_NOTE:
            if self.color != NOTE_COLOR_PAPER:
                raise ValueError("笔记底色固定为 paper，不能指定其他颜色")
            if not (self.title or "").strip() and not (self.content or "").strip():
                raise ValueError("笔记至少要有标题或正文")
        elif self.note_type == NOTE_TYPE_STICKY:
            if self.summary not in (None, ""):
                raise ValueError("便签没有摘要，summary 只能用于笔记")
        return self


def _title_from_content(content: str) -> str:
    """笔记没给标题时，取正文首个标题行或首行，去掉常见 Markdown 标记。"""
    in_fence = False
    for line in (content or "").replace("\r\n", "\n").split("\n"):
        text = line.strip()
        if text.startswith("```"):
            in_fence = not in_fence
            continue
        if not text or in_fence:
            continue
        heading = re.match(r"^#{1,6}\s+(.*)$", text)
        text = heading.group(1) if heading else text
        text = re.sub(r"`{1,3}", "", text)
        text = re.sub(r"\*\*|__|~~", "", text)
        text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
        text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
        text = re.sub(r"^[-*+>]\s+", "", text).strip()
        if text:
            return text[:40]
    return ""


def _user_id(config: RunnableConfig | None) -> int:
    uid = (config or {}).get("configurable", {}).get("user_id")
    if not uid:
        raise AppError(400, "缺少用户身份，无法操作随记")
    return uid


def create_note(db, user_id: int, payload: CreateNoteIn) -> dict:
    """受控新建核心逻辑：复用 notes service 的校验与落库，创建后自动切块 / 排队向量。"""
    title = (payload.title or "").strip()
    if payload.note_type == NOTE_TYPE_NOTE and not title:
        title = _title_from_content(payload.content)
        if not title:
            raise AppError(400, "笔记至少要有标题或正文")

    data = NoteIn(
        note_type=payload.note_type,
        title=title or None,
        summary=payload.summary if payload.note_type == NOTE_TYPE_NOTE else None,
        content=payload.content or "",
        color=payload.color if payload.note_type == NOTE_TYPE_STICKY else NOTE_COLOR_PAPER,
        pinned=payload.pinned,
    )
    created = notes_service.create_note(db, user_id, data)
    label = NOTE_TYPE_LABELS.get(created["note_type"], "随记")
    return {
        "ok": True,
        "status": "created",
        "note_id": created["id"],
        "note_type": created["note_type"],
        "type_label": label,
        "title": created["title"],
        "summary_text": created["summary"],
        "color": created["color"],
        "pinned": created["pinned"],
        "char_count": created["char_count"],
        "created_at": created["created_at"],
        "updated_at": created["updated_at"],
        "summary": f"已新建{label}《{created['title'] or '无标题'}》。",
    }


class UpdateNoteIn(BaseModel):
    """随记元数据修改入参：只收可安全局部修改的字段，正文必须走 patch_note。"""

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


async def _create_note(
    note_type: str = NOTE_TYPE_NOTE,
    title: str | None = None,
    summary: str | None = None,
    content: str = "",
    color: str = NOTE_COLOR_PAPER,
    pinned: bool = False,
    config: RunnableConfig = None,
) -> dict:
    user_id = _user_id(config)
    payload = CreateNoteIn(
        note_type=note_type,
        title=title,
        summary=summary,
        content=content,
        color=color,
        pinned=pinned,
    )
    with SessionLocal() as db:
        return create_note(db, user_id, payload)


create_note_tool = StructuredTool.from_function(
    coroutine=_create_note,
    name="create_note",
    description=(
        "新建并保存一条用户随记。note=长文笔记（标题优先，没给时取正文首个标题行 / 首行），"
        "sticky=短句便签（标题可空，适合提醒 / 待办 / 一小段话）。"
        "只在用户明确要求新建、记一下或保存为笔记 / 便签时调用；只是讨论或让你记住上下文时不要落库。"
        "正文用 Markdown；便签可选 7 种马卡龙底色，笔记固定 paper。"
        "不要传 user_id、sort、状态或数据库字段；成功后返回 note_id，后续修改用 update_note / patch_note。"
    ),
    args_schema=CreateNoteIn,
)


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
