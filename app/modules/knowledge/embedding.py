"""内置知识块向量化：复用随记的 embedding 路由，按块补齐向量。

- 路由优先 ``embed.note_chunks``，未配置回落到 ``embed.notes``；不新增功能键。
- 只处理 ``knowledge_chunks``；向量 SQL 是 PostgreSQL + pgvector 专用，
  非 PostgreSQL、未配路由或接口失败时静默跳过，检索退回纯关键词。
- 参与向量化的文本 = 文档标题 + 标题路径 + 正文，让同一段落在不同文档里也能区分语义。
"""
from __future__ import annotations

import logging

from sqlalchemy import text as sql_text
from sqlalchemy.orm import Session

from app.ai.embedding import EmbeddingError, embed_texts, embedding_ready
from app.ai.models.registry import ModelConfigurationError, resolve_embedding
from config import settings
from database import SessionLocal

logger = logging.getLogger(__name__)

PRIMARY_FEATURE = "embed.note_chunks"
FALLBACK_FEATURE = "embed.notes"
EMBED_BATCH = 10
QUERY_CHARS = 2000
EMBED_TEXT_CHARS = 1600


def _resolve():
    try:
        return resolve_embedding(PRIMARY_FEATURE), PRIMARY_FEATURE
    except Exception:
        return resolve_embedding(FALLBACK_FEATURE), FALLBACK_FEATURE


def active_alias() -> str:
    try:
        return _resolve()[0].alias
    except Exception:
        return ""


def is_enabled() -> bool:
    if not bool(getattr(settings, "knowledge_rag_enabled", True)):
        return False
    if embedding_ready(PRIMARY_FEATURE):
        return True
    return embedding_ready(FALLBACK_FEATURE)


def vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{float(x):.7f}" for x in vector) + "]"


def query_vector(query: str) -> str | None:
    if not is_enabled() or not (query or "").strip():
        return None
    try:
        _cfg, feature = _resolve()
        vector = embed_texts([query.strip()[:QUERY_CHARS]], feature)[0]
    except (EmbeddingError, ModelConfigurationError) as exc:
        logger.warning("知识库查询向量化失败：%s", exc)
        return None
    return vector_literal(vector)


def _is_postgres(db: Session) -> bool:
    return db.bind is not None and db.bind.dialect.name == "postgresql"


def embed_input(title: str, heading_path: str, text: str) -> str:
    """拼出参与向量化的文本（不影响入库与展示的原文）。"""
    joined = "\n".join(part for part in (title or "", heading_path or "", text or "") if part)
    return joined[:EMBED_TEXT_CHARS]


def embed_document_now(document_id: int) -> int:
    """同步补齐一篇文档下缺向量的块；返回本次写入的块数。"""
    if not is_enabled():
        return 0
    try:
        cfg, feature = _resolve()
    except Exception:
        return 0
    with SessionLocal() as db:
        if not _is_postgres(db):
            return 0
        doc_row = db.execute(sql_text(
            "SELECT title FROM knowledge_documents WHERE id = :id"
        ), {"id": int(document_id)}).fetchone()
        if doc_row is None:
            return 0
        title = doc_row[0]
        rows = db.execute(sql_text(
            "SELECT id, heading_path, text FROM knowledge_chunks WHERE document_id = :id "
            "AND (embedding IS NULL OR embedding_model IS DISTINCT FROM :alias) ORDER BY id"
        ), {"id": int(document_id), "alias": cfg.alias}).fetchall()
        written = 0
        try:
            for start in range(0, len(rows), EMBED_BATCH):
                batch = rows[start:start + EMBED_BATCH]
                inputs = [embed_input(title, row[1], row[2]) for row in batch]
                vectors = embed_texts(inputs, feature)
                for row, vector in zip(batch, vectors):
                    db.execute(sql_text(
                        "UPDATE knowledge_chunks SET embedding = CAST(:vec AS vector), "
                        "embedding_model = :model, embedding_at = now() WHERE id = :id"
                    ), {"vec": vector_literal(vector), "model": cfg.alias, "id": int(row[0])})
                    written += 1
            db.execute(sql_text(
                "UPDATE knowledge_documents SET embedding_model = :model WHERE id = :id"
            ), {"model": cfg.alias, "id": int(document_id)})
            db.commit()
        except (EmbeddingError, ModelConfigurationError) as exc:
            db.rollback()
            logger.warning("知识库知识块向量化失败 document=%s：%s", document_id, exc)
            return 0
        return written


def semantic_chunk_ids(
    db: Session,
    kb_ids: list[int],
    query: str,
    limit: int,
    document_id: int | None = None,
) -> list[int]:
    """块级余弦召回；不可用或非 PostgreSQL 时返回空列表，由调用方退回关键词。"""
    if not kb_ids or not _is_postgres(db) or not is_enabled():
        return []
    vector = query_vector(query)
    if vector is None:
        return []
    id_list = ",".join(str(int(item)) for item in kb_ids)
    sql = (
        f"SELECT id FROM knowledge_chunks WHERE kb_id IN ({id_list}) "
        "AND embedding IS NOT NULL AND (:document_id IS NULL OR document_id = :document_id) "
        "ORDER BY embedding <=> CAST(:vec AS vector) LIMIT :limit"
    )
    rows = db.execute(sql_text(sql), {
        "document_id": document_id, "vec": vector, "limit": int(limit),
    }).fetchall()
    return [int(row[0]) for row in rows]