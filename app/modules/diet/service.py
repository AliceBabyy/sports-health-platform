"""饮食模块业务逻辑：食物详情 / 自定义食物 / 饮食记录 / 当日汇总 / 每日目标。"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.modules.auth.models import User
from app.modules.body import service as body_service
from app.modules.diet.constants import (
    ACTIVITY_FACTORS,
    ACTIVITY_LABELS,
    FAT_ENERGY_RATIO,
    GAIN_SURPLUS_KCAL,
    GOAL_TYPE_LABELS,
    KCAL_FLOOR_FEMALE,
    KCAL_FLOOR_MALE,
    LOSE_DEFICIT_KCAL,
    MEAL_LABELS,
    MEAL_ORDER,
    PROTEIN_PER_KG,
    SOURCE_CUSTOM,
)
from app.modules.diet.models import (
    DietFoodAlias,
    DietFoodPortion,
    DietFoodsLibrary,
    DietGoal,
    DietRecord,
)
from app.modules.diet.pinyin_utils import build_pinyin_aliases, normalize_text
from app.modules.diet.schemas import (
    DietFoodCustomCreate,
    DietFoodCustomUpdate,
    DietGoalUpdate,
    DietRecordCreate,
    DietRecordUpdate,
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


def _food_detail_dict(db: Session, food: DietFoodsLibrary) -> dict:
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
        "editable": is_custom,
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


def get_food_detail(db: Session, user_id: int, food_id: int) -> dict:
    food = _get_visible_food(db, user_id, food_id)
    return _food_detail_dict(db, food)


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
    db.delete(food)
    db.commit()
    return {"ok": True, "deleted_id": food_id}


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
# 每日目标与自动推荐
# ---------------------------------------------------------------------------

def _auto_targets(db: Session, user: User, activity_level: str, goal_type: str) -> tuple[dict | None, str | None]:
    snap = body_service.latest_snapshot(db, user.id)
    weight = snap["weight"]["value"]
    height = snap["height"]["value"]
    gender = (user.gender or "").strip()
    age = user.age
    missing: list[str] = []
    if gender not in ("男", "女"):
        missing.append("性别")
    if age is None or not (1 <= int(age) <= 120):
        missing.append("年龄")
    if weight is None:
        missing.append("体重")
    if height is None:
        missing.append("身高")
    if missing:
        return None, "需先完善" + "、".join(missing) + "（账号资料 / 身材数据）后才能生成推荐目标"

    weight = float(weight)
    height = float(height)
    age = int(age)
    if gender == "男":
        bmr = 10 * weight + 6.25 * height - 5 * age + 5
        floor_kcal = KCAL_FLOOR_MALE
    else:
        bmr = 10 * weight + 6.25 * height - 5 * age - 161
        floor_kcal = KCAL_FLOOR_FEMALE
    factor = ACTIVITY_FACTORS.get(activity_level, ACTIVITY_FACTORS["light"])
    tdee = bmr * factor
    if goal_type == "lose":
        target = max(tdee - LOSE_DEFICIT_KCAL, min(float(floor_kcal), tdee))
    elif goal_type == "gain":
        target = tdee + GAIN_SURPLUS_KCAL
    else:
        target = tdee
    target_kcal = round(target)
    protein_g = max(round(weight * PROTEIN_PER_KG), 0)
    fat_g = max(round(target_kcal * FAT_ENERGY_RATIO / 9.0), 0)
    carb_g = max(round((target_kcal - protein_g * 4 - fat_g * 9) / 4.0), 0)
    return {
        "bmr_kcal": round(bmr),
        "tdee_kcal": round(tdee),
        "activity_factor": factor,
        "target_kcal": target_kcal,
        "protein_g": protein_g,
        "fat_g": fat_g,
        "carb_g": carb_g,
    }, None


def goal_info(
    db: Session,
    user: User,
    *,
    activity_level: str | None = None,
    goal_type: str | None = None,
) -> dict:
    """读取目标设置；传入 activity_level / goal_type 时按预览参数计算自动推荐。"""
    row = db.get(DietGoal, user.id)
    mode = row.mode if row else "auto"
    saved_activity = row.activity_level if row else "light"
    saved_goal_type = row.goal_type if row else "maintain"
    if activity_level not in ACTIVITY_FACTORS:
        activity_level = saved_activity
    if goal_type not in GOAL_TYPE_LABELS:
        goal_type = saved_goal_type
    auto, reason = _auto_targets(db, user, activity_level, goal_type)
    saved = None
    if row is not None and row.mode == "manual":
        saved = {
            "target_kcal": _num(row.target_kcal, 1),
            "protein_g": _num(row.protein_g, 1),
            "fat_g": _num(row.fat_g, 1),
            "carb_g": _num(row.carb_g, 1),
        }
    if mode == "manual" and saved is not None:
        effective = dict(saved)
    elif mode == "auto":
        effective = (
            {k: auto[k] for k in ("target_kcal", "protein_g", "fat_g", "carb_g")} if auto else None
        )
    else:
        effective = None
    return {
        "mode": mode,
        "activity_level": saved_activity,
        "activity_label": ACTIVITY_LABELS.get(saved_activity, saved_activity),
        "goal_type": saved_goal_type,
        "goal_type_label": GOAL_TYPE_LABELS.get(saved_goal_type, saved_goal_type),
        "saved": saved,
        "auto": auto,
        "auto_reason": reason,
        "effective": effective,
    }


def save_goal(db: Session, user: User, payload: DietGoalUpdate) -> dict:
    if payload.mode == "manual":
        values = (payload.target_kcal, payload.protein_g, payload.fat_g, payload.carb_g)
        if any(value is None for value in values):
            raise AppError(400, "手动模式需填写完整的热量、蛋白质、脂肪与碳水目标")
    row = db.get(DietGoal, user.id)
    if row is None:
        row = DietGoal(user_id=user.id)
        db.add(row)
    row.mode = payload.mode
    row.activity_level = payload.activity_level
    row.goal_type = payload.goal_type
    if payload.mode == "manual":
        row.target_kcal = _dec(payload.target_kcal, 1)
        row.protein_g = _dec(payload.protein_g, 1)
        row.fat_g = _dec(payload.fat_g, 1)
        row.carb_g = _dec(payload.carb_g, 1)
    else:
        row.target_kcal = None
        row.protein_g = None
        row.fat_g = None
        row.carb_g = None
    db.commit()
    db.refresh(row)
    return goal_info(db, user)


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
    goal = goal_info(db, user)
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
    }