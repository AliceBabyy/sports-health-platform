"""技能知识切块：复用随记的 Markdown 切块，再把“只有标题没有正文”的小块并到后一块。

技能参考文档里常见「父标题单独成节、正文都在子标题下」的写法，
父标题单独成块会挤占检索名额；这里把纯标题块并到后一块（末块并入前一块），
正文段落不动，块文本与偏移仍保持连续。
"""
from __future__ import annotations

from app.core.markdown_chunks import MAX_CHARS, ChunkPiece, split_chunks, text_hash

HEADING_ONLY_CHARS = 120


def _heading_only(text: str) -> bool:
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return bool(lines) and all(line.startswith("#") for line in lines)


def _should_merge(piece: ChunkPiece) -> bool:
    return len(piece.text) <= HEADING_ONLY_CHARS and _heading_only(piece.text)


def split_source(text: str) -> list[ChunkPiece]:
    pieces = split_chunks(text)
    if not pieces:
        return []
    merged: list[ChunkPiece] = []
    index = 0
    while index < len(pieces):
        piece = pieces[index]
        if _should_merge(piece) and index + 1 < len(pieces):
            nxt = pieces[index + 1]
            if nxt.end - piece.start <= MAX_CHARS:
                body = text[piece.start:nxt.end]
                merged.append(ChunkPiece(
                    0, nxt.heading_path or piece.heading_path, piece.start, nxt.end,
                    body, text_hash(body),
                ))
                index += 2
                continue
        merged.append(piece)
        index += 1

    if len(merged) > 1 and _should_merge(merged[-1]):
        last = merged.pop()
        prev = merged.pop()
        if last.end - prev.start <= MAX_CHARS:
            body = text[prev.start:last.end]
            merged.append(ChunkPiece(
                0, prev.heading_path, prev.start, last.end, body, text_hash(body),
            ))
        else:
            merged.extend([prev, last])

    return [
        ChunkPiece(position, item.heading_path, item.start, item.end, item.text, item.text_hash)
        for position, item in enumerate(merged)
    ]
