"""随记正文局部修改：按操作列表改 Markdown，不整篇覆盖。

边界（代码强制）：
- 调用方只给语义操作（追加 / 节后插入 / 整节替换 / 唯一子串替换），偏移与标题边界全部由服务端计算；
- 写入前锁住 notes 行并校验 `expected_updated_at`（乐观锁），不一致返回 409，让调用方重新读取；
- 修改前写 `notes_revisions` 快照；只有正文变化才提交、才重算向量；
- 每次操作只动目标区间，区间外字符逐字符保留，避免模型没读到的部分被覆盖。
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from . import chunk_embedding, chunks as note_chunks
from . import embedding as note_embedding
from . import service as notes_service
from .models import Note, NoteRevision

CONTENT_MAX_LEN = 200_000
OP_TEXT_MAX_LEN = 20_000
HEADING_MAX_LEN = 200
PATCH_MAX_OPS = 10

_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$")


class AppendOp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    op: Literal["append"]
    text: str = Field(min_length=1, max_length=OP_TEXT_MAX_LEN,
                      description="追加到正文末尾的内容（Markdown），不要重复已有正文")


class InsertAfterSectionOp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    op: Literal["insert_after_section"]
    heading: str = Field(min_length=1, max_length=HEADING_MAX_LEN,
                         description="锚点标题，如“## 下肢”或“下肢”，必须在正文中唯一")
    text: str = Field(min_length=1, max_length=OP_TEXT_MAX_LEN,
                      description="插入到该节之后的新内容（Markdown），通常自带标题")


class ReplaceSectionOp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    op: Literal["replace_section"]
    heading: str = Field(min_length=1, max_length=HEADING_MAX_LEN,
                         description="要整节替换的标题，必须唯一；标题行本身保留")
    body: str = Field(max_length=CONTENT_MAX_LEN,
                      description="该节新的正文（不含标题行）；传空串表示清空该节正文")


class ReplaceTextOp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    op: Literal["replace_text"]
    old_text: str = Field(min_length=1, max_length=2000,
                          description="要被替换的原文片段，必须在全文唯一命中")
    new_text: str = Field(max_length=OP_TEXT_MAX_LEN,
                          description="替换后的内容；传空串表示删除该片段")


class ReplaceChunkOp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    op: Literal["replace_chunk"]
    chunk_id: int = Field(ge=1, description="要整块替换的 chunk_id，先用 get_note_chunks 取到")
    expected_text_hash: str = Field(
        min_length=8, max_length=64,
        description="该块的 text_hash（可只传前 8 位），用于确认块没被改过",
    )
    body: str = Field(max_length=OP_TEXT_MAX_LEN,
                      description="该块的新正文；传空串表示清空这一块")


class AppendToChunkOp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    op: Literal["append_to_chunk"]
    chunk_id: int = Field(ge=1, description="要追加的 chunk_id")
    expected_text_hash: str = Field(
        min_length=8, max_length=64,
        description="该块的 text_hash（可只传前 8 位）",
    )
    text: str = Field(min_length=1, max_length=OP_TEXT_MAX_LEN,
                      description="追加到该块末尾的内容")


PatchOp = Annotated[
    Union[
        AppendOp, InsertAfterSectionOp, ReplaceSectionOp, ReplaceTextOp,
        ReplaceChunkOp, AppendToChunkOp,
    ],
    Field(discriminator="op"),
]
CHUNK_OPS = ("replace_chunk", "append_to_chunk")
_OP_ADAPTER: TypeAdapter[PatchOp] = TypeAdapter(PatchOp)


class PatchNoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note_id: int = Field(ge=1, description="要修改的随记 id，先用 get_notes 查到")
    expected_updated_at: str = Field(
        min_length=1, max_length=40,
        description="从 get_notes 返回的 updated_at 原样复制，用于乐观锁校验",
    )
    operations: list[PatchOp] = Field(min_length=1, max_length=PATCH_MAX_OPS,
                                      description="按顺序执行的正文修改操作")

    @model_validator(mode="after")
    def _no_mixing(self) -> "PatchNoteIn":
        kinds = {operation.op for operation in self.operations}
        if kinds & set(CHUNK_OPS) and kinds - set(CHUNK_OPS):
            raise ValueError("块操作（replace_chunk / append_to_chunk）不能与文本操作混用，请分两次调用")
        return self


def _line_starts(content: str) -> list[tuple[int, str, int]]:
    """逐行返回 (行首偏移, 去掉换行的行文本, 含换行的长度)。"""
    lines: list[tuple[int, str, int]] = []
    offset = 0
    for raw in content.splitlines(keepends=True):
        text = raw.rstrip("\r\n")
        lines.append((offset, text, len(raw)))
        offset += len(raw)
    if content and (not lines or offset < len(content)):
        lines.append((offset, content[offset:], len(content) - offset))
    return lines


def _parse_heading_arg(heading: str) -> tuple[int | None, str]:
    value = heading.strip()
    match = _HEADING_RE.match(value)
    if match:
        return len(match.group(1)), match.group(2).strip()
    return None, value.lstrip("#").strip()


def _find_section(content: str, heading: str) -> tuple[int, int, int]:
    """返回 (标题层级, 节正文起点, 节正文终点)；标题找不到或不唯一都按 409 处理。"""
    level_arg, title_arg = _parse_heading_arg(heading)
    lines = _line_starts(content)
    matches: list[tuple[int, int, str]] = []
    in_fence = False
    for index, (start, text, _length) in enumerate(lines):
        stripped = text.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = _HEADING_RE.match(text)
        if not match:
            continue
        level = len(match.group(1))
        title = match.group(2).strip()
        if title != title_arg:
            continue
        if level_arg is not None and level != level_arg:
            continue
        matches.append((index, level, start))

    if not matches:
        raise AppError(409, f"正文里没有找到标题“{heading}”，请先重新读取当前正文")
    if len(matches) > 1:
        raise AppError(409, f"标题“{heading}”在正文中出现 {len(matches)} 次，请改用更具体的标题")

    index, level, heading_start = matches[0]
    body_start = heading_start + lines[index][2]
    body_end = len(content)
    in_fence = False
    for start, text, _length in lines[index + 1:]:
        stripped = text.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = _HEADING_RE.match(text)
        if match and len(match.group(1)) <= level:
            body_end = start
            break
    return level, body_start, body_end


def _apply_append(content: str, op: AppendOp) -> tuple[str, bool]:
    text = op.text.strip("\n")
    if not text:
        raise AppError(422, "追加内容不能为空")
    if content.rstrip().endswith(text.rstrip()):
        return content, True
    if not content:
        return text, False
    if content.endswith("\n\n"):
        separator = ""
    elif content.endswith("\n"):
        separator = "\n"
    else:
        separator = "\n\n"
    return f"{content}{separator}{text}", False


def _apply_insert_after_section(content: str, op: InsertAfterSectionOp) -> str:
    text = op.text.strip("\n")
    if not text:
        raise AppError(422, "插入内容不能为空")
    _level, _body_start, body_end = _find_section(content, op.heading)
    if body_end >= len(content):
        if content.endswith("\n\n"):
            separator = ""
        elif content.endswith("\n"):
            separator = "\n"
        else:
            separator = "\n\n"
        return f"{content}{separator}{text}"
    return f"{content[:body_end]}{text}\n\n{content[body_end:]}"


def _apply_replace_section(content: str, op: ReplaceSectionOp) -> str:
    _level, body_start, body_end = _find_section(content, op.heading)
    body = op.body.strip("\n")
    has_following = body_end < len(content)
    if body:
        replacement = body + ("\n\n" if has_following else "\n")
    else:
        replacement = "\n" if has_following else ""
    return f"{content[:body_start]}{replacement}{content[body_end:]}"


def _apply_replace_text(content: str, op: ReplaceTextOp) -> str:
    count = content.count(op.old_text)
    if count == 0:
        raise AppError(409, "正文里没有找到要替换的原文，请重新读取后再改")
    if count > 1:
        raise AppError(409, f"要替换的原文命中 {count} 处，请给出更长、唯一的片段")
    return content.replace(op.old_text, op.new_text, 1)


def apply_ops(content: str, operations: list[PatchOp]) -> tuple[str, list[str], list[str]]:
    """按顺序在内存里应用操作，返回 (新正文, 已执行 op, 被跳过的 op)。"""
    current = content
    applied: list[str] = []
    skipped: list[str] = []
    for raw in operations:
        operation = _OP_ADAPTER.validate_python(raw)
        if isinstance(operation, AppendOp):
            current, duplicated = _apply_append(current, operation)
            (skipped if duplicated else applied).append(operation.op)
        elif isinstance(operation, InsertAfterSectionOp):
            current = _apply_insert_after_section(current, operation)
            applied.append(operation.op)
        elif isinstance(operation, ReplaceSectionOp):
            current = _apply_replace_section(current, operation)
            applied.append(operation.op)
        else:
            current = _apply_replace_text(current, operation)
            applied.append(operation.op)
    if len(current) > CONTENT_MAX_LEN:
        raise AppError(400, f"修改后正文超过 {CONTENT_MAX_LEN} 字")
    return current, applied, skipped


def _hash_matches(expected: str, actual: str) -> bool:
    value = expected.strip().lower()
    return bool(value) and actual.lower().startswith(value)


def apply_chunk_ops(
    db: Session,
    user_id: int,
    note_id: int,
    content: str,
    operations: list,
) -> tuple[str, list[str], list[str]]:
    """按 chunk_id + text_hash 定位后替换 / 追加；全部校验通过才动正文。"""
    chunk_ids = [operation.chunk_id for operation in operations]
    rows = note_chunks.get_chunks(db, user_id, note_id, chunk_ids)
    by_id = {row.id: row for row in rows}
    missing = [str(cid) for cid in dict.fromkeys(chunk_ids) if cid not in by_id]
    if missing:
        raise AppError(404, f"块不存在或不属于这条随记：{', '.join(missing)}，请重新读取")

    applied: list[str] = []
    skipped: list[str] = []
    replacements: list[tuple[int, int, str, str]] = []
    for operation in operations:
        chunk = by_id[operation.chunk_id]
        if not _hash_matches(operation.expected_text_hash, chunk.text_hash):
            raise AppError(409, f"块 {chunk.id} 已被修改，请重新读取后再改")
        if content[chunk.start_offset:chunk.end_offset] != chunk.text:
            raise AppError(409, f"块 {chunk.id} 的偏移与当前正文不一致，请重新读取")

        if isinstance(operation, ReplaceChunkOp):
            new_text = operation.body
            trailing = chunk.text[len(chunk.text.rstrip("\n")):]
            if trailing:
                stripped = new_text.rstrip("\n")
                new_text = f"{stripped}{trailing}" if stripped else trailing
        else:
            text = operation.text.strip("\n")
            if not text.strip():
                raise AppError(422, "追加内容不能为空")
            if chunk.text.rstrip().endswith(text.rstrip()):
                skipped.append(operation.op)
                continue
            base = chunk.text
            if not base:
                new_text = text
                replacements.append((chunk.start_offset, chunk.end_offset, new_text, operation.op))
                applied.append(operation.op)
                continue
            trailing = base[len(base.rstrip("\n")):]
            if trailing:
                new_text = f"{base[:len(base) - len(trailing)].rstrip()}\n\n{text}{trailing}"
            else:
                new_text = f"{base}\n\n{text}"

        replacements.append((chunk.start_offset, chunk.end_offset, new_text, operation.op))
        applied.append(operation.op)

    replacements.sort(key=lambda item: item[0], reverse=True)
    for left, right in zip(replacements, replacements[1:]):
        if right[1] > left[0]:
            raise AppError(409, "多个块区间重叠，请分次修改")

    result = content
    for start, end, new_text, _op in replacements:
        result = f"{result[:start]}{new_text}{result[end:]}"
    if len(result) > CONTENT_MAX_LEN:
        raise AppError(400, f"修改后正文超过 {CONTENT_MAX_LEN} 字")
    return result, applied, skipped


def _parse_expected(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError as exc:
        raise AppError(400, "expected_updated_at 不是合法的 ISO 时间") from exc
    return parsed.replace(tzinfo=None) if parsed.tzinfo else parsed


def _trace(
    before_len: int,
    after_len: int,
    applied: list[str],
    chunk_count: int,
    *,
    changed: bool = True,
) -> list[dict]:
    steps = [
        {"stage": "lock", "label": "锁定随记", "detail": "已获取行锁", "status": "done"},
        {"stage": "verify", "label": "版本校验", "detail": "updated_at 一致", "status": "done"},
        {
            "stage": "apply",
            "label": "应用修改",
            "detail": f"{len(applied)} 个操作：{', '.join(applied) or '无'}",
            "status": "done" if changed else "skipped",
        },
    ]
    if changed:
        steps.extend([
            {"stage": "snapshot", "label": "改前快照", "detail": "已写入 notes_revisions", "status": "done"},
            {"stage": "commit", "label": "提交正文", "detail": f"{before_len} 字 → {after_len} 字", "status": "done"},
            {"stage": "reindex", "label": "重建块", "detail": f"共 {chunk_count} 块，未变块保留原 id / 向量", "status": "done"},
            {"stage": "embed", "label": "向量重算", "detail": "已排队异步执行", "status": "done"},
        ])
    return steps


def patch_note(db: Session, user_id: int, payload: PatchNoteIn) -> dict:
    """加锁读取 → 校验版本 → 应用操作 → 留快照 → 写正文 → 提交 → 重算向量。"""
    expected = _parse_expected(payload.expected_updated_at)
    row = (
        db.query(Note)
        .filter(Note.id == payload.note_id, Note.user_id == user_id, Note.deleted_at.is_(None))
        .with_for_update()
        .first()
    )
    if row is None:
        raise AppError(404, "随记不存在或已删除")
    if row.updated_at is None or row.updated_at != expected:
        raise AppError(409, "这条随记已被修改，请重新读取后再改")

    before = row.content or ""
    chunk_ops = [operation for operation in payload.operations if operation.op in CHUNK_OPS]
    if chunk_ops:
        new_content, applied, skipped = apply_chunk_ops(
            db, user_id, row.id, before, chunk_ops
        )
    else:
        new_content, applied, skipped = apply_ops(before, payload.operations)
    notes_service.validate_note_content(row.note_type, row.title, row.summary, new_content)

    if new_content == before:
        return {
            "ok": True,
            "status": "no_change",
            "note_id": row.id,
            "note_type": row.note_type,
            "title": row.title or "",
            "applied": applied,
            "skipped": skipped,
            "content_length_before": len(before),
            "content_length_after": len(before),
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            "trace": _trace(len(before), len(before), applied, 0, changed=False),
            "summary": "正文没有实际变化，未写入。",
        }

    db.add(NoteRevision(
        note_id=row.id,
        user_id=user_id,
        before_content=before,
        changed_fields="content",
        source="ai",
    ))
    row.content = new_content
    db.flush()
    chunk_count = note_chunks.reindex_note(db, row.id)
    db.commit()
    db.refresh(row)
    note_embedding.schedule_embed(row.id)
    chunk_embedding.schedule_note(row.id)

    return {
        "ok": True,
        "status": "updated",
        "note_id": row.id,
        "note_type": row.note_type,
        "title": row.title or "",
        "applied": applied,
        "skipped": skipped,
        "content_length_before": len(before),
        "content_length_after": len(new_content),
        "reindexed_chunks": chunk_count,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "trace": _trace(len(before), len(new_content), applied, chunk_count),
        "summary": f"已修改正文，{len(before)} 字 → {len(new_content)} 字。",
    }
