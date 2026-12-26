"""内置知识库检索：关键词优先，向量只补关键词没覆盖到的空位。

口径与技能知识检索（app/modules/skills_knowledge/search.py）一致：
- 标题路径命中权重 3、正文命中权重 1；强命中（>=3）排在前面；
- 关键词命中已够 limit 时不发 embedding 请求；``prefer_keyword`` 时有强命中就跳过向量；
- 不够才按余弦取差额补在后面；向量不可用（未配路由 / 接口失败 / 非 PostgreSQL）时静默退回关键词；
- 结果预算按 ``knowledge_rag_max_chars`` 裁剪；同一范围 + 同一问法短时缓存。

作用域由调用方传入 ``kb_keys``（角色授权后的有效知识库键列表，None 表示全部启用库），
工具层只读，不写索引。
"""
from __future__ import annotations

import copy
import threading
import time

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.chunk_search import clip_text, informative_terms, keyword_hits, query_terms
from app.core.exceptions import AppError
from config import settings
from . import embedding
from .models import KnowledgeBase, KnowledgeChunk, KnowledgeDocument

_CACHE: dict[tuple, tuple[float, dict]] = {}
_CACHE_LOCK = threading.Lock()


def _cache_ttl() -> float:
    return float(getattr(settings, "knowledge_rag_cache_ttl_seconds", 300) or 0)


def _cache_size() -> int:
    return max(1, int(getattr(settings, "knowledge_rag_cache_size", 128) or 128))


def _cache_get(key: tuple) -> dict | None:
    if _cache_ttl() <= 0:
        return None
    with _CACHE_LOCK:
        item = _CACHE.get(key)
        if item is None:
            return None
        expires_at, value = item
        if expires_at < time.monotonic():
            _CACHE.pop(key, None)
            return None
        return copy.deepcopy(value)


def _cache_put(key: tuple, value: dict) -> None:
    if _cache_ttl() <= 0:
        return
    limit = _cache_size()
    with _CACHE_LOCK:
        if len(_CACHE) >= limit:
            for stale_key in [k for k, (exp, _v) in _CACHE.items() if exp < time.monotonic()]:
                _CACHE.pop(stale_key, None)
            while len(_CACHE) >= limit:
                _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = (time.monotonic() + _cache_ttl(), copy.deepcopy(value))


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def _limit(value: int | None) -> int:
    maximum = int(getattr(settings, "knowledge_rag_max_limit", 10))
    default = int(getattr(settings, "knowledge_rag_default_limit", 4))
    if value is None:
        return default
    if value < 1:
        raise AppError(400, "limit 需为正整数")
    return min(int(value), maximum)


def _scope_bases(
    db: Session,
    kb_keys: list[str] | frozenset[str] | set[str] | None,
    *,
    kb_key: str | None = None,
    include_disabled: bool = False,
) -> list[KnowledgeBase]:
    """解析本次检索可用的知识库：默认只含启用库，再按授权键 / 指定键收窄。"""
    query = db.query(KnowledgeBase)
    if not include_disabled:
        query = query.filter(KnowledgeBase.status == "active")
    bases = query.order_by(KnowledgeBase.sort_order, KnowledgeBase.id).all()
    if kb_key:
        base = next((item for item in bases if item.kb_key == kb_key), None)
        if base is None:
            exists = db.query(KnowledgeBase).filter(KnowledgeBase.kb_key == kb_key).first()
            if exists is None:
                raise AppError(404, f"知识库不存在：{kb_key}")
            raise AppError(403, f"知识库未启用：{kb_key}")
        bases = [base]
    if kb_keys is not None:
        allowed = set(kb_keys)
        bases = [item for item in bases if item.kb_key in allowed]
    return bases


def scope_bases(
    db: Session,
    kb_keys: list[str] | frozenset[str] | set[str] | None,
    *,
    kb_key: str | None = None,
    include_disabled: bool = False,
) -> list[KnowledgeBase]:
    """解析本次检索可用的知识库（工具层预取展示名称时复用同一范围口径）。"""
    return _scope_bases(db, kb_keys, kb_key=kb_key, include_disabled=include_disabled)


def _scope_chunks(db: Session, kb_ids: list[int], document_id: int | None = None) -> list[dict]:
    if not kb_ids:
        return []
    query = (
        db.query(
            KnowledgeChunk,
            KnowledgeDocument.title,
            KnowledgeDocument.source,
            KnowledgeBase.kb_key,
            KnowledgeBase.name,
        )
        .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
        .join(KnowledgeBase, KnowledgeChunk.kb_id == KnowledgeBase.id)
        .filter(KnowledgeChunk.kb_id.in_(kb_ids))
    )
    if document_id is not None:
        query = query.filter(KnowledgeChunk.document_id == document_id)
    rows = query.order_by(
        KnowledgeChunk.kb_id, KnowledgeChunk.document_id, KnowledgeChunk.ordinal
    ).all()
    chunks: list[dict] = []
    for chunk, doc_title, doc_source, kb_key, kb_name in rows:
        chunks.append(_chunk_dict({
            "chunk_id": chunk.id,
            "kb_key": kb_key,
            "kb_name": kb_name,
            "document_id": chunk.document_id,
            "document_title": doc_title,
            "source": doc_source or doc_title,
            "ordinal": chunk.ordinal,
            "heading_path": chunk.heading_path,
            "start_offset": chunk.start_offset,
            "end_offset": chunk.end_offset,
            "text": chunk.text,
            "text_hash": chunk.text_hash,
            "kb_id": chunk.kb_id,
        }))
    return chunks


def _chunk_dict(row: KnowledgeChunk | dict, **extra) -> dict:
    if isinstance(row, dict):
        data = dict(row)
    else:
        data = {
            "chunk_id": row.id,
            "kb_id": row.kb_id,
            "document_id": row.document_id,
            "ordinal": row.ordinal,
            "heading_path": row.heading_path,
            "start_offset": row.start_offset,
            "end_offset": row.end_offset,
            "text": row.text,
            "text_hash": row.text_hash,
        }
    data.pop("kb_id", None)
    data["chars"] = len(data.get("text") or "")
    data.update(extra)
    return data


def _index_signature(db: Session, kb_ids: list[int]) -> tuple[int, int]:
    if not kb_ids:
        return 0, 0
    count, max_id = (
        db.query(func.count(KnowledgeChunk.id), func.max(KnowledgeChunk.id))
        .filter(KnowledgeChunk.kb_id.in_(kb_ids))
        .one()
    )
    return int(count or 0), int(max_id or 0)


def _normalise_query(query: str) -> str:
    return " ".join((query or "").split()).lower()


def search(
    db: Session,
    query: str,
    *,
    kb_keys: list[str] | frozenset[str] | set[str] | None = None,
    kb_key: str | None = None,
    document_id: int | None = None,
    limit: int | None = None,
    prefer_keyword: bool = False,
    include_disabled: bool = False,
) -> dict:
    """在可用知识库里检索知识块。``kb_keys=None`` 表示全部启用库（管理员页/不限授权时）。"""
    keyword = (query or "").strip()
    if not keyword:
        raise AppError(400, "query 不能为空")
    limit = _limit(limit)
    bases = _scope_bases(db, kb_keys, kb_key=kb_key, include_disabled=include_disabled)
    base_keys = [item.kb_key for item in bases]
    base_ids = [item.id for item in bases]

    if not bases:
        note = (
            "当前角色没有可用的知识库（未授权或已停用）。"
            if kb_keys is not None
            else "当前没有启用的知识库，请先在知识库管理页创建或启用。"
        )
        return {
            "ok": True, "mode": "empty", "query": keyword, "limit": limit,
            "kb_keys": [], "count": 0,
            "retrieval": {"mode": "empty", "keyword_hits": 0, "vector_hits": 0, "fused": 0},
            "chunks": [], "trace": [],
            "note": note,
        }

    if document_id is not None:
        doc = db.get(KnowledgeDocument, int(document_id))
        if doc is None or doc.kb_id not in base_ids:
            raise AppError(404, "文档不存在或不在当前知识库范围内")

    signature = _index_signature(db, base_ids)
    cache_key = (
        tuple((item.id, item.kb_key, item.name, item.status) for item in bases),
        _normalise_query(keyword), limit, document_id, prefer_keyword, include_disabled, signature,
    )
    cached = _cache_get(cache_key)
    if cached is not None:
        cached["cached"] = True
        return cached

    chunks = _scope_chunks(db, base_ids, document_id)
    if not chunks:
        return {
            "ok": True, "mode": "empty", "query": keyword, "limit": limit,
            "kb_keys": base_keys, "count": 0,
            "retrieval": {"mode": "empty", "keyword_hits": 0, "vector_hits": 0, "fused": 0},
            "chunks": [], "trace": [],
            "note": "范围内还没有可检索的知识块。",
        }

    terms = informative_terms(chunks, query_terms(keyword) or [keyword])
    hits: list[tuple[int, dict]] = []
    seen_hashes: set[str] = set()
    for score, chunk in keyword_hits(chunks, terms):
        if chunk["text_hash"] in seen_hashes:
            continue
        seen_hashes.add(chunk["text_hash"])
        hits.append((score, chunk))
        if len(hits) >= limit:
            break

    strong = [(score, chunk) for score, chunk in hits if score >= 3]
    weak = [(score, chunk) for score, chunk in hits if score < 3]
    picked = [chunk for _score, chunk in strong]
    picked_hashes = {chunk["text_hash"] for chunk in picked}

    fast_keyword = prefer_keyword and bool(strong)
    need_vector = (len(hits) < limit or not strong) and not fast_keyword

    vector_hits: list[dict] = []
    if need_vector:
        ids = embedding.semantic_chunk_ids(
            db, base_ids, keyword, max(limit - len(picked), 1) * 2, document_id
        )
        by_id = {chunk["chunk_id"]: chunk for chunk in chunks}
        for chunk_id in ids:
            chunk = by_id.get(chunk_id)
            if chunk is None or chunk["text_hash"] in picked_hashes:
                continue
            if len(picked) + len(vector_hits) >= limit:
                break
            vector_hits.append(_chunk_dict(chunk, matched_by="vector"))
            picked_hashes.add(chunk["text_hash"])

    results: list[dict] = []
    for score, chunk in strong:
        results.append(_chunk_dict(chunk, score=score, matched_by="keyword"))
    results.extend(vector_hits)
    for score, chunk in weak:
        if chunk["text_hash"] in {item["text_hash"] for item in results}:
            continue
        if len(results) >= limit:
            break
        results.append(_chunk_dict(chunk, score=score, matched_by="keyword"))

    budget = int(getattr(settings, "knowledge_rag_max_chars", 2500))
    used = 0
    truncated = False
    final: list[dict] = []
    for item in results:
        text = item.get("text") or ""
        if used + len(text) > budget:
            remain = budget - used
            if remain <= 0:
                truncated = True
                break
            item["text"] = clip_text(text, remain)
            item["chars"] = len(item["text"])
            item["truncated"] = True
            truncated = True
            final.append(item)
            used += item["chars"]
            break
        used += len(text)
        final.append(item)

    mode = "hybrid" if vector_hits else ("keyword" if final else "empty")
    if fast_keyword and not vector_hits:
        vector_note = "关键词强命中，已跳过向量检索"
    elif vector_hits:
        vector_note = f"补 {len(vector_hits)} 块"
    else:
        vector_note = "关键词已够用或向量不可用，未补位"
    trace = [
        {"stage": "keyword", "label": "知识块关键词", "detail": f"命中 {len(hits)} 块",
         "status": "done" if hits else "skipped"},
        {"stage": "vector", "label": "知识块向量补位", "detail": vector_note,
         "status": "done" if vector_hits else "skipped"},
        {"stage": "result", "label": "检索完成",
         "detail": f"返回 {len(final)} 块，共 {used} 字", "status": "done"},
    ]
    payload = {
        "ok": True,
        "mode": mode,
        "query": keyword,
        "limit": limit,
        "kb_keys": base_keys,
        "count": len(final),
        "retrieval": {
            "mode": mode,
            "order": "keyword_first",
            "prefer_keyword": prefer_keyword,
            "keyword_hits": len(hits),
            "vector_hits": len(vector_hits),
            "fused": len(final),
            "truncated": truncated,
            "index": "ready",
        },
        "chunks": final,
        "trace": trace,
        "note": (
            "chunk 是知识库文档的一段，kb_key + document_title + heading_path 是来源定位；"
            "需要上下文时用 chunk_id 调 get_knowledge_chunks，不要凭记忆补全未返回的内容。"
        ),
    }
    _cache_put(cache_key, payload)
    return payload


def read_chunks(
    db: Session,
    chunk_ids: list[int] | None = None,
    *,
    kb_keys: list[str] | frozenset[str] | set[str] | None = None,
    kb_key: str | None = None,
    document_id: int | None = None,
    heading: str | None = None,
    ordinal: int | None = None,
    limit: int | None = None,
    include_disabled: bool = False,
) -> dict:
    """按 chunk_id / 文档序号上下文 / 标题路径 / 文档读取知识块（只读）。"""
    limit = _limit(limit)
    bases = _scope_bases(db, kb_keys, kb_key=kb_key, include_disabled=include_disabled)
    if not bases:
        raise AppError(403, "当前角色没有可用的知识库")
    base_ids = [item.id for item in bases]
    base_keys = [item.kb_key for item in bases]
    if document_id is not None:
        doc = db.get(KnowledgeDocument, int(document_id))
        if doc is None or doc.kb_id not in base_ids:
            raise AppError(404, "文档不存在或不在当前知识库范围内")

    base = (
        db.query(
            KnowledgeChunk,
            KnowledgeDocument.title,
            KnowledgeDocument.source,
            KnowledgeBase.kb_key,
            KnowledgeBase.name,
        )
        .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
        .join(KnowledgeBase, KnowledgeChunk.kb_id == KnowledgeBase.id)
        .filter(KnowledgeChunk.kb_id.in_(base_ids))
    )
    if document_id is not None:
        base = base.filter(KnowledgeChunk.document_id == int(document_id))

    def to_dict(row) -> dict:
        chunk, doc_title, doc_source, kb_key_value, kb_name = row
        return _chunk_dict({
            "chunk_id": chunk.id,
            "kb_key": kb_key_value,
            "kb_name": kb_name,
            "document_id": chunk.document_id,
            "document_title": doc_title,
            "source": doc_source or doc_title,
            "ordinal": chunk.ordinal,
            "heading_path": chunk.heading_path,
            "start_offset": chunk.start_offset,
            "end_offset": chunk.end_offset,
            "text": chunk.text,
            "text_hash": chunk.text_hash,
        })

    mode = "list"
    if chunk_ids:
        mode = "ids"
        ids = [int(item) for item in chunk_ids][:limit]
        fetched = base.filter(KnowledgeChunk.id.in_(ids)).all()
        by_id = {row[0].id: row for row in fetched}
        missing = [str(chunk_id) for chunk_id in ids if chunk_id not in by_id]
        if missing:
            raise AppError(404, f"知识块不存在或不在当前知识库范围内：{', '.join(missing)}")
        rows = [by_id[chunk_id] for chunk_id in ids]
    elif document_id is not None and ordinal is not None:
        mode = "neighbors"
        rows = base.filter(
            KnowledgeChunk.ordinal >= max(0, int(ordinal) - 1),
            KnowledgeChunk.ordinal <= int(ordinal) + 1,
        ).order_by(KnowledgeChunk.ordinal).limit(limit).all()
    elif document_id is not None and (heading or "").strip():
        mode = "heading"
        literal = heading.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = base.filter(
            KnowledgeChunk.heading_path.ilike(f"%{literal}%", escape="\\")
        ).order_by(KnowledgeChunk.ordinal).limit(limit).all()
    elif document_id is not None:
        mode = "document"
        rows = base.order_by(KnowledgeChunk.ordinal).limit(limit).all()
    else:
        rows = base.order_by(
            KnowledgeChunk.kb_id, KnowledgeChunk.document_id, KnowledgeChunk.ordinal
        ).limit(limit).all()

    chunks = [to_dict(row) for row in rows]
    return {
        "ok": True,
        "mode": mode,
        "kb_keys": base_keys,
        "document_id": document_id,
        "count": len(chunks),
        "total_chars": sum(item["chars"] for item in chunks),
        "chunks": chunks,
        "note": "chunk_id 只在当前索引版本内有效；重建索引后未变化的块会沿用原 id。",
    }