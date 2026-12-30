"""内置知识库管理服务：知识库与 Markdown 文档的增删改查、切块/向量化编排、检索测试。

约定：
- 知识库键（kb_key）全局唯一、创建后不可改，供角色授权与检索范围过滤使用；
- 同一知识库下文档标题唯一，便于导入脚本按标题幂等跳过；
- 文档只接受 Markdown 文本（``.md`` / ``.markdown``），保存时同步重建切块，提交后后台补向量。
"""
from __future__ import annotations

import re
from datetime import datetime

from sqlalchemy import func, text as sql_text
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from config import settings
from . import embedding, index, search
from .chunking import (
    MAX_DOC_CHARS,
    MAX_UPLOAD_BYTES,
    content_hash,
    validate_markdown,
)
from app.modules.system.dictionaries import service as dict_service
from .models import KnowledgeBase, KnowledgeChunk, KnowledgeDocument

# 兼容旧引用：运行时以字典表 knowledge.category 为准，这里仅作初始兜底。
CATEGORY_LABELS = {
    "fitness": "健身原理",
    "exercise": "动作库",
    "sex_diff": "男女差异",
    "nutrition": "营养基础",
    "sports_nutrition": "运动营养",
    "recovery": "恢复与伤痛",
    "custom": "自定义",
}
STATUS_LABELS = {"active": "启用", "disabled": "停用"}
KB_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
MAX_CHARS = MAX_DOC_CHARS


def _iso(value: datetime | None) -> str | None:
    return value.isoformat(timespec="seconds") if value else None


def _clean_text(value, *, max_len: int, field: str, required: bool = False) -> str:
    text = str(value or "").strip()
    if required and not text:
        raise AppError(400, f"{field}不能为空")
    if len(text) > max_len:
        raise AppError(400, f"{field}不能超过 {max_len} 个字符")
    return text


def _clean_status(value) -> str:
    status = str(value or "active").strip()
    if status not in STATUS_LABELS:
        raise AppError(400, "状态只能是 active 或 disabled")
    return status


def _clean_category(db: Session, value) -> str:
    raw = str(value or "custom").strip()
    code = dict_service.resolve_code(db, "knowledge.category", raw)
    if not code:
        raise AppError(400, "知识库分类无效")
    return code


def _clean_sort_order(value) -> int:
    try:
        number = int(value or 0)
    except (TypeError, ValueError):
        raise AppError(400, "排序值需为整数")
    if number < -9999 or number > 9999:
        raise AppError(400, "排序值需在 -9999 ~ 9999 之间")
    return number


def _vector_counts(db: Session, kb_ids: list[int]) -> dict[int, int]:
    if not kb_ids or db.bind is None or db.bind.dialect.name != "postgresql":
        return {}
    id_list = ",".join(str(int(item)) for item in kb_ids)
    rows = db.execute(sql_text(
        f"SELECT kb_id, COUNT(*) FROM knowledge_chunks WHERE kb_id IN ({id_list}) "
        "AND embedding IS NOT NULL GROUP BY kb_id"
    )).fetchall()
    return {int(row[0]): int(row[1]) for row in rows}


def _stats_map(db: Session) -> dict[int, dict]:
    stats: dict[int, dict] = {}
    for kb_id, doc_count, char_count in db.query(
        KnowledgeDocument.kb_id,
        func.count(KnowledgeDocument.id),
        func.coalesce(func.sum(KnowledgeDocument.char_count), 0),
    ).group_by(KnowledgeDocument.kb_id).all():
        stats[int(kb_id)] = {
            "doc_count": int(doc_count or 0),
            "chunk_count": 0,
            "char_count": int(char_count or 0),
        }
    for kb_id, chunk_count in db.query(
        KnowledgeChunk.kb_id, func.count(KnowledgeChunk.id)
    ).group_by(KnowledgeChunk.kb_id).all():
        item = stats.setdefault(int(kb_id), {"doc_count": 0, "chunk_count": 0, "char_count": 0})
        item["chunk_count"] = int(chunk_count or 0)
    return stats


def _kb_dict(
    base: KnowledgeBase,
    stat: dict | None = None,
    vector_count: int = 0,
    category_labels: dict[str, str] | None = None,
) -> dict:
    stat = stat or {}
    chunk_count = int(stat.get("chunk_count") or 0)
    labels = category_labels if category_labels is not None else CATEGORY_LABELS
    return {
        "id": base.id,
        "kb_key": base.kb_key,
        "name": base.name,
        "description": base.description or "",
        "category": base.category,
        "category_label": labels.get(base.category, base.category),
        "status": base.status,
        "status_label": STATUS_LABELS.get(base.status, base.status),
        "sort_order": base.sort_order,
        "doc_count": int(stat.get("doc_count") or 0),
        "chunk_count": chunk_count,
        "char_count": int(stat.get("char_count") or 0),
        "vector_count": int(vector_count or 0),
        "vector_ready": bool(chunk_count and vector_count >= chunk_count),
        "created_at": _iso(base.created_at),
        "updated_at": _iso(base.updated_at),
    }


def _get_kb(db: Session, kb_id: int) -> KnowledgeBase:
    base = db.get(KnowledgeBase, int(kb_id))
    if base is None:
        raise AppError(404, "知识库不存在")
    return base


def _kb_with_stats(db: Session, base: KnowledgeBase) -> dict:
    stats = _stats_map(db).get(base.id, {})
    vectors = _vector_counts(db, [base.id]).get(base.id, 0)
    return _kb_dict(base, stats, vectors, dict_service.flat_map(db, "knowledge.category"))


def list_kbs(db: Session) -> list[dict]:
    rows = db.query(KnowledgeBase).order_by(
        KnowledgeBase.sort_order, KnowledgeBase.id
    ).all()
    stats = _stats_map(db)
    vectors = _vector_counts(db, [row.id for row in rows])
    labels = dict_service.flat_map(db, "knowledge.category")
    return [
        _kb_dict(row, stats.get(row.id), vectors.get(row.id, 0), labels)
        for row in rows
    ]


def get_kb(db: Session, kb_id: int) -> dict:
    base = _get_kb(db, kb_id)
    return _kb_with_stats(db, base)


def create_kb(db: Session, data: dict) -> dict:
    kb_key = str(data.get("kb_key") or "").strip().lower().replace("-", "_")
    if not KB_KEY_RE.match(kb_key):
        raise AppError(400, "知识库键须以小写字母开头，仅含小写字母、数字、下划线，最长 48 位")
    if db.query(KnowledgeBase).filter(KnowledgeBase.kb_key == kb_key).first():
        raise AppError(409, f"知识库键已存在：{kb_key}")
    name = _clean_text(data.get("name"), max_len=48, field="名称", required=True)
    base = KnowledgeBase(
        kb_key=kb_key,
        name=name,
        description=_clean_text(data.get("description"), max_len=200, field="描述"),
        category=_clean_category(db, data.get("category")),
        status=_clean_status(data.get("status")),
        sort_order=_clean_sort_order(data.get("sort_order")),
    )
    db.add(base)
    db.commit()
    db.refresh(base)
    return _kb_with_stats(db, base)


def update_kb(db: Session, kb_id: int, data: dict) -> dict:
    base = _get_kb(db, kb_id)
    if "name" in data and data["name"] is not None:
        base.name = _clean_text(data["name"], max_len=48, field="名称", required=True)
    if "description" in data and data["description"] is not None:
        base.description = _clean_text(data["description"], max_len=200, field="描述")
    if "category" in data and data["category"] is not None:
        base.category = _clean_category(db, data["category"])
    if "status" in data and data["status"] is not None:
        base.status = _clean_status(data["status"])
    if "sort_order" in data and data["sort_order"] is not None:
        base.sort_order = _clean_sort_order(data["sort_order"])
    base.updated_at = datetime.now()
    db.commit()
    db.refresh(base)
    search.clear_cache()
    return _kb_with_stats(db, base)


def _kb_grant_references(db: Session, kb_key: str) -> tuple[int, int]:
    """统计显式授权了该知识库的角色数与通用对话配置数（NULL 表示全部，不算显式引用）。"""
    from app.modules.agent.models import AgentChatDefault, AgentPersona

    personas = [
        row for row in db.query(AgentPersona)
        .filter(AgentPersona.knowledge_grants.isnot(None)).all()
        if kb_key in (row.knowledge_grants or [])
    ]
    defaults = [
        row for row in db.query(AgentChatDefault)
        .filter(AgentChatDefault.knowledge_grants.isnot(None)).all()
        if kb_key in (row.knowledge_grants or [])
    ]
    return len(personas), len(defaults)


def delete_kb(db: Session, kb_id: int) -> dict:
    base = _get_kb(db, kb_id)
    persona_refs, default_refs = _kb_grant_references(db, base.kb_key)
    if persona_refs or default_refs:
        refs = []
        if persona_refs:
            refs.append(f"{persona_refs} 个角色")
        if default_refs:
            refs.append("通用对话配置")
        raise AppError(
            409,
            f"知识库已被{'、'.join(refs)}授权，请先在「系统设置 → 内置角色」取消勾选后再删除",
        )
    doc_count = db.query(KnowledgeDocument).filter(KnowledgeDocument.kb_id == base.id).count()
    db.query(KnowledgeChunk).filter(KnowledgeChunk.kb_id == base.id).delete(synchronize_session="fetch")
    db.query(KnowledgeDocument).filter(KnowledgeDocument.kb_id == base.id).delete(synchronize_session="fetch")
    db.delete(base)
    db.commit()
    search.clear_cache()
    return {"ok": True, "deleted_documents": doc_count}


# ---------- 文档 ----------

def _doc_summary(doc: KnowledgeDocument) -> dict:
    return {
        "id": doc.id,
        "kb_id": doc.kb_id,
        "title": doc.title,
        "source": doc.source or "",
        "char_count": int(doc.char_count or 0),
        "chunk_count": int(doc.chunk_count or 0),
        "embedding_model": doc.embedding_model,
        "indexed_at": _iso(doc.indexed_at),
        "created_at": _iso(doc.created_at),
        "updated_at": _iso(doc.updated_at),
    }


def _doc_detail(doc: KnowledgeDocument) -> dict:
    data = _doc_summary(doc)
    data["content"] = doc.content or ""
    data["content_hash"] = doc.content_hash or ""
    return data


def _get_document(db: Session, document_id: int) -> KnowledgeDocument:
    doc = db.get(KnowledgeDocument, int(document_id))
    if doc is None:
        raise AppError(404, "文档不存在")
    return doc


def _ensure_unique_title(db: Session, kb_id: int, title: str, exclude_id: int | None = None) -> None:
    query = db.query(KnowledgeDocument).filter(
        KnowledgeDocument.kb_id == kb_id, KnowledgeDocument.title == title
    )
    if exclude_id is not None:
        query = query.filter(KnowledgeDocument.id != exclude_id)
    if query.first() is not None:
        raise AppError(409, f"同一知识库下已存在同名文档：{title}")


def list_documents(db: Session, kb_id: int) -> list[dict]:
    base = _get_kb(db, kb_id)
    rows = (
        db.query(KnowledgeDocument)
        .filter(KnowledgeDocument.kb_id == base.id)
        .order_by(KnowledgeDocument.updated_at.desc(), KnowledgeDocument.id.desc())
        .all()
    )
    return [_doc_summary(row) for row in rows]


def get_document(db: Session, document_id: int) -> dict:
    return _doc_detail(_get_document(db, document_id))


def list_document_chunks(db: Session, document_id: int) -> dict:
    doc = _get_document(db, document_id)
    rows = (
        db.query(KnowledgeChunk)
        .filter(KnowledgeChunk.document_id == doc.id)
        .order_by(KnowledgeChunk.ordinal)
        .all()
    )
    return {
        "document_id": doc.id,
        "title": doc.title,
        "count": len(rows),
        "chunks": [
            {
                "chunk_id": row.id,
                "ordinal": row.ordinal,
                "heading_path": row.heading_path or "",
                "chars": len(row.text or ""),
                "start_offset": row.start_offset,
                "end_offset": row.end_offset,
                "text_hash": row.text_hash,
                "text": row.text,
            }
            for row in rows
        ],
    }


def create_document(
    db: Session, kb_id: int, *, title: str, content: str, source: str = ""
) -> dict:
    base = _get_kb(db, kb_id)
    clean_title = _clean_text(title, max_len=120, field="文档标题", required=True)
    clean_source = _clean_text(source, max_len=160, field="来源文件名")
    markdown = validate_markdown(content)
    _ensure_unique_title(db, base.id, clean_title)
    doc = KnowledgeDocument(
        kb_id=base.id,
        title=clean_title,
        source=clean_source,
        content=markdown,
        char_count=len(markdown),
        content_hash=content_hash(markdown),
    )
    db.add(doc)
    db.flush()
    index.reindex_document(db, doc)
    base.updated_at = datetime.now()
    db.commit()
    db.refresh(doc)
    index.schedule_embed_document(doc.id)
    search.clear_cache()
    return {**_doc_detail(doc), "reindexed": True}


def update_document(
    db: Session,
    document_id: int,
    *,
    title: str | None = None,
    source: str | None = None,
    content: str | None = None,
) -> dict:
    doc = _get_document(db, document_id)
    changed_content = False
    if title is not None:
        clean_title = _clean_text(title, max_len=120, field="文档标题", required=True)
        _ensure_unique_title(db, doc.kb_id, clean_title, exclude_id=doc.id)
        doc.title = clean_title
    if source is not None:
        doc.source = _clean_text(source, max_len=160, field="来源文件名")
    if content is not None:
        markdown = validate_markdown(content)
        if content_hash(markdown) != doc.content_hash:
            doc.content = markdown
            index.reindex_document(db, doc)
            changed_content = True
    doc.updated_at = datetime.now()
    base = db.get(KnowledgeBase, doc.kb_id)
    if base is not None:
        base.updated_at = datetime.now()
    db.commit()
    db.refresh(doc)
    if changed_content:
        index.schedule_embed_document(doc.id)
    search.clear_cache()
    return {**_doc_detail(doc), "reindexed": changed_content}


def delete_document(db: Session, document_id: int) -> dict:
    doc = _get_document(db, document_id)
    db.query(KnowledgeChunk).filter(KnowledgeChunk.document_id == doc.id).delete(synchronize_session="fetch")
    db.delete(doc)
    db.commit()
    search.clear_cache()
    return {"ok": True}


# ---------- 管理操作 ----------

def reindex_kb(db: Session, kb_id: int) -> dict:
    result = index.reindex_kb(db, kb_id, embed=True)
    search.clear_cache()
    return result


def search_test(
    db: Session,
    kb_id: int,
    query: str,
    *,
    document_id: int | None = None,
    limit: int | None = None,
) -> dict:
    base = _get_kb(db, kb_id)
    return search.search(
        db,
        query,
        kb_key=base.kb_key,
        document_id=document_id,
        limit=limit,
        include_disabled=True,
    )


def kb_keys_for_scope(scope) -> list[str] | None:
    """把角色/通用对话 scope 的 ``knowledge_grants`` 转成工具可用的 kb_keys。

    None 表示不限制（全部启用库）；列表表示显式白名单，空列表表示不使用知识库。
    """
    grants = getattr(scope, "knowledge_grants", None)
    if grants is None:
        return None
    return sorted(str(item) for item in grants)


def capability_block(
    db: Session,
    kb_keys: list[str] | frozenset[str] | set[str] | None,
) -> str:
    """角色授权范围内可用知识库的动态提示段（列出 kb_key、名称与描述）。"""
    bases = (
        db.query(KnowledgeBase)
        .filter(KnowledgeBase.status == "active")
        .order_by(KnowledgeBase.sort_order, KnowledgeBase.id)
        .all()
    )
    if kb_keys is not None:
        allowed = set(kb_keys)
        bases = [base for base in bases if base.kb_key in allowed]
    if not bases:
        return (
            "## 可用内置知识库\n"
            "当前角色没有已授权的启用知识库；知识类问题如实说明未检索平台知识库，"
            "按通用知识回答即可，不要假装检索过。"
        )
    lines = ["## 可用内置知识库（当前角色仅能检索以下知识库）"]
    for base in bases:
        desc = (base.description or "").strip()
        if len(desc) > 60:
            desc = desc[:60] + "…"
        tail = f"：{desc}" if desc else ""
        lines.append(f"- {base.kb_key}（{base.name}）{tail}")
    lines.append(
        "通用知识问题先调用 search_knowledge；可用 kb_key 参数限定上述单个知识库，"
        "不传则在上述全部知识库中检索。"
    )
    return "\n".join(lines)


def runtime_hint(db: Session, scope) -> str:
    """Agent 每轮追加的可用知识库提示；总开关关闭时返回空串。"""
    if not bool(getattr(settings, "knowledge_rag_enabled", True)):
        return ""
    return capability_block(db, kb_keys_for_scope(scope))


def page_context(db: Session) -> dict:
    return {
        "categories": dict_service.options(db, "knowledge.category"),
        "limits": {
            "max_doc_chars": MAX_DOC_CHARS,
            "max_upload_kb": MAX_UPLOAD_BYTES // 1024,
        },
        "embedding_enabled": embedding.is_enabled(),
    }