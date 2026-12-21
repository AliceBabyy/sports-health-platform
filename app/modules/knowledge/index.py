"""内置知识库索引：文档切块落库，按 text_hash 复用未变块与已有向量。

- 文档保存/修改时同步重建它的切块（同一事务），提交后把向量化丢到后台线程。
- 重建索引时按 ``text_hash`` 沿用旧块行：块 id 与已有向量都不动，只补新块。
- 同一时刻只有一个后台向量化线程；同一文档重复排队只算一次。
"""
from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from database import SessionLocal
from .chunking import content_hash, split_document
from .models import KnowledgeBase, KnowledgeChunk, KnowledgeDocument

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="knowledge-embed")
_pending: set[int] = set()
_pending_lock = threading.Lock()


def reindex_document(db: Session, document: KnowledgeDocument) -> int:
    """重建一篇文档的切块；调用方负责 commit。"""
    pieces = split_document(document.content)
    old_rows = (
        db.query(KnowledgeChunk)
        .filter(KnowledgeChunk.document_id == document.id)
        .order_by(KnowledgeChunk.ordinal)
        .all()
    )
    for row in old_rows:
        row.ordinal = -(row.ordinal + 1)
    db.flush()

    by_hash: dict[str, KnowledgeChunk] = {}
    for row in old_rows:
        by_hash.setdefault(row.text_hash, row)

    for piece in pieces:
        row = by_hash.pop(piece.text_hash, None)
        if row is None:
            db.add(KnowledgeChunk(
                kb_id=document.kb_id, document_id=document.id,
                ordinal=piece.ordinal, heading_path=piece.heading_path[:400],
                start_offset=piece.start, end_offset=piece.end,
                text=piece.text, text_hash=piece.text_hash,
            ))
            continue
        row.kb_id = document.kb_id
        row.ordinal = piece.ordinal
        row.heading_path = piece.heading_path[:400]
        row.start_offset = piece.start
        row.end_offset = piece.end
        row.text = piece.text

    for row in by_hash.values():
        db.delete(row)
    db.flush()

    document.content_hash = content_hash(document.content)
    document.char_count = len(document.content)
    document.chunk_count = len(pieces)
    document.indexed_at = datetime.now()
    return len(pieces)


def _worker(document_id: int) -> None:
    try:
        from . import embedding
        embedding.embed_document_now(document_id)
    except Exception:  # 向量化失败不影响关键词检索
        logger.exception("知识库文档向量化失败 document=%s", document_id)
    finally:
        with _pending_lock:
            _pending.discard(document_id)


def schedule_embed_document(document_id: int) -> None:
    """把一篇文档的向量补齐排到后台；同一文档只排一次。"""
    with _pending_lock:
        if document_id in _pending:
            return
        _pending.add(document_id)
    _executor.submit(_worker, int(document_id))


def reindex_kb(db: Session, kb_id: int, *, embed: bool = True) -> dict:
    """重建一个知识库下全部文档的切块；返回文档数、块数与排队的向量化任务数。"""
    kb = db.get(KnowledgeBase, kb_id)
    if kb is None:
        raise AppError(404, "知识库不存在")
    docs = (
        db.query(KnowledgeDocument)
        .filter(KnowledgeDocument.kb_id == kb_id)
        .order_by(KnowledgeDocument.id)
        .all()
    )
    total_chunks = 0
    for doc in docs:
        total_chunks += reindex_document(db, doc)
    db.commit()
    if embed:
        for doc in docs:
            schedule_embed_document(doc.id)
    return {
        "ok": True,
        "kb_id": kb.id,
        "documents": len(docs),
        "chunks": total_chunks,
        "embedding_scheduled": len(docs) if embed else 0,
    }