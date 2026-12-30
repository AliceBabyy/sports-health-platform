"""食物库导入逻辑（数据来源：Sanotsu/china-food-composition-data 增强版 CSV + GI JSON，
以及按同一行结构组织的后补来源：中国疾控中心 CDC、日本 MEXT、USDA FDC、香港 CFS）。

- 解析：CSV「食物成分表标准版（第 6 版）」汇总；Tr 记 0、— 记空、带 * 脚注的数值去星号解析、un 记空。
- 落库：按 food_code 幂等 upsert 系统食物（owner_user_id IS NULL），并重建英文名/全拼/首字母/俗称别名
  （食物名方括号内为俗称，如「番茄［西红柿］」「马铃薯［土豆、洋芋］」）。
- GI：按食物名精确匹配或主名称（去掉括号说明）匹配，匹配不到留空。
- 常用份量：按食物名精确匹配写入 diet_food_portions（幂等）。
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Iterable

from sqlalchemy.orm import Session

from app.modules.diet.constants import DEDUPE_BY_NAME_SOURCES, SOURCE_SYSTEM
from app.modules.diet.models import (
    DietFoodAlias,
    DietFoodPortion,
    DietFoodsLibrary,
)
from app.modules.diet.pinyin_utils import build_pinyin_aliases, normalize_text
from app.modules.diet.taxonomy import category_codes, classify_category

CSV_URL = (
    "https://raw.githubusercontent.com/Sanotsu/china-food-composition-data/main/"
    "json_data_v3_20260825_qwen38max_kimi_k3_fixed_en/food_composition_full.csv"
)
GI_URL = (
    "https://raw.githubusercontent.com/Sanotsu/china-food-composition-data/main/"
    "json_gi_of_foods/glycemic_index_of_foods.json"
)

# CSV 列 -> 食物库核心字段（数值列）
_CORE_NUMERIC: dict[str, str] = {
    "edible": "edible_pct",
    "energyKCal": "energy_kcal",
    "energyKJ": "energy_kj",
    "protein": "protein_g",
    "fat": "fat_g",
    "CHO": "carb_g",
    "dietaryFiber": "fiber_g",
    "Na": "sodium_mg",
}
# CSV 列 -> extra_nutrients 键（按源字段名保存）
_EXTRA_NUMERIC: tuple[str, ...] = (
    "water",
    "cholesterol",
    "ash",
    "vitaminA",
    "carotene",
    "retinol",
    "thiamin",
    "riboflavin",
    "niacin",
    "vitaminC",
    "vitaminETotal",
    "vitaminE1",
    "vitaminE2",
    "vitaminE3",
    "Ca",
    "P",
    "K",
    "Mg",
    "Fe",
    "Zn",
    "Se",
    "Cu",
    "Mn",
    "iodine",
)
_RAW_COLUMNS: tuple[str, ...] = (
    "category",
    "foodCode",
    "foodName",
    "englishName",
    "edible",
    "energyKCal",
    "energyKJ",
    "protein",
    "fat",
    "CHO",
    "dietaryFiber",
    "Na",
)

# (食物名, 份量名称, 克数, 排序)；仅当系统中存在该食物名时写入
PORTION_SEEDS: tuple[tuple[str, str, float, int], ...] = (
    ("米饭（蒸，代表值）", "1 碗", 150.0, 1),
    ("馒头（代表值）", "1 个", 100.0, 1),
    ("面条（生，代表值）", "1 碗（生）", 100.0, 1),
    ("面条（富强粉，煮）", "1 碗（熟）", 200.0, 1),
    ("鸡蛋（代表值）", "1 个", 50.0, 1),
    ("纯牛奶（代表值，全脂）", "1 盒", 250.0, 1),
    ("苹果（代表值）", "1 个", 200.0, 1),
    ("梨（代表值）", "1 个", 180.0, 1),
    ("香蕉［甘蕉］", "1 根", 120.0, 1),
    ("橙", "1 个", 150.0, 1),
    ("鸡胸脯肉", "1 块", 150.0, 1),
    ("豆腐（代表值）", "1 块", 100.0, 1),
    ("豆浆", "1 杯", 250.0, 1),
    ("番茄［西红柿］", "1 个", 150.0, 1),
    ("黄瓜（鲜）［胡瓜］", "1 根", 200.0, 1),
    ("马铃薯［土豆、洋芋］", "1 个", 150.0, 1),
    ("大白菜（代表值）", "1 份", 100.0, 1),
    ("猪肉（瘦）", "1 份", 100.0, 1),
    ("牛肉（代表值，瘦，fat3g）", "1 份", 100.0, 1),
    ("燕麦", "1 份", 40.0, 1),
    # 官方参考食物（意面 / 拉面 / 奶茶等）
    ("意大利面（干制）［意面、通心粉］", "1 份", 100.0, 1),
    ("意大利面（水煮）［意面、通心粉］", "1 碗", 200.0, 1),
    ("意大利面（炒制）［意面、通心粉］", "1 份", 250.0, 1),
    ("新鲜意面（生）［意面］", "1 份", 100.0, 1),
    ("拉面（中华面，水煮）［拉面、中华面］", "1 碗", 200.0, 1),
    ("方便面（油炸，含调料，煮后）［方便面、泡面］", "1 碗", 350.0, 1),
    ("乌冬面（水煮）［乌冬、乌龙面］", "1 碗", 250.0, 1),
    ("拉面（牛肉汤面）［拉面、牛肉拉面］", "1 碗", 500.0, 1),
    ("拉面（鸡肉汤面）［拉面、鸡肉拉面］", "1 碗", 500.0, 1),
    ("港式奶茶［奶茶］", "1 杯", 300.0, 1),
    ("珍珠奶茶［波霸奶茶］", "1 杯", 500.0, 1),
    ("焗肉酱意粉［肉酱意面、意式肉酱面］", "1 份", 300.0, 1),
)

_MISSING_MARKS = {"", "—", "–", "-", "--", "/", "…", "...", "un", "UN"}
_TRACE_MARKS = {"tr", "trace", "微量"}
_BRACKET_SPLIT_RE = re.compile(r"[（［(\[]")
_ALIAS_BRACKET_RE = re.compile(r"［([^］]+)］|\[([^\]]+)\]")
_ALIAS_SEP_RE = re.compile(r"[，、,;；]")


def extract_common_aliases(name: str) -> list[str]:
    """从食物名的方括号中拆出俗称别名（如「番茄［西红柿］」→ ['西红柿']）。"""
    base_norm = normalize_text(_ALIAS_BRACKET_RE.sub("", name or ""))
    full_norm = normalize_text(name or "")
    seen: set[str] = {base_norm, full_norm}
    aliases: list[str] = []
    for match in _ALIAS_BRACKET_RE.finditer(name or ""):
        inside = (match.group(1) or match.group(2) or "").strip()
        for part in _ALIAS_SEP_RE.split(inside):
            alias = part.strip()[:160]
            norm = normalize_text(alias)
            if not norm or norm in seen:
                continue
            seen.add(norm)
            aliases.append(alias)
    return aliases


def parse_number(raw: Any) -> float | None:
    """解析成分表文本：Tr/微量→0，—/空/un→None，去脚注星号后转 float。"""
    text = str(raw if raw is not None else "").strip()
    if not text:
        return None
    if text.lower() in _TRACE_MARKS:
        return 0.0
    if text in _MISSING_MARKS or text.lower() in _MISSING_MARKS:
        return None
    cleaned = text.rstrip("*").strip().replace(",", "")
    try:
        return float(cleaned)
    except ValueError:
        return None


def _to_decimal(value: float | None, ndigits: int = 2) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(round(float(value), ndigits)))


def row_to_food_fields(row: dict[str, Any]) -> dict[str, Any]:
    """把一行来源数据转成食物库字段（不含 id / 时间戳）。"""
    category = (row.get("category") or "").strip()
    if "-" in category:
        source_l1, source_l2 = category.split("-", 1)
    else:
        source_l1, source_l2 = category, ""
    name = (row.get("foodName") or "").strip()
    category_l1_label, category_l2_label = classify_category(source_l1, source_l2, name)
    category_l1, category_l2 = category_codes(category_l1_label, category_l2_label)
    fields: dict[str, Any] = {
        "food_code": (row.get("foodCode") or "").strip() or None,
        "name": name,
        "name_norm": normalize_text(name),
        "english_name": (row.get("englishName") or "").strip()[:255],
        "category_l1": category_l1[:64],
        "category_l2": category_l2[:64],
        "extra_nutrients": {},
        "raw_values": {},
        "source": (row.get("source") or SOURCE_SYSTEM).strip(),
    }
    for csv_col, field in _CORE_NUMERIC.items():
        fields[field] = _to_decimal(parse_number(row.get(csv_col)))
    for col in _EXTRA_NUMERIC:
        value = parse_number(row.get(col))
        if value is not None:
            fields["extra_nutrients"][col] = value
    for col in _RAW_COLUMNS:
        fields["raw_values"][col] = (row.get(col) or "").strip()
    if row.get("detailUrl"):
        fields["raw_values"]["detailUrl"] = str(row["detailUrl"])
    if row.get("note"):
        fields["raw_values"]["note"] = str(row["note"])
    return fields


def build_gi_lookup(gi_data: Iterable[dict[str, Any]] | None) -> dict[str, float]:
    """GI JSON 分组列表 → {食物名: GI}。"""
    lookup: dict[str, float] = {}
    for group in gi_data or []:
        for item in group.get("list") or []:
            name = str(item.get("foodName") or "").strip().lstrip("*").strip()
            gi = parse_number(item.get("GI"))
            if name and gi is not None and name not in lookup:
                lookup[name] = gi
    return lookup


def _base_name(name: str) -> str:
    return _BRACKET_SPLIT_RE.split(name, maxsplit=1)[0].strip()


def _match_gi(name: str, by_name: dict[str, list[DietFoodsLibrary]], by_base: dict[str, list[DietFoodsLibrary]], lookup: dict[str, float]) -> float | None:
    candidates = by_name.get(name)
    gi = lookup.get(name)
    if candidates and gi is not None:
        return gi
    base = _base_name(name)
    gi = lookup.get(base)
    if gi is not None:
        base_candidates = by_base.get(base) or []
        return gi if base_candidates else None
    return None


def _replace_system_aliases(db: Session, food: DietFoodsLibrary) -> None:
    db.query(DietFoodAlias).filter(DietFoodAlias.food_id == food.id).delete(synchronize_session=False)
    entries: list[tuple[str, str, str]] = []
    seen: set[str] = set()

    def add(raw: str, alias_type: str) -> None:
        norm = normalize_text(raw)
        if not norm or norm in seen:
            return
        seen.add(norm)
        entries.append((raw.strip()[:160], norm[:160], alias_type))

    if food.english_name:
        add(food.english_name, "english")
    full, initials = build_pinyin_aliases(food.name)
    add(full, "pinyin")
    add(initials, "initials")
    for common in extract_common_aliases(food.name):
        add(common, "common")
    for alias, alias_norm, alias_type in entries:
        db.add(DietFoodAlias(food_id=food.id, alias=alias, alias_norm=alias_norm, alias_type=alias_type))


def import_foods(db: Session, rows: Iterable[dict[str, Any]], gi_data: Iterable[dict[str, Any]] | None = None) -> dict[str, int]:
    """幂等导入系统食物、别名、GI 与常用份量，返回统计。"""
    gi_lookup = build_gi_lookup(gi_data)
    stats = {"total": 0, "inserted": 0, "updated": 0, "skipped": 0, "gi_matched": 0, "aliases": 0, "portions": 0}

    existing = {
        food.food_code: food
        for food in db.query(DietFoodsLibrary).filter(DietFoodsLibrary.owner_user_id.is_(None)).all()
        if food.food_code
    }
    system_names = {food.name_norm for food in existing.values()}
    imported: list[DietFoodsLibrary] = []
    for row in rows:
        fields = row_to_food_fields(row)
        if not fields["food_code"] or not fields["name"]:
            continue
        stats["total"] += 1
        food = existing.get(fields["food_code"])
        if food is None:
            # 补充类目/官方参考来源与既有食物同名时，只保留先导入的版本
            if fields["source"] in DEDUPE_BY_NAME_SOURCES and fields["name_norm"] in system_names:
                stats["skipped"] += 1
                continue
            food = DietFoodsLibrary(owner_user_id=None, **fields)
            db.add(food)
            existing[fields["food_code"]] = food
            system_names.add(fields["name_norm"])
            stats["inserted"] += 1
        else:
            for key, value in fields.items():
                setattr(food, key, value)
            stats["updated"] += 1
        imported.append(food)
    db.flush()

    by_name: dict[str, list[DietFoodsLibrary]] = {}
    by_base: dict[str, list[DietFoodsLibrary]] = {}
    for food in imported:
        by_name.setdefault(food.name, []).append(food)
        by_base.setdefault(_base_name(food.name), []).append(food)

    for food in imported:
        gi = _match_gi(food.name, by_name, by_base, gi_lookup)
        if gi is not None:
            food.gi = _to_decimal(gi)
            stats["gi_matched"] += 1
        _replace_system_aliases(db, food)
        stats["aliases"] += 1

    # 常用份量（按食物名精确匹配；同名的全部食物共用份量）
    for food_name, unit_name, grams, sort_order in PORTION_SEEDS:
        for food in by_name.get(food_name, []):
            portion = (
                db.query(DietFoodPortion)
                .filter(DietFoodPortion.food_id == food.id, DietFoodPortion.unit_name == unit_name)
                .first()
            )
            if portion is None:
                db.add(DietFoodPortion(food_id=food.id, unit_name=unit_name, grams=_to_decimal(grams, 1), sort_order=sort_order))
            else:
                portion.grams = _to_decimal(grams, 1)
                portion.sort_order = sort_order
            stats["portions"] += 1

    db.commit()
    return stats


def ensure_system_foods_exist(db: Session) -> bool:
    """判断系统食物库是否已有数据。"""
    return db.query(DietFoodsLibrary.id).filter(DietFoodsLibrary.owner_user_id.is_(None)).first() is not None


def ensure_source_foods_exist(db: Session, source: str) -> bool:
    """判断指定来源的系统食物是否已导入。"""
    return (
        db.query(DietFoodsLibrary.id)
        .filter(DietFoodsLibrary.owner_user_id.is_(None), DietFoodsLibrary.source == source)
        .first()
        is not None
    )


def ensure_sources_foods_exist(db: Session, sources: Iterable[str]) -> bool:
    """判断一组来源的系统食物是否都已导入。"""
    return all(ensure_source_foods_exist(db, source) for source in sources)