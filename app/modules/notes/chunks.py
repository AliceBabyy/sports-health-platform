"""随记块级数据：切块落库、块级检索、块级定位。

职责边界：
- `reindex_note()` 是唯一的块重建入口：按 text_hash 对比新旧块，未变块保留原 id / ordinal / 向量；
- 块偏移与 `text_hash` 只在同一份正文版本内有效，写入前必须与 `notes.updated_at` 一起校验；
- 向量 SQL 是 PostgreSQL + pgvector 专用，SQLite 单测只走关键词/列表路径。
"""
from __future__ import annotations

from difflib import SequenceMatcher

from sqlalchemy import or_, text as sql_text
from sqlalchemy.orm import Session

from app.ai.embedding import EMBEDDING_DIM
from app.core.exceptions import AppError
from .chunking import split_chunks
from .models import Note, NoteChunk

CANDIDATE_LIMIT = 50
OUTLINE_LIMIT = 30
PAGE_CHUNK_LIMIT = 500


def _is_postgres(db: Session) -> bool:
    return db.bind is not None and db.bind.dialect.name == "postgresql"


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _match_pieces(old_rows: list[NoteChunk], pieces) -> tuple[list[tuple[NoteChunk, object]], list[NoteChunk], list]:
    """按 text_hash 顺序做最长公共子序列，未变块配对，变化块删/增。"""
    matcher = SequenceMatcher(
        a=[row.text_hash or "" for row in old_rows],
        b=[piece.text_hash for piece in pieces],
        autojunk=False,
    )
    pairs: list[tuple[NoteChunk, object]] = []
    used_old: set[int] = set()
    used_new: set[int] = set()
    for block in matcher.get_matching_blocks():
        for offset in range(block.size):
            pairs.append((old_rows[block.a + offset], pieces[block.b + offset]))
            used_old.add(block.a + offset)
            used_new.add(block.b + offset)
    dropped = [row for index, row in enumerate(old_rows) if index not in used_old]
    added = [piece for index, piece in enumerate(pieces) if index not in used_new]
    return pairs, dropped, added


def reindex_note(db: Session, note_id: int) -> int:
    """增量重建块：未变块保留原 id / ordinal / 向量，只重建变化窗口。

    调用方负责事务与行锁；这里只 flush 不 commit。
    """
    row = db.query(Note).filter(Note.id == note_id).first()
    if row is None:
        return 0

    old_vectors: dict[str, tuple[str, str | None]] = {}
    if _is_postgres(db):
        rows = db.execute(sql_text(
            "SELECT text_hash, embedding::text, embedding_model FROM note_chunks "
            "WHERE note_id = :note_id AND embedding IS NOT NULL"
        ), {"note_id": note_id}).fetchall()
        old_vectors = {str(r[0]): (str(r[1]), r[2]) for r in rows}

    old_rows = (
        db.query(NoteChunk)
        .filter(NoteChunk.note_id == note_id)
        .order_by(NoteChunk.ordinal)
        .all()
    )
    pieces = split_chunks(row.content or "")
    pairs, dropped, added = _match_pieces(old_rows, pieces)

    # 先把旧 ordinal 挪到负数，避免“新增/移动块”与旧行唯一键冲突。
    for old in old_rows:
        old.ordinal = -(old.ordinal + 1)
    db.flush()

    for old, piece in pairs:
        old.ordinal = piece.ordinal
        old.heading_path = piece.heading_path[:400]
        old.start_offset = piece.start
        old.end_offset = piece.end
        old.text = piece.text
        old.text_hash = piece.text_hash

    for old in dropped:
        db.delete(old)
    db.flush()

    for piece in added:
        db.add(NoteChunk(
            note_id=note_id,
            user_id=row.user_id,
            ordinal=piece.ordinal,
            heading_path=piece.heading_path[:400],
            start_offset=piece.start,
            end_offset=piece.end,
            text=piece.text,
            text_hash=piece.text_hash,
        ))
    db.flush()

    if old_vectors:
        reusable = {piece.text_hash for piece in pieces} & set(old_vectors)
        if reusable:
            for chunk in db.query(NoteChunk).filter(
                NoteChunk.note_id == note_id, NoteChunk.text_hash.in_(reusable)
            ).all():
                vector, model = old_vectors[chunk.text_hash]
                db.execute(sql_text(
                    "UPDATE note_chunks SET embedding = CAST(:vec AS vector), "
                    "embedding_model = :model, embedding_at = now() "
                    "WHERE id = :id AND embedding IS NULL"
                ), {"vec": vector, "model": model, "id": chunk.id})
    return len(pieces)


def delete_chunks(db: Session, note_id: int) -> None:
    """软删除随记时清掉块，避免块级检索还能命中已删除内容。"""
    db.query(NoteChunk).filter(NoteChunk.note_id == note_id).delete(synchronize_session="fetch")


def outline_by_note(db: Session, note_ids: list[int]) -> dict[int, dict]:
    """给 get_notes 的每条结果补块概览；没有块时返回空列表。"""
    if not note_ids:
        return {}
    rows = (
        db.query(NoteChunk)
        .filter(NoteChunk.note_id.in_(note_ids))
        .order_by(NoteChunk.note_id, NoteChunk.ordinal)
        .all()
    )
    grouped: dict[int, list[dict]] = {}
    for chunk in rows:
        bucket = grouped.setdefault(chunk.note_id, [])
        if len(bucket) >= OUTLINE_LIMIT:
            continue
        bucket.append({
            "chunk_id": chunk.id,
            "ordinal": chunk.ordinal,
            "heading_path": chunk.heading_path,
            "start_offset": chunk.start_offset,
            "end_offset": chunk.end_offset,
            "chars": len(chunk.text or ""),
            "text_hash": chunk.text_hash,
        })
    return {
        note_id: {"chunks": items, "truncated": len(items) >= OUTLINE_LIMIT}
        for note_id, items in grouped.items()
    }


def note_header(db: Session, user_id: int, note_id: int) -> dict | None:
    row = db.query(Note).filter(
        Note.id == note_id, Note.user_id == user_id, Note.deleted_at.is_(None)
    ).first()
    if row is None:
        return None
    return {
        "note_id": row.id,
        "note_type": row.note_type,
        "title": row.title or "",
        "summary": row.summary,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "char_count": len(row.content or ""),
    }


def chunk_dict(chunk: NoteChunk) -> dict:
    return {
        "chunk_id": chunk.id,
        "ordinal": chunk.ordinal,
        "heading_path": chunk.heading_path,
        "start_offset": chunk.start_offset,
        "end_offset": chunk.end_offset,
        "chars": len(chunk.text or ""),
        "text_hash": chunk.text_hash,
        "text": chunk.text,
    }


def get_chunks(db: Session, user_id: int, note_id: int, chunk_ids: list[int]) -> list[NoteChunk]:
    rows = db.query(NoteChunk).filter(
        NoteChunk.note_id == note_id,
        NoteChunk.user_id == user_id,
        NoteChunk.id.in_(chunk_ids),
    ).all()
    order = {chunk_id: index for index, chunk_id in enumerate(chunk_ids)}
    return sorted(rows, key=lambda chunk: order.get(chunk.id, len(order)))


def keyword_chunks(
    db: Session, user_id: int, note_id: int, keyword: str, limit: int
) -> list[NoteChunk]:
    pattern = f"%{_escape_like(keyword)}%"
    return (
        db.query(NoteChunk)
        .filter(
            NoteChunk.note_id == note_id,
            NoteChunk.user_id == user_id,
            or_(
                NoteChunk.text.ilike(pattern, escape="\\"),
                NoteChunk.heading_path.ilike(pattern, escape="\\"),
            ),
        )
        .order_by(NoteChunk.ordinal)
        .limit(limit)
        .all()
    )


def all_chunks(db: Session, user_id: int, note_id: int, limit: int) -> list[NoteChunk]:
    return (
        db.query(NoteChunk)
        .filter(NoteChunk.note_id == note_id, NoteChunk.user_id == user_id)
        .order_by(NoteChunk.ordinal)
        .limit(limit)
        .all()
    )


def semantic_chunk_ids(
    db: Session, user_id: int, note_id: int, query: str, limit: int
) -> list[int]:
    """块级余弦召回；不可用或非 PostgreSQL 时返回空列表，由调用方退回关键词。"""
    from . import chunk_embedding

    if not chunk_embedding.is_enabled() or not (query or "").strip():
        return []
    vector = chunk_embedding.query_vector(query)
    if vector is None:
        return []
    rows = db.execute(sql_text(
        "SELECT id FROM note_chunks WHERE user_id = :uid AND note_id = :nid "
        "AND embedding IS NOT NULL ORDER BY embedding <=> CAST(:vec AS vector) LIMIT :limit"
    ), {"vec": vector, "uid": user_id, "nid": note_id, "limit": int(limit)}).fetchall()
    return [int(r[0]) for r in rows]


def chunk_ids_needing_embedding(
    db: Session, note_id: int, alias: str, limit: int | None = None
) -> list[int]:
    sql = ("SELECT id FROM note_chunks WHERE note_id = :nid "
           "AND (embedding IS NULL OR embedding_model IS DISTINCT FROM :alias) "
           "ORDER BY ordinal")
    params: dict = {"nid": note_id, "alias": alias}
    if limit:
        sql += " LIMIT :limit"
        params["limit"] = int(limit)
    return [int(r[0]) for r in db.execute(sql_text(sql), params).fetchall()]


def vector_dims() -> int:
    return EMBEDDING_DIM


def read_chunks(
    db: Session,
    user_id: int,
    note_id: int,
    keyword: str,
    chunk_ids: list[int] | None,
    limit: int,
) -> dict:
    """块级读取：优先按 chunk_ids，其次关键词，最后按序号列出；返回定位元信息与过程。"""
    header = note_header(db, user_id, note_id)
    if header is None:
        raise AppError(404, "随记不存在或已删除")

    trace: list[dict] = [{
        "stage": "locate",
        "label": "定位随记",
        "detail": f"《{header['title'] or '无标题'}》· {header['char_count']} 字",
        "status": "done",
    }]
    keyword_ids: list[int] = []
    vector_ids: list[int] = []
    mode = "list"

    if chunk_ids:
        mode = "ids"
        rows = get_chunks(db, user_id, note_id, chunk_ids)
        found = {row.id for row in rows}
        missing = [str(cid) for cid in chunk_ids if cid not in found]
        if missing:
            raise AppError(404, f"块不存在或不属于这条随记：{', '.join(missing)}")
        trace.append({
            "stage": "ids",
            "label": "按块号定位",
            "detail": f"指定 {len(chunk_ids)} 块，全部命中",
            "status": "done",
        })
    elif keyword:
        mode = "keyword"
        keyword_ids = [row.id for row in keyword_chunks(
            db, user_id, note_id, keyword, CANDIDATE_LIMIT
        )]
        trace.append({
            "stage": "keyword",
            "label": "块内关键词",
            "detail": f"命中 {len(keyword_ids)} 块",
            "status": "done",
        })
        if len(keyword_ids) < limit:
            vector_ids = [
                cid for cid in semantic_chunk_ids(db, user_id, note_id, keyword, limit)
                if cid not in set(keyword_ids)
            ][: max(0, limit - len(keyword_ids))]
        trace.append({
            "stage": "vector",
            "label": "块向量补位",
            "detail": (
                f"补 {len(vector_ids)} 块" if vector_ids else "关键词已够用或向量不可用，未补位"
            ),
            "status": "done" if vector_ids else "skipped",
        })
        order = {cid: index for index, cid in enumerate(keyword_ids + vector_ids)}
        rows = db.query(NoteChunk).filter(
            NoteChunk.id.in_(list(order)), NoteChunk.user_id == user_id
        ).all()
        rows = sorted(rows, key=lambda row: order.get(row.id, len(order)))[:limit]
    else:
        rows = all_chunks(db, user_id, note_id, limit)

    chunks = [chunk_dict(row) for row in rows]
    trace.append({
        "stage": "result",
        "label": "块读取完成",
        "detail": f"返回 {len(chunks)} 块，共 {sum(item['chars'] for item in chunks)} 字",
        "status": "done",
    })
    return {
        "ok": True,
        **header,
        "mode": mode,
        "keyword": keyword,
        "count": len(chunks),
        "retrieval": {
            "mode": mode,
            "keyword_hits": len(keyword_ids),
            "vector_hits": len(vector_ids),
        },
        "chunks": chunks,
        "trace": trace,
        "note": (
            "chunk 是正文的一段，start_offset / end_offset 是相对整篇正文的字符区间；"
            "text_hash 标识块版本，写入时把 chunk_id + text_hash 一起带上；"
            "任何写入都会让当前块的 id / hash 失效，必须重新读取。"
        ),
    }


def page_chunks(db: Session, user_id: int, note_id: int) -> dict:
    """页面块视图：一次返回整篇块列表（最多 PAGE_CHUNK_LIMIT 块），只读。"""
    header = note_header(db, user_id, note_id)
    if header is None:
        raise AppError(404, "随记不存在或已删除")
    query = db.query(NoteChunk).filter(
        NoteChunk.note_id == note_id, NoteChunk.user_id == user_id
    )
    total = query.count()
    rows = query.order_by(NoteChunk.ordinal).limit(PAGE_CHUNK_LIMIT).all()
    chunks = [chunk_dict(row) for row in rows]
    return {
        **header,
        "count": len(chunks),
        "total": total,
        "truncated": total > len(chunks),
        "chunks": chunks,
    }
