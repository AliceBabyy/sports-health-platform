"""Markdown 切块（随记与技能知识库共用）：切成带偏移、可复现的块。

规则（确定性，同一份正文永远切出同一组块）：
- 先按 ATX 标题（# ~ ######）切节，`heading_path` 记录标题层级路径；
- 一节超过 `MAX_CHARS` 时按空行分段合并，段落仍超长才按句末标点硬切；
- 围栏代码块、表格尽量整块保留，只有超过 `HARD_MAX_CHARS` 才硬切；
- 块间不重叠，`start_offset / end_offset` 是相对整篇正文的左闭右开下标；
- `text_hash = sha256(text)`，用于版本校验、向量复用和写入时防串块。
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

MAX_CHARS = 800
HARD_MAX_CHARS = 4000
_SENTENCE_ENDS = "。！？；!?;\n"
_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_TABLE_RE = re.compile(r"^\s*\|")
_TABLE_SEP_RE = re.compile(r"^\s*\|?[\s:|-]+\|[\s:|-]*$")


@dataclass(frozen=True)
class ChunkPiece:
    ordinal: int
    heading_path: str
    start: int
    end: int
    text: str
    text_hash: str


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _lines(content: str) -> list[tuple[int, str, int]]:
    """返回 (行首偏移, 去掉换行的行文本, 含换行的长度)。"""
    rows: list[tuple[int, str, int]] = []
    offset = 0
    for raw in content.splitlines(keepends=True):
        rows.append((offset, raw.rstrip("\r\n"), len(raw)))
        offset += len(raw)
    if content and (not rows or offset < len(content)):
        rows.append((offset, content[offset:], len(content) - offset))
    return rows


def _headings(content: str) -> list[tuple[int, int, int, str]]:
    """返回 (标题行起点, 标题行终点, 层级, 标题文字)，跳过围栏代码块内的 # 行。"""
    found: list[tuple[int, int, int, str]] = []
    in_fence = False
    for start, text, length in _lines(content):
        stripped = text.strip()
        if _FENCE_RE.match(text):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = _HEADING_RE.match(text)
        if match:
            found.append((start, start + length, len(match.group(1)), match.group(2).strip()))
    return found


def _atomic_blocks(content: str, start: int, end: int) -> list[tuple[int, int, str]]:
    """把 [start, end) 拆成不可再分的块：围栏代码 / 表格 / 段落（含尾部空行）。

    第三个值是类型 `fence` / `table` / `text`：代码与表格允许放宽到 HARD_MAX_CHARS，
    超长时再按行切，避免把表格行或代码行从中间切断。
    """
    rows = [row for row in _lines(content) if row[0] < end]
    blocks: list[tuple[int, int, str]] = []
    index = 0
    while index < len(rows):
        line_start, text, length = rows[index]
        if line_start < start:
            index += 1
            continue
        stripped = text.strip()
        if _FENCE_RE.match(text):
            fence = stripped[:3]
            cursor = index + 1
            while cursor < len(rows):
                if rows[cursor][1].strip().startswith(fence):
                    cursor += 1
                    break
                cursor += 1
            block_end = rows[cursor - 1][0] + rows[cursor - 1][2]
            blocks.append((line_start, min(block_end, end), "fence"))
            index = cursor
        elif _TABLE_RE.match(text):
            cursor = index
            while cursor < len(rows) and _TABLE_RE.match(rows[cursor][1]):
                cursor += 1
            block_end = rows[cursor - 1][0] + rows[cursor - 1][2]
            blocks.append((line_start, min(block_end, end), "table"))
            index = cursor
        elif not stripped:
            if blocks:
                blocks[-1] = (blocks[-1][0], min(line_start + length, end), blocks[-1][2])
            else:
                blocks.append((line_start, min(line_start + length, end), "text"))
            index += 1
        else:
            cursor = index
            while cursor < len(rows):
                nxt = rows[cursor][1]
                if not nxt.strip() or _FENCE_RE.match(nxt) or _TABLE_RE.match(nxt):
                    break
                cursor += 1
            block_end = rows[cursor - 1][0] + rows[cursor - 1][2]
            blocks.append((line_start, min(block_end, end), "text"))
            index = cursor
    return blocks


def _split_oversize(content: str, start: int, end: int) -> list[tuple[int, int]]:
    """把超长普通段落按句末标点切；没有标点再退到换行 / 空格，最后才硬切。"""
    pieces: list[tuple[int, int]] = []
    cursor = start
    while end - cursor > MAX_CHARS:
        window = content[cursor:cursor + MAX_CHARS]
        cut = max(window.rfind(ch) for ch in _SENTENCE_ENDS) + 1
        if cut < MAX_CHARS // 2:
            cut = max(window.rfind("\n"), window.rfind(" ")) + 1
        if cut < MAX_CHARS // 2:
            cut = MAX_CHARS
        pieces.append((cursor, cursor + cut))
        cursor += cut
    if cursor < end:
        pieces.append((cursor, end))
    return pieces


def _split_keep_lines(content: str, start: int, end: int, target: int) -> list[tuple[int, int]]:
    """按完整行切分超长代码 / 表格，单行本身超长时才硬切。"""
    rows = [row for row in _lines(content) if start <= row[0] < end]
    ranges: list[tuple[int, int]] = []
    current_start = start
    current_end = start
    for row_start, _text, length in rows:
        row_end = min(row_start + length, end)
        if row_end - row_start > target:
            if current_end > current_start:
                ranges.append((current_start, current_end))
            ranges.extend(_split_oversize(content, row_start, row_end))
            current_start = row_end
            current_end = row_end
        elif current_end > current_start and row_end - current_start > target:
            ranges.append((current_start, current_end))
            current_start, current_end = row_start, row_end
        else:
            current_end = row_end
    if current_end > current_start:
        ranges.append((current_start, current_end))
    return ranges


def _split_table_rows(content: str, start: int, end: int, target: int) -> list[tuple[int, int]]:
    """表格按行切，首块带表头与分隔行；后续块只含数据行，保证不切断单元格。"""
    rows = [
        row for row in _lines(content)
        if start <= row[0] < end and _TABLE_RE.match(row[1])
    ]
    if len(rows) < 3:
        return _split_keep_lines(content, start, end, target)
    header_count = 2 if _TABLE_SEP_RE.match(rows[1][1]) else 1
    header_end = rows[header_count - 1][0] + rows[header_count - 1][2]
    ranges: list[tuple[int, int]] = []
    current_start = start
    current_end = header_end
    for row_start, _text, length in rows[header_count:]:
        row_end = min(row_start + length, end)
        if current_end > header_end and row_end - current_start > target:
            ranges.append((current_start, current_end))
            current_start, current_end = row_start, row_end
        else:
            current_end = row_end
    if current_end > current_start:
        ranges.append((current_start, current_end))
    return ranges or [(start, end)]


def _pack(content: str, blocks: list[tuple[int, int, str]]) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    current_start: int | None = None
    current_end = 0
    for start, end, kind in blocks:
        if start >= end:
            continue
        if kind == "table" and end - start > MAX_CHARS:
            if current_start is not None:
                ranges.append((current_start, current_end))
                current_start = None
            ranges.extend(_split_table_rows(content, start, end, MAX_CHARS))
            continue
        limit = HARD_MAX_CHARS if kind in ("fence", "table") else MAX_CHARS
        if end - start > limit:
            if current_start is not None:
                ranges.append((current_start, current_end))
                current_start = None
            if kind in ("fence", "table"):
                ranges.extend(_split_keep_lines(content, start, end, MAX_CHARS))
            else:
                ranges.extend(_split_oversize(content, start, end))
            continue
        if current_start is None:
            current_start, current_end = start, end
        elif end - current_start <= MAX_CHARS:
            current_end = end
        else:
            ranges.append((current_start, current_end))
            current_start, current_end = start, end
    if current_start is not None:
        ranges.append((current_start, current_end))
    return ranges


MIN_CHARS = 80


def _merge_small(content: str, pieces: list[ChunkPiece]) -> list[ChunkPiece]:
    """把过短的块并到后一块，避免“只有一行标题”的块单独占一个向量。"""
    merged: list[ChunkPiece] = []
    for piece in pieces:
        if (merged and len(merged[-1].text) < MIN_CHARS
                and piece.heading_path == merged[-1].heading_path
                and piece.end - merged[-1].start <= MAX_CHARS):
            prev = merged.pop()
            text = content[prev.start:piece.end]
            merged.append(ChunkPiece(0, prev.heading_path, prev.start, piece.end, text, text_hash(text)))
        else:
            merged.append(piece)
    return [
        ChunkPiece(index, piece.heading_path, piece.start, piece.end, piece.text, piece.text_hash)
        for index, piece in enumerate(merged)
    ]


def split_chunks(content: str) -> list[ChunkPiece]:
    """把正文切成有序块；空正文返回空列表。"""
    if not content:
        return []
    headings = _headings(content)
    sections: list[tuple[int, int, str]] = []
    stack: list[tuple[int, str]] = []
    cursor = 0

    for index, (heading_start, _heading_end, level, title) in enumerate(headings):
        if heading_start > cursor and content[cursor:heading_start].strip():
            path = "/".join(t for _, t in stack)
            sections.append((cursor, heading_start, path))
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        section_end = headings[index + 1][0] if index + 1 < len(headings) else len(content)
        sections.append((heading_start, section_end, "/".join(t for _, t in stack)))
        cursor = section_end

    if cursor < len(content) and content[cursor:].strip():
        sections.append((cursor, len(content), "/".join(t for _, t in stack)))

    pieces: list[ChunkPiece] = []
    ordinal = 0
    for start, end, path in sections:
        if start >= end:
            continue
        for piece_start, piece_end in _pack(content, _atomic_blocks(content, start, end)):
            text = content[piece_start:piece_end]
            if not text.strip():
                continue
            pieces.append(ChunkPiece(
                ordinal=ordinal,
                heading_path=path,
                start=piece_start,
                end=piece_end,
                text=text,
                text_hash=text_hash(text),
            ))
            ordinal += 1
    return _merge_small(content, pieces)


def outline(content: str) -> list[dict]:
    """不落库的块概览：给 get_notes 在正文被截断时指路。"""
    return [
        {
            "ordinal": piece.ordinal,
            "heading_path": piece.heading_path,
            "start_offset": piece.start,
            "end_offset": piece.end,
            "chars": len(piece.text),
            "text_hash": piece.text_hash,
        }
        for piece in split_chunks(content)
    ]
