"""随记 service：便签 / 笔记的增删改查、分页搜索、排序与 AI 取数。

口径：
- 便签与笔记同表，按 `note_type` 分区；所有读写都带 `deleted_at IS NULL`，删除只做软删除。
- 便签排序：`sort` 升序（未填排最后），再按更新时间倒序；新便签自动取「当前最大 sort + 1」。
- 笔记排序：`sort` 优先（未填排最后），再按更新时间倒序。
- 列表搜索按「标题 > 摘要 > 正文」优先级模糊匹配：命中的字段优先靠前，而不是简单 OR。
- AI 取数（`search_for_ai`）复用同一套排序与匹配优先级，并受上下文预算约束：
  单条正文最多 `AI_ITEM_CHARS`，整次返回最多 `AI_MAX_CHARS`，超出即截断并标注。
"""
import re
from datetime import datetime

from sqlalchemy import case, func, or_
from sqlalchemy.orm import Query, Session

from app.core.exceptions import AppError
from app.modules.notes import chunk_embedding, chunks as note_chunks
from app.modules.notes import embedding as note_embedding
from app.modules.notes.models import (
    NOTE_TYPE_LABELS,
    NOTE_TYPE_NOTE,
    NOTE_TYPE_STICKY,
    NOTE_TYPES,
    Note,
)

# AI 取数上下文预算（字符数）：单条正文上限 + 一次调用总上限
AI_ITEM_CHARS = 1500
AI_MAX_CHARS = 12000
AI_DEFAULT_LIMIT = 20
CANDIDATE_LIMIT = 50          # 混合检索时关键词 / 向量各取多少条候选再融合

_ESCAPE = "\\"


def _like_pattern(keyword: str) -> str:
    """转义 LIKE 通配符，避免用户输入 % / _ 把搜索放大成全表匹配。"""
    escaped = (
        keyword.replace(_ESCAPE, _ESCAPE + _ESCAPE)
        .replace("%", _ESCAPE + "%")
        .replace("_", _ESCAPE + "_")
    )
    return f"%{escaped.lower()}%"


def _hit_flags(keyword: str):
    pattern = _like_pattern(keyword)
    on_title = func.lower(Note.title).like(pattern, escape=_ESCAPE)
    on_summary = func.lower(func.coalesce(Note.summary, "")).like(pattern, escape=_ESCAPE)
    on_content = func.lower(Note.content).like(pattern, escape=_ESCAPE)
    return on_title, on_summary, on_content


def _alive(db: Session, user_id: int, note_type: str | None = None) -> Query:
    q = db.query(Note).filter(Note.user_id == user_id, Note.deleted_at.is_(None))
    if note_type:
        q = q.filter(Note.note_type == note_type)
    return q


def _order_ranked(q: Query) -> Query:
    """统一排序：置顶优先 → sort 未填排最后 → sort 升序 → 更新时间倒序。"""
    return q.order_by(
        Note.pinned.desc(),
        Note.sort.is_(None),
        Note.sort.asc(),
        Note.updated_at.desc(),
        Note.id.desc(),
    )


def char_count(content: str | None) -> int:
    """字数按非空白字符统计，供页面「N 字」展示。"""
    return len(re.sub(r"\s", "", content or ""))


def to_dict(row: Note, *, with_content: bool = True) -> dict:
    data = {
        "id": row.id,
        "note_type": row.note_type,
        "type_label": NOTE_TYPE_LABELS.get(row.note_type, row.note_type),
        "title": row.title or "",
        "summary": row.summary,
        "color": row.color or "paper",
        "pinned": bool(row.pinned),
        "sort": row.sort,
        "char_count": char_count(row.content),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    if with_content:
        data["content"] = row.content or ""
    return data


def list_stickies(db: Session, user_id: int, limit: int = 200) -> dict:
    """便签全量（按 sort / 更新时间排），页面默认只铺前 9 条，其余走「查看全部」。"""
    rows = _order_ranked(_alive(db, user_id, NOTE_TYPE_STICKY)).limit(limit).all()
    return {"list": [to_dict(r) for r in rows], "total": len(rows)}


def list_notes(db: Session, user_id: int, page: int = 1, page_size: int = 5, keyword: str = "") -> dict:
    """笔记分页；keyword 按标题 > 摘要 > 正文的优先级排序，列表不返回正文。"""
    page = max(1, int(page))
    page_size = max(1, min(100, int(page_size)))
    q = _alive(db, user_id, NOTE_TYPE_NOTE)
    keyword = (keyword or "").strip()
    if keyword:
        on_title, on_summary, on_content = _hit_flags(keyword)
        q = q.filter(or_(on_title, on_summary, on_content))
        priority = case(
            (on_title, 0),
            (on_summary, 1),
            (on_content, 2),
            else_=3,
        )
        q = q.order_by(priority)
        q = _order_ranked(q)
    else:
        q = _order_ranked(q)
    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "list": [to_dict(r, with_content=False) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size if total else 0,
        "keyword": keyword,
    }


def get_note(db: Session, user_id: int, note_id: int) -> dict:
    row = _alive(db, user_id).filter(Note.id == note_id).first()
    if row is None:
        raise AppError(404, "随记不存在或已删除")
    return to_dict(row)


def _validate(note_type: str, title: str, summary: str | None, content: str) -> None:
    if note_type not in NOTE_TYPES:
        raise AppError(400, "随记类型不合法")
    if note_type == NOTE_TYPE_NOTE and not title:
        raise AppError(400, "笔记标题不能为空")
    if note_type == NOTE_TYPE_STICKY and not title and not content.strip():
        raise AppError(400, "便签内容不能为空")
    if summary is not None and len(summary) > 255:
        raise AppError(400, "摘要最多 255 字")


def validate_note_content(note_type: str, title: str, summary: str | None, content: str) -> None:
    """给局部修改等写入方复用的字段校验，保证和页面编辑同一套规则。"""
    _validate(note_type, title, summary, content)


def _next_sticky_sort(db: Session, user_id: int) -> int:
    current = (
        db.query(func.max(Note.sort))
        .filter(
            Note.user_id == user_id,
            Note.note_type == NOTE_TYPE_STICKY,
            Note.deleted_at.is_(None),
            Note.sort.isnot(None),
        )
        .scalar()
    )
    return int(current or 0) + 1


def create_note(db: Session, user_id: int, data) -> dict:
    note_type = data.note_type
    title = (data.title or "").strip()
    summary = data.summary
    content = data.content or ""
    _validate(note_type, title, summary, content)
    sort = data.sort
    if sort is None and note_type == NOTE_TYPE_STICKY:
        sort = _next_sticky_sort(db, user_id)
    row = Note(
        user_id=user_id,
        note_type=note_type,
        title=title,
        summary=summary or None,
        content=content,
        color=(getattr(data, "color", None) or "paper") if note_type == NOTE_TYPE_STICKY else "paper",
        pinned=bool(getattr(data, "pinned", False)),
        sort=sort,
    )
    db.add(row)
    db.flush()
    note_chunks.reindex_note(db, row.id)
    db.commit()
    db.refresh(row)
    note_embedding.schedule_embed(row.id)
    chunk_embedding.schedule_note(row.id)
    return to_dict(row)


def update_note(db: Session, user_id: int, note_id: int, data) -> dict:
    row = _alive(db, user_id).filter(Note.id == note_id).first()
    if row is None:
        raise AppError(404, "随记不存在或已删除")
    sent = getattr(data, "model_fields_set", set())
    title = (data.title if data.title is not None else row.title or "").strip()
    summary = data.summary if "summary" in sent else row.summary
    content = data.content if "content" in sent else row.content
    _validate(row.note_type, title, summary, content)
    row.title = title
    row.summary = summary or None
    row.content = content or ""
    if row.note_type == NOTE_TYPE_STICKY and "color" in sent:
        row.color = data.color or "paper"
    if "pinned" in sent:
        row.pinned = bool(data.pinned)
    if "sort" in sent:
        row.sort = data.sort
    if "content" in sent:
        note_chunks.reindex_note(db, row.id)
    db.commit()
    db.refresh(row)
    # 只有改动标题 / 摘要 / 正文才需要重算向量；改颜色、置顶、排序不触发
    if {"title", "summary", "content"} & sent:
        note_embedding.schedule_embed(row.id)
    if "content" in sent:
        chunk_embedding.schedule_note(row.id)
    return to_dict(row)


def delete_note(db: Session, user_id: int, note_id: int) -> bool:
    """软删除：只置 `deleted_at`，数据保留以便后续回收或清理。"""
    row = _alive(db, user_id).filter(Note.id == note_id).first()
    if row is None:
        return False
    row.deleted_at = datetime.now()
    note_chunks.delete_chunks(db, row.id)
    db.commit()
    return True


def reorder_stickies(db: Session, user_id: int, ids: list[int]) -> dict:
    """便签拖拽排序：按 ids 顺序写 1..N，未列出的便签保持原 sort。"""
    unique_ids = list(dict.fromkeys(ids))
    rows = (
        _alive(db, user_id, NOTE_TYPE_STICKY)
        .filter(Note.id.in_(unique_ids))
        .all()
    )
    by_id = {row.id: row for row in rows}
    updated = 0
    for index, note_id in enumerate(unique_ids, start=1):
        row = by_id.get(note_id)
        if row is None:
            continue
        row.sort = index
        updated += 1
    db.commit()
    return {"updated": updated, "ids": [nid for nid in unique_ids if nid in by_id]}


def _matched_in(title: str, summary: str | None, content: str, keyword: str) -> list[str]:
    needle = keyword.lower()
    fields = []
    if needle in (title or "").lower():
        fields.append("title")
    if needle in (summary or "").lower():
        fields.append("summary")
    if needle in (content or "").lower():
        fields.append("content")
    return fields


def search_for_ai(
    db: Session,
    user_id: int,
    keyword: str = "",
    note_type: str = "all",
    limit: int | None = None,
) -> dict:
    """AI 只读取数：关键词优先，向量只用来补足关键词没覆盖到的空位。

    顺序固定为「关键词命中（标题 > 摘要 > 正文）→ 向量命中」，两段之间不交错：
    - 关键词命中数已经够 limit（或未指定 limit）时，不调用向量接口，省一次 embedding 请求；
    - 关键词为空或不够 limit 时，才按余弦相似度取差额补在后面，语义相近但用词不同的内容靠这一步捞到；
    - 向量不可用（未配路由 / 接口失败）时静默退回纯关键词，不影响回答。
    返回结构在原有基础上增加 `retrieval` 与每条笔记的 `matched_by`。
    """
    if note_type not in ("all", *NOTE_TYPES):
        raise AppError(400, "随记类型不合法")
    if limit is not None and limit < 1:
        raise AppError(400, "limit 需为正整数")
    keyword = (keyword or "").strip()
    scope_type = None if note_type == "all" else note_type

    if keyword:
        on_title, on_summary, on_content = _hit_flags(keyword)
        keyword_q = (
            _alive(db, user_id, scope_type)
            .filter(or_(on_title, on_summary, on_content))
            .order_by(case((on_title, 0), (on_summary, 1), (on_content, 2), else_=3))
        )
        keyword_ids = [row.id for row in _order_ranked(keyword_q).limit(CANDIDATE_LIMIT).all()]
        vector_ids: list[int] = []
        # 关键词优先：命中够用就不再花一次向量请求；0 命中或不够 limit 才补
        if not keyword_ids or (limit is not None and len(keyword_ids) < limit):
            need = (limit - len(keyword_ids)) if limit is not None else CANDIDATE_LIMIT
            if need > 0:
                seen = set(keyword_ids)
                vector_ids = [
                    nid
                    for nid, _ in note_embedding.semantic_ids(
                        db, user_id, keyword, scope_type, need
                    )
                    if nid not in seen
                ]
        selected_ids = (keyword_ids + vector_ids)[:limit] if limit else keyword_ids + vector_ids
        rows_by_id = {
            row.id: row
            for row in db.query(Note).filter(
                Note.user_id == user_id, Note.deleted_at.is_(None), Note.id.in_(selected_ids)
            ).all()
        } if selected_ids else {}
        selected = [rows_by_id[nid] for nid in selected_ids if nid in rows_by_id]
        total = len(selected_ids)
        retrieval = {
            "mode": "hybrid" if vector_ids else "keyword",
            "order": "keyword_first",
            "keyword_hits": len(keyword_ids),
            "vector_hits": len(vector_ids),
            "fused": len(selected_ids),
        }
        keyword_id_set = set(keyword_ids)
        vector_id_set = set(vector_ids)
    else:
        q = _alive(db, user_id, scope_type)
        q = _order_ranked(q)
        total = q.count()
        selected = q.limit(limit).all() if limit else q.all()
        retrieval = {"mode": "recent", "vector_hits": 0}
        keyword_id_set = {row.id for row in selected}
        vector_id_set = set()

    notes: list[dict] = []
    matched = {"title": 0, "summary": 0, "content": 0}
    used = 0
    omitted = 0
    for row in selected:
        fields = _matched_in(row.title, row.summary, row.content, keyword) if keyword else []
        if keyword:
            for field in fields:
                matched[field] += 1
        in_keyword = row.id in keyword_id_set
        in_vector = row.id in vector_id_set
        matched_by = "keyword" if in_keyword else "vector" if in_vector else "recent"
        content = row.content or ""
        truncated = len(content) > AI_ITEM_CHARS
        body = content[:AI_ITEM_CHARS]
        if used + len(body) > AI_MAX_CHARS:
            omitted += 1
            continue
        used += len(body)
        notes.append({
            "id": row.id,
            "note_type": row.note_type,
            "type_label": NOTE_TYPE_LABELS.get(row.note_type, row.note_type),
            "title": row.title or "",
            "summary": row.summary,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            "char_count": char_count(row.content),
            "matched_in": fields,
            "matched_by": matched_by,
            "content": body,
            "truncated": truncated,
        })

    outlines = note_chunks.outline_by_note(db, [item["id"] for item in notes])
    for item in notes:
        outline = outlines.get(item["id"])
        item["outline"] = outline["chunks"] if outline else []
        item["outline_truncated"] = bool(outline and outline["truncated"])

    trace: list[dict] = []
    if keyword:
        trace.append({
            "stage": "keyword",
            "label": "关键词召回",
            "detail": (
                f"命中 {len(keyword_ids)} 条（标题 {matched['title']} / 摘要 {matched['summary']}"
                f" / 正文 {matched['content']}）"
            ),
            "status": "done",
        })
        if vector_ids:
            trace.append({
                "stage": "vector",
                "label": "向量补位",
                "detail": f"关键词不够 {limit or '所需'} 条，语义补 {len(vector_ids)} 条并排在后面",
                "status": "done",
            })
        else:
            trace.append({
                "stage": "vector",
                "label": "向量补位",
                "detail": "关键词已够用，本轮未调用向量接口",
                "status": "skipped",
            })
    else:
        trace.append({
            "stage": "recent",
            "label": "最近随记",
            "detail": f"按置顶 / 排序 / 更新时间取 {len(notes)} 条（共 {total} 条）",
            "status": "done",
        })
    trace.append({
        "stage": "outline",
        "label": "块索引",
        "detail": f"为 {sum(1 for item in notes if item['outline'])} 条结果附上块定位",
        "status": "done",
    })
    trace.append({
        "stage": "budget",
        "label": "上下文预算",
        "detail": f"正文 {used}/{AI_MAX_CHARS} 字，单条上限 {AI_ITEM_CHARS} 字，省略 {omitted} 条",
        "status": "done",
    })

    return {
        "keyword": keyword,
        "note_type": note_type,
        "total": total,
        "count": len(notes),
        "matched": matched if keyword else None,
        "retrieval": retrieval,
        "trace": trace,
        "budget": {
            "max_chars": AI_MAX_CHARS,
            "per_note_chars": AI_ITEM_CHARS,
            "used_chars": used,
            "omitted": omitted,
        },
        "notes": notes,
        "note": (
            "便签与笔记都存在这里，content 是 Markdown 源码；"
            "有关键词时先按关键词命中排序（标题 > 摘要 > 正文），不够时才用向量补在后面，"
            "matched_by 标明来源（keyword / vector），matched_in 是关键词命中的字段；"
            "正文超过 per_note_chars 会截断（truncated=true），整次返回受 max_chars 限制；"
            "truncated=true 表示你只看到前半段，不要把这半段当全文回写，改正文请用 patch_note；"
            "outline 是这条随记的块索引（chunk_id / 标题路径 / 字符区间），要看被截断的部分或做块级定位时，"
            "用 get_note_chunks 按 chunk_ids 或关键词取块；"
            "用户问『我记过什么』时才全量取，不要一次把全部笔记正文塞进回答。"
        ),
    }
