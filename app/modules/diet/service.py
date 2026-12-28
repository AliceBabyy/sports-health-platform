"""饮食模块业务逻辑：食物详情 / 自定义食物 / 饮食记录 / 当日汇总 / 每日目标。"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.modules.auth.models import User
from app.modules.body import service as body_service
from app.modules.diet.constants import (
    BODY_FAT_FRESH_DAYS,
    FAT_ENERGY_RATIO,
    FAT_MIN_PER_KG,
    GAIN_SURPLUS_KCAL,
    GOAL_TYPE_LABELS,
    KCAL_FLOOR_FEMALE,
    KCAL_FLOOR_MALE,
    KATCH_MCARDLE_BASE,
    KATCH_MCARDLE_PER_KG,
    LOSE_DEFICIT_KCAL,
    MEAL_LABELS,
    MEAL_ORDER,
    PROTEIN_PER_KG,
    SOURCE_CUSTOM,
    SOURCE_OFFICIAL,
    WEIGHT_FRESH_DAYS,
)
from app.modules.diet.constants import ACTIVITY_LABELS
from app.modules.diet.models import (
    DietDailyTraining,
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
from app.modules.diet.schemas import (
    AdminDietFoodPayload,
    DietDailyTrainingUpdate,
    DietFoodCustomCreate,
    DietFoodCustomUpdate,
    DietGoalUpdate,
    DietRecordCreate,
    DietRecordUpdate,
    DietSupplementCreate,
    DietSupplementUpdate,
)
from app.modules.diet.training import (
    exercise_summary,
    normalize_addback,
    normalize_level,
    round10,
    round_half_up,
    step_activity_factor,
    training_options,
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
    return {
        "id": food.id,
        "food_code": food.food_code or "",
        "name": food.name,
        "alias": common_alias.alias if common_alias else "",
        "english_name": food.english_name or "",
        "category_l1": food.category_l1 or "",
        "category_l2": food.category_l2 or "",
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
    food = DietFoodsLibrary(
        owner_user_id=None,
        food_code=None,
        name=name,
        name_norm=name_norm,
        english_name="",
        category_l1=payload.category_l1,
        category_l2=payload.category_l2,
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
    food.name = name
    food.name_norm = name_norm
    food.category_l1 = payload.category_l1
    food.category_l2 = payload.category_l2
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


def _supplement_catalog_dict(row: DietSupplementLibrary, favorite_ids: set[int] | None = None) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "category": row.category,
        "default_amount": round(float(row.default_amount), 2),
        "unit": row.unit,
        "is_favorited": bool(favorite_ids and row.id in favorite_ids),
    }


def supplement_catalog(db: Session, user_id: int | None = None) -> list[dict]:
    rows = db.query(DietSupplementLibrary).order_by(DietSupplementLibrary.sort_order.asc(), DietSupplementLibrary.id.asc()).all()
    favorite_ids: set[int] = set()
    if user_id is not None:
        favorite_ids = {
            sid
            for (sid,) in db.query(DietSupplementFavorite.supplement_id)
            .filter(DietSupplementFavorite.user_id == user_id)
            .all()
        }
    return [_supplement_catalog_dict(row, favorite_ids) for row in rows]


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
    row = DietSupplementRecord(
        user_id=user_id,
        record_date=payload.record_date or date.today(),
        supplement_id=supplement_id,
        name=payload.name.strip()[:60],
        amount=_dec(_normalize_supplement_amount(payload.amount), 2),
        unit=payload.unit,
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
        row.unit = payload.unit
    db.commit()
    db.refresh(row)
    return _supplement_dict(row)


def delete_supplement(db: Session, user_id: int, record_id: int) -> dict:
    row = _get_owned_supplement(db, user_id, record_id)
    db.delete(row)
    db.commit()
    return {"ok": True, "deleted_id": record_id}


# ---------------------------------------------------------------------------
# 每日目标与智能推荐（休息日基础 + 16 种训练组合）
# ---------------------------------------------------------------------------

_UNSET = object()


def _basic_info(db: Session, user: User, today: date) -> dict:
    """智能推荐的基础数据：账号性别/年龄 + 身材快照身高/体重/体脂（含新鲜度）。"""
    snap = body_service.latest_snapshot(db, user.id)
    gender = (user.gender or "").strip()
    if gender not in ("男", "女"):
        gender = None
    age = int(user.age) if user.age is not None and 1 <= int(user.age) <= 120 else None
    height = snap["height"]["value"]
    height_date = snap["height"]["record_date"]
    weight = snap["weight"]["value"]
    weight_date = snap["weight"]["record_date"]
    body_fat = snap["body_fat"]["value"]
    body_fat_date = snap["body_fat"]["record_date"]
    weight_stale = bool(
        weight is not None
        and weight_date
        and (today - date.fromisoformat(weight_date)).days > WEIGHT_FRESH_DAYS
    )
    body_fat_fresh = bool(
        body_fat is not None
        and body_fat_date
        and (today - date.fromisoformat(body_fat_date)).days <= BODY_FAT_FRESH_DAYS
    )
    return {
        "gender": gender,
        "age": age,
        "height_cm": round(float(height), 1) if height is not None else None,
        "height_date": height_date,
        "weight_kg": round(float(weight), 1) if weight is not None else None,
        "weight_date": weight_date,
        "weight_stale": weight_stale,
        "body_fat_pct": round(float(body_fat), 1) if body_fat_fresh else None,
        "body_fat_date": body_fat_date if body_fat_fresh else None,
        "body_fat_raw": round(float(body_fat), 1) if body_fat is not None else None,
        "body_fat_raw_date": body_fat_date,
    }


def _missing_required(basic: dict) -> list[dict]:
    missing: list[dict] = []
    if basic["gender"] is None:
        missing.append({"key": "gender", "label": "性别", "kind": "select", "options": ["男", "女"]})
    if basic["age"] is None:
        missing.append({"key": "age", "label": "年龄", "unit": "岁", "min": 1, "max": 120})
    if basic["height_cm"] is None:
        missing.append({"key": "height_cm", "label": "身高", "unit": "cm", "min": 80, "max": 250})
    if basic["weight_kg"] is None or basic["weight_stale"]:
        item = {"key": "weight_kg", "label": "体重", "unit": "kg", "min": 20, "max": 300}
        if basic["weight_kg"] is not None:
            item["value"] = basic["weight_kg"]
            item["stale_date"] = basic["weight_date"]
        missing.append(item)
    return missing


def _optional_missing(basic: dict) -> list[dict]:
    if basic["body_fat_pct"] is not None:
        return []
    item = {"key": "body_fat_pct", "label": "体脂率", "unit": "%", "min": 3, "max": 60}
    if basic["body_fat_raw"] is not None:
        item["value"] = basic["body_fat_raw"]
        item["stale_date"] = basic["body_fat_raw_date"]
    return [item]


def _basics_payload(basic: dict) -> dict:
    return {
        "gender": basic["gender"],
        "age": basic["age"],
        "height_cm": basic["height_cm"],
        "weight_kg": basic["weight_kg"],
        "weight_date": basic["weight_date"],
        "weight_stale": basic["weight_stale"],
        "body_fat_pct": basic["body_fat_pct"],
        "body_fat_date": basic["body_fat_date"],
    }


def _saved_settings(row: DietGoal | None) -> dict:
    goal_type = row.goal_type if row and row.goal_type in GOAL_TYPE_LABELS else "maintain"
    return {
        "goal_type": goal_type,
        "default_strength_level": normalize_level(row.default_strength_level if row else None),
        "default_cardio_level": normalize_level(row.default_cardio_level if row else None),
        "addback_pct": normalize_addback(row.addback_pct if row else None, goal_type),
        "average_steps": row.average_steps if row else None,
    }


def _targets_dict(values: dict) -> dict:
    return {
        "target_kcal": float(values["target_kcal"]),
        "protein_g": float(values["protein_g"]),
        "fat_g": float(values["fat_g"]),
        "carb_g": float(values["carb_g"]),
    }


def _compute_rest(basic: dict, goal_type: str, average_steps: int | None) -> dict:
    """休息日基础目标：BMR × 步数活动系数 + 目标调整，再分配宏量。"""
    weight = float(basic["weight_kg"])
    height = float(basic["height_cm"])
    age = int(basic["age"])
    gender = basic["gender"]
    body_fat = basic.get("body_fat_pct")
    if body_fat is not None and 0 < float(body_fat) < 75:
        lean_mass = weight * (1 - float(body_fat) / 100.0)
        bmr = KATCH_MCARDLE_BASE + KATCH_MCARDLE_PER_KG * lean_mass
        bmr_formula = "katch_mcardle"
    elif gender == "男":
        bmr = 10 * weight + 6.25 * height - 5 * age + 5
        bmr_formula = "mifflin"
    else:
        bmr = 10 * weight + 6.25 * height - 5 * age - 161
        bmr_formula = "mifflin"

    step_factor, step_band_label = step_activity_factor(average_steps)
    maintenance = bmr * step_factor
    floor_kcal = float(KCAL_FLOOR_MALE if gender == "男" else KCAL_FLOOR_FEMALE)
    if goal_type == "lose":
        target = max(maintenance - LOSE_DEFICIT_KCAL, min(floor_kcal, maintenance))
        goal_delta = -LOSE_DEFICIT_KCAL
    elif goal_type == "gain":
        target = maintenance + GAIN_SURPLUS_KCAL
        goal_delta = GAIN_SURPLUS_KCAL
    else:
        target = maintenance
        goal_delta = 0
    target_kcal = round10(target)
    protein_g = max(round_half_up(weight * PROTEIN_PER_KG), 0)
    fat_g = max(round_half_up(target_kcal * FAT_ENERGY_RATIO / 9.0), round_half_up(weight * FAT_MIN_PER_KG))
    fat_g = min(fat_g, max(round_half_up((target_kcal - protein_g * 4) / 9.0), 0))
    carb_g = max(round_half_up((target_kcal - protein_g * 4 - fat_g * 9) / 4.0), 0)
    return {
        "bmr_kcal": round_half_up(bmr),
        "bmr_formula": bmr_formula,
        "step_activity_factor": round(step_factor, 2),
        "step_band_label": step_band_label,
        "average_steps": average_steps,
        "maintenance_kcal": round10(maintenance),
        "goal_delta_kcal": goal_delta,
        "target_kcal": target_kcal,
        "protein_g": protein_g,
        "fat_g": fat_g,
        "carb_g": carb_g,
    }


def _apply_training(base: dict, weight_kg: float | None, strength_level: str, cardio_level: str, addback_pct: int) -> dict:
    """在休息日基础上叠加当天训练组合；体重缺失时只返回基础目标并标记。"""
    pct = int(addback_pct)
    if weight_kg is None:
        summary = {
            "strength_level": normalize_level(strength_level),
            "cardio_level": normalize_level(cardio_level),
            "strength_label": "",
            "cardio_label": "",
            "training_label": "体重缺失",
            "strength_coeff": 0.0,
            "cardio_coeff": 0.0,
            "combo_coeff": 0.0,
            "exercise_kcal": 0,
            "addback_pct": pct,
            "addback_kcal": 0,
            "extra_carb_g": 0,
            "is_rest": True,
        }
    else:
        summary = exercise_summary(weight_kg, strength_level, cardio_level, pct)
    rest_target = int(round(float(base["target_kcal"])))
    rest_protein = int(round(float(base["protein_g"])))
    rest_fat = int(round(float(base["fat_g"])))
    rest_carb = int(round(float(base["carb_g"])))
    return {
        "target_kcal": rest_target + int(summary["addback_kcal"]),
        "protein_g": rest_protein,
        "fat_g": rest_fat,
        "carb_g": rest_carb + int(summary["extra_carb_g"]),
        "rest_target_kcal": rest_target,
        "rest_protein_g": rest_protein,
        "rest_fat_g": rest_fat,
        "rest_carb_g": rest_carb,
        "weight_missing": weight_kg is None,
        **summary,
    }


def _rest_sources(basic: dict, rest: dict) -> list[str]:
    sources = [
        f"体重 {basic['weight_kg']:g} kg（{basic['weight_date'] or '—'}）· 身高 {basic['height_cm']:g} cm · {basic['age']} 岁 · {basic['gender']}",
    ]
    if rest["bmr_formula"] == "katch_mcardle":
        sources.append(f"体脂率 {basic['body_fat_pct']:g}%（{basic['body_fat_date']}），基础代谢按 Katch-McArdle 公式")
    else:
        sources.append("基础代谢按 Mifflin-St Jeor 公式")
    if rest["average_steps"] is None:
        sources.append("未填平均步数，日常活动系数按默认 1.25")
    else:
        sources.append(f"日常平均步数 {rest['average_steps']} 步，活动系数 {rest['step_activity_factor']}")
    return sources


def _result_sources(basic: dict, rest: dict, result: dict) -> list[str]:
    sources = _rest_sources(basic, rest)
    if result["is_rest"]:
        sources.append("今日为休息日，不叠加运动消耗")
    else:
        sources.append(
            f"今日组合：{result['training_label']}；估算运动消耗 {result['exercise_kcal']} kcal，"
            f"按 {result['addback_pct']}% 加回 {result['addback_kcal']} kcal（主要加到碳水）"
        )
    return sources


def _resolve_training(db: Session, user_id: int, target_date: date, row: DietGoal | None) -> dict:
    daily = (
        db.query(DietDailyTraining)
        .filter(DietDailyTraining.user_id == user_id, DietDailyTraining.record_date == target_date)
        .first()
    )
    if daily is not None:
        return {
            "strength_level": normalize_level(daily.strength_level),
            "cardio_level": normalize_level(daily.cardio_level),
            "is_default": False,
        }
    settings = _saved_settings(row)
    return {
        "strength_level": settings["default_strength_level"],
        "cardio_level": settings["default_cardio_level"],
        "is_default": True,
    }


def _daily_training_payload(db: Session, user_id: int, target_date: date, row: DietGoal | None, base: dict, weight_kg: float | None) -> dict:
    resolved = _resolve_training(db, user_id, target_date, row)
    addback_pct = _saved_settings(row)["addback_pct"]
    result = _apply_training(base, weight_kg, resolved["strength_level"], resolved["cardio_level"], addback_pct)
    return {
        "date": target_date.isoformat(),
        "is_default": resolved["is_default"],
        **result,
    }


def auto_preview(
    db: Session,
    user: User,
    *,
    goal_type: str | None = None,
    default_strength_level: str | None = None,
    default_cardio_level: str | None = None,
    addback_pct: int | None = None,
    average_steps: object = _UNSET,
    today: date | None = None,
) -> dict:
    """智能推荐预览：休息日基础 + 默认训练组合后的目标（不落库）。"""
    today = today or date.today()
    row = db.get(DietGoal, user.id)
    saved = _saved_settings(row)
    goal_type = goal_type if goal_type in GOAL_TYPE_LABELS else saved["goal_type"]
    strength = normalize_level(default_strength_level) if default_strength_level is not None else saved["default_strength_level"]
    cardio = normalize_level(default_cardio_level) if default_cardio_level is not None else saved["default_cardio_level"]
    if addback_pct is None:
        if row is not None and goal_type == saved["goal_type"]:
            addback = saved["addback_pct"]
        else:
            addback = normalize_addback(None, goal_type)
    else:
        addback = normalize_addback(addback_pct, goal_type)
    if average_steps is _UNSET:
        steps = saved["average_steps"]
    else:
        steps = None if average_steps is None else int(average_steps)
    basic = _basic_info(db, user, today)
    missing = _missing_required(basic)
    settings = {
        "goal_type": goal_type,
        "default_strength_level": strength,
        "default_cardio_level": cardio,
        "addback_pct": addback,
        "average_steps": steps,
    }
    result = None
    rest = None
    reason = None
    if missing:
        reason = "需先完善" + "、".join(item["label"] for item in missing) + "后才能生成推荐目标"
    else:
        rest = _compute_rest(basic, goal_type, steps)
        result = _apply_training(rest, basic["weight_kg"], strength, cardio, addback)
        result.update(
            {
                "bmr_kcal": rest["bmr_kcal"],
                "bmr_formula": rest["bmr_formula"],
                "step_activity_factor": rest["step_activity_factor"],
                "step_band_label": rest["step_band_label"],
                "average_steps": rest["average_steps"],
                "maintenance_kcal": rest["maintenance_kcal"],
                "goal_delta_kcal": rest["goal_delta_kcal"],
            }
        )
        result["sources"] = _result_sources(basic, rest, result)
    return {
        "goal_type": goal_type,
        "basics": _basics_payload(basic),
        "missing": missing,
        "optional_missing": _optional_missing(basic),
        "settings": settings,
        "training_options": training_options(),
        "rest": rest,
        "result": result,
        "auto_reason": reason,
    }


def save_auto_basics(db: Session, user: User, payload, today: date | None = None) -> dict:
    """补全智能推荐缺失的基础数据：账号性别/年龄写回 users，身高/体重/体脂写回今日身材快照。"""
    today = today or date.today()
    messages: list[str] = []
    if payload.gender is not None:
        user.gender = payload.gender
        messages.append(f"性别已更新为{payload.gender}")
    if payload.age is not None:
        user.age = payload.age
        messages.append(f"年龄已更新为 {payload.age} 岁")
    body_values: dict[str, float] = {}
    if payload.height_cm is not None:
        body_values["height"] = payload.height_cm
        messages.append(f"身高已更新为 {payload.height_cm:g} cm")
    if payload.weight_kg is not None:
        body_values["weight"] = payload.weight_kg
        messages.append(f"今日体重已更新为 {payload.weight_kg:g} kg")
    if payload.body_fat_pct is not None:
        body_values["body_fat"] = payload.body_fat_pct
        messages.append(f"今日体脂率已更新为 {payload.body_fat_pct:g}%")
    if body_values:
        body_service.upsert_group(db, user.id, "basic", today, body_values)
    else:
        db.commit()
    return {"ok": True, "messages": messages, "basics": _basics_payload(_basic_info(db, user, today))}


def _stored_goal(row: DietGoal | None) -> dict | None:
    if row is None:
        return None
    if None in (row.target_kcal, row.protein_g, row.fat_g, row.carb_g):
        return None
    return _targets_dict(
        {
            "target_kcal": row.target_kcal,
            "protein_g": row.protein_g,
            "fat_g": row.fat_g,
            "carb_g": row.carb_g,
        }
    )


def goal_info(
    db: Session,
    user: User,
    *,
    activity_level: str | None = None,
    goal_type: str | None = None,
    target_date: date | None = None,
    today: date | None = None,
) -> dict:
    """读取目标设置；effective 为指定日期叠加当天训练组合后的实际目标。"""
    today = today or date.today()
    target_date = target_date or today
    row = db.get(DietGoal, user.id)
    saved_settings = _saved_settings(row)
    mode = row.mode if row else "auto"
    saved_activity = row.activity_level if row else "light"
    preview_goal_type = goal_type if goal_type in GOAL_TYPE_LABELS else saved_settings["goal_type"]
    live = auto_preview(
        db,
        user,
        goal_type=preview_goal_type,
        default_strength_level=saved_settings["default_strength_level"],
        default_cardio_level=saved_settings["default_cardio_level"],
        addback_pct=saved_settings["addback_pct"],
        average_steps=saved_settings["average_steps"],
        today=today,
    )
    auto = live["result"]
    reason = live["auto_reason"]
    stored = _stored_goal(row)
    basic = _basic_info(db, user, today)
    daily_training = None
    rest_target = None
    effective = None
    if mode == "manual":
        effective = dict(stored) if stored else None
        rest_target = dict(effective) if effective else None
    elif mode == "auto":
        if stored is not None:
            rest_target = dict(stored)
            daily_training = _daily_training_payload(db, user.id, target_date, row, rest_target, basic["weight_kg"])
            effective = _targets_dict(daily_training)
    return {
        "mode": mode,
        "activity_level": saved_activity,
        "activity_label": ACTIVITY_LABELS.get(saved_activity, saved_activity),
        "goal_type": saved_settings["goal_type"],
        "goal_type_label": GOAL_TYPE_LABELS.get(saved_settings["goal_type"], saved_settings["goal_type"]),
        "settings": saved_settings,
        "saved": stored,
        "auto": auto,
        "auto_reason": reason,
        "rest_target": rest_target,
        "daily_training": daily_training,
        "effective": effective,
        "training_options": training_options(),
    }


def _upsert_daily_training(db: Session, user_id: int, target_date: date, strength_level: str, cardio_level: str) -> DietDailyTraining:
    row = (
        db.query(DietDailyTraining)
        .filter(DietDailyTraining.user_id == user_id, DietDailyTraining.record_date == target_date)
        .first()
    )
    if row is None:
        row = DietDailyTraining(user_id=user_id, record_date=target_date)
        db.add(row)
    row.strength_level = normalize_level(strength_level)
    row.cardio_level = normalize_level(cardio_level)
    return row


def save_daily_training(
    db: Session,
    user: User,
    payload: DietDailyTrainingUpdate,
    today: date | None = None,
) -> dict:
    """保存某日训练组合；两者均无视为休息日，并返回该日更新后的目标。"""
    today = today or date.today()
    target_date = payload.record_date or today
    _upsert_daily_training(db, user.id, target_date, payload.strength_level, payload.cardio_level)
    db.commit()
    goal = goal_info(db, user, target_date=target_date, today=today)
    return {
        "ok": True,
        "date": target_date.isoformat(),
        "strength_level": normalize_level(payload.strength_level),
        "cardio_level": normalize_level(payload.cardio_level),
        "daily_training": goal["daily_training"],
        "goal": goal,
    }


def save_goal(db: Session, user: User, payload: DietGoalUpdate, today: date | None = None) -> dict:
    today = today or date.today()
    row = db.get(DietGoal, user.id)
    if row is None:
        row = DietGoal(user_id=user.id)
        db.add(row)
    if payload.mode == "manual":
        values = (payload.target_kcal, payload.protein_g, payload.fat_g, payload.carb_g)
        if any(value is None for value in values):
            raise AppError(400, "手动模式需填写完整的热量、蛋白质、脂肪与碳水目标")
        targets = {
            "target_kcal": payload.target_kcal,
            "protein_g": payload.protein_g,
            "fat_g": payload.fat_g,
            "carb_g": payload.carb_g,
        }
        row.default_strength_level = normalize_level((row.default_strength_level if row else None))
        row.default_cardio_level = normalize_level((row.default_cardio_level if row else None))
        if row.addback_pct is None:
            row.addback_pct = normalize_addback(None, payload.goal_type)
    else:
        basic = _basic_info(db, user, today)
        missing = _missing_required(basic)
        if missing:
            raise AppError(400, "需先完善" + "、".join(item["label"] for item in missing) + "后才能保存智能推荐目标")
        strength = normalize_level(payload.default_strength_level)
        cardio = normalize_level(payload.default_cardio_level)
        addback_pct = normalize_addback(payload.addback_pct, payload.goal_type)
        rest = _compute_rest(basic, payload.goal_type, payload.average_steps)
        targets = {
            "target_kcal": rest["target_kcal"],
            "protein_g": rest["protein_g"],
            "fat_g": rest["fat_g"],
            "carb_g": rest["carb_g"],
        }
        row.default_strength_level = strength
        row.default_cardio_level = cardio
        row.addback_pct = addback_pct
        row.average_steps = payload.average_steps
        _upsert_daily_training(db, user.id, today, strength, cardio)
    row.mode = payload.mode
    row.activity_level = payload.activity_level
    row.goal_type = payload.goal_type
    row.target_kcal = _dec(targets["target_kcal"], 1)
    row.protein_g = _dec(targets["protein_g"], 1)
    row.fat_g = _dec(targets["fat_g"], 1)
    row.carb_g = _dec(targets["carb_g"], 1)
    db.commit()
    db.refresh(row)
    return goal_info(db, user, target_date=today, today=today)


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
    goal = goal_info(db, user, target_date=target_date)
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
        "supplement_catalog": supplement_catalog(db, user.id),
    }