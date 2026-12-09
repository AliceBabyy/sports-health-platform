"""技能知识块向量化：复用随记的 embedding 路由，按块补齐向量。

- 路由优先 `embed.note_chunks`，未配置回落到 `embed.notes`；不新增功能键，避免模型配置页与迁移。
- 只处理 `skill_chunks`；向量 SQL 是 PostgreSQL + pgvector 专用，失败只记日志，检索退回关键词。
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
    if not bool(getattr(settings, "skill_rag_enabled", True)):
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
        logger.warning("技能知识查询向量化失败：%s", exc)
        return None
    return vector_literal(vector)


def _is_postgres(db: Session) -> bool:
    return db.bind is not None and db.bind.dialect.name == "postgresql"


def embed_skill_now(skill_key: str) -> int:
    """同步补齐一个技能下缺向量的块；返回本次写入的块数。"""
    if not is_enabled():
        return 0
    try:
        cfg, feature = _resolve()
    except Exception:
        return 0
    with SessionLocal() as db:
        if not _is_postgres(db):
            return 0
        rows = db.execute(sql_text(
            "SELECT id, text FROM skill_chunks WHERE skill_key = :key "
            "AND (embedding IS NULL OR embedding_model IS DISTINCT FROM :alias) ORDER BY id"
        ), {"key": skill_key, "alias": cfg.alias}).fetchall()
        if not rows:
            return 0
        written = 0
        try:
            for start in range(0, len(rows), EMBED_BATCH):
                batch = rows[start:start + EMBED_BATCH]
                vectors = embed_texts([row[1] for row in batch], feature)
                for row, vector in zip(batch, vectors):
                    db.execute(sql_text(
                        "UPDATE skill_chunks SET embedding = CAST(:vec AS vector), "
                        "embedding_model = :model, embedding_at = now() WHERE id = :id"
                    ), {"vec": vector_literal(vector), "model": cfg.alias, "id": int(row[0])})
                    written += 1
            db.commit()
        except (EmbeddingError, ModelConfigurationError) as exc:
            db.rollback()
            logger.warning("技能知识块向量化失败 skill=%s：%s", skill_key, exc)
            return 0
        return written


def semantic_chunk_ids(
    db: Session, skill_key: str, query: str, limit: int, source: str | None = None
) -> list[int]:
    """块级余弦召回；不可用或非 PostgreSQL 时返回空列表，由调用方退回关键词。"""
    if not _is_postgres(db) or not is_enabled():
        return []
    vector = query_vector(query)
    if vector is None:
        return []
    sql = (
        "SELECT id FROM skill_chunks WHERE skill_key = :key AND embedding IS NOT NULL "
        "AND (:source IS NULL OR source = :source) "
        "ORDER BY embedding <=> CAST(:vec AS vector) LIMIT :limit"
    )
    rows = db.execute(sql_text(sql), {
        "key": skill_key, "source": source, "vec": vector, "limit": int(limit),
    }).fetchall()
    return [int(row[0]) for row in rows]
