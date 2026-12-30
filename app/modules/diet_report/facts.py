"""昨日饮食报告的确定性事实层：代码算事实，模型只挑项并解释。

输出一份 JSON 快照，包含：当日生效目标、宏量摄入合计与供能比、按餐次食物明细、
补剂清单、食物库核算的微量候选池（含参考摄入量）、记录完整性。
不调模型、不写库。
"""
from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from app.modules.auth.models import User
from app.modules.diet.constants import MEAL_LABELS, MEAL_ORDER
from app.modules.diet.models import DietFoodsLibrary, DietRecord, DietSupplementRecord
from app.modules.diet.service import goal_info

# 食物库 extra_nutrients 的键名（兼容成分表字段名与常量里的英文全名）→ 规范营养素定义
# dec：展示/落库保留小数位；ref：成年人参考摄入量（《中国居民膳食营养素参考摄入量（2023）》大致值，只作模型判断背景）
LIBRARY_NUTRIENTS: dict[str, dict] = {
    "calcium": {
        "name": "钙", "unit": "mg", "keys": ("Ca", "calcium"), "dec": 0, "ref_kind": "RNI",
        "ref": {"男": 800, "女": 800, "default": 800},
    },
    "iron": {
        "name": "铁", "unit": "mg", "keys": ("Fe", "iron"), "dec": 1, "ref_kind": "RNI",
        "ref": {"男": 12, "女": 18, "default": 12},
    },
    "zinc": {
        "name": "锌", "unit": "mg", "keys": ("Zn", "zinc"), "dec": 1, "ref_kind": "RNI",
        "ref": {"男": 12.5, "女": 7.5, "default": 10},
    },
    "selenium": {
        "name": "硒", "unit": "μg", "keys": ("Se", "selenium"), "dec": 0, "ref_kind": "RNI",
        "ref": {"男": 60, "女": 60, "default": 60},
    },
    "potassium": {
        "name": "钾", "unit": "mg", "keys": ("K", "potassium"), "dec": 0, "ref_kind": "AI",
        "ref": {"男": 2000, "女": 2000, "default": 2000},
    },
    "magnesium": {
        "name": "镁", "unit": "mg", "keys": ("Mg", "magnesium"), "dec": 0, "ref_kind": "RNI",
        "ref": {"男": 330, "女": 330, "default": 330},
    },
    "phosphorus": {
        "name": "磷", "unit": "mg", "keys": ("P", "phosphorus"), "dec": 0, "ref_kind": "RNI",
        "ref": {"男": 720, "女": 720, "default": 720},
    },
    "copper": {
        "name": "铜", "unit": "mg", "keys": ("Cu", "copper"), "dec": 2, "ref_kind": "RNI",
        "ref": {"男": 0.8, "女": 0.8, "default": 0.8},
    },
    "manganese": {
        "name": "锰", "unit": "mg", "keys": ("Mn", "manganese"), "dec": 2, "ref_kind": "AI",
        "ref": {"男": 4.5, "女": 4.5, "default": 4.5},
    },
    "iodine": {
        "name": "碘", "unit": "μg", "keys": ("iodine", "I"), "dec": 0, "ref_kind": "RNI",
        "ref": {"男": 120, "女": 120, "default": 120},
    },
    "vitamin_a": {
        "name": "维生素 A", "unit": "μg RAE", "keys": ("vitaminA", "retinol", "vitamin_a"), "dec": 0,
        "ref_kind": "RNI", "ref": {"男": 800, "女": 700, "default": 700},
    },
    "vitamin_c": {
        "name": "维生素 C", "unit": "mg", "keys": ("vitaminC", "vitamin_c"), "dec": 1, "ref_kind": "RNI",
        "ref": {"男": 100, "女": 100, "default": 100},
    },
    "vitamin_e": {
        "name": "维生素 E", "unit": "mg", "keys": ("vitaminETotal", "vitaminE", "vitamin_e"), "dec": 1,
        "ref_kind": "AI", "ref": {"男": 14, "女": 14, "default": 14},
    },
    "thiamin": {
        "name": "维生素 B1", "unit": "mg", "keys": ("thiamin", "thiamine", "vitaminB1"), "dec": 2,
        "ref_kind": "RNI", "ref": {"男": 1.4, "女": 1.2, "default": 1.2},
    },
    "riboflavin": {
        "name": "维生素 B2", "unit": "mg", "keys": ("riboflavin", "vitaminB2"), "dec": 2,
        "ref_kind": "RNI", "ref": {"男": 1.4, "女": 1.2, "default": 1.2},
    },
    "niacin": {
        "name": "烟酸", "unit": "mg", "keys": ("niacin", "vitaminB3"), "dec": 1, "ref_kind": "RNI",
        "ref": {"男": 15, "女": 12, "default": 12},
    },
}
FIBER_DEF = {
    "name": "膳食纤维", "unit": "g", "dec": 1, "ref_kind": "AI",
    "ref": {"男": 25, "女": 25, "default": 25},
}
# 钠按「建议上限」看（AI 2000 mg/日，约等于 5 g 盐），不追求达到、也不鼓励偏低
SODIUM_DEF = {
    "name": "钠", "unit": "mg", "dec": 0, "ref_kind": "AI",
    "ref": {"男": 2000, "女": 2000, "default": 2000},
    "direction": "upper",
}

# 补剂名称 → 指标 key（只映射能换算为单位剂量的单项补剂；复合维生素不拆项）
SUPPLEMENT_ALIASES: dict[str, str] = {
    "钙": "calcium", "钙片": "calcium", "碳酸钙": "calcium", "柠檬酸钙": "calcium",
    "铁": "iron", "铁片": "iron", "硫酸亚铁": "iron",
    "锌": "zinc", "锌片": "zinc", "葡萄糖酸锌": "zinc",
    "镁": "magnesium", "镁片": "magnesium", "甘氨酸镁": "magnesium",
    "硒": "selenium", "硒片": "selenium",
    "碘": "iodine", "碘片": "iodine",
    "钾": "potassium", "钾片": "potassium",
    "维生素c": "vitamin_c", "vc": "vitamin_c", "维c": "vitamin_c",
    "维生素e": "vitamin_e", "ve": "vitamin_e", "维e": "vitamin_e",
    "维生素b1": "thiamin", "b1": "thiamin",
    "维生素b2": "riboflavin", "b2": "riboflavin",
    "烟酸": "niacin", "b3": "niacin",
    "维生素a": "vitamin_a", "va": "vitamin_a",
    "鱼油": "epa_dha", "omega-3": "epa_dha", "omega3": "epa_dha", "epa": "epa_dha", "dha": "epa_dha",
    "益生菌": "probiotics",
    "蛋白粉": "protein",
}
# 非食物库指标（只作为补剂文字上下文交给模型）
EXTRA_SUPPLEMENT_LABELS = {
    "epa_dha": "EPA+DHA",
    "probiotics": "益生菌",
    "protein": "蛋白质",
}

# 目标与状态判定阈值（供 sanitize 兜底宏量状态）
LEVEL_RATIO_LOW = 0.85
LEVEL_RATIO_HIGH = 1.10
LEVEL_RATIO_VERY_HIGH = 1.25

ENERGY_RATIO = {"protein_g": 4.0, "fat_g": 9.0, "carb_g": 4.0}


def _clean_name(name: str) -> str:
    return (name or "").strip().lower().replace(" ", "").replace("（", "").replace("）", "")


def supplement_target(name: str) -> dict | None:
    """补剂名称 → {key, label}；无法归类的复合补剂返回 None。"""
    key = SUPPLEMENT_ALIASES.get(_clean_name(name))
    if key is None:
        return None
    if key in LIBRARY_NUTRIENTS:
        return {"key": key, "label": LIBRARY_NUTRIENTS[key]["name"]}
    return {"key": key, "label": EXTRA_SUPPLEMENT_LABELS.get(key, key)}


def _to_float(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _unit_factor(from_unit: str, to_unit: str) -> float | None:
    """补剂剂量单位换算到指标单位；不可换算（IU / 粒 / 片等）返回 None。"""
    src = (from_unit or "").strip().lower().replace("μ", "u").replace("µ", "u")
    dst = (to_unit or "").strip().lower().replace("μ", "u").replace("µ", "u")
    if src == dst:
        return 1.0
    if src == "g" and dst in ("mg", "ug"):
        return 1000.0
    if src == "mg" and dst == "ug":
        return 1000.0
    if src == "ug" and dst == "mg":
        return 0.001
    return None


def _ref_value(defn: dict, gender: str | None) -> float:
    ref = defn["ref"]
    return ref.get(gender or "", ref["default"])


def _round(value: float, dec: int) -> float:
    return round(float(value) + 0.0, dec)


def _format_amount(value: float, defn: dict) -> str:
    dec = defn["dec"]
    text = f"{_round(value, dec):,.{dec}f}".rstrip("0").rstrip(".") if dec else f"{int(round(value)):,}"
    return f"约 {text} {defn['unit']}"


def library_micro_defs() -> dict[str, dict]:
    defs = {key: dict(defn) for key, defn in LIBRARY_NUTRIENTS.items()}
    defs["fiber"] = dict(FIBER_DEF)
    defs["sodium"] = dict(SODIUM_DEF)
    return defs


def _record_extra(row: DietRecord, foods: dict[int, DietFoodsLibrary]) -> tuple[dict, bool]:
    """单条记录的微量快照；历史记录快照为空时按 food_id 回查食物库兜底。"""
    extra = row.extra_nutrients if isinstance(row.extra_nutrients, dict) else {}
    if extra:
        return extra, True
    if row.food_id is not None and row.food_id in foods:
        food = foods[row.food_id]
        raw = food.extra_nutrients if isinstance(food.extra_nutrients, dict) else {}
        if raw:
            ratio = float(row.amount_g or 0) / 100.0
            scaled = {}
            for key, value in raw.items():
                num = _to_float(value)
                if num is not None and num >= 0:
                    scaled[key] = num * ratio
            return scaled, bool(scaled)
    return {}, False


def build_facts(db: Session, user: User, day: date) -> dict:
    """组装某一天的确定性事实快照。"""
    rows = (
        db.query(DietRecord)
        .filter(DietRecord.user_id == user.id, DietRecord.record_date == day)
        .order_by(DietRecord.id.asc())
        .all()
    )
    food_ids = {row.food_id for row in rows if row.food_id is not None}
    foods: dict[int, DietFoodsLibrary] = {}
    if food_ids:
        for food in db.query(DietFoodsLibrary).filter(DietFoodsLibrary.id.in_(food_ids)).all():
            foods[food.id] = food

    def _sum(key: str) -> float:
        return round(sum(float(getattr(row, key) or 0) for row in rows), 1)

    intake = {
        "energy_kcal": _sum("energy_kcal"),
        "protein_g": _sum("protein_g"),
        "fat_g": _sum("fat_g"),
        "carb_g": _sum("carb_g"),
        "fiber_g": _sum("fiber_g"),
        "sodium_mg": _sum("sodium_mg"),
    }
    energy_from_macros = (
        intake["protein_g"] * ENERGY_RATIO["protein_g"]
        + intake["fat_g"] * ENERGY_RATIO["fat_g"]
        + intake["carb_g"] * ENERGY_RATIO["carb_g"]
    )
    if energy_from_macros > 0:
        energy_ratio = {
            "protein_pct": round(intake["protein_g"] * 4.0 / energy_from_macros * 100, 1),
            "fat_pct": round(intake["fat_g"] * 9.0 / energy_from_macros * 100, 1),
            "carb_pct": round(intake["carb_g"] * 4.0 / energy_from_macros * 100, 1),
        }
    else:
        energy_ratio = None

    grouped: dict[str, list[dict]] = {meal: [] for meal in MEAL_ORDER}
    for row in rows:
        food = foods.get(row.food_id)
        grouped.setdefault(row.meal_type, []).append(
            {
                "food_id": row.food_id,
                "name": row.food_name,
                "amount_g": round(float(row.amount_g or 0), 1),
                "unit_name": row.unit_name or "",
                "unit_count": _to_float(row.unit_count),
                "meal_type": row.meal_type,
                "meal_label": MEAL_LABELS.get(row.meal_type, row.meal_type),
                "energy_kcal": round(float(row.energy_kcal or 0), 1),
                "protein_g": round(float(row.protein_g or 0), 1),
                "fat_g": round(float(row.fat_g or 0), 1),
                "carb_g": round(float(row.carb_g or 0), 1),
                "fiber_g": _to_float(row.fiber_g),
                "category_l1": (food.category_l1 if food else "") or "",
                "note": row.note or "",
            }
        )
    meals = []
    for meal in MEAL_ORDER:
        items = grouped.get(meal, [])
        if not items:
            continue
        meals.append(
            {
                "meal_type": meal,
                "meal_label": MEAL_LABELS[meal],
                "energy_kcal": round(sum(item["energy_kcal"] for item in items), 1),
                "items": items,
            }
        )
    meal_labels = [item["meal_label"] for item in meals]
    missing_meals = [MEAL_LABELS[m] for m in MEAL_ORDER if MEAL_LABELS[m] not in meal_labels]

    supplement_rows = (
        db.query(DietSupplementRecord)
        .filter(DietSupplementRecord.user_id == user.id, DietSupplementRecord.record_date == day)
        .order_by(DietSupplementRecord.id.asc())
        .all()
    )
    supplements = [
        {
            "name": row.name,
            "amount": round(float(row.amount or 0), 2),
            "unit": row.unit or "",
        }
        for row in supplement_rows
    ]

    gender = user.gender or ""
    micros: dict[str, dict] = {}
    # 1) 食物库核算池
    totals: dict[str, float] = {}
    has_any: dict[str, bool] = {}
    supplement_numeric: dict[str, float] = {}
    supplement_labels: dict[str, list[str]] = {}
    for row in rows:
        extra, present = _record_extra(row, foods)
        if not present:
            continue
        for key, defn in LIBRARY_NUTRIENTS.items():
            for raw_key in defn["keys"]:
                if raw_key in extra:
                    num = _to_float(extra[raw_key])
                    if num is not None and num >= 0:
                        totals[key] = totals.get(key, 0.0) + num
                        has_any[key] = True
                    break

    defs = library_micro_defs()
    # 2) 补剂映射：能换算成指标单位的单项补剂并入对应项；其余保留原始文字
    for sup in supplement_rows:
        target = supplement_target(sup.name)
        if target is None or target["key"] not in defs:
            continue
        defn = defs[target["key"]]
        factor = _unit_factor(sup.unit or "", defn["unit"])
        if factor is None:
            continue
        supplement_numeric[target["key"]] = supplement_numeric.get(target["key"], 0.0) + float(sup.amount or 0) * factor
        supplement_labels.setdefault(target["key"], []).append(sup.name)

    for key, defn in defs.items():
        if key == "fiber":
            lib_amount = intake["fiber_g"] if intake["fiber_g"] > 0 else 0.0
            has_lib = lib_amount > 0
        elif key == "sodium":
            # 所有记录都没填钠（食物源值缺失）时不进池，避免把「未知」当成 0
            lib_amount = intake["sodium_mg"]
            has_lib = any(row.sodium_mg is not None for row in rows) and lib_amount > 0
        else:
            lib_amount = totals.get(key, 0.0)
            has_lib = bool(has_any.get(key))
        sup_amount = supplement_numeric.get(key, 0.0)
        if not has_lib and sup_amount <= 0:
            continue
        total = lib_amount + sup_amount
        source = "mixed" if (has_lib and sup_amount > 0) else ("library" if has_lib else "supplement")
        micros[key] = {
            "key": key,
            "name": defn["name"],
            "amount": _round(total, defn["dec"]),
            "unit": defn["unit"],
            "ref": _ref_value(defn, gender),
            "ref_kind": defn["ref_kind"],
            "source": source,
            "library_amount": _round(lib_amount, defn["dec"]),
            "supplement_amount": _round(sup_amount, defn["dec"]),
        }
        if defn.get("direction"):
            micros[key]["direction"] = defn["direction"]

    goal_raw = goal_info(db, user, day)
    effective = goal_raw.get("effective")
    goal = None
    if effective:
        goal = {
            "target_kcal": effective["target_kcal"],
            "protein_g": effective["protein_g"],
            "fat_g": effective["fat_g"],
            "carb_g": effective["carb_g"],
        }
        if goal_raw.get("day_type"):
            goal["day_type"] = goal_raw["day_type"]
        saved = goal_raw.get("saved") or {}
        if saved.get("goal_type_label"):
            goal["goal_label"] = saved["goal_type_label"]

    food_count = len({row.food_name for row in rows})
    return {
        "date": day.isoformat(),
        "gender": gender or "未填",
        "age": user.age,
        "goal": goal,
        "intake": intake,
        "energy_ratio": energy_ratio,
        "meals": meals,
        "supplements": supplements,
        "micros": micros,
        "completeness": {
            "has_record": bool(rows),
            "record_count": len(rows),
            "food_count": food_count,
            "meal_count": len(meals),
            "meal_labels": meal_labels,
            "missing_meals": missing_meals,
            "supplement_count": len(supplements),
            "unknown_food_count": sum(1 for row in rows if row.food_id is None),
        },
    }