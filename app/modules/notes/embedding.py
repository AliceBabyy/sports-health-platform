"""随记向量化：检索文本拼接、异步落库、向量召回查询。

分工：
- 写入侧：`schedule_embed(note_id)` 只在开关打开且 embed.notes 路由可用时提交后台线程，
  算完写回 notes.embedding / embedding_model / embedding_at；失败只记日志，不影响保存。
- 读取侧：`semantic_ids()` 给 AI 取数提供余弦召回候选，`ids_needing_embedding()` 给回填脚本用。
- 所有向量 SQL 都是 PostgreSQL + pgvector 专用；测试用 SQLite 时这些路径不会进入
  （`embedding_ready()` 在没有 AI 配置的库里为 False）。
"""
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import text as sql_text
from sqlalchemy.orm import Session

from app.ai.embedding import EMBEDDING_DIM, EmbeddingError, embed_texts, embedding_ready
from app.ai.models.registry import ModelConfigurationError, resolve_embedding
from config import settings
from database import SessionLocal

logger = logging.getLogger(__name__)

NOTE_TEXT_CHARS = 2000        # 拼给向量的文本上限：标题 + 摘要 + 正文前 2000 字
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="notes-embed")
_pending: set[int] = set()
_pending_lock = threading.Lock()


def build_text(title: str | None, summary: str | None, content: str | None) -> str:
    """检索文本 = 标题 / 摘要 / 正文按行拼；正文截断，避免一次送太长。"""
    parts = [(title or "").strip(), (summary or "").strip(), (content or "").strip()]
    body = "\n".join(p for p in parts if p)
    return body[:NOTE_TEXT_CHARS]


def vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{float(x):.7f}" for x in vector) + "]"


def active_alias() -> str:
    """当前 embed.notes 路由的模型别名；不可用时返回空串。"""
    try:
        return resolve_embedding("embed.notes").alias
    except Exception:
        return ""


def is_enabled() -> bool:
    return bool(getattr(settings, "notes_embedding_enabled", True)) and embedding_ready("embed.notes")


def _write_vector(note_id: int, vector: list[float], alias: str) -> None:
    with SessionLocal() as db:
        db.execute(sql_text(
            "UPDATE notes SET embedding = CAST(:vec AS vector), embedding_model = :model, "
            "embedding_at = now() WHERE id = :id"
        ), {"vec": vector_literal(vector), "model": alias, "id": note_id})
        db.commit()


def embed_note_now(note_id: int) -> bool:
    """同步算一条并落库（回填脚本直接调用）；失败返回 False。"""
    alias = active_alias()
    if not alias:
        return False
    with SessionLocal() as db:
        row = db.execute(sql_text(
            "SELECT title, summary, content FROM notes WHERE id = :id AND deleted_at IS NULL"
        ), {"id": note_id}).first()
    if row is None:
        return False
    payload = build_text(row[0], row[1], row[2])
    try:
        vector = embed_texts([payload], "embed.notes")[0]
    except (EmbeddingError, ModelConfigurationError) as exc:
        logger.warning("随记向量化失败 id=%s：%s", note_id, exc)
        return False
    _write_vector(note_id, vector, alias)
    return True


def _worker(note_id: int) -> None:
    try:
        embed_note_now(note_id)
    finally:
        with _pending_lock:
            _pending.discard(note_id)


def schedule_embed(note_id: int) -> None:
    """保存后异步算向量：同一 id 只排一次，失败不影响接口返回。"""
    if not is_enabled():
        return
    with _pending_lock:
        if note_id in _pending:
            return
        _pending.add(note_id)
    _executor.submit(_worker, note_id)


def semantic_ids(
    db: Session,
    user_id: int,
    query: str,
    note_type: str | None = None,
    limit: int = 50,
) -> list[tuple[int, float]]:
    """把查询语句向量化后做余弦召回，返回 [(note_id, 相似度)]，相似度降序。

    任何一步不可用都返回空列表，由调用方退回纯关键词检索。
    """
    if not is_enabled() or not (query or "").strip():
        return []
    try:
        vector = embed_texts([query.strip()[:NOTE_TEXT_CHARS]], "embed.notes")[0]
    except (EmbeddingError, ModelConfigurationError) as exc:
        logger.warning("随记查询向量化失败：%s", exc)
        return []
    rows = db.execute(sql_text(
        "SELECT id, 1 - (embedding <=> CAST(:vec AS vector)) AS score FROM notes "
        "WHERE user_id = :uid AND deleted_at IS NULL AND embedding IS NOT NULL "
        "AND (:ntype IS NULL OR note_type = :ntype) "
        "ORDER BY embedding <=> CAST(:vec AS vector) LIMIT :limit"
    ), {"vec": vector_literal(vector), "uid": user_id, "ntype": note_type,
        "limit": int(limit)}).fetchall()
    return [(int(r[0]), float(r[1])) for r in rows]


def ids_needing_embedding(db: Session, alias: str, limit: int | None = None) -> list[int]:
    """待回填的 id：没有向量，或向量是别的模型算的。"""
    sql = ("SELECT id FROM notes WHERE deleted_at IS NULL "
           "AND (embedding IS NULL OR embedding_model IS DISTINCT FROM :alias) "
           "ORDER BY updated_at DESC, id DESC")
    if limit:
        sql += " LIMIT :limit"
    params = {"alias": alias}
    if limit:
        params["limit"] = int(limit)
    return [int(r[0]) for r in db.execute(sql_text(sql), params).fetchall()]


def vector_dims() -> int:
    return EMBEDDING_DIM
