"""随记块向量化：块级异步写入与查询向量。

- 功能键优先 `embed.note_chunks`，未配置时回落到 `embed.notes`，避免新增路由后旧库直接失效；
- 只处理 `note_chunks`，与整篇 `notes.embedding` 互不影响；
- 向量 SQL 仅 PostgreSQL 可用，失败只记日志，检索自动退回关键词。
"""
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import text as sql_text

from app.ai.embedding import EmbeddingError, embed_texts, embedding_ready
from app.ai.models.registry import ModelConfigurationError, resolve_embedding
from config import settings
from database import SessionLocal
from .embedding import vector_literal

logger = logging.getLogger(__name__)

PRIMARY_FEATURE = "embed.note_chunks"
FALLBACK_FEATURE = "embed.notes"
EMBED_BATCH = 10
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="note-chunks-embed")
_pending: set[int] = set()
_pending_lock = threading.Lock()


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
    if not bool(getattr(settings, "notes_embedding_enabled", True)):
        return False
    if embedding_ready(PRIMARY_FEATURE):
        return True
    return embedding_ready(FALLBACK_FEATURE)


def query_vector(query: str) -> str | None:
    """把查询语句转成 pgvector 字面量；不可用时返回 None。"""
    if not is_enabled() or not (query or "").strip():
        return None
    try:
        _cfg, feature = _resolve()
        vector = embed_texts([query.strip()[:2000]], feature)[0]
    except (EmbeddingError, ModelConfigurationError) as exc:
        logger.warning("随记块查询向量化失败：%s", exc)
        return None
    return vector_literal(vector)


def _write_vector(chunk_id: int, vector: list[float], alias: str) -> None:
    with SessionLocal() as db:
        db.execute(sql_text(
            "UPDATE note_chunks SET embedding = CAST(:vec AS vector), embedding_model = :model, "
            "embedding_at = now() WHERE id = :id"
        ), {"vec": vector_literal(vector), "model": alias, "id": chunk_id})
        db.commit()


def embed_note_chunks_now(note_id: int) -> bool:
    """同步补齐一条笔记下缺向量的块（回填脚本直接调用）。"""
    try:
        cfg, feature = _resolve()
    except Exception:
        return False
    with SessionLocal() as db:
        rows = db.execute(sql_text(
            "SELECT id, text FROM note_chunks WHERE note_id = :nid "
            "AND (embedding IS NULL OR embedding_model IS DISTINCT FROM :alias) ORDER BY ordinal"
        ), {"nid": note_id, "alias": cfg.alias}).fetchall()
    if not rows:
        return True
    try:
        for start in range(0, len(rows), EMBED_BATCH):
            batch = rows[start:start + EMBED_BATCH]
            vectors = embed_texts([row[1] for row in batch], feature)
            for row, vector in zip(batch, vectors):
                _write_vector(int(row[0]), vector, cfg.alias)
    except (EmbeddingError, ModelConfigurationError) as exc:
        logger.warning("随记块向量化失败 note_id=%s：%s", note_id, exc)
        return False
    return True


def _worker(note_id: int) -> None:
    try:
        embed_note_chunks_now(note_id)
    finally:
        with _pending_lock:
            _pending.discard(note_id)


def schedule_note(note_id: int) -> None:
    """正文变更后异步补块向量：同一 note 只排一次，失败不影响保存。"""
    if not is_enabled():
        return
    with _pending_lock:
        if note_id in _pending:
            return
        _pending.add(note_id)
    _executor.submit(_worker, note_id)
