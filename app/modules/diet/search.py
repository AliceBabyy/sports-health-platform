"""饮食食物检索：精确 / 前缀 / 子串 / 别名（英文、拼音、首字母）分层排序。

检索口径：
- 候选：系统食物（owner_user_id IS NULL）+ 当前用户自定义食物；SQL 以 LIKE 预筛（PG 走 pg_trgm GIN 索引）。
- 排序在应用层按「名称完全一致 > 名称前缀 > 别名完全一致 > 名称包含 > 别名前缀 > 别名包含」，
  同分按名称长度、ID 升序；1677 条系统食物量级下开销可忽略。
"""
from __future__ import annotations

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.modules.diet.constants import ALIAS_LABELS, MEAL_ORDER
from app.modules.diet.models import DietFoodAlias, DietFoodFavorite, DietFoodsLibrary
from app.modules.diet.pinyin_utils import escape_like, normalize_text
from app.modules.diet.taxonomy import TAXONOMY, taxonomy_rank
from app.modules.system.dictionaries import service as dict_service

_ALIAS_PRIORITY = {"common": 0, "english": 1, "pinyin": 2, "initials": 3}
_CANDIDATE_LIMIT = 400


def _f(value) -> float | None:
    return None if value is None else round(float(value), 2)


def visible_scope(user_id: int):
    """可见范围：系统食物 + 本人自定义食物。"""
    return or_(DietFoodsLibrary.owner_user_id.is_(None), DietFoodsLibrary.owner_user_id == user_id)


def food_brief(
    food: DietFoodsLibrary,
    matched_by: str = "",
    is_favorited: bool = False,
    root_labels: dict[str, str] | None = None,
    leaf_labels: dict[tuple[str, str], str] | None = None,
) -> dict:
    l1_code = food.category_l1 or ""
    l2_code = food.category_l2 or ""
    l1_label = (root_labels or {}).get(l1_code, l1_code)
    l2_label = (leaf_labels or {}).get((l1_code, l2_code), l2_code)
    return {
        "id": food.id,
        "name": food.name,
        "english_name": food.english_name or "",
        "category_l1": l1_label,
        "category_l2": l2_label,
        "category_l1_code": l1_code,
        "category_l2_code": l2_code,
        "energy_kcal": _f(food.energy_kcal),
        "protein_g": _f(food.protein_g),
        "fat_g": _f(food.fat_g),
        "carb_g": _f(food.carb_g),
        "gi": _f(food.gi),
        "is_custom": food.owner_user_id is not None,
        "is_favorited": bool(is_favorited),
        "matched_by": ALIAS_LABELS.get(matched_by, matched_by) if matched_by else "",
    }


def favorite_ids_for(db: Session, user_id: int, food_ids: list[int]) -> set[int]:
    """批量查询当前用户已收藏的食物 ID，用于列表 / 详情标记。"""
    if not food_ids:
        return set()
    rows = (
        db.query(DietFoodFavorite.food_id)
        .filter(DietFoodFavorite.user_id == user_id, DietFoodFavorite.food_id.in_(food_ids))
        .all()
    )
    return {row[0] for row in rows}


def _match_rank(food: DietFoodsLibrary, aliases: list[DietFoodAlias], kw: str) -> tuple[int, int, str] | None:
    name = food.name_norm
    best: tuple[int, int, str] | None = None
    if name == kw:
        best = (0, 0, "name")
    elif name.startswith(kw):
        best = (1, 0, "name")
    elif kw in name:
        best = (3, 0, "name")
    for alias in aliases:
        alias_norm = alias.alias_norm
        if alias_norm == kw:
            cand = (2, _ALIAS_PRIORITY.get(alias.alias_type, 9), alias.alias_type)
        elif alias_norm.startswith(kw):
            cand = (4, _ALIAS_PRIORITY.get(alias.alias_type, 9), alias.alias_type)
        elif kw in alias_norm:
            cand = (5, _ALIAS_PRIORITY.get(alias.alias_type, 9), alias.alias_type)
        else:
            continue
        if best is None or cand < best:
            best = cand
    return best


def search_foods(db: Session, user_id: int, keyword: str, limit: int = 20) -> dict:
    """按名称 / 英文名 / 全拼 / 首字母 / 俗称搜索可见食物。"""
    raw_keyword = (keyword or "").strip()
    kw = normalize_text(raw_keyword)
    if not kw:
        return {"keyword": raw_keyword, "list": []}
    like = f"%{escape_like(kw)}%"
    alias_food_ids = select(DietFoodAlias.food_id).where(DietFoodAlias.alias_norm.like(like, escape="\\"))
    candidates = (
        db.query(DietFoodsLibrary)
        .filter(
            visible_scope(user_id),
            or_(
                DietFoodsLibrary.name_norm.like(like, escape="\\"),
                DietFoodsLibrary.id.in_(alias_food_ids),
            ),
        )
        .limit(_CANDIDATE_LIMIT)
        .all()
    )
    if not candidates:
        return {"keyword": raw_keyword, "list": []}

    ids = [food.id for food in candidates]
    aliases_by_food: dict[int, list[DietFoodAlias]] = {fid: [] for fid in ids}
    alias_rows = (
        db.query(DietFoodAlias)
        .filter(DietFoodAlias.food_id.in_(ids), DietFoodAlias.alias_norm.like(like, escape="\\"))
        .all()
    )
    for alias in alias_rows:
        aliases_by_food.setdefault(alias.food_id, []).append(alias)

    ranked: list[tuple[tuple[int, int, int, int], DietFoodsLibrary, str]] = []
    for food in candidates:
        match = _match_rank(food, aliases_by_food.get(food.id, []), kw)
        if match is None:
            continue
        rank, _prio, matched_by = match
        representative = 0 if "代表值" in food.name else 1
        ranked.append(((rank, representative, len(food.name), food.id), food, matched_by))
    ranked.sort(key=lambda item: item[0])
    top = ranked[:limit]
    fav_ids = favorite_ids_for(db, user_id, [food.id for _key, food, _matched in top])
    root_labels, leaf_labels = dict_service.label_maps(db, "diet.food_category")
    items = [
        food_brief(
            food,
            matched_by,
            is_favorited=food.id in fav_ids,
            root_labels=root_labels,
            leaf_labels=leaf_labels,
        )
        for _key, food, matched_by in top
    ]
    return {"keyword": raw_keyword, "list": items}


def browse_foods(
    db: Session,
    user_id: int,
    *,
    category_l1: str = "",
    category_l2: str = "",
    scope: str = "all",
    page: int = 1,
    page_size: int = 30,
) -> dict:
    """分类 / 自定义 / 收藏食物浏览分页，并返回分类计数。"""
    favorite_food_ids = (
        select(DietFoodFavorite.food_id).where(DietFoodFavorite.user_id == user_id)
    )
    query = db.query(DietFoodsLibrary).filter(visible_scope(user_id))
    if scope == "system":
        query = query.filter(DietFoodsLibrary.owner_user_id.is_(None))
    elif scope == "custom":
        query = query.filter(DietFoodsLibrary.owner_user_id == user_id)
    elif scope == "favorite":
        query = query.filter(DietFoodsLibrary.id.in_(favorite_food_ids))
    category_l1 = (category_l1 or "").strip()
    category_l2 = (category_l2 or "").strip()
    l1_code = (
        dict_service.resolve_code(db, "diet.food_category", category_l1, allow_disabled=True)
        if category_l1
        else None
    )
    if category_l1:
        if l1_code:
            query = query.filter(DietFoodsLibrary.category_l1 == l1_code)
        else:
            query = query.filter(DietFoodsLibrary.category_l1 == category_l1)
    if category_l2:
        l2_code = dict_service.resolve_code(
            db,
            "diet.food_category",
            category_l2,
            parent_code=l1_code or None,
            allow_disabled=True,
        )
        if l2_code:
            query = query.filter(DietFoodsLibrary.category_l2 == l2_code)
        else:
            query = query.filter(DietFoodsLibrary.category_l2 == category_l2)

    total = query.count()
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    pages = (total + page_size - 1) // page_size if total else 0
    rows = (
        query.order_by(
            case((DietFoodsLibrary.owner_user_id.is_(None), 0), else_=1),
            DietFoodsLibrary.category_l1.asc(),
            DietFoodsLibrary.id.asc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    fav_ids = favorite_ids_for(db, user_id, [food.id for food in rows])
    root_labels, leaf_labels = dict_service.label_maps(db, "diet.food_category")
    dict_tree = dict_service.tree(db, "diet.food_category", include_disabled=True)
    root_order = {node["code"]: node["sort_order"] for node in dict_tree}
    child_order = {
        (node["code"], child["code"]): child["sort_order"]
        for node in dict_tree
        for child in node.get("children", [])
    }

    category_rows = (
        db.query(
            DietFoodsLibrary.category_l1,
            DietFoodsLibrary.category_l2,
            func.count(DietFoodsLibrary.id),
        )
        .filter(visible_scope(user_id), DietFoodsLibrary.category_l1 != "")
        .group_by(DietFoodsLibrary.category_l1, DietFoodsLibrary.category_l2)
        .all()
    )
    category_nodes: dict[str, dict] = {}
    for l1, l2, count in category_rows:
        if not l1:
            continue
        node = category_nodes.setdefault(l1, {"count": 0, "children": {}})
        node["count"] += count
        if l2:
            node["children"][l2] = node["children"].get(l2, 0) + count
    categories: list[dict] = []
    for l1, node in category_nodes.items():
        children = [
            {
                "code": l2,
                "name": leaf_labels.get((l1, l2), l2),
                "count": child_count,
            }
            for l2, child_count in node["children"].items()
        ]
        children.sort(
            key=lambda c: (
                child_order.get(
                    (l1, c["code"]),
                    10_000 + taxonomy_rank(l1, c["code"])[1],
                ),
                -c["count"],
                c["name"],
            )
        )
        categories.append(
            {
                "code": l1,
                "name": root_labels.get(l1, l1),
                "count": node["count"],
                "children": children,
            }
        )
    categories.sort(
        key=lambda c: (
            root_order.get(c["code"], 10_000 + taxonomy_rank(c["code"])[0]),
            -c["count"],
            c["name"],
        )
    )
    system_count = (
        db.query(func.count(DietFoodsLibrary.id)).filter(DietFoodsLibrary.owner_user_id.is_(None)).scalar()
        or 0
    )
    custom_count = (
        db.query(func.count(DietFoodsLibrary.id)).filter(DietFoodsLibrary.owner_user_id == user_id).scalar()
        or 0
    )
    favorite_count = (
        db.query(func.count(DietFoodFavorite.id))
        .filter(DietFoodFavorite.user_id == user_id)
        .scalar()
        or 0
    )
    return {
        "list": [
            food_brief(
                food,
                is_favorited=food.id in fav_ids,
                root_labels=root_labels,
                leaf_labels=leaf_labels,
            )
            for food in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "scope": scope,
        "category_l1": category_l1,
        "category_l2": category_l2,
        "categories": categories,
        "system_count": system_count,
        "custom_count": custom_count,
        "favorite_count": favorite_count,
    }


def admin_list_official_foods(
    db: Session,
    *,
    q: str = "",
    category_l1: str = "",
    category_l2: str = "",
    page: int = 1,
    page_size: int = 20,
) -> dict:
    """管理员官方食物库列表：仅 owner_user_id IS NULL，支持名称/别名搜索与分类筛选。"""
    base = db.query(DietFoodsLibrary).filter(DietFoodsLibrary.owner_user_id.is_(None))
    query = base
    kw = normalize_text((q or "").strip())
    if kw:
        like = f"%{escape_like(kw)}%"
        alias_food_ids = select(DietFoodAlias.food_id).where(DietFoodAlias.alias_norm.like(like, escape="\\"))
        query = query.filter(
            or_(
                DietFoodsLibrary.name_norm.like(like, escape="\\"),
                DietFoodsLibrary.id.in_(alias_food_ids),
            )
        )
    category_l1 = (category_l1 or "").strip()
    category_l2 = (category_l2 or "").strip()
    l1_code = (
        dict_service.resolve_code(db, "diet.food_category", category_l1, allow_disabled=True)
        if category_l1
        else None
    )
    if category_l1:
        if l1_code:
            query = query.filter(DietFoodsLibrary.category_l1 == l1_code)
        else:
            query = query.filter(DietFoodsLibrary.category_l1 == category_l1)
    if category_l2:
        l2_code = dict_service.resolve_code(
            db,
            "diet.food_category",
            category_l2,
            parent_code=l1_code or None,
            allow_disabled=True,
        )
        if l2_code:
            query = query.filter(DietFoodsLibrary.category_l2 == l2_code)
        else:
            query = query.filter(DietFoodsLibrary.category_l2 == category_l2)

    total = query.count()
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    pages = (total + page_size - 1) // page_size if total else 0
    rows = (
        query.order_by(DietFoodsLibrary.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    official_total = base.count()
    source_rows = (
        db.query(DietFoodsLibrary.source, func.count(DietFoodsLibrary.id))
        .filter(DietFoodsLibrary.owner_user_id.is_(None))
        .group_by(DietFoodsLibrary.source)
        .all()
    )
    root_labels, leaf_labels = dict_service.label_maps(db, "diet.food_category")
    items: list[dict] = []
    for food in rows:
        item = food_brief(food, root_labels=root_labels, leaf_labels=leaf_labels)
        item["source"] = food.source or ""
        items.append(item)
    taxonomy = [
        {
            "code": node["code"],
            "name": node["label"],
            "children": [
                {"code": child["code"], "name": child["label"]}
                for child in node.get("children", [])
            ],
        }
        for node in dict_service.tree(db, "diet.food_category", include_disabled=False)
    ]
    return {
        "list": items,
        "total": total,
        "official_total": official_total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "q": (q or "").strip(),
        "category_l1": category_l1,
        "category_l2": category_l2,
        "source_counts": {source: count for source, count in source_rows},
        "taxonomy": taxonomy,
    }