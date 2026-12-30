"""饮食模块业务逻辑：食物详情 / 自定义食物 / 饮食记录 / 当日汇总 / 目标设定。"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.modules.auth.models import User
from app.modules.diet import goal_ai
from app.modules.diet.constants import (
    MEAL_LABELS,
    MEAL_ORDER,
    SOURCE_CUSTOM,
    SOURCE_OFFICIAL,
)
from app.modules.diet.goal_config import GOAL_TYPE_LABELS, GOAL_TYPE_LEGACY
from app.modules.diet.models import (
    DietDayType,
    DietFoodAlias,
    DietFoodFavorite,
    DietFoodPortion,
    DietFoodsLibrary,
    DietGoal,
    DietRecord,
    DietSupplementFavorite,
    DietSupplementLibrary,
    DietSupplementRecord,
)
from app.modules.diet.pinyin_utils import build_pinyin_aliases, normalize_text
from app.modules.system.dictionaries import service as dict_service
from app.modules.diet.schemas import (
    AdminDietFoodPayload,
    DietDayTypeUpdate,
    DietFoodCustomCreate,
    DietFoodCustomUpdate,
    DietGoalAiRequest,
    DietGoalUpdate,
    DietRecordCreate,
    DietRecordUpdate,
    DietSupplementCreate,
    DietSupplementUpdate,
)


def _f(value) -> float | None:
    return None if value is None else round(float(value), 2)


def _num(value, ndigits: int = 1) -> float:
    if value is None:
        return 0.0
    return round(float(value), ndigits)


def _dec(value: float, ndigits: int = 2) -> Decimal:
    return Decimal(str(round(float(value), ndigits)))


# ---------------------------------------------------------------------------
# 食物库：详情 / 自定义食物
# ---------------------------------------------------------------------------

def _get_visible_food(db: Session, user_id: int, food_id: int) -> DietFoodsLibrary:
    food = db.get(DietFoodsLibrary, food_id)
    if food is None or (food.owner_user_id is not None and food.owner_user_id != user_id):
        raise AppError(404, "食物不存在")
    return food


def _food_category_labels(db: Session, l1_code: str, l2_code: str) -> tuple[str, str]:
    root_labels, leaf_labels = dict_service.label_maps(db, "diet.food_category")
    l1 = root_labels.get(l1_code or "", l1_code or "")
    l2 = leaf_labels.get((l1_code or "", l2_code or ""), l2_code or "")
    return l1, l2


def _resolve_food_category(db: Session, l1: str, l2: str) -> tuple[str, str]:
    l1_code = dict_service.resolve_code(db, "diet.food_category", l1)
    if not l1_code:
        raise AppError(400, "请选择有效的食物分类")
    l2_code = dict_service.resolve_code(db, "diet.food_category", l2, parent_code=l1_code)
    if not l2_code:
        raise AppError(400, "请选择有效的食物分类")
    return l1_code, l2_code


def _food_detail_dict(db: Session, food: DietFoodsLibrary, *, is_favorited: bool = False) -> dict:
    portions = (
        db.query(DietFoodPortion)
        .filter(DietFoodPortion.food_id == food.id)
        .order_by(DietFoodPortion.sort_order.asc(), DietFoodPortion.id.asc())
        .all()
    )
    common_alias = (
        db.query(DietFoodAlias)
        .filter(DietFoodAlias.food_id == food.id, DietFoodAlias.alias_type == "common")
        .order_by(DietFoodAlias.id.asc())
        .first()
    )
    is_custom = food.owner_user_id is not None
    category_l1_label, category_l2_label = _food_category_labels(
        db, food.category_l1 or "", food.category_l2 or ""
    )
    return {
        "id": food.id,
        "food_code": food.food_code or "",
        "name": food.name,
        "alias": common_alias.alias if common_alias else "",
        "english_name": food.english_name or "",
        "category_l1": category_l1_label,
        "category_l2": category_l2_label,
        "category_l1_code": food.category_l1 or "",
        "category_l2_code": food.category_l2 or "",
        "source": food.source,
        "is_custom": is_custom,
        "is_official": not is_custom,
        "editable": is_custom,
        "is_favorited": bool(is_favorited),
        "edible_pct": _f(food.edible_pct),
        "energy_kcal": _f(food.energy_kcal),
        "energy_kj": _f(food.energy_kj),
        "protein_g": _f(food.protein_g),
        "fat_g": _f(food.fat_g),
        "carb_g": _f(food.carb_g),
        "fiber_g": _f(food.fiber_g),
        "sodium_mg": _f(food.sodium_mg),
        "gi": _f(food.gi),
        "extra_nutrients": food.extra_nutrients or {},
        "portions": [
            {"id": p.id, "unit_name": p.unit_name, "grams": round(float(p.grams), 1)}
            for p in portions
        ],
    }


def is_food_favorited(db: Session, user_id: int, food_id: int) -> bool:
    return (
        db.query(DietFoodFavorite.id)
        .filter(DietFoodFavorite.user_id == user_id, DietFoodFavorite.food_id == food_id)
        .first()
        is not None
    )


def get_food_detail(db: Session, user_id: int, food_id: int) -> dict:
    food = _get_visible_food(db, user_id, food_id)
    return _food_detail_dict(db, food, is_favorited=is_food_favorited(db, user_id, food_id))


def _replace_aliases(db: Session, food: DietFoodsLibrary, common_alias: str = "") -> None:
    """重建食物别名：英文名 + 全拼 + 首字母 + 俗称（按 alias_norm 去重）。"""
    db.query(DietFoodAlias).filter(DietFoodAlias.food_id == food.id).delete(synchronize_session=False)
    entries: list[tuple[str, str, str]] = []
    seen: set[str] = set()

    def add(alias: str, alias_type: str) -> None:
        raw = (alias or "").strip()
        norm = normalize_text(raw)
        if not norm or norm in seen:
            return
        seen.add(norm)
        entries.append((raw[:160], norm[:160], alias_type))

    if food.english_name:
        add(food.english_name, "english")
    full, initials = build_pinyin_aliases(food.name)
    add(full, "pinyin")
    add(initials, "initials")
    add(common_alias, "common")
    if common_alias:
        alias_full, alias_initials = build_pinyin_aliases(common_alias)
        add(alias_full, "pinyin")
        add(alias_initials, "initials")
    for alias, alias_norm, alias_type in entries:
        db.add(DietFoodAlias(food_id=food.id, alias=alias, alias_norm=alias_norm, alias_type=alias_type))


def _replace_portion(db: Session, food_id: int, unit_name: str, grams: float) -> None:
    db.query(DietFoodPortion).filter(DietFoodPortion.food_id == food_id).delete(synchronize_session=False)
    db.add(DietFoodPortion(food_id=food_id, unit_name=unit_name.strip()[:32], grams=_dec(grams, 1), sort_order=0))


def _check_custom_name_conflict(db: Session, user_id: int, name_norm: str, exclude_id: int | None = None) -> None:
    query = db.query(DietFoodsLibrary.id).filter(
        DietFoodsLibrary.owner_user_id == user_id,
        DietFoodsLibrary.name_norm == name_norm,
    )
    if exclude_id is not None:
        query = query.filter(DietFoodsLibrary.id != exclude_id)
    if query.first() is not None:
        raise AppError(409, "已有同名自定义食物")


def create_custom_food(db: Session, user_id: int, payload: DietFoodCustomCreate) -> dict:
    name = payload.name.strip()
    name_norm = normalize_text(name)
    _check_custom_name_conflict(db, user_id, name_norm)
    food = DietFoodsLibrary(
        owner_user_id=user_id,
        food_code=None,
        name=name,
        name_norm=name_norm,
        english_name="",
        category_l1="",
        category_l2="",
        energy_kcal=_dec(payload.energy_kcal, 2),
        energy_kj=None,
        protein_g=_dec(payload.protein_g, 2),
        fat_g=_dec(payload.fat_g, 2),
        carb_g=_dec(payload.carb_g, 2),
        fiber_g=_dec(payload.fiber_g, 2) if payload.fiber_g is not None else None,
        sodium_mg=_dec(payload.sodium_mg, 2) if payload.sodium_mg is not None else None,
        gi=None,
        extra_nutrients={},
        raw_values={},
        source=SOURCE_CUSTOM,
    )
    db.add(food)
    db.flush()
    _replace_aliases(db, food, payload.alias)
    if payload.serving_name and payload.serving_grams is not None:
        _replace_portion(db, food.id, payload.serving_name, payload.serving_grams)
    else:
        _replace_portion(db, food.id, "100 克", 100.0)
    db.commit()
    db.refresh(food)
    return _food_detail_dict(db, food)


def update_custom_food(db: Session, user_id: int, food_id: int, payload: DietFoodCustomUpdate) -> dict:
    food = _get_visible_food(db, user_id, food_id)
    if food.owner_user_id is None:
        raise AppError(403, "系统食物库只读，不能修改")
    fields = payload.model_fields_set
    effective_alias = (
        payload.alias
        if "alias" in fields and payload.alias is not None
        else _current_common_alias(db, food.id)
    )
    if "name" in fields and payload.name is not None:
        name = payload.name.strip()
        name_norm = normalize_text(name)
        _check_custom_name_conflict(db, user_id, name_norm, exclude_id=food.id)
        food.name = name
        food.name_norm = name_norm
    if "alias" in fields:
        effective_alias = (payload.alias or "").strip()
    for key in ("energy_kcal", "protein_g", "fat_g", "carb_g", "fiber_g", "sodium_mg"):
        if key in fields:
            value = getattr(payload, key)
            setattr(food, key, _dec(value, 2) if value is not None else None)
    if "name" in fields or "alias" in fields:
        _replace_aliases(db, food, effective_alias)
    if "serving_name" in fields or "serving_grams" in fields:
        if payload.serving_name and payload.serving_grams is not None:
            _replace_portion(db, food.id, payload.serving_name, payload.serving_grams)
        else:
            _replace_portion(db, food.id, "100 克", 100.0)
    db.commit()
    db.refresh(food)
    return _food_detail_dict(db, food)


def _current_common_alias(db: Session, food_id: int) -> str:
    row = (
        db.query(DietFoodAlias)
        .filter(DietFoodAlias.food_id == food_id, DietFoodAlias.alias_type == "common")
        .order_by(DietFoodAlias.id.asc())
        .first()
    )
    return row.alias if row else ""


def delete_custom_food(db: Session, user_id: int, food_id: int) -> dict:
    food = _get_visible_food(db, user_id, food_id)
    if food.owner_user_id is None:
        raise AppError(403, "系统食物库只读，不能删除")
    # 记录保留名称与营养快照，仅解除食物关联（不依赖数据库外键级联）
    db.query(DietRecord).filter(DietRecord.food_id == food.id).update(
        {DietRecord.food_id: None}, synchronize_session=False
    )
    db.query(DietFoodFavorite).filter(DietFoodFavorite.food_id == food.id).delete(synchronize_session=False)
    db.delete(food)
    db.commit()
    return {"ok": True, "deleted_id": food_id}


# ---------------------------------------------------------------------------
# 官方食物库（管理员维护 owner_user_id IS NULL 的条目）与收藏
# ---------------------------------------------------------------------------

def _get_official_food(db: Session, food_id: int) -> DietFoodsLibrary:
    food = db.get(DietFoodsLibrary, food_id)
    if food is None or food.owner_user_id is not None:
        raise AppError(404, "官方食物不存在")
    return food


def get_official_food_detail(db: Session, food_id: int) -> dict:
    food = _get_official_food(db, food_id)
    return _food_detail_dict(db, food)


def _check_official_name_conflict(db: Session, name_norm: str, exclude_id: int | None = None) -> None:
    query = db.query(DietFoodsLibrary.id).filter(
        DietFoodsLibrary.owner_user_id.is_(None),
        DietFoodsLibrary.name_norm == name_norm,
    )
    if exclude_id is not None:
        query = query.filter(DietFoodsLibrary.id != exclude_id)
    if query.first() is not None:
        raise AppError(409, "官方食物库已有同名食物")


def create_official_food(db: Session, payload: AdminDietFoodPayload) -> dict:
    name = payload.name.strip()
    name_norm = normalize_text(name)
    _check_official_name_conflict(db, name_norm)
    category_l1, category_l2 = _resolve_food_category(db, payload.category_l1, payload.category_l2)
    food = DietFoodsLibrary(
        owner_user_id=None,
        food_code=None,
        name=name,
        name_norm=name_norm,
        english_name="",
        category_l1=category_l1,
        category_l2=category_l2,
        energy_kcal=_dec(payload.energy_kcal, 2),
        energy_kj=None,
        protein_g=_dec(payload.protein_g, 2),
        fat_g=_dec(payload.fat_g, 2),
        carb_g=_dec(payload.carb_g, 2),
        fiber_g=_dec(payload.fiber_g, 2) if payload.fiber_g is not None else None,
        sodium_mg=_dec(payload.sodium_mg, 2) if payload.sodium_mg is not None else None,
        gi=None,
        extra_nutrients={},
        raw_values={},
        source=SOURCE_OFFICIAL,
    )
    db.add(food)
    db.flush()
    _replace_aliases(db, food, payload.alias)
    if payload.serving_name and payload.serving_grams is not None:
        _replace_portion(db, food.id, payload.serving_name, payload.serving_grams)
    else:
        _replace_portion(db, food.id, "100 克", 100.0)
    db.commit()
    db.refresh(food)
    return _food_detail_dict(db, food)


def update_official_food(db: Session, food_id: int, payload: AdminDietFoodPayload) -> dict:
    food = _get_official_food(db, food_id)
    name = payload.name.strip()
    name_norm = normalize_text(name)
    _check_official_name_conflict(db, name_norm, exclude_id=food.id)
    category_l1, category_l2 = _resolve_food_category(db, payload.category_l1, payload.category_l2)
    food.name = name
    food.name_norm = name_norm
    food.category_l1 = category_l1
    food.category_l2 = category_l2
    food.energy_kcal = _dec(payload.energy_kcal, 2)
    food.protein_g = _dec(payload.protein_g, 2)
    food.fat_g = _dec(payload.fat_g, 2)
    food.carb_g = _dec(payload.carb_g, 2)
    food.fiber_g = _dec(payload.fiber_g, 2) if payload.fiber_g is not None else None
    food.sodium_mg = _dec(payload.sodium_mg, 2) if payload.sodium_mg is not None else None
    _replace_aliases(db, food, payload.alias)
    if payload.serving_name and payload.serving_grams is not None:
        _replace_portion(db, food.id, payload.serving_name, payload.serving_grams)
    else:
        _replace_portion(db, food.id, "100 克", 100.0)
    db.commit()
    db.refresh(food)
    return _food_detail_dict(db, food)


def delete_official_food(db: Session, food_id: int) -> dict:
    food = _get_official_food(db, food_id)
    # 记录保留名称与营养快照，仅解除食物关联；收藏行一并清理（不依赖外键级联）
    db.query(DietRecord).filter(DietRecord.food_id == food.id).update(
        {DietRecord.food_id: None}, synchronize_session=False
    )
    db.query(DietFoodFavorite).filter(DietFoodFavorite.food_id == food.id).delete(synchronize_session=False)
    db.delete(food)
    db.commit()
    return {"ok": True, "deleted_id": food_id}


def add_food_favorite(db: Session, user_id: int, food_id: int) -> dict:
    food = _get_visible_food(db, user_id, food_id)
    if not is_food_favorited(db, user_id, food.id):
        db.add(DietFoodFavorite(user_id=user_id, food_id=food.id))
        db.commit()
    return {"ok": True, "food_id": food.id, "favorited": True}


def remove_food_favorite(db: Session, user_id: int, food_id: int) -> dict:
    food = _get_visible_food(db, user_id, food_id)
    db.query(DietFoodFavorite).filter(
        DietFoodFavorite.user_id == user_id,
        DietFoodFavorite.food_id == food.id,
    ).delete(synchronize_session=False)
    db.commit()
    return {"ok": True, "food_id": food.id, "favorited": False}


# ---------------------------------------------------------------------------
# 饮食记录
# ---------------------------------------------------------------------------

def _record_dict(row: DietRecord) -> dict:
    return {
        "id": row.id,
        "record_date": row.record_date.isoformat(),
        "meal_type": row.meal_type,
        "meal_label": MEAL_LABELS.get(row.meal_type, row.meal_type),
        "food_id": row.food_id,
        "food_name": row.food_name,
        "amount_g": round(float(row.amount_g), 1),
        "unit_name": row.unit_name or "",
        "unit_count": _f(row.unit_count),
        "energy_kcal": _num(row.energy_kcal, 1),
        "protein_g": _num(row.protein_g, 1),
        "fat_g": _num(row.fat_g, 1),
        "carb_g": _num(row.carb_g, 1),
        "fiber_g": _f(row.fiber_g),
        "sodium_mg": _f(row.sodium_mg),
        "note": row.note or "",
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _scale_extra(extra: dict | None, ratio: float) -> dict:
    """把食物库 extra_nutrients（每 100g）按食用量折算为本次摄入快照。"""
    scaled: dict[str, float] = {}
    for key, value in (extra or {}).items():
        try:
            num = float(value)
        except (TypeError, ValueError):
            continue
        if num < 0:
            continue
        scaled[key] = round(num * ratio, 4)
    return scaled


def _snapshot_from_food(food: DietFoodsLibrary, amount_g: float) -> dict:
    ratio = amount_g / 100.0
    return {
        "food_id": food.id,
        "food_name": food.name,
        "energy_kcal": _dec(_num(food.energy_kcal, 2) * ratio, 1),
        "protein_g": _dec(_num(food.protein_g, 2) * ratio, 1),
        "fat_g": _dec(_num(food.fat_g, 2) * ratio, 1),
        "carb_g": _dec(_num(food.carb_g, 2) * ratio, 1),
        "fiber_g": _dec(_num(food.fiber_g, 2) * ratio, 1) if food.fiber_g is not None else None,
        "sodium_mg": _dec(_num(food.sodium_mg, 2) * ratio, 1) if food.sodium_mg is not None else None,
        "extra_nutrients": _scale_extra(food.extra_nutrients, ratio),
    }


def _apply_snapshot(row: DietRecord, food: DietFoodsLibrary, amount_g: float) -> None:
    snap = _snapshot_from_food(food, amount_g)
    for key, value in snap.items():
        setattr(row, key, value)


def _normalize_amount(value: float) -> float:
    amount = round(float(value), 1)
    if amount < 0.1:
        raise AppError(400, "食用量至少 0.1 克")
    if amount > 5000:
        raise AppError(400, "单条食用量不能超过 5000 克")
    return amount


def create_record(db: Session, user_id: int, payload: DietRecordCreate) -> dict:
    record_date = payload.record_date or date.today()
    food = _get_visible_food(db, user_id, payload.food_id)
    amount = _normalize_amount(payload.amount_g)
    row = DietRecord(
        user_id=user_id,
        record_date=record_date,
        meal_type=payload.meal_type,
        amount_g=_dec(amount, 1),
        unit_name=(payload.unit_name or "").strip()[:32],
        unit_count=_dec(payload.unit_count, 2) if payload.unit_count is not None else None,
        note=(payload.note or "").strip()[:200],
    )
    _apply_snapshot(row, food, amount)
    db.add(row)
    db.commit()
    db.refresh(row)
    return _record_dict(row)


def _get_owned_record(db: Session, user_id: int, record_id: int) -> DietRecord:
    row = db.get(DietRecord, record_id)
    if row is None or row.user_id != user_id:
        raise AppError(404, "饮食记录不存在")
    return row


def update_record(db: Session, user_id: int, record_id: int, payload: DietRecordUpdate) -> dict:
    row = _get_owned_record(db, user_id, record_id)
    fields = payload.model_fields_set
    if "record_date" in fields:
        if payload.record_date is None:
            raise AppError(400, "日期不能为空")
        row.record_date = payload.record_date
    if "meal_type" in fields:
        if payload.meal_type is None:
            raise AppError(400, "餐次不能为空")
        row.meal_type = payload.meal_type
    if "unit_name" in fields and payload.unit_name is not None:
        row.unit_name = payload.unit_name.strip()[:32]
    if "unit_count" in fields:
        row.unit_count = _dec(payload.unit_count, 2) if payload.unit_count is not None else None
    if "note" in fields and payload.note is not None:
        row.note = payload.note.strip()[:200]

    new_food_id = row.food_id
    if "food_id" in fields:
        if payload.food_id is None:
            raise AppError(400, "食物不能为空")
        new_food_id = payload.food_id
    new_amount = round(float(row.amount_g), 1)
    if "amount_g" in fields:
        if payload.amount_g is None:
            raise AppError(400, "食用量不能为空")
        new_amount = _normalize_amount(payload.amount_g)

    if "food_id" in fields or "amount_g" in fields:
        old_amount = round(float(row.amount_g), 1)
        food = db.get(DietFoodsLibrary, new_food_id) if new_food_id is not None else None
        if food is not None and (food.owner_user_id is None or food.owner_user_id == user_id):
            row.food_id = food.id
            row.food_name = food.name
            _apply_snapshot(row, food, new_amount)
        else:
            if "food_id" in fields and payload.food_id is not None:
                raise AppError(404, "食物不存在")
            # 食物已被删除：按新克数等比例缩放已有快照
            ratio = new_amount / old_amount if old_amount else 1.0
            row.energy_kcal = _dec(_num(row.energy_kcal) * ratio, 1)
            row.protein_g = _dec(_num(row.protein_g) * ratio, 1)
            row.fat_g = _dec(_num(row.fat_g) * ratio, 1)
            row.carb_g = _dec(_num(row.carb_g) * ratio, 1)
            if row.fiber_g is not None:
                row.fiber_g = _dec(_num(row.fiber_g) * ratio, 1)
            if row.sodium_mg is not None:
                row.sodium_mg = _dec(_num(row.sodium_mg) * ratio, 1)
            row.extra_nutrients = _scale_extra(row.extra_nutrients, ratio)
        row.amount_g = _dec(new_amount, 1)
    db.commit()
    db.refresh(row)
    return _record_dict(row)


def delete_record(db: Session, user_id: int, record_id: int) -> dict:
    row = _get_owned_record(db, user_id, record_id)
    db.delete(row)
    db.commit()
    return {"ok": True, "deleted_id": record_id}


def list_records(db: Session, user_id: int, *, record_date: date | None = None, page: int = 1, page_size: int = 20) -> dict:
    query = db.query(DietRecord).filter(DietRecord.user_id == user_id)
    if record_date is not None:
        query = query.filter(DietRecord.record_date == record_date)
    total = query.count()
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    pages = (total + page_size - 1) // page_size if total else 0
    rows = (
        query.order_by(DietRecord.record_date.desc(), DietRecord.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "list": [_record_dict(row) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
    }


# ---------------------------------------------------------------------------
# 营养素 / 补剂（纯剂量记录，不参与热量与宏量营养统计）
# ---------------------------------------------------------------------------

def _supplement_dict(row: DietSupplementRecord) -> dict:
    return {
        "id": row.id,
        "record_date": row.record_date.isoformat(),
        "supplement_id": row.supplement_id,
        "name": row.name,
        "amount": round(float(row.amount), 2),
        "unit": row.unit,
    }


def _supplement_catalog_dict(
    row: DietSupplementLibrary,
    favorite_ids: set[int] | None = None,
    category_labels: dict[str, str] | None = None,
) -> dict:
    labels = category_labels or {}
    return {
        "id": row.id,
        "name": row.name,
        "category": row.category,
        "category_label": labels.get(row.category, row.category),
        "default_amount": round(float(row.default_amount), 2),
        "unit": row.unit,
        "is_favorited": bool(favorite_ids and row.id in favorite_ids),
    }


def supplement_catalog(db: Session, user_id: int | None = None) -> list[dict]:
    rows = db.query(DietSupplementLibrary).order_by(DietSupplementLibrary.sort_order.asc(), DietSupplementLibrary.id.asc()).all()
    category_labels = dict_service.flat_map(db, "diet.supplement_category")
    favorite_ids: set[int] = set()
    if user_id is not None:
        favorite_ids = {
            sid
            for (sid,) in db.query(DietSupplementFavorite.supplement_id)
            .filter(DietSupplementFavorite.user_id == user_id)
            .all()
        }
    return [_supplement_catalog_dict(row, favorite_ids, category_labels) for row in rows]


def add_supplement_favorite(db: Session, user_id: int, supplement_id: int) -> dict:
    library = db.get(DietSupplementLibrary, supplement_id)
    if library is None:
        raise AppError(404, "补剂目录条目不存在")
    exists = (
        db.query(DietSupplementFavorite.id)
        .filter(DietSupplementFavorite.user_id == user_id, DietSupplementFavorite.supplement_id == library.id)
        .first()
    )
    if exists is None:
        db.add(DietSupplementFavorite(user_id=user_id, supplement_id=library.id))
        db.commit()
    return {"ok": True, "supplement_id": library.id, "favorited": True}


def remove_supplement_favorite(db: Session, user_id: int, supplement_id: int) -> dict:
    library = db.get(DietSupplementLibrary, supplement_id)
    if library is None:
        raise AppError(404, "补剂目录条目不存在")
    db.query(DietSupplementFavorite).filter(
        DietSupplementFavorite.user_id == user_id,
        DietSupplementFavorite.supplement_id == library.id,
    ).delete(synchronize_session=False)
    db.commit()
    return {"ok": True, "supplement_id": library.id, "favorited": False}


def _normalize_supplement_amount(value: float) -> float:
    amount = round(float(value), 2)
    if amount <= 0:
        raise AppError(400, "剂量需大于 0")
    if amount > 100000:
        raise AppError(400, "剂量不能超过 100000")
    return amount


def create_supplement(db: Session, user_id: int, payload: DietSupplementCreate) -> dict:
    supplement_id = payload.supplement_id
    if supplement_id is not None:
        lib = db.get(DietSupplementLibrary, supplement_id)
        if lib is None:
            raise AppError(404, "补剂目录条目不存在")
    unit = dict_service.require_code(db, "diet.supplement_unit", payload.unit, field="单位")
    row = DietSupplementRecord(
        user_id=user_id,
        record_date=payload.record_date or date.today(),
        supplement_id=supplement_id,
        name=payload.name.strip()[:60],
        amount=_dec(_normalize_supplement_amount(payload.amount), 2),
        unit=unit,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _supplement_dict(row)


def _get_owned_supplement(db: Session, user_id: int, record_id: int) -> DietSupplementRecord:
    row = db.get(DietSupplementRecord, record_id)
    if row is None or row.user_id != user_id:
        raise AppError(404, "营养素/补剂记录不存在")
    return row


def update_supplement(db: Session, user_id: int, record_id: int, payload: DietSupplementUpdate) -> dict:
    row = _get_owned_supplement(db, user_id, record_id)
    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        new_name = payload.name.strip()[:60]
        if new_name != row.name:
            row.name = new_name
            row.supplement_id = None
    if "amount" in fields and payload.amount is not None:
        row.amount = _dec(_normalize_supplement_amount(payload.amount), 2)
    if "unit" in fields and payload.unit is not None:
        row.unit = dict_service.require_code(db, "diet.supplement_unit", payload.unit, field="单位")
    db.commit()
    db.refresh(row)
    return _supplement_dict(row)


def delete_supplement(db: Session, user_id: int, record_id: int) -> dict:
    row = _get_owned_supplement(db, user_id, record_id)
    db.delete(row)
    db.commit()
    return {"ok": True, "deleted_id": record_id}


# ---------------------------------------------------------------------------
# 目标设定（手动设置 / 智能推荐 / AI 推荐 / 按日期切换训练日·休息日）
# ---------------------------------------------------------------------------

def _goal_four(row: DietGoal, rest: bool = False) -> dict | None:
    values = (
        (row.rest_target_kcal, row.rest_protein_g, row.rest_fat_g, row.rest_carb_g)
        if rest
        else (row.target_kcal, row.protein_g, row.fat_g, row.carb_g)
    )
    if None in values:
        return None
    return {
        "target_kcal": _num(values[0], 1),
        "protein_g": _num(values[1], 1),
        "fat_g": _num(values[2], 1),
        "carb_g": _num(values[3], 1),
    }


def _has_split(row: DietGoal | None) -> bool:
    return bool(row is not None and _goal_four(row) is not None and _goal_four(row, rest=True) is not None)


def _active_target(row: DietGoal | None, day_type: str | None = None) -> dict | None:
    if row is None:
        return None
    training = _goal_four(row)
    if training is None:
        return None
    if _has_split(row):
        effective_day = day_type or row.day_type or "rest"
        if effective_day == "rest":
            return _goal_four(row, rest=True)
    return training


def _clear_day_types(db: Session, user_id: int) -> None:
    """目标重新设定后清空按日期的旧标准，统一按新目标的默认标准生效。"""
    db.query(DietDayType).filter(DietDayType.user_id == user_id).delete(synchronize_session=False)


def _effective_day_type(db: Session, row: DietGoal | None, target_date: date) -> str | None:
    if row is None or not _has_split(row):
        return None
    override = (
        db.query(DietDayType.day_type)
        .filter(DietDayType.user_id == row.user_id, DietDayType.target_date == target_date)
        .scalar()
    )
    return override or row.day_type or "rest"


def _goal_payload(row: DietGoal | None) -> dict | None:
    if row is None:
        return None
    training = _goal_four(row)
    if training is None:
        return None
    split = _has_split(row)
    subtype = row.goal_subtype
    return {
        "mode": row.mode,
        "goal_type": row.goal_type,
        "goal_subtype": subtype,
        "goal_type_label": GOAL_TYPE_LABELS.get(subtype) if subtype else None,
        "is_split": split,
        "training": training,
        "rest": _goal_four(row, rest=True) if split else None,
        "day_type": row.day_type if split else None,
        "pal": float(row.pal) if row.pal is not None else None,
        "meta": row.meta or None,
    }


def goal_info(db: Session, user: User, on_date: date | None = None) -> dict:
    """读取目标设定：已保存结构、某日期生效标准与生效四项（未指定日期用默认标准）。"""
    on_date = on_date or date.today()
    row = db.get(DietGoal, user.id)
    saved = _goal_payload(row)
    split = bool(saved and saved["is_split"])
    effective_day = _effective_day_type(db, row, on_date)
    active = _active_target(row, effective_day)
    return {
        "saved": saved,
        "effective": active,
        "is_split": split,
        "day_type": effective_day,
        "default_day_type": saved["day_type"] if saved else None,
        "current_target": active,
        "date": on_date.isoformat(),
    }


def save_goal(db: Session, user: User, payload: DietGoalUpdate) -> dict:
    """手动设置四项目标（覆盖推荐目标并清空休息日、推荐元数据与按日期标准）。"""
    values = (payload.target_kcal, payload.protein_g, payload.fat_g, payload.carb_g)
    if any(value is None for value in values):
        raise AppError(400, "需填写完整的热量、蛋白质、脂肪与碳水目标")
    row = db.get(DietGoal, user.id)
    if row is None:
        row = DietGoal(user_id=user.id)
        db.add(row)
    row.mode = "manual"
    row.goal_type = "maintain"
    row.goal_subtype = None
    row.day_type = "rest"
    row.target_kcal = _dec(payload.target_kcal, 1)
    row.protein_g = _dec(payload.protein_g, 1)
    row.fat_g = _dec(payload.fat_g, 1)
    row.carb_g = _dec(payload.carb_g, 1)
    row.rest_target_kcal = None
    row.rest_protein_g = None
    row.rest_fat_g = None
    row.rest_carb_g = None
    row.pal = None
    row.meta = None
    _clear_day_types(db, user.id)
    db.commit()
    db.refresh(row)
    return goal_info(db, user)


def goal_ai_context(db: Session, user: User) -> dict:
    """AI 推荐数据获取：基础数据 + 近 30 天运动统计（只读，不保存）。"""
    ctx = goal_ai.goal_ai_context(db, user)
    basic = ctx["basic"]
    if not basic["missing"]:
        bf_for_calc = basic["body_fat_raw"] if basic.get("body_fat_ignored") else basic["body_fat_pct"]
        bmr = goal_ai.calc_bmr(
            basic["gender"], basic["age"], basic["height_cm"], basic["weight_kg"], bf_for_calc
        )
        ctx["bmr"] = {
            "bmr_kcal": bmr["bmr_kcal"],
            "bmr_formula": bmr["bmr_formula"],
            "body_fat_ignored": bmr["body_fat_ignored"],
        }
    else:
        ctx["bmr"] = None
    return ctx


def _compute_goal_ai(db: Session, user: User, payload: DietGoalAiRequest) -> dict:
    basic = goal_ai.basic_context(db, user)
    payload_dict = payload.model_dump()
    merged_basic = goal_ai.merge_basic_from_request(basic, payload_dict)
    data = {
        **merged_basic,
        "goal_type": payload.goal_type,
        "exercise_mode": payload.exercise_mode,
        "steps": payload.steps,
        "strength_freq": payload.strength_freq,
        "strength_min": payload.strength_min,
        "aerobic_freq": payload.aerobic_freq,
        "aerobic_min": payload.aerobic_min,
        "training_days": payload.training_days,
        "llm_enhance": payload.llm_enhance,
        "accepted_pal": payload.accepted_pal,
    }
    try:
        return goal_ai.compute_recommendation(data)
    except (goal_ai.GoalInputError, goal_ai.GoalInfeasibleError) as exc:
        raise AppError(400, str(exc)) from exc


def preview_goal_ai(db: Session, user: User, payload: DietGoalAiRequest) -> dict:
    """计算 AI 推荐目标并返回完整预览（不写库）。"""
    return _compute_goal_ai(db, user, payload)


def apply_goal_ai(db: Session, user: User, payload: DietGoalAiRequest) -> dict:
    """重新计算校验后保存推荐目标；有拆分时记录默认生效标准（默认休息日）。"""
    result = _compute_goal_ai(db, user, payload)
    row = db.get(DietGoal, user.id)
    if row is None:
        row = DietGoal(user_id=user.id)
        db.add(row)
    training = result["training"]
    rest = result["rest"]
    row.mode = "auto"
    row.goal_type = GOAL_TYPE_LEGACY[result["goal_subtype"]]
    row.goal_subtype = result["goal_subtype"]
    row.day_type = (payload.default_day_type or "rest") if rest is not None else "rest"
    row.target_kcal = _dec(training["target_kcal"], 1)
    row.protein_g = _dec(training["protein_g"], 1)
    row.fat_g = _dec(training["fat_g"], 1)
    row.carb_g = _dec(training["carb_g"], 1)
    if rest is not None:
        row.rest_target_kcal = _dec(rest["target_kcal"], 1)
        row.rest_protein_g = _dec(rest["protein_g"], 1)
        row.rest_fat_g = _dec(rest["fat_g"], 1)
        row.rest_carb_g = _dec(rest["carb_g"], 1)
    else:
        row.rest_target_kcal = None
        row.rest_protein_g = None
        row.rest_fat_g = None
        row.rest_carb_g = None
    row.pal = _dec(result["pal"], 2)
    row.meta = result["meta"]
    _clear_day_types(db, user.id)
    db.commit()
    db.refresh(row)
    return goal_info(db, user)


def set_day_type(db: Session, user: User, payload: DietDayTypeUpdate) -> dict:
    """设置某一日期生效标准（训练日/休息日），按日期写入 diet_day_types。"""
    row = db.get(DietGoal, user.id)
    if row is None or not _has_split(row):
        raise AppError(400, "当前目标未区分训练日/休息日，无法切换")
    override = (
        db.query(DietDayType)
        .filter(DietDayType.user_id == user.id, DietDayType.target_date == payload.date)
        .first()
    )
    if override is None:
        db.add(DietDayType(user_id=user.id, target_date=payload.date, day_type=payload.day_type))
    else:
        override.day_type = payload.day_type
    db.commit()
    return goal_info(db, user, payload.date)


def daily_summary(db: Session, user: User, target_date: date) -> dict:
    rows = (
        db.query(DietRecord)
        .filter(DietRecord.user_id == user.id, DietRecord.record_date == target_date)
        .order_by(DietRecord.id.asc())
        .all()
    )
    records = [_record_dict(row) for row in rows]
    grouped: dict[str, list[dict]] = {meal: [] for meal in MEAL_ORDER}
    for item in records:
        grouped.setdefault(item["meal_type"], []).append(item)

    def sum_field(items: list[dict], key: str) -> float:
        return round(sum(float(item.get(key) or 0) for item in items), 1)

    meals = []
    for meal in MEAL_ORDER:
        items = grouped.get(meal, [])
        meals.append(
            {
                "meal_type": meal,
                "meal_label": MEAL_LABELS[meal],
                "energy_kcal": sum_field(items, "energy_kcal"),
                "protein_g": sum_field(items, "protein_g"),
                "fat_g": sum_field(items, "fat_g"),
                "carb_g": sum_field(items, "carb_g"),
                "items": items,
            }
        )
    intake = {
        key: sum_field(records, key)
        for key in ("energy_kcal", "protein_g", "fat_g", "carb_g", "fiber_g", "sodium_mg")
    }
    supplement_rows = (
        db.query(DietSupplementRecord)
        .filter(DietSupplementRecord.user_id == user.id, DietSupplementRecord.record_date == target_date)
        .order_by(DietSupplementRecord.id.asc())
        .all()
    )
    supplements = [_supplement_dict(row) for row in supplement_rows]
    goal = goal_info(db, user, target_date)
    effective = goal["effective"]
    remaining = None
    if effective:
        remaining = {
            "energy_kcal": round(float(effective["target_kcal"]) - float(intake["energy_kcal"]), 1),
            "protein_g": round(float(effective["protein_g"]) - float(intake["protein_g"]), 1),
            "fat_g": round(float(effective["fat_g"]) - float(intake["fat_g"]), 1),
            "carb_g": round(float(effective["carb_g"]) - float(intake["carb_g"]), 1),
        }
    return {
        "date": target_date.isoformat(),
        "goal": goal,
        "intake": intake,
        "remaining": remaining,
        "meals": meals,
        "record_count": len(rows),
        "supplements": supplements,
        "supplement_count": len(supplements),
        "supplement_categories": dict_service.options(db, "diet.supplement_category"),
        "supplement_units": dict_service.options(db, "diet.supplement_unit"),
        "supplement_catalog": supplement_catalog(db, user.id),
    }