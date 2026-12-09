"""技能知识检索：关键词优先，向量只补关键词没覆盖到的空位。

顺序固定为「关键词命中（标题权重高于正文）→ 向量命中」，两段不交错：
- 关键词命中数已够 limit 时不发 embedding 请求；
- 技能调用时的自动检索走 ``prefer_keyword``：只要有标题级强命中就只用关键词，
  把 embedding 请求留给“关键词完全没命中”的情况，压低单次技能调用延迟；
- 命中不够才按余弦取差额补在后面；
- 向量不可用（未配路由 / 接口失败 / 非 PostgreSQL）时静默退回纯关键词。

检索只读：索引过期时用内存切块兜底，并把重建任务丢到后台。
同一技能 + 同一问法的结果短时缓存（``skill_rag_cache_ttl_seconds``，0 关闭）。
"""
from __future__ import annotations

import copy
import re
import threading
import time

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai.skills import SkillPackage, get_package
from app.core.exceptions import AppError
from config import settings
from . import embedding, index
from .chunking import split_source
from .models import SkillChunk

_STOPWORDS = (
    "怎么", "如何", "怎样", "什么", "哪些", "多少", "为什么", "是否", "一下",
    "介绍", "讲讲", "说说", "请问", "可以", "需要", "应该", "还有",
)
_SPLIT_RE = re.compile(r"[\s，。！？；：、,.!?;:()（）\[\]【】\"'“”‘’]+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_MAX_TERMS = 16
# 检索结果缓存：key -> (过期时间, 结果)；只缓存索引就绪的只读结果
_CACHE: dict[tuple, tuple[float, dict]] = {}
_CACHE_LOCK = threading.Lock()


def _cache_ttl() -> float:
    return float(getattr(settings, "skill_rag_cache_ttl_seconds", 300) or 0)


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
    ttl = _cache_ttl()
    if ttl <= 0:
        return
    limit = max(1, int(getattr(settings, "skill_rag_cache_size", 128) or 128))
    with _CACHE_LOCK:
        if len(_CACHE) >= limit:
            for stale_key in [k for k, (exp, _v) in _CACHE.items() if exp < time.monotonic()]:
                _CACHE.pop(stale_key, None)
            while len(_CACHE) >= limit:
                _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = (time.monotonic() + ttl, copy.deepcopy(value))


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def _index_signature(db: Session, skill_key: str) -> tuple[int, int]:
    count, max_id = (
        db.query(func.count(SkillChunk.id), func.max(SkillChunk.id))
        .filter(SkillChunk.skill_key == skill_key)
        .one()
    )
    return int(count or 0), int(max_id or 0)


def _normalise_query(query: str) -> str:
    return " ".join((query or "").split()).lower()


def _clip_text(text: str, remain: int) -> str:
    """按段落/句子边界截断，避免半句话进上下文。"""
    if len(text) <= remain:
        return text
    cut = text[:remain]
    floor = max(40, int(remain * 0.6))
    for separator in ("\n\n", "\n", "。", "；", "！", "？"):
        position = cut.rfind(separator)
        if position >= floor:
            return cut[:position + len(separator)].rstrip()
    return cut.rstrip()


def query_terms(query: str) -> list[str]:
    """把查询拆成关键词项：去问句词后按标点/空格切；中文长串补 2 字滑窗。"""
    text = (query or "").strip().lower()
    for word in _STOPWORDS:
        text = text.replace(word, " ")
    terms: list[str] = []
    for token in _SPLIT_RE.split(text):
        token = token.strip()
        if not token:
            continue
        if _CJK_RE.search(token):
            if len(token) <= 4:
                terms.append(token)
            else:
                terms.extend(token[i:i + 2] for i in range(len(token) - 1))
        elif len(token) >= 2:
            terms.append(token)
    seen: set[str] = set()
    ordered: list[str] = []
    for term in terms:
        if term in seen:
            continue
        seen.add(term)
        ordered.append(term)
        if len(ordered) >= _MAX_TERMS:
            break
    return ordered


def _chunk_dict(row: SkillChunk | dict, **extra) -> dict:
    if isinstance(row, dict):
        data = dict(row)
    else:
        data = {
            "chunk_id": row.id,
            "source": row.source,
            "ordinal": row.ordinal,
            "heading_path": row.heading_path,
            "start_offset": row.start_offset,
            "end_offset": row.end_offset,
            "text": row.text,
            "text_hash": row.text_hash,
        }
    data["chars"] = len(data.get("text") or "")
    data.update(extra)
    return data


def _memory_chunks(texts: dict[str, str], source: str | None) -> list[dict]:
    chunks: list[dict] = []
    for name, text in texts.items():
        if source and name != source:
            continue
        for piece in split_source(text):
            chunks.append({
                "chunk_id": None, "source": name, "ordinal": piece.ordinal,
                "heading_path": piece.heading_path, "start_offset": piece.start,
                "end_offset": piece.end, "text": piece.text, "text_hash": piece.text_hash,
            })
    return chunks


def _keyword_hits(chunks: list[dict], terms: list[str]) -> list[tuple[int, dict]]:
    hits: list[tuple[int, dict]] = []
    for chunk in chunks:
        heading = (chunk.get("heading_path") or "").lower()
        text = (chunk.get("text") or "").lower()
        score = 0
        for term in terms:
            if term in heading:
                score += 3
            elif term in text:
                score += 1
        if score:
            hits.append((score, chunk))
    hits.sort(key=lambda item: (
        -item[0], item[1].get("source") or "", item[1].get("ordinal") or 0,
    ))
    return hits


def _informative_terms(chunks: list[dict], terms: list[str]) -> list[str]:
    """过滤“几乎每块都有”的常见词，避免中文滑窗词项把无关块顶上来。"""
    total = len(chunks)
    if total == 0:
        return []
    ceiling = max(3, int(total * 0.35))
    kept: list[str] = []
    for term in terms:
        hits = sum(
            1 for chunk in chunks
            if term in (chunk.get("heading_path") or "").lower()
            or term in (chunk.get("text") or "").lower()
        )
        if 0 < hits <= ceiling:
            kept.append(term)
    return kept


def _fetch_rows(db: Session, skill_key: str, ids: list[int]) -> list[SkillChunk]:
    if not ids:
        return []
    rows = db.query(SkillChunk).filter(
        SkillChunk.skill_key == skill_key, SkillChunk.id.in_(ids)
    ).all()
    order = {chunk_id: position for position, chunk_id in enumerate(ids)}
    return sorted(rows, key=lambda row: order.get(row.id, len(order)))


def _package_or_404(skill_key: str) -> SkillPackage:
    package = get_package(skill_key)
    if package is None:
        raise AppError(404, f"技能包不存在：{skill_key}")
    return package


def _limit(value: int | None) -> int:
    maximum = int(getattr(settings, "skill_rag_max_limit", 10))
    default = int(getattr(settings, "skill_rag_default_limit", 5))
    if value is None:
        return default
    if value < 1:
        raise AppError(400, "limit 需为正整数")
    return min(int(value), maximum)


def search(
    db: Session,
    skill_key: str,
    query: str,
    limit: int | None = None,
    source: str | None = None,
    *,
    prefer_keyword: bool = False,
) -> dict:
    package = _package_or_404(skill_key)
    keyword = (query or "").strip()
    if not keyword:
        raise AppError(400, "query 不能为空")
    limit = _limit(limit)
    source = (source or "").strip() or None
    if source and source not in package.references:
        raise AppError(404, f"参考文档不存在：{source}")

    if not package.references:
        return {
            "ok": True, "skill": package.key, "skill_name": package.name,
            "mode": "empty", "query": keyword, "source": source, "count": 0,
            "limit": limit, "retrieval": {"keyword_hits": 0, "vector_hits": 0, "fused": 0},
            "chunks": [], "references": [],
            "note": "该技能没有参考知识库，按技能指令直接回答即可。",
        }

    signature = _index_signature(db, package.key)
    cache_key = (
        package.key, _normalise_query(keyword), limit, source, prefer_keyword, signature,
    )
    cached = _cache_get(cache_key)
    if cached is not None:
        cached["cached"] = True
        return cached

    texts = index.source_texts(package)
    stale = index.is_stale(db, package.key, texts)
    if stale:
        index.schedule_index(package.key)
        chunks = _memory_chunks(texts, source)
    else:
        query_rows = db.query(SkillChunk).filter(SkillChunk.skill_key == package.key)
        if source:
            query_rows = query_rows.filter(SkillChunk.source == source)
        chunks = [_chunk_dict(row) for row in query_rows.order_by(
            SkillChunk.source, SkillChunk.ordinal
        ).all()]

    terms = _informative_terms(chunks, query_terms(keyword) or [keyword])
    hits: list[tuple[int, dict]] = []
    seen_hashes: set[str] = set()
    for score, chunk in _keyword_hits(chunks, terms):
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

    # 技能调用时的自动检索：有标题级强命中就直接用关键词，把 embedding 留到没命中时
    fast_keyword = prefer_keyword and bool(strong)
    need_vector = (len(hits) < limit or not strong) and not stale and not fast_keyword

    vector_hits: list[dict] = []
    if need_vector:
        ids = embedding.semantic_chunk_ids(
            db, package.key, keyword, max(limit - len(picked), 1) * 2, source
        )
        for row in _fetch_rows(db, package.key, ids):
            if row.text_hash in picked_hashes:
                continue
            if len(picked) + len(vector_hits) >= limit:
                break
            vector_hits.append(_chunk_dict(row, matched_by="vector"))
            picked_hashes.add(row.text_hash)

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

    budget = int(getattr(settings, "skill_rag_max_chars", 2500))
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
            item["text"] = _clip_text(text, remain)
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
    elif stale:
        vector_note = "索引重建中，本次只用关键词"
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
        "skill": package.key,
        "skill_name": package.name,
        "mode": mode,
        "query": keyword,
        "source": source,
        "limit": limit,
        "count": len(final),
        "retrieval": {
            "mode": mode,
            "order": "keyword_first",
            "prefer_keyword": prefer_keyword,
            "keyword_hits": len(hits),
            "vector_hits": len(vector_hits),
            "fused": len(final),
            "truncated": truncated,
            "index": "building" if stale else "ready",
        },
        "chunks": final,
        "references": list(package.references),
        "trace": trace,
        "note": (
            "chunk 是参考文档的一段，source + heading_path 是来源定位；"
            "需要上下文时用 chunk_id 调 get_skill_chunks，不要凭记忆补全未返回的内容。"
        ),
    }
    if not stale:
        _cache_put(cache_key, payload)
    return payload


def read_chunks(
    db: Session,
    skill_key: str,
    chunk_ids: list[int] | None = None,
    source: str | None = None,
    heading: str | None = None,
    ordinal: int | None = None,
    limit: int | None = None,
) -> dict:
    package = _package_or_404(skill_key)
    limit = _limit(limit)
    source = (source or "").strip() or None
    if source and source not in package.references:
        raise AppError(404, f"参考文档不存在：{source}")

    if not package.references:
        return {
            "ok": True, "skill": package.key, "skill_name": package.name,
            "mode": "empty", "count": 0, "chunks": [], "references": [],
            "note": "该技能没有参考知识库。",
        }

    base = db.query(SkillChunk).filter(SkillChunk.skill_key == package.key)
    if source:
        base = base.filter(SkillChunk.source == source)
    mode = "list"
    if chunk_ids:
        mode = "ids"
        ids = [int(item) for item in chunk_ids][:limit]
        rows = _fetch_rows(db, package.key, ids)
        found = {row.id for row in rows}
        missing = [str(chunk_id) for chunk_id in ids if chunk_id not in found]
        if missing:
            raise AppError(404, f"知识块不存在或不属于该技能：{', '.join(missing)}")
    elif source and ordinal is not None:
        mode = "neighbors"
        rows = base.filter(
            SkillChunk.ordinal >= max(0, int(ordinal) - 1),
            SkillChunk.ordinal <= int(ordinal) + 1,
        ).order_by(SkillChunk.ordinal).limit(limit).all()
    elif source and (heading or "").strip():
        mode = "heading"
        literal = heading.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = base.filter(
            SkillChunk.heading_path.ilike(f"%{literal}%", escape="\\")
        ).order_by(SkillChunk.ordinal).limit(limit).all()
    elif source:
        mode = "source"
        rows = base.order_by(SkillChunk.ordinal).limit(limit).all()
    else:
        rows = base.order_by(SkillChunk.source, SkillChunk.ordinal).limit(limit).all()

    chunks = [_chunk_dict(row) for row in rows]
    return {
        "ok": True,
        "skill": package.key,
        "skill_name": package.name,
        "mode": mode,
        "source": source,
        "count": len(chunks),
        "total_chars": sum(item["chars"] for item in chunks),
        "chunks": chunks,
        "references": list(package.references),
        "note": "chunk_id 只在当前索引版本内有效；索引重建后需要重新检索。",
    }
