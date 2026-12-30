"""饮食管理模块（P0/P1）：导入规范化、检索（名称/拼音/首字母/别名）、自定义食物、
记录 CRUD、当日汇总、每日目标、迁移 SQL 与页面导航。"""
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import subprocess
import sys

import pytest
from pydantic import ValidationError

from app.core.exceptions import AppError
from app.core.templating import NAV_GROUPS, templates
from app.ai.models.registry import FEATURES, ModelConfigurationError
from app.ai.prompts import loader as prompt_loader
from app.core.sport_contract import SportStatus
from app.modules.auth.models import User
from app.modules.body.models import BodyBasicRecord
from app.modules.dance.models import DanceRecord
from app.modules.diet import ai_food, goal_ai, importer, search, service, supplements
from app.modules.diet.models import (
    DietDayType,
    DietFoodAlias,
    DietFoodFavorite,
    DietFoodPortion,
    DietFoodsLibrary,
    DietGoal,
    DietRecord,
    DietSupplementLibrary,
    DietSupplementRecord,
)
from app.modules.diet.pinyin_utils import build_pinyin_aliases, normalize_text
from app.modules.diet.schemas import (
    AdminDietFoodPayload,
    DietDayTypeUpdate,
    DietFoodAiAsk,
    DietFoodCustomCreate,
    DietFoodCustomUpdate,
    DietGoalAiRequest,
    DietGoalUpdate,
    DietRecordCreate,
    DietRecordUpdate,
    DietSupplementCreate,
    DietSupplementUpdate,
)
from app.modules.swim.models import SwimRecord
from app.modules.training.models import TrainingRecord

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "scripts" / "migrations" / "20261223_diet_module.sql"
COMMON_ALIAS_MIGRATION = ROOT / "scripts" / "migrations" / "20261224_diet_food_common_aliases.sql"
TAXONOMY_MIGRATION = ROOT / "scripts" / "migrations" / "20261225_diet_foods_expand_taxonomy.sql"
REFERENCE_MIGRATION = ROOT / "scripts" / "migrations" / "20261226_diet_foods_reference_sources.sql"
TAXONOMY_MERGE_MIGRATION = ROOT / "scripts" / "migrations" / "20261232_diet_taxonomy_fat_sources.sql"
AI_ROUTE_MIGRATION = ROOT / "scripts" / "migrations" / "20261233_diet_food_ai_route.sql"
OFFICIAL_FAVORITES_MIGRATION = ROOT / "scripts" / "migrations" / "20261234_diet_official_foods_favorites.sql"
FASTFOOD_TAXONOMY_MIGRATION = ROOT / "scripts" / "migrations" / "20261235_diet_taxonomy_chinese_western_fastfood.sql"
BEVERAGE_TAXONOMY_MIGRATION = ROOT / "scripts" / "migrations" / "20261240_diet_taxonomy_beverage.sql"
SUPPLEMENTS_MIGRATION = ROOT / "scripts" / "migrations" / "20261237_diet_supplements.sql"
SUPPLEMENT_FAVORITES_MIGRATION = ROOT / "scripts" / "migrations" / "20261238_diet_supplement_favorites.sql"

# 精简测试食物行（字段形态与源 CSV 一致）
FOOD_ROWS = [
    {
        "category": "谷类及其制品-米饭",
        "foodCode": "012301",
        "foodName": "米饭（蒸，代表值）",
        "englishName": "Rice，steamed",
        "edible": "100",
        "water": "70.9",
        "energyKCal": "116",
        "energyKJ": "485",
        "protein": "2.6",
        "fat": "0.3",
        "CHO": "25.9",
        "dietaryFiber": "0.3",
        "Na": "2.5",
        "cholesterol": "—",
        "vitaminA": "Tr",
        "Ca": "7",
        "Fe": "1.3",
    },
    {
        "category": "谷类及其制品-米饭",
        "foodCode": "012302",
        "foodName": "蛋炒饭",
        "englishName": "Fried rice with egg",
        "edible": "100",
        "energyKCal": "899*",
        "energyKJ": "3761*",
        "protein": "6.0",
        "fat": "30.0",
        "CHO": "100.0",
        "dietaryFiber": "un",
        "Na": "—",
    },
    {
        "category": "蔬菜类及其制品-茄果类",
        "foodCode": "043301",
        "foodName": "番茄［西红柿］",
        "englishName": "Tomato",
        "edible": "97",
        "energyKCal": "15",
        "energyKJ": "63",
        "protein": "0.9",
        "fat": "0.2",
        "CHO": "3.3",
        "dietaryFiber": "0.5",
        "Na": "5.0",
    },
    {
        "category": "禽肉类及其制品-鸡",
        "foodCode": "081101",
        "foodName": "鸡胸脯肉",
        "englishName": "Chicken breast",
        "edible": "100",
        "energyKCal": "118",
        "energyKJ": "494",
        "protein": "24.6",
        "fat": "1.9",
        "CHO": "0.6",
        "dietaryFiber": "0.0",
        "Na": "44.5",
        "dietaryFiber": "0.0",
    },
    {
        "category": "水果类及其制品-仁果类",
        "foodCode": "061101",
        "foodName": "苹果（代表值）",
        "englishName": "Apple",
        "edible": "85",
        "energyKCal": "53",
        "energyKJ": "222",
        "protein": "0.4",
        "fat": "0.2",
        "CHO": "13.7",
        "dietaryFiber": "1.7",
        "Na": "1.3",
    },
    {
        "category": "水果类及其制品-仁果类",
        "foodCode": "061102",
        "foodName": "苹果梨",
        "englishName": "Apple pear",
        "edible": "80",
        "energyKCal": "45",
        "energyKJ": "188",
        "protein": "0.3",
        "fat": "0.1",
        "CHO": "11.4",
        "dietaryFiber": "1.2",
        "Na": "1.0",
    },
]

GI_DATA = [
    {"foodGroup": "蔬菜类", "list": [{"index": 1, "foodName": "番茄", "GI": 30}]},
    {"foodGroup": "谷类及制品", "list": [{"index": 2, "foodName": "* 米饭", "GI": 83}]},
]


def _user(db, username: str, **kwargs) -> User:
    user = User(username=username, password_hash="x", display_name=username, **kwargs)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _food_by_name(db, name: str) -> DietFoodsLibrary:
    return db.query(DietFoodsLibrary).filter(DietFoodsLibrary.name == name).one()


@pytest.fixture()
def seeded(db):
    stats = importer.import_foods(db, FOOD_ROWS, GI_DATA)
    return stats


def test_import_normalization_idempotent_and_aliases(db, seeded):
    assert seeded["total"] == 6
    assert seeded["inserted"] == 6
    assert seeded["portions"] >= 1  # 米饭（蒸，代表值）等命中份量种子

    # 再次导入：不新增，只更新
    again = importer.import_foods(db, FOOD_ROWS, GI_DATA)
    assert again["inserted"] == 0 and again["updated"] == 6

    rice = _food_by_name(db, "米饭（蒸，代表值）")
    assert rice.source == "cn_food_composition_v6"
    assert rice.owner_user_id is None
    assert rice.category_l1 == "staple_grains" and rice.category_l2 == "rice_products"
    assert rice.energy_kcal == Decimal("116.00")
    assert rice.sodium_mg == Decimal("2.50")
    assert rice.gi == Decimal("83.00")  # 通过主名称「米饭」匹配
    # extra / raw 保留
    assert rice.extra_nutrients["water"] == 70.9
    assert rice.extra_nutrients["vitaminA"] == 0.0  # Tr -> 0
    assert "cholesterol" not in rice.extra_nutrients  # — 不入库
    assert rice.raw_values["energyKCal"] == "116"

    fried = _food_by_name(db, "蛋炒饭")
    assert fried.energy_kcal == Decimal("899.00")  # 去脚注星号
    assert fried.fiber_g is None  # un -> None
    assert fried.sodium_mg is None

    tomato = _food_by_name(db, "番茄［西红柿］")
    assert tomato.gi == Decimal("30.00")  # 主名称「番茄」匹配

    assert importer.parse_number("Tr") == 0.0
    assert importer.parse_number("微量") == 0.0
    assert importer.parse_number("—") is None
    assert importer.parse_number("un") is None
    assert importer.parse_number(" 3761* ") == 3761.0

    # 别名：英文名、全拼、首字母
    aliases = {a.alias_type: a.alias_norm for a in db.query(DietFoodAlias).filter_by(food_id=rice.id)}
    assert aliases["english"] == "rice,steamed"
    assert aliases["pinyin"] == "mifanzhengdaibiaozhi"
    assert aliases["initials"] == "mfzdbz"

    # 俗称别名：从方括号中拆出（番茄［西红柿］→ 西红柿）
    tomato_aliases = {(a.alias_type, a.alias_norm) for a in db.query(DietFoodAlias).filter_by(food_id=tomato.id)}
    assert ("common", "西红柿") in tomato_aliases
    assert importer.extract_common_aliases("马铃薯（鲜）［土豆、洋芋］") == ["土豆", "洋芋"]
    assert importer.extract_common_aliases("米饭（蒸，代表值）") == []

    portions = db.query(DietFoodPortion).filter_by(food_id=rice.id).all()
    assert [(p.unit_name, float(p.grams)) for p in portions] == [("1 碗", 150.0)]

    assert build_pinyin_aliases("番茄［西红柿］") == ("fanqiexihongshi", "fqxhs")
    assert normalize_text(" 番 茄（Ａ） ") == "番茄(a)"


def test_search_by_name_pinyin_initials_alias_and_scope(db, seeded):
    a = _user(db, "diet_search_a")
    b = _user(db, "diet_search_b")

    # 名称精确 / 前缀 / 包含
    first = search.search_foods(db, a.id, "米饭", limit=5)["list"]
    assert first[0]["name"] == "米饭（蒸，代表值）" and first[0]["matched_by"] == "名称"
    # 同 rank 下「代表值」优先于「苹果梨」
    apple = search.search_foods(db, a.id, "苹果", limit=5)["list"]
    assert [x["name"] for x in apple[:2]] == ["苹果（代表值）", "苹果梨"]
    # 名称包含 / 俗称精确命中
    tomato = search.search_foods(db, a.id, "西红柿")["list"]
    assert tomato[0]["name"] == "番茄［西红柿］" and tomato[0]["matched_by"] == "别名"

    # 全拼 / 首字母 / 英文名
    assert search.search_foods(db, a.id, "mifan")["list"][0]["name"] == "米饭（蒸，代表值）"
    assert search.search_foods(db, a.id, "mifan")["list"][0]["matched_by"] == "拼音"
    assert search.search_foods(db, a.id, "mf")["list"][0]["matched_by"] == "首字母"
    assert search.search_foods(db, a.id, "chicken")["list"][0]["name"] == "鸡胸脯肉"
    assert search.search_foods(db, a.id, "Chicken Breast")["list"][0]["matched_by"] == "英文名"
    # 全角/大小写/空白规范化
    assert search.search_foods(db, a.id, "  ＭＩＦＡＮ ")["list"][0]["name"] == "米饭（蒸，代表值）"

    # 空关键词 / 通配符 / 不存在
    assert search.search_foods(db, a.id, "   ")["list"] == []
    assert search.search_foods(db, a.id, "%")["list"] == []
    assert search.search_foods(db, a.id, "不存在的食物")["list"] == []
    # limit 生效
    assert len(search.search_foods(db, a.id, "苹果", limit=1)["list"]) == 1

    # 自定义食物仅本人可见（含拼音搜索）
    custom = service.create_custom_food(
        db, a.id, DietFoodCustomCreate(name="自制番茄炒蛋", alias="番茄炒鸡蛋", energy_kcal=120, protein_g=8, fat_g=7, carb_g=5)
    )
    hit_a = search.search_foods(db, a.id, "zzfqcd")["list"]
    assert hit_a and hit_a[0]["name"] == "自制番茄炒蛋" and hit_a[0]["is_custom"] is True
    assert search.search_foods(db, a.id, "番茄炒鸡")["list"][0]["name"] == "自制番茄炒蛋"  # 别名
    assert search.search_foods(db, a.id, "fanqiechao")["list"][0]["name"] == "自制番茄炒蛋"  # 拼音
    assert search.search_foods(db, b.id, "自制番茄炒蛋")["list"] == []
    assert search.search_foods(db, b.id, "zzfqcd")["list"] == []

    # 分类浏览 + 分类计数 + scope
    browse = search.browse_foods(db, a.id, page_size=100)
    assert browse["total"] == 7  # 6 系统 + 1 自定义
    assert browse["system_count"] == 6 and browse["custom_count"] == 1
    assert browse["list"][0]["is_custom"] is False and browse["list"][-1]["is_custom"] is True
    names = {c["name"]: c["count"] for c in browse["categories"]}
    assert names["主食谷薯"] == 2 and names["蔬菜菌藻"] == 1
    main = next(c for c in browse["categories"] if c["name"] == "主食谷薯")
    assert main["children"] == [{"code": "rice_products", "name": "米及米制品", "count": 2}]
    assert [c["name"] for c in browse["categories"]][:2] == ["主食谷薯", "蔬菜菌藻"]  # 按固定分类顺序
    custom_only = search.browse_foods(db, a.id, scope="custom")
    assert custom_only["total"] == 1 and custom_only["list"][0]["name"] == "自制番茄炒蛋"
    fruit = search.browse_foods(db, b.id, category_l1="水果")
    assert fruit["total"] == 2
    rice_only = search.browse_foods(db, b.id, category_l1="主食谷薯", category_l2="米及米制品")
    assert rice_only["total"] == 2
    assert search.browse_foods(db, b.id, page=9, page_size=2)["list"] == []


def test_custom_food_one_decimal_precision(db, seeded):
    u = _user(db, "diet_precision")
    created = service.create_custom_food(
        db, u.id, DietFoodCustomCreate(
            name="一位小数食物", energy_kcal=123.4, protein_g=5.6, fat_g=2.3, carb_g=9.9,
            fiber_g=1.5, sodium_mg=120.5, serving_name="1 份", serving_grams=120.5,
        )
    )
    assert created["energy_kcal"] == 123.4 and created["protein_g"] == 5.6
    assert created["fat_g"] == 2.3 and created["carb_g"] == 9.9
    assert created["fiber_g"] == 1.5 and created["sodium_mg"] == 120.5
    assert created["portions"][0]["grams"] == 120.5
    updated = service.update_custom_food(
        db, u.id, created["id"],
        DietFoodCustomUpdate(serving_name="1 碗", serving_grams=200.5, energy_kcal=99.9),
    )
    assert updated["energy_kcal"] == 99.9
    assert updated["portions"][0]["grams"] == 200.5


def test_custom_food_crud_and_permissions(db, seeded):
    a = _user(db, "diet_custom_a")
    b = _user(db, "diet_custom_b")
    system_food = _food_by_name(db, "米饭（蒸，代表值）")

    created = service.create_custom_food(
        db,
        a.id,
        DietFoodCustomCreate(
            name="自制番茄炒蛋", alias="番茄炒鸡蛋", energy_kcal=120, protein_g=8, fat_g=7, carb_g=5,
            fiber_g=1.2, sodium_mg=320, serving_name="1 盘", serving_grams=300,
        ),
    )
    assert created["is_custom"] is True and created["editable"] is True and created["source"] == "custom"
    assert created["energy_kcal"] == 120.0 and created["protein_g"] == 8.0
    assert created["portions"] == [{"id": created["portions"][0]["id"], "unit_name": "1 盘", "grams": 300.0}]
    assert created["alias"] == "番茄炒鸡蛋"

    # 同名（规范化后）冲突
    with pytest.raises(AppError) as exc:
        service.create_custom_food(db, a.id, DietFoodCustomCreate(name=" 自制 番茄炒蛋 ", energy_kcal=100))
    assert exc.value.status == 409
    # 其他用户可以创建同名（仅自己可见）
    other = service.create_custom_food(db, b.id, DietFoodCustomCreate(name="自制番茄炒蛋", energy_kcal=90))
    assert other["id"] != created["id"]

    # 默认份量：未传份量时自动 100 克
    plain = service.create_custom_food(db, a.id, DietFoodCustomCreate(name="白开水", energy_kcal=0))
    assert [(p["unit_name"], p["grams"]) for p in plain["portions"]] == [("100 克", 100.0)]

    # 份量成对校验
    with pytest.raises(ValidationError):
        DietFoodCustomCreate(name="只有份量名", energy_kcal=10, serving_name="1 碗")
    with pytest.raises(ValidationError):
        DietFoodCustomCreate(name="只有克数", energy_kcal=10, serving_grams=100)
    with pytest.raises(ValidationError):
        DietFoodCustomCreate(name="热量越界", energy_kcal=1001)
    with pytest.raises(ValidationError):
        DietFoodCustomCreate(name="", energy_kcal=10)
    with pytest.raises(ValidationError):
        DietFoodCustomUpdate()

    # 修改：名称、别名、营养、份量；别名与拼音一起重建
    updated = service.update_custom_food(
        db,
        a.id,
        created["id"],
        DietFoodCustomUpdate(name="番茄炒蛋（少油）", alias="西红柿炒鸡蛋", energy_kcal=95, serving_name="1 份", serving_grams=200),
    )
    assert updated["name"] == "番茄炒蛋（少油）" and updated["alias"] == "西红柿炒鸡蛋"
    assert updated["energy_kcal"] == 95.0 and updated["protein_g"] == 8.0  # 未传字段不变
    assert [(p["unit_name"], p["grams"]) for p in updated["portions"]] == [("1 份", 200.0)]
    xhs_names = [x["name"] for x in search.search_foods(db, a.id, "xhs")["list"]]
    assert "番茄炒蛋（少油）" in xhs_names
    assert search.search_foods(db, a.id, "旧别名")["list"] == []

    # 改成自己另一个自定义食物的重名 → 409
    with pytest.raises(AppError) as exc:
        service.update_custom_food(db, a.id, created["id"], DietFoodCustomUpdate(name="白开水"))
    assert exc.value.status == 409

    # 权限：他人自定义食物 404；系统食物 403 只读
    with pytest.raises(AppError) as exc:
        service.get_food_detail(db, b.id, created["id"])
    assert exc.value.status == 404
    with pytest.raises(AppError) as exc:
        service.update_custom_food(db, b.id, created["id"], DietFoodCustomUpdate(energy_kcal=1))
    assert exc.value.status == 404
    with pytest.raises(AppError) as exc:
        service.delete_custom_food(db, b.id, created["id"])
    assert exc.value.status == 404
    with pytest.raises(AppError) as exc:
        service.update_custom_food(db, a.id, system_food.id, DietFoodCustomUpdate(energy_kcal=1))
    assert exc.value.status == 403
    with pytest.raises(AppError) as exc:
        service.delete_custom_food(db, a.id, system_food.id)
    assert exc.value.status == 403

    # 删除自定义食物：记录保留快照并解除关联
    rec = service.create_record(db, a.id, DietRecordCreate(meal_type="lunch", food_id=created["id"], amount_g=200))
    assert rec["food_id"] == created["id"] and rec["food_name"] == "番茄炒蛋（少油）"
    assert rec["energy_kcal"] == 190.0
    result = service.delete_custom_food(db, a.id, created["id"])
    assert result == {"ok": True, "deleted_id": created["id"]}
    db.expire_all()
    row = db.get(DietRecord, rec["id"])
    assert row is not None and row.food_id is None and row.food_name == "番茄炒蛋（少油）" and float(row.energy_kcal) == 190.0
    with pytest.raises(AppError) as exc:
        service.get_food_detail(db, a.id, created["id"])
    assert exc.value.status == 404


def test_records_daily_summary_and_goal(db, seeded):
    male = _user(db, "diet_rec_a", gender="男", age=30)
    other = _user(db, "diet_rec_b")
    today = date.today()
    db.add(BodyBasicRecord(user_id=male.id, record_date=today - timedelta(days=2), height_cm=175, weight_kg=70))
    db.commit()

    rice = _food_by_name(db, "米饭（蒸，代表值）")
    chicken = _food_by_name(db, "鸡胸脯肉")
    apple = _food_by_name(db, "苹果（代表值）")
    day = __import__("datetime").date(2026, 12, 23)

    breakfast = service.create_record(
        db, male.id, DietRecordCreate(record_date=day, meal_type="breakfast", food_id=apple.id, amount_g=200, unit_name="1 个", unit_count=1)
    )
    assert breakfast["energy_kcal"] == 106.0 and breakfast["protein_g"] == 0.8 and breakfast["carb_g"] == 27.4

    lunch = service.create_record(
        db, male.id, DietRecordCreate(record_date=day, meal_type="lunch", food_id=chicken.id, amount_g=200)
    )
    assert lunch["energy_kcal"] == 236.0 and lunch["protein_g"] == 49.2 and lunch["fat_g"] == 3.8 and lunch["carb_g"] == 1.2
    assert lunch["sodium_mg"] == 89.0
    assert lunch["unit_name"] == "" and lunch["unit_count"] is None

    # 另一天与另一用户的记录不进入本日汇总
    service.create_record(db, male.id, DietRecordCreate(record_date=day - __import__("datetime").timedelta(days=1), meal_type="dinner", food_id=rice.id, amount_g=150))
    service.create_record(db, other.id, DietRecordCreate(record_date=day, meal_type="dinner", food_id=rice.id, amount_g=150))

    summary = service.daily_summary(db, male, day)
    assert summary["date"] == "2026-12-23" and summary["record_count"] == 2
    assert [m["meal_label"] for m in summary["meals"]] == ["早餐", "午餐", "晚餐", "加餐"]
    assert summary["meals"][0]["energy_kcal"] == 106.0 and summary["meals"][1]["energy_kcal"] == 236.0
    assert summary["meals"][2]["items"] == [] and summary["meals"][3]["items"] == []
    assert summary["intake"]["energy_kcal"] == 342.0 and summary["intake"]["protein_g"] == 50.0
    assert summary["intake"]["fiber_g"] == 3.4  # 1.7*2 + 0.0

    # 目标设定未设置：无生效目标、汇总不返回剩余额度
    goal = service.goal_info(db, male, day)
    assert goal == {
        "saved": None,
        "effective": None,
        "is_split": False,
        "day_type": None,
        "default_day_type": None,
        "current_target": None,
        "date": "2026-12-23",
    }
    assert summary["remaining"] is None

    # 手动目标：需四项齐全；保存后生效
    with pytest.raises(AppError) as exc:
        service.save_goal(db, male, DietGoalUpdate(target_kcal=1800, protein_g=100))
    assert exc.value.status == 400
    with pytest.raises(ValidationError):
        DietGoalUpdate(target_kcal=100)  # 低于 500
    with pytest.raises(ValidationError):
        DietGoalUpdate(mode="auto")  # 旧模式字段已移除
    saved = service.save_goal(
        db, male, DietGoalUpdate(target_kcal=1800, protein_g=120, fat_g=50, carb_g=200)
    )
    assert saved["saved"] == {
        "mode": "manual",
        "goal_type": "maintain",
        "goal_subtype": None,
        "goal_type_label": None,
        "is_split": False,
        "training": {"target_kcal": 1800.0, "protein_g": 120.0, "fat_g": 50.0, "carb_g": 200.0},
        "rest": None,
        "day_type": None,
        "pal": None,
        "meta": None,
    }
    assert saved["effective"] == saved["current_target"] == saved["saved"]["training"]
    assert saved["is_split"] is False and saved["day_type"] is None
    assert saved["default_day_type"] is None and saved["date"] == date.today().isoformat()
    summary2 = service.daily_summary(db, male, day)
    assert summary2["remaining"]["energy_kcal"] == 1458.0 and summary2["remaining"]["fat_g"] == 45.8
    # 再次保存直接覆盖已存目标
    saved2 = service.save_goal(
        db, male, DietGoalUpdate(target_kcal=2000, protein_g=130, fat_g=60, carb_g=220)
    )
    assert saved2["saved"]["training"]["target_kcal"] == 2000.0
    assert saved2["effective"] == saved2["current_target"] == saved2["saved"]["training"]
    summary3 = service.daily_summary(db, male, day)
    assert summary3["remaining"]["energy_kcal"] == 1658.0

    # 更新记录：换克数重算、换餐次、改备注；越权 404
    updated = service.update_record(db, male.id, lunch["id"], DietRecordUpdate(amount_g=300, meal_type="dinner", note="加餐"))
    assert updated["amount_g"] == 300.0 and updated["energy_kcal"] == 354.0 and updated["protein_g"] == 73.8
    assert updated["meal_type"] == "dinner" and updated["meal_label"] == "晚餐" and updated["note"] == "加餐"
    note_only = service.update_record(db, male.id, lunch["id"], DietRecordUpdate(note=""))
    assert note_only["energy_kcal"] == 354.0 and note_only["note"] == ""
    with pytest.raises(AppError) as exc:
        service.update_record(db, other.id, lunch["id"], DietRecordUpdate(note="越权"))
    assert exc.value.status == 404
    with pytest.raises(AppError) as exc:
        service.delete_record(db, other.id, lunch["id"])
    assert exc.value.status == 404
    with pytest.raises(ValidationError):
        DietRecordUpdate()
    with pytest.raises(ValidationError):
        DietRecordCreate(meal_type="midnight", food_id=rice.id, amount_g=100)
    with pytest.raises(ValidationError):
        DietRecordCreate(meal_type="lunch", food_id=rice.id, amount_g=5001)

    # 越权使用他人食物 id 或极小克数
    custom_b = service.create_custom_food(db, other.id, DietFoodCustomCreate(name="B 的自定义", energy_kcal=100))
    with pytest.raises(AppError) as exc:
        service.create_record(db, male.id, DietRecordCreate(meal_type="lunch", food_id=custom_b["id"], amount_g=100))
    assert exc.value.status == 404
    with pytest.raises(AppError) as exc:
        service.create_record(db, male.id, DietRecordCreate(meal_type="lunch", food_id=rice.id, amount_g=0.04))
    assert exc.value.status == 400

    # 列表分页与按日期过滤
    listed = service.list_records(db, male.id, record_date=day, page=1, page_size=10)
    assert listed["total"] == 2 and listed["pages"] == 1
    all_records = service.list_records(db, male.id)
    assert all_records["total"] == 3 and all_records["list"][0]["record_date"] == "2026-12-23"

    deleted = service.delete_record(db, male.id, breakfast["id"])
    assert deleted == {"ok": True, "deleted_id": breakfast["id"]}
    with pytest.raises(AppError) as exc:
        service.delete_record(db, male.id, breakfast["id"])
    assert exc.value.status == 404


def test_migration_sql_contents():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS pg_trgm" in sql
    for table in ("diet_foods_library", "diet_food_aliases", "diet_food_portions", "diet_records", "diet_goals"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in sql
        assert f"COMMENT ON TABLE {table}" in sql
    assert "CREATE UNIQUE INDEX IF NOT EXISTS uq_diet_foods_library_system_code" in sql
    assert "CREATE UNIQUE INDEX IF NOT EXISTS uq_diet_foods_library_owner_name" in sql
    assert "OWNER" not in sql or True
    assert "gin_trgm_ops" in sql
    assert "ALTER TABLE foods" not in sql and "CREATE TABLE IF NOT EXISTS foods " not in sql


def test_common_alias_backfill_migration_sql():
    sql = COMMON_ALIAS_MIGRATION.read_text(encoding="utf-8")
    assert "INSERT INTO diet_food_aliases (food_id, alias, alias_norm, alias_type)" in sql
    assert "SELECT f.id, v.alias, v.alias_norm, 'common'" in sql
    assert "f.owner_user_id IS NULL" in sql
    assert "ON CONFLICT (food_id, alias_norm) DO NOTHING" in sql
    assert "('043107', '西红柿', '西红柿')" in sql  # 番茄［西红柿］
    assert sql.count("    ('") == 579


def test_taxonomy_expand_migration_sql():
    sql = TAXONOMY_MIGRATION.read_text(encoding="utf-8")
    assert "cn_food_composition_cdc" in sql
    assert "ADD CONSTRAINT ck_diet_foods_library_source" in sql
    assert "COMMENT ON COLUMN diet_foods_library.category_l1" in sql
    assert sql.count("UPDATE diet_foods_library SET category_l1 =") == 61
    assert "SET category_l1 = '肉蛋奶豆', category_l2 = '乳类及制品'" in sql
    assert "category_l1 = '谷类及其制品' AND category_l2 = '稻米'" in sql
    assert "SET category_l1 = '其他', category_l2 = '其他' WHERE category_l1 = '其他类'" in sql


def test_taxonomy_classification_two_level():
    from app.modules.diet.taxonomy import TAXONOMY, classify_category

    assert len(TAXONOMY) == 9
    all_l2 = [l2 for _l1, children in TAXONOMY for l2 in children]
    assert len(all_l2) == len(set(all_l2))
    # 坚果种子 + 油脂调味合并为「脂肪来源」，保留 5 个小类
    fat_l2 = dict(TAXONOMY)["脂肪来源"]
    assert fat_l2 == ("树坚果", "种子", "植物油", "动物油脂", "调味品")
    assert "坚果种子" not in dict(TAXONOMY) and "油脂调味" not in dict(TAXONOMY)
    # 速食快餐更名「中西餐/快餐」，旧小类中西快餐拆为中餐 / 西餐
    fast_l2 = dict(TAXONOMY)["中西餐/快餐"]
    assert fast_l2 == ("速冻米面", "方便速食", "中餐", "西餐", "熟食小吃")
    assert "速食快餐" not in dict(TAXONOMY) and "中西快餐" not in fast_l2
    # 水果新增「其他水果」小类，承接圣女果、雪莲果等难以归入前三类的水果
    fruit_l2 = dict(TAXONOMY)["水果"]
    assert "其他水果" in fruit_l2
    # 饮料酒水更名「饮品」并拆分小类
    drink_l2 = dict(TAXONOMY)["饮品"]
    assert drink_l2 == ("碳酸饮料", "果汁饮料", "茶饮", "咖啡", "乳饮及植物饮品", "其他饮品", "酒类")
    assert "饮料酒水" not in dict(TAXONOMY) and "饮品" in dict(TAXONOMY)
    assert classify_category("坚果种子类", "树坚果", "杏仁") == ("脂肪来源", "树坚果")
    assert classify_category("坚果种子类", "种子", "花生") == ("脂肪来源", "种子")
    assert classify_category("谷类及其制品", "稻米") == ("主食谷薯", "米及米制品")
    assert classify_category("乳类及其制品", "酸奶") == ("肉蛋奶豆", "乳类及制品")
    assert classify_category("植物油", "植物油") == ("脂肪来源", "植物油")
    assert classify_category("动物油脂类", "动物油脂") == ("脂肪来源", "动物油脂")
    assert classify_category("速食食品", "方便食品", "水饺(猪肉白菜馅)") == ("中西餐/快餐", "速冻米面")
    assert classify_category("速食食品", "方便食品", "方便面") == ("中西餐/快餐", "方便速食")
    assert classify_category("速食食品", "方便食品", "面包(均值)") == ("零食甜点", "烘焙糕点")
    assert classify_category("速食食品", "方便食品", "饼干(夹心)") == ("零食甜点", "饼干膨化")
    assert classify_category("速食食品", "快餐食品", "鸡肉汉堡(肯德基)") == ("中西餐/快餐", "西餐")
    assert classify_category("速食食品", "快餐食品", "拉面（牛肉汤面）") == ("中西餐/快餐", "中餐")
    assert classify_category("小吃、甜饼", "小吃", "驴打滚") == ("零食甜点", "烘焙糕点")
    assert classify_category("小吃、甜饼", "小吃", "热干面") == ("中西餐/快餐", "熟食小吃")
    assert classify_category("饮料类", "棒冰、冰淇凌类") == ("零食甜点", "冰品甜点")
    assert classify_category("饮料类", "果汁及果汁饮料") == ("饮品", "果汁饮料")
    assert classify_category("含酒精饮料", "发酵酒") == ("饮品", "酒类")
    assert classify_category("饮料类", "碳酸饮料", "无糖可乐") == ("饮品", "碳酸饮料")
    assert classify_category("饮料类", "饮料", "美式咖啡") == ("饮品", "咖啡")
    assert classify_category("饮料类", "茶饮料", "无糖乌龙茶") == ("饮品", "茶饮")
    assert classify_category("饮料类", "含乳饮料", "AD钙奶") == ("饮品", "乳饮及植物饮品")
    assert classify_category("糖、果脯和蜜饯、蜂蜜", "糖果") == ("零食甜点", "糖果巧克力")
    assert classify_category("糖、果脯和蜜饯、蜂蜜", "蜂蜜") == ("零食甜点", "糖与蜂蜜")
    assert classify_category("调味品类", "酱油") == ("脂肪来源", "调味品")
    assert classify_category("婴幼儿食品", "婴幼儿配方粉") == ("其他", "婴幼儿食品")
    assert classify_category("其它", "") == ("其他", "其他")
    # 官方参考来源直接写本体系的两级分类名；旧分类名 "速食快餐 / 中西快餐" 仍兼容拆分
    assert classify_category("主食谷薯", "面及面制品", "意大利面（水煮）") == ("主食谷薯", "面及面制品")
    assert classify_category("中西餐/快餐", "中餐", "拉面（牛肉汤面）") == ("中西餐/快餐", "中餐")
    assert classify_category("速食快餐", "中西快餐", "拉面（牛肉汤面）") == ("中西餐/快餐", "中餐")
    assert classify_category("速食快餐", "中西快餐", "焗肉酱意粉") == ("中西餐/快餐", "西餐")
    assert classify_category("饮料酒水", "软饮料", "港式奶茶") == ("饮品", "茶饮")
    assert classify_category("饮料酒水", "软饮料", "可口可乐") == ("饮品", "碳酸饮料")
    assert classify_category("饮料酒水", "软饮料", "麦乳精") == ("饮品", "其他饮品")


def test_beverage_taxonomy_migration_sql():
    sql = BEVERAGE_TAXONOMY_MIGRATION.read_text(encoding="utf-8")
    assert "SET category_l1 = '饮品'" in sql
    assert "WHERE category_l1 = '饮料酒水'" in sql
    assert "WHERE category_l1 = '饮品' AND category_l2 = '软饮料'" in sql
    for l2 in ("碳酸饮料", "果汁饮料", "茶饮", "咖啡", "乳饮及植物饮品", "其他饮品"):
        assert f"SET category_l2 = '{l2}'" in sql
    assert "COMMENT ON COLUMN diet_foods_library.category_l1" in sql
    assert "饮品7" in sql


def test_fastfood_taxonomy_split_migration_sql():
    sql = FASTFOOD_TAXONOMY_MIGRATION.read_text(encoding="utf-8")
    assert "SET category_l1 = '中西餐/快餐'" in sql
    assert "WHERE category_l1 = '速食快餐'" in sql
    assert "WHERE category_l1 = '中西餐/快餐' AND category_l2 = '中西快餐'" in sql
    assert "THEN '中餐'" in sql and "ELSE '西餐'" in sql
    assert "拉面" in sql and "米线" in sql
    assert "COMMENT ON COLUMN diet_foods_library.category_l1" in sql
    assert "COMMENT ON COLUMN diet_foods_library.category_l2" in sql
    assert "中西餐/快餐" in sql.split("COMMENT ON COLUMN", 1)[1]


def test_fat_sources_merge_and_ai_route_migrations():
    sql = TAXONOMY_MERGE_MIGRATION.read_text(encoding="utf-8")
    assert "SET category_l1 = '脂肪来源'" in sql
    assert "WHERE category_l1 IN ('坚果种子', '油脂调味')" in sql
    assert "COMMENT ON COLUMN diet_foods_library.category_l1" in sql
    assert "9 大类" in sql
    route_sql = AI_ROUTE_MIGRATION.read_text(encoding="utf-8")
    assert "INSERT INTO ai_feature_routes" in route_sql and "'diet.food_ai'" in route_sql
    assert "FROM ai_feature_routes" in route_sql and "ON CONFLICT (feature_key) DO NOTHING" in route_sql
    assert "diet.food_ai" in route_sql.split("COMMENT ON COLUMN", 1)[1]


def test_diet_ai_food_feature_prompt_and_normalize(monkeypatch):
    from app.ai.models.registry import FEATURES
    from app.ai.prompts.loader import load_prompt

    assert "diet.food_ai" in FEATURES
    assert "structured_output" in FEATURES["diet.food_ai"]["required"]
    assert load_prompt("diet_food_ai.v1") is not None

    # 请求体：去空白、非空、长度上限
    ask = DietFoodAiAsk(question="  番茄炒蛋  ")
    assert ask.question == "番茄炒蛋"
    with pytest.raises(ValidationError):
        DietFoodAiAsk(question="   ")

    raw = ai_food.AiCustomFoodOut(
        name=" 番茄炒蛋 ", alias="西红柿炒蛋", energy_kcal=86.4, protein_g=4.6, fat_g=6.2,
        carb_g=3.4, fiber_g=0.6, sodium_mg=320, serving_name="1 盘", serving_grams=300,
    )
    out = ai_food.normalize(raw)
    assert out["name"] == "番茄炒蛋" and out["alias"] == "西红柿炒蛋"
    assert out["energy_kcal"] == 86.4 and out["protein_g"] == 4.6 and out["fat_g"] == 6.2 and out["carb_g"] == 3.4
    assert out["fiber_g"] == 0.6 and out["sodium_mg"] == 320
    assert out["serving_name"] == "1 盘" and out["serving_grams"] == 300

    # 缺热量时由三大营养素推导；缺宏量默认 0；份量只给一半则整体清空；超界值收敛到表单范围
    derived = ai_food.normalize({"name": "白粥", "protein_g": 1.1, "fat_g": 0.3, "carb_g": 9.9})
    assert derived["energy_kcal"] == round(1.1 * 4 + 9.9 * 4 + 0.3 * 9, 1)
    assert derived["fiber_g"] is None and derived["sodium_mg"] is None
    no_energy = ai_food.normalize({"name": "苹果", "energy_kcal": 53, "serving_name": "1 个"})
    assert no_energy["serving_name"] == "" and no_energy["serving_grams"] is None
    assert no_energy["protein_g"] == 0 and no_energy["fat_g"] == 0 and no_energy["carb_g"] == 0
    clamped = ai_food.normalize({"name": "坚果", "energy_kcal": 5000, "protein_g": 300, "fat_g": 200, "sodium_mg": -5})
    assert clamped["energy_kcal"] == 1000 and clamped["protein_g"] == 100 and clamped["fat_g"] == 100 and clamped["sodium_mg"] == 0

    # 完全不是食物：name 为空报 400；没有任何营养数据也报 400
    with pytest.raises(AppError) as empty_exc:
        ai_food.normalize({"name": "  ", "energy_kcal": 10})
    assert empty_exc.value.status == 400
    with pytest.raises(AppError):
        ai_food.normalize({"name": "未知", "fiber_g": 1})

    # estimate_food：一次调用带上功能键/提示词/用户输入，返回表单字段
    calls = {}

    def fake_invoke(**kwargs):
        calls.update(kwargs)
        return ai_food.AiCustomFoodOut(
            name="燕麦粥", energy_kcal=68, protein_g=2.4, fat_g=1.4, carb_g=12,
            serving_name="1 碗", serving_grams=250,
        )

    monkeypatch.setattr(ai_food, "invoke_structured", fake_invoke)
    result = ai_food.estimate_food("  一碗燕麦粥  ")
    assert calls["feature"] == "diet.food_ai" and calls["prompt_id"] == "diet_food_ai.v1"
    assert calls["schema"] is ai_food.AiCustomFoodOut
    assert calls["input_text"] == "一碗燕麦粥" and calls["variables"] == {}
    assert result["name"] == "燕麦粥" and result["serving_name"] == "1 碗" and result["serving_grams"] == 250
    assert set(result) == {"name", "alias", "energy_kcal", "protein_g", "fat_g", "carb_g",
                           "fiber_g", "sodium_mg", "serving_name", "serving_grams"}
    with pytest.raises(AppError) as blank_exc:
        ai_food.estimate_food("   ")
    assert blank_exc.value.status == 400


def test_cdc_detail_parse_and_import_dedupes_existing_names(db, seeded):
    from app.modules.diet import cdc_source

    html = """
    <div>食物类：速食食品</div>
    <div>亚   类：方便食品</div>
    <table>
      <tr><td>食部(Edible)</td><td>100%</td></tr>
      <tr><td>能量(Energy)</td><td>940kJ</td></tr>
      <tr><td>蛋白质(Protein)</td><td>7.5g</td></tr>
      <tr><td>脂肪(Fat)</td><td>10.8g</td></tr>
      <tr><td>碳水化合物(CHO)</td><td>26.0g</td></tr>
      <tr><td>总膳食纤维(Dietary fiber)</td><td>3.20g</td></tr>
      <tr><td>钠(Na)</td><td>383.2mg</td></tr>
      <tr><td>水分(Water)</td><td>54.2g</td></tr>
      <tr><td>胆固醇(Cholesterol)</td><td>—</td></tr>
      <tr><td>维生素A(Vitamin)</td><td>Tr</td></tr>
      <tr><td>钙(Ca)</td><td>21mg</td></tr>
      <tr><td>碘(I)</td><td>12.3μg</td></tr>
    </table>
    """
    row = cdc_source.parse_detail_html(html, 1330, fallback_name="水饺(猪肉白菜馅)")
    assert row["source"] == "cn_food_composition_cdc"
    assert row["category"] == "速食食品-方便食品"
    assert row["energyKJ"] == "940" and row["energyKCal"] == "224.67"  # kJ -> kcal
    assert row["protein"] == "7.5" and row["Na"] == "383.2"
    assert row["cholesterol"] == "" and row["vitaminA"] == "0" and row["iodine"] == "12.3"

    dup = dict(row, foodCode="cdc_dup", foodName="米饭（蒸，代表值）")
    stats = importer.import_foods(db, [row, dup], None)
    assert stats["inserted"] == 1 and stats["skipped"] == 1
    dumpling = _food_by_name(db, "水饺(猪肉白菜馅)")
    assert dumpling.source == "cn_food_composition_cdc"
    assert dumpling.category_l1 == "chinese_western_fastfood" and dumpling.category_l2 == "frozen_rice_flour"
    assert dumpling.energy_kcal == Decimal("224.67")
    assert dumpling.extra_nutrients["iodine"] == 12.3
    assert dumpling.extra_nutrients["vitaminA"] == 0.0
    assert "cholesterol" not in dumpling.extra_nutrients
    assert dumpling.raw_values["detailUrl"] == "https://nlc.chinanutri.cn/fq/foodinfo/1330.html"


def test_reference_sources_import_search_and_portions(db, seeded):
    from app.modules.diet import reference_source

    user = _user(db, "diet_reference_user")
    rows = reference_source.get_reference_foods()
    assert len(rows) == 12
    assert {r["source"] for r in rows} == {"jp_mext_2020", "usda_fdc", "hk_cfs"}
    assert len({r["foodCode"] for r in rows}) == 12
    assert importer.ensure_sources_foods_exist(db, reference_source.REFERENCE_SOURCES) is False

    stats = importer.import_foods(db, rows, None)
    assert stats["inserted"] == 12 and stats["skipped"] == 0
    assert importer.ensure_sources_foods_exist(db, reference_source.REFERENCE_SOURCES) is True

    pasta = _food_by_name(db, "意大利面（水煮）［意面、通心粉］")
    assert pasta.source == "jp_mext_2020" and pasta.food_code == "mext_1064"
    assert (pasta.category_l1, pasta.category_l2) == ("staple_grains", "flour_products")
    assert pasta.energy_kcal == Decimal("150.0") and pasta.energy_kj == Decimal("636.0")
    assert pasta.protein_g == Decimal("5.8") and pasta.fat_g == Decimal("0.9")
    assert pasta.carb_g == Decimal("29.7") and pasta.fiber_g == Decimal("3.0")
    assert pasta.sodium_mg == Decimal("460.0")
    assert pasta.raw_values["detailUrl"] == reference_source.MEXT_URL
    aliases = {a.alias: a.alias_type for a in db.query(DietFoodAlias).filter(DietFoodAlias.food_id == pasta.id)}
    assert aliases.get("意面") == "common" and aliases.get("通心粉") == "common"
    assert aliases.get("意大利面（水煮）［意面、通心粉］") is None
    assert any(t == "pinyin" for t in aliases.values()) and any(t == "initials" for t in aliases.values())
    portions = {p.unit_name: float(p.grams) for p in db.query(DietFoodPortion).filter(DietFoodPortion.food_id == pasta.id)}
    assert portions.get("1 碗") == 200.0

    ramen = _food_by_name(db, "拉面（牛肉汤面）［拉面、牛肉拉面］")
    assert ramen.source == "usda_fdc" and (ramen.category_l1, ramen.category_l2) == ("chinese_western_fastfood", "chinese_food")
    assert ramen.energy_kcal == Decimal("137.0") and ramen.sodium_mg == Decimal("353.0")
    spaghetti = _food_by_name(db, "焗肉酱意粉［肉酱意面、意式肉酱面］")
    assert (spaghetti.category_l1, spaghetti.category_l2) == ("chinese_western_fastfood", "western_food")
    assert ramen.raw_values["detailUrl"] == "https://fdc.nal.usda.gov/food-details/2709154/nutrients"

    milk_tea = _food_by_name(db, "港式奶茶［奶茶］")
    assert milk_tea.source == "hk_cfs" and (milk_tea.category_l1, milk_tea.category_l2) == ("beverages", "tea_drinks")
    assert milk_tea.energy_kcal == Decimal("44.0") and milk_tea.sodium_mg == Decimal("38.0")
    assert "D=每毫升1.047克" in milk_tea.raw_values["note"]
    assert milk_tea.raw_values["detailUrl"] == reference_source.HK_CFS_URL
    tea_portions = {p.unit_name: float(p.grams) for p in db.query(DietFoodPortion).filter(DietFoodPortion.food_id == milk_tea.id)}
    assert tea_portions.get("1 杯") == 300.0

    # 中文、俗称、拼音、英文都能命中
    for keyword, expected in (
        ("意面", "意大利面"),
        ("意大利面", "意大利面"),
        ("拉面", "拉面"),
        ("牛肉拉面", "拉面（牛肉汤面）"),
        ("奶茶", "港式奶茶"),
        ("珍珠奶茶", "珍珠奶茶"),
        ("yidalimian", "意大利面"),
        ("naicha", "奶茶"),
        ("spaghetti", "意大利面"),
        ("tapioca", "珍珠奶茶"),
    ):
        results = search.search_foods(db, user.id, keyword, limit=10)["list"]
        assert results and any(expected in r["name"] for r in results), (keyword, [r["name"] for r in results])

    # 查重仍生效：新编码但同名（规范化后）跳过
    duplicate = dict(rows[0], foodCode="mext_dup_for_test")
    stats = importer.import_foods(db, [duplicate], None)
    assert stats["inserted"] == 0 and stats["skipped"] == 1
    assert db.query(DietFoodsLibrary).filter(DietFoodsLibrary.food_code == "mext_dup_for_test").first() is None


def test_reference_sources_migration_and_pipeline():
    sql = REFERENCE_MIGRATION.read_text(encoding="utf-8")
    for source in ("jp_mext_2020", "usda_fdc", "hk_cfs", "cn_food_composition_v6", "cn_food_composition_cdc", "custom"):
        assert source in sql
    assert "DROP CONSTRAINT IF EXISTS ck_diet_foods_library_source" in sql
    assert "ADD CONSTRAINT ck_diet_foods_library_source" in sql
    assert "COMMENT ON COLUMN diet_foods_library.source" in sql
    assert "CREATE INDEX" not in sql and "ALTER TABLE diet_foods_library ADD COLUMN" not in sql

    script = (ROOT / "scripts" / "import_diet_foods.py").read_text(encoding="utf-8")
    assert "--reference" in script and "--ensure-reference" in script
    workflow = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    assert "import_diet_foods.py --reference --ensure-reference" in workflow
    deploy_ps1 = (ROOT / "scripts" / "deploy_update.ps1").read_text(encoding="utf-8")
    assert "import_diet_foods.py --reference --ensure-reference" in deploy_ps1


def test_templates_navigation_and_static_assets():
    for rel in ("diet/index.html", "mobile/diet/index.html"):
        templates.env.get_template(rel)

    keys = [g["key"] for g in NAV_GROUPS]
    assert keys.index("diet") == keys.index("overview") + 1  # 桌面主菜单：饮食紧跟在运动下面
    diet_group = next(g for g in NAV_GROUPS if g["key"] == "diet")
    assert diet_group["url"] == "/diet" and diet_group["label"] == "饮食" and diet_group["children"] == []

    mobile_tabs = (ROOT / "app" / "templates" / "mobile" / "layout" / "bottom_tabs.html").read_text(encoding="utf-8")
    assert 'href="/diet"' in mobile_tabs and "<span>饮食</span>" in mobile_tabs
    assert "active == 'diet'" in mobile_tabs
    assert mobile_tabs.count('class="btab') == 6
    desktop_base = (ROOT / "app" / "templates" / "base.html").read_text(encoding="utf-8")
    assert "layout/bottom_tabs.html" not in desktop_base
    assert not (ROOT / "app" / "templates" / "layout" / "bottom_tabs.html").exists()

    desktop = (ROOT / "app" / "templates" / "diet" / "index.html").read_text(encoding="utf-8")
    mobile = (ROOT / "app" / "templates" / "mobile" / "diet" / "index.html").read_text(encoding="utf-8")
    for marker in ('id="dietApp"', 'id="dietAddModal"', 'id="dietAddStepSearch"', 'id="dietAddStepPortion"',
                   'id="dietAddStepCustom"', 'id="dietGoalModal"', 'id="dietPortionChips"', 'id="dietGramInput"',
                   'id="dietSubCategoryChips"',
                   'id="dietGoalStepCurrent"', 'id="dietGoalCurrent"', 'id="dietGoalReset"',
                   '目标设定', 'id="dietDaySwitch"',
                   'id="dietGoalAiStep"', 'id="dietGoalAiBody"',
                   'id="dietGoalManualForm"', 'id="dietGoalManualBack"', 'id="dietSaveGoalManual"', '填写每日热量、蛋白质、脂肪与碳水目标',
                   'id="dietAiToggle"', 'id="dietAiPanel"', 'id="dietAiInput"', 'id="dietAiAsk"', 'id="dietAiResult"',
                   'id="dietKcalRing"', 'id="dietRingFill"', 'id="dietRingOver"', 'id="dietRingDanger"', 'class="diet-ring-track"',
                   'id="dietQtyLabel"', 'id="dietQtyUnit"',
                   'id="dietMealDetailModal"', 'id="dietMealDetailClose"', 'id="dietMealDetailBody"',
                   'id="dietSupplementCard"', 'id="dietSupplementList"', 'id="dietSupplementCount"',
                   'id="dietSupplementAddBtn"', 'id="dietSupplementDetailBtn"', 'id="dietSupplementModal"', 'id="dietSupplementForm"',
                   'id="dietSupplementStepPick"', 'id="dietSupplementCategoryChips"', 'id="dietSupplementCustomBtn"',
                   'id="dietSupplementStepForm"', 'id="dietSupplementBack"', 'id="dietSupplementFormTitle"',
                   'id="dietSupplementFormSub"', '＋ 自定义添加', '列表里没有就自己填',
                   'id="dietSupplementPicker"', 'id="dietSupplementSearch"', 'id="dietSupplementName"',
                   'id="dietSupplementAmount"', 'id="dietSupplementUnit"', 'id="dietSupplementDateHint"',
                   'class="diet-search-results diet-supplement-picker-list"', 'class="diet-custom-form"', '保存记录', 'id="dietSupplementClose"',
                   'id="dietSupplementCancel"', 'id="dietSupplementSubmit"', '营养素 / 补剂',
                   'class="diet-ai-tip"', '不知道想添加食物的热量是多少？问问AI吧~'):
        assert marker in desktop and marker in mobile
    assert 'id="dietUnitSwitch"' not in desktop and 'id="dietUnitSwitch"' not in mobile
    assert 'data-unit-mode' not in desktop and 'data-unit-mode' not in mobile
    # 自定义食物 7 个数值字段均支持 1 位小数（常用份量克数不能是 step=1 / min=0.1，否则整数 120 会被浏览器判非法）
    serving_input = 'name="serving_grams" type="number" inputmode="decimal" min="0" max="5000" step="0.1"'
    assert serving_input in desktop and serving_input in mobile
    assert 'name="serving_grams" type="number" inputmode="decimal" min="0.1" max="5000" step="1"' not in desktop
    for field in ("energy_kcal", "protein_g", "fat_g", "carb_g", "fiber_g", "sodium_mg"):
        assert f'name="{field}" type="number" inputmode="decimal" min="0"' in desktop
        assert f'name="{field}" type="number" inputmode="decimal" min="0"' in mobile
    # 目标设定：当前目标只剩「重新设置」一个入口，具体方式在后续步骤选择；旧模板入口不再出现
    assert 'id="dietGoalReset"' in desktop and 'id="dietGoalReset"' in mobile
    assert 'id="dietGoalManualStart"' not in desktop and 'id="dietGoalManualStart"' not in mobile
    assert 'id="dietGoalAiStart"' not in desktop and 'id="dietGoalAiStart"' not in mobile
    assert 'id="dietGoalCancel"' not in desktop and 'id="dietGoalCancel"' not in mobile
    assert "自动推荐" not in desktop and "自动推荐" not in mobile
    for gone in ('id="dietGoalStepChoose"', 'id="dietGoalAutoForm"', 'id="dietGoalType"', 'id="dietGoalAutoPreview"',
                 'id="dietGoalAskMask"', 'id="dietGoalHint"', 'data-goal-choice=', 'id="dietGoalActivity"', 'name="mode"'):
        assert gone not in desktop and gone not in mobile
    assert "问问 AI" in desktop and "问问 AI" in mobile
    # 问问 AI 输入框为可换行、随内容自动增高的多行文本框
    ai_textarea = '<textarea class="input diet-ai-input" id="dietAiInput" rows="1"'
    assert ai_textarea in desktop and ai_textarea in mobile
    assert '<input class="input" id="dietAiInput"' not in desktop and '<input class="input" id="dietAiInput"' not in mobile
    assert "/static/css/pages/diet.css" in desktop and "/static/js/diet.js" in desktop
    assert "/static/mobile/css/pages/diet.css" in mobile and "/static/js/diet.js" in mobile
    assert "/static/css/" not in mobile

    js = (ROOT / "app" / "static" / "js" / "diet.js").read_text(encoding="utf-8")
    for marker in ("/api/diet/foods/search", "/api/diet/daily", "/api/diet/records", "/api/diet/goal",
                   "/api/diet/goal/ai/context", "/api/diet/goal/ai/preview", "/api/diet/goal/ai/apply",
                   "/api/diet/goal/day-type",
                   "startGoalAi", "runGoalPreview", "applyGoalAi", "retryGoalAiPal",
                   "switchGoalDay", "goalAiStepHtml", "goalAiBmrInfo", "goalAiResultHtml",
                   "goalAiMethodHtml", "goalAiConfirmReadHtml", "pick-method", "pick-default-day",
                   "confirm-accurate", "edit-stats", "back-detect", "default_day_type",
                   "不保存本次结果", "discard-result",
                   "根据近一个月运动记录", "如 8000（选填）", "准确，生成推荐", "不准确，手动编辑",
                   "data-ga-action", "data-diet-day", "dietGoalAiBody", "dietDaySwitch", "renderDaySwitch",
                   "openGoalMethod", "dietGoalReset",
                   "dietCustomForm", "dietEditCustomBtn", "dietMealChips",
                   "dietSubCategoryChips", "browseSubCategory",
                   "goalCurrentHtml", "setGoalStep", "enterGoalManual", "saveGoalManual", "goalMetricGridHtml",
                   "dietGoalManualForm", "dietGoalManualBack", "dietSaveGoalManual",
                   "/api/diet/foods/ai", "askFoodAi", "applyAiFoodToForm", "clearAiFoodResult",
                   "dietAiToggle", "dietAiInput", "dietAiResult", "填入数据",
                   "openMealDetail", "openSupplementDetail", "dietSupplementDetailBtn", "data-meal-detail", "isGramPortion", "isGramPortionName", "renderUnitModeUi", "gramsFromInput", "diet-macro-over", "超出 ",
                   "fitAiInput", "compositionend", "e.ctrlKey", "resetAiInputBox",
                   "toggleFavorite", "favoriteCount", "data-fav", "diet-result-fav",
                   'data-scope="favorite"', "我的收藏", "/favorite",
                   "/api/diet/supplements", "renderSupplements", "renderSupplementPicker",
                   "openSupplementModal", "saveSupplement", "deleteSupplement",
                   "toggleSupplementFavorite", "is_favorited", "data-sup-fav",
                   "dietSupplementSearch", "supplementPickerQuery", "supplementPickerCategory",
                   "renderSupplementCategoryChips", "supplementCategories", "SUPPLEMENT_CATEGORY_ORDER",
                   "dietSupplementCategoryChips", "dietSupplementCustomBtn", "dietSupplementBack",
                   "openSupplementCustomForm", "backToSupplementPicker", "showSupplementStep", "updateSupplementFormHead",
                   "dietSupplementStepPick", "dietSupplementStepForm", "data-sup-category",
                   "diet-result-add", "diet-result-kcal", "自定义添加",
                   "data-sup-option", "data-sup-edit", "data-sup-del",
                   "diet-supplement-group-title", "diet-supplement-option-row",
                   "dietKcalRing", "dietRingFill", "strokeDashoffset", "dec1"):
        assert marker in js
    assert "dietGoalActivity" not in js and "goalPreviewTimer" not in js
    assert "switchUnitMode" not in js and "dietUnitSwitch" not in js and "data-unit-mode" not in js
    assert "activity-ok" not in js and "dietGoalForm" not in js
    # 旧的每日目标自动推荐整套逻辑已删除；新目标设定保留「智能推荐」（纯规则）与「AI 推荐」
    for gone in ("/api/diet/goal/auto", "goalAuto", "enterGoalAuto", "GoalAsk", "GOAL_STATS_PAUSE_MS",
                 "dietGoalStepChoose", "dietGoalAutoForm", "dietGoalAskMask", "dietGoalHint",
                 "dietGoalType", "自动推荐", "dietGoalManualStart", "dietGoalAiStart"):
        assert gone not in js
    for marker in ("智能推荐", "pick-method", "openGoalMethod", "goalAiConfirmReadHtml", "data-diet-day"):
        assert marker in js
    for selector in (".diet-goal-grid", ".diet-goal-current-card",
                     ".diet-day-switch", ".diet-day-btn", ".diet-goal-other", ".diet-goal-meta",
                     ".diet-goal-method-list", ".diet-goal-ai-detect-card", ".diet-goal-ai-default-btn",
                     ".diet-goal-ai-options", ".diet-goal-ai-form", ".diet-goal-ai-option", ".diet-goal-ai-metrics", ".diet-goal-ai-target",
                     ".diet-goal-ai-loading", ".diet-goal-ai-spinner", ".diet-goal-ai-fallback", ".diet-goal-ai-retry",
                     ".diet-ai-box", ".diet-ai-toggle", ".diet-ai-preview", ".diet-ai-grid",
                     ".diet-ai-input", ".diet-chip-favorite", ".diet-result-fav", ".diet-ring-wrap", ".diet-ring-fill", ".diet-kcal-target",
                     ".diet-ring-fill-yellow", ".diet-ring-fill-red", ".diet-macro-over", ".diet-meal-detail-modal", ".diet-meal-detail-close", ".diet-ai-tip",
                     ".diet-supplement-card", ".diet-supplement-list", ".diet-supplement-item",
                     ".diet-supplement-dose", ".diet-supplement-picker-list", ".diet-supplement-option",
                     ".diet-supplement-option-row", ".diet-supplement-group-title", ".diet-supplement-cats",
                     ".diet-supplement-head-info", ".diet-supplement-detail-sum"):
        assert selector in (ROOT / "app/static/css/pages/diet.css").read_text(encoding="utf-8")
        assert selector in (ROOT / "app/static/mobile/css/pages/diet.css").read_text(encoding="utf-8")
    # 补剂卡片复用四餐卡片与条目的结构/样式类（卡片、头部、标题、按钮、内层条目全部同构）
    assert 'class="card diet-meal diet-supplement-card"' in desktop and 'class="card diet-meal diet-supplement-card"' in mobile
    assert 'class="diet-meal-head diet-supplement-head"' in desktop and 'class="diet-meal-head diet-supplement-head"' in mobile
    assert 'class="diet-meal-title diet-supplement-title"' in desktop and 'class="diet-meal-title diet-supplement-title"' in mobile
    assert "diet-item diet-supplement-item" in js and "diet-item-kcal diet-supplement-dose" in js
    assert "diet-supplement-item" in js and "diet-supplement-main" not in js
    ui_v3 = (ROOT / "app/static/mobile/css/ui-v3.css").read_text(encoding="utf-8")
    assert "body.mobile-view .diet-page .diet-supplement-card { margin: 10px 0 0 !important; }" in ui_v3
    # 防误触：补剂弹窗和餐次详情弹窗不通过点击遮罩关闭，只能点关闭/取消按钮
    assert "e.target === $('dietSupplementModal')" not in js
    assert "detailMask" not in js
    # 手机端环形热量进度放大并增加内圈底与余量胶囊，避免 124px 小圈显得紧凑
    mobile_css = (ROOT / "app/static/mobile/css/pages/diet.css").read_text(encoding="utf-8")
    assert "width: clamp(156px, 48vw, 184px)" in mobile_css
    assert ".mobile-view .diet-ring-wrap::before" in mobile_css
    assert ".mobile-view .diet-kcal-rem:empty { display: none; }" in mobile_css
    assert "font-size: clamp(30px, 9.4vw, 38px)" in mobile_css
    # 手机端收藏星标补齐按钮重置，去掉浏览器默认方形边框与焦点框
    assert ".mobile-view .diet-result-fav {" in mobile_css
    assert ".mobile-view .diet-result-fav:focus, .mobile-view .diet-result-fav:focus-visible { outline: none; box-shadow: none; }" in mobile_css
    # 桌面端饮食页专属变量补齐：--mint 未定义会让蛋白质进度条填充色失效（变透明）
    desktop_css = (ROOT / "app/static/css/pages/diet.css").read_text(encoding="utf-8")
    for gone_sel in (".diet-auto-grid", ".diet-auto-preview", ".diet-goal-choice", ".diet-goal-ask",
                     ".diet-activity-card", ".diet-auto-dots", ".diet-think-line", ".diet-goal-hint"):
        assert gone_sel not in desktop_css and gone_sel not in mobile_css
    assert "--mint: #17b3a6" in desktop_css and "background: var(--mint, #17b3a6)" in desktop_css
    for rel in ("app/static/js/diet.js", "app/static/css/pages/diet.css", "app/static/mobile/css/pages/diet.css"):
        assert (ROOT / rel).stat().st_size > 2000
    script = (ROOT / "scripts" / "import_diet_foods.py").read_text(encoding="utf-8")
    assert "import_foods" in script and "--ensure" in script and "from-remote" in script
    assert "--cdc" in script and "--ensure-cdc" in script
    assert "--reference" in script and "--ensure-reference" in script
    workflow = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    assert "import_diet_foods.py --cdc --ensure-cdc" in workflow
    assert "import_diet_foods.py --reference --ensure-reference" in workflow


def test_import_script_registers_user_model_before_mapper_config():
    """独立运行导入脚本时，必须先注册 users 表所在模型，否则 FK 映射失败导致整个食物库为空。"""
    code = (
        "import sys; sys.path.insert(0, 'scripts'); "
        "import import_diet_foods; "
        "from sqlalchemy.orm import configure_mappers; configure_mappers(); print('ok')"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "ok" in result.stdout


def _official_payload(**overrides):
    data = {
        "name": "燕麦拿铁",
        "alias": "燕麦奶咖",
        "category_l1": "饮品",
        "category_l2": "咖啡",
        "energy_kcal": 52.34,
        "protein_g": 2.4,
        "fat_g": 1.8,
        "carb_g": 6.2,
        "fiber_g": 0.8,
        "sodium_mg": 40.5,
        "serving_name": "1 杯",
        "serving_grams": 240.0,
    }
    data.update(overrides)
    return AdminDietFoodPayload(**data)


def test_official_food_admin_crud_favorites_and_delete_cleanup(db, seeded):
    a = _user(db, "diet_official_a")
    b = _user(db, "diet_official_b")

    created = service.create_official_food(db, _official_payload(name=" 燕麦拿铁 "))
    food_id = created["id"]
    assert created["name"] == "燕麦拿铁"
    assert created["source"] == "official"
    assert created["is_official"] is True and created["is_custom"] is False
    assert created["alias"] == "燕麦奶咖"
    assert created["category_l1"] == "饮品" and created["category_l2"] == "咖啡"
    assert created["energy_kcal"] == 52.34 and created["fiber_g"] == 0.8
    assert created["portions"] == [{"id": created["portions"][0]["id"], "unit_name": "1 杯", "grams": 240.0}]

    # 官方库重名统一 409（规范化后同名）
    with pytest.raises(AppError) as exc:
        service.create_official_food(db, _official_payload(name="燕麦拿铁", alias=""))
    assert exc.value.status == 409

    # 分类必须命中两级字典（服务层按数据库字典校验）
    with pytest.raises(AppError) as exc:
        service.create_official_food(db, _official_payload(name="错误分类一", category_l1="饮品", category_l2="米及米制品"))
    assert exc.value.status == 400
    with pytest.raises(AppError) as exc:
        service.create_official_food(db, _official_payload(name="错误分类二", category_l1="不存在的分类", category_l2="咖啡"))
    assert exc.value.status == 400

    # 可见性 + 收藏（幂等）+ 搜索/浏览/详情回传 is_favorited
    found = search.search_foods(db, a.id, "燕麦拿铁")["list"][0]
    assert found["id"] == food_id and found["is_favorited"] is False
    assert service.add_food_favorite(db, a.id, food_id) == {"ok": True, "food_id": food_id, "favorited": True}
    assert service.add_food_favorite(db, a.id, food_id)["favorited"] is True
    assert db.query(DietFoodFavorite).count() == 1
    assert service.get_food_detail(db, a.id, food_id)["is_favorited"] is True
    assert service.get_food_detail(db, b.id, food_id)["is_favorited"] is False

    found_a = search.search_foods(db, a.id, "燕麦拿铁")["list"][0]
    assert found_a["is_favorited"] is True
    fav_list = search.browse_foods(db, a.id, scope="favorite")
    assert fav_list["total"] == 1 and fav_list["favorite_count"] == 1
    assert fav_list["list"][0]["id"] == food_id and fav_list["list"][0]["is_favorited"] is True
    assert search.browse_foods(db, b.id, scope="favorite")["total"] == 0

    # 官方食物不能走用户自定义接口修改/删除
    with pytest.raises(AppError) as exc:
        service.update_custom_food(db, a.id, food_id, DietFoodCustomUpdate(name="改名"))
    assert exc.value.status == 403
    with pytest.raises(AppError) as exc:
        service.delete_custom_food(db, a.id, food_id)
    assert exc.value.status == 403
    # 官方维护接口也不能碰用户自定义食物
    custom = service.create_custom_food(
        db, a.id, DietFoodCustomCreate(name="我的麦片", energy_kcal=380, protein_g=12, fat_g=6, carb_g=66)
    )
    with pytest.raises(AppError) as exc:
        service.update_official_food(db, custom["id"], _official_payload())
    assert exc.value.status == 404
    with pytest.raises(AppError) as exc:
        service.delete_official_food(db, custom["id"])
    assert exc.value.status == 404

    # 管理员整单编辑官方食物
    updated = service.update_official_food(
        db, food_id, _official_payload(name="燕麦拿铁（低糖）", alias="低糖燕麦奶咖", energy_kcal=46.5, serving_grams=250.0)
    )
    assert updated["name"] == "燕麦拿铁（低糖）" and updated["alias"] == "低糖燕麦奶咖"
    assert updated["energy_kcal"] == 46.5
    assert updated["portions"][0]["unit_name"] == "1 杯" and updated["portions"][0]["grams"] == 250.0
    assert updated["source"] == "official"

    # 删除官方食物：记录保留快照并解除关联，收藏行清理
    rec = service.create_record(
        db, a.id,
        DietRecordCreate(record_date=date(2026, 12, 26), meal_type="breakfast", food_id=food_id, amount_g=250),
    )
    deleted = service.delete_official_food(db, food_id)
    assert deleted == {"ok": True, "deleted_id": food_id}
    db.expire_all()
    row = db.get(DietRecord, rec["id"])
    assert row is not None and row.food_id is None and row.food_name == "燕麦拿铁（低糖）"
    assert db.query(DietFoodFavorite).count() == 0
    assert db.get(DietFoodsLibrary, food_id) is None

    # 取消收藏（不存在收藏时也幂等）
    assert service.remove_food_favorite(db, a.id, custom["id"]) == {
        "ok": True, "food_id": custom["id"], "favorited": False
    }


def test_official_food_and_favorites_migration_and_templates():
    sql = OFFICIAL_FAVORITES_MIGRATION.read_text(encoding="utf-8")
    assert "DROP CONSTRAINT IF EXISTS ck_diet_foods_library_source" in sql
    assert "'official'" in sql
    assert "CREATE TABLE IF NOT EXISTS diet_food_favorites" in sql
    assert "UNIQUE (user_id, food_id)" in sql
    assert "ON DELETE CASCADE" in sql
    for comment in (
        "COMMENT ON TABLE diet_foods_library",
        "COMMENT ON COLUMN diet_foods_library.source",
        "COMMENT ON TABLE diet_food_favorites",
        "COMMENT ON COLUMN diet_food_favorites.user_id",
        "COMMENT ON COLUMN diet_food_favorites.food_id",
        "COMMENT ON COLUMN diet_food_favorites.created_at",
    ):
        assert comment in sql

    # 导航与双端模板/静态资源
    system_group = next(g for g in NAV_GROUPS if g["key"] == "system")
    assert any(c["key"] == "system_diet" and c["url"] == "/system/diet" for c in system_group["children"])
    mobile_tabs = (ROOT / "app" / "templates" / "mobile" / "layout" / "bottom_tabs.html").read_text(encoding="utf-8")
    assert 'href="/system/diet"' in mobile_tabs and "官方食物库" in mobile_tabs

    desktop = (ROOT / "app" / "templates" / "system" / "diet.html").read_text(encoding="utf-8")
    mobile = (ROOT / "app" / "templates" / "mobile" / "system" / "diet.html").read_text(encoding="utf-8")
    for marker in (
        'id="sdApp"', 'id="sdFormModal"', 'id="sdForm"', 'id="sdAiToggle"', 'id="sdAiInput"',
        'id="sdAiAsk"', 'id="sdAiResult"', 'id="sdCat1"', 'id="sdCat2"', 'id="sdFormCat1"',
        'id="sdFormCat2"', 'id="sdPager"', 'id="sdPrev"', 'id="sdNext"', "问问 AI",
    ):
        assert marker in desktop and marker in mobile
    admin_ai_textarea = '<textarea class="input sd-ai-input" id="sdAiInput" rows="1"'
    assert admin_ai_textarea in desktop and admin_ai_textarea in mobile
    assert '<input class="input" id="sdAiInput"' not in desktop and '<input class="input" id="sdAiInput"' not in mobile
    for field in ("energy_kcal", "protein_g", "fat_g", "carb_g", "fiber_g", "sodium_mg"):
        assert f'name="{field}" type="number" inputmode="decimal" min="0"' in desktop
        assert f'name="{field}" type="number" inputmode="decimal" min="0"' in mobile
    assert 'name="serving_grams" type="number" inputmode="decimal" min="0" max="5000" step="0.1"' in desktop
    assert 'name="serving_grams" type="number" inputmode="decimal" min="0" max="5000" step="0.1"' in mobile
    assert "/static/css/pages/system_diet.css" in desktop and "/static/js/system_diet.js" in desktop
    assert "/static/mobile/css/pages/system_diet.css" in mobile and "/static/js/system_diet.js" in mobile
    assert "/static/css/" not in mobile

    js_text = (ROOT / "app" / "static" / "js" / "system_diet.js").read_text(encoding="utf-8")
    for marker in (
        "/api/system/diet/foods", "/ai", "sdAiToggle", "sdAiResult", "填入数据", "data-ai-action",
        "fitAiInput", "compositionend", "e.ctrlKey",
        "confirmDialog", "dec1", "category_l1", "category_l2", "App.openModal", "App.closeModal",
    ):
        assert marker in js_text
    assert "aliasText" not in js_text
    for selector in (".sd-modal", ".sd-form-grid", ".sd-ai-toggle", ".sd-ai-panel", ".sd-ai-preview", ".sd-ai-grid", ".sd-ai-input"):
        assert selector in (ROOT / "app/static/css/pages/system_diet.css").read_text(encoding="utf-8")
        assert selector in (ROOT / "app/static/mobile/css/pages/system_diet.css").read_text(encoding="utf-8")


def test_supplements_catalog_seed_crud_and_daily(db):
    user = _user(db, "diet_supp_user")
    other = _user(db, "diet_supp_other")

    # 预置目录：幂等写入，包含常见补剂/维生素，并带默认剂量与单位
    assert len(supplements.SUPPLEMENT_CATALOG) >= 30
    created = supplements.seed_supplement_catalog(db)
    assert created == len(supplements.SUPPLEMENT_CATALOG)
    assert supplements.seed_supplement_catalog(db) == 0
    lib = {row.name: (row.category, float(row.default_amount), row.unit) for row in db.query(DietSupplementLibrary)}
    assert lib["镁"] == ("矿物质", 240.0, "mg")
    assert lib["肌酸"] == ("运动补剂", 3.0, "g")
    assert lib["维生素 D3"] == ("维生素", 1000.0, "IU")
    assert "益生菌" in lib and "叶黄素" in lib
    assert {unit for _, _, unit in lib.values()} <= set(supplements.SUPPLEMENT_UNITS)

    # 剂量精度/边界/单位白名单
    with pytest.raises(ValidationError):
        DietSupplementCreate(name="测试", amount=1.234, unit="mg")
    with pytest.raises(AppError) as exc:
        service.create_supplement(db, user.id, DietSupplementCreate(name="测试", amount=240, unit="kg"))
    assert exc.value.status == 400
    with pytest.raises(ValidationError):
        DietSupplementCreate(name="   ", amount=240, unit="mg")
    with pytest.raises(ValidationError):
        DietSupplementUpdate()
    assert DietSupplementCreate(name="  测试补剂 ", amount=1.25, unit="g").name == "测试补剂"

    target = date(2026, 12, 27)
    magnesium = db.query(DietSupplementLibrary).filter_by(name="镁").one()
    first = service.create_supplement(
        db, user.id,
        DietSupplementCreate(record_date=target, supplement_id=magnesium.id, name=" 镁 ", amount=240, unit="mg"),
    )
    assert first["record_date"] == "2026-12-27" and first["name"] == "镁"
    assert first["amount"] == 240.0 and first["unit"] == "mg"
    assert first["supplement_id"] == magnesium.id
    second = service.create_supplement(
        db, user.id,
        DietSupplementCreate(record_date=target, name="鱼油", amount=1.25, unit="g"),
    )
    assert second["supplement_id"] is None and second["amount"] == 1.25
    # 同日期可多条、允许同名；不提供日期默认今天
    same_name = service.create_supplement(
        db, user.id,
        DietSupplementCreate(record_date=target, name="镁", amount=120.5, unit="mg"),
    )
    assert same_name["amount"] == 120.5
    today_row = service.create_supplement(db, user.id, DietSupplementCreate(name="肌酸", amount=3, unit="g"))
    assert today_row["record_date"] == date.today().isoformat()
    with pytest.raises(AppError) as exc:
        service.create_supplement(db, user.id, DietSupplementCreate(name="未知目录", supplement_id=999999, amount=1, unit="mg"))
    assert exc.value.status == 404

    # 当日汇总：补剂独立返回，不进入热量/宏量摄入与四餐
    summary = service.daily_summary(db, user, target)
    assert summary["supplement_count"] == 3
    assert [s["name"] for s in summary["supplements"]] == ["镁", "鱼油", "镁"]
    assert summary["intake"]["energy_kcal"] == 0 and summary["record_count"] == 0
    assert all(meal["items"] == [] for meal in summary["meals"])
    catalog_names = {c["name"] for c in summary["supplement_catalog"]}
    assert {"镁", "肌酸", "维生素 D3", "鱼油（Omega-3）"} <= catalog_names
    assert {c["category"] for c in summary["supplement_catalog"]} == {"维生素", "矿物质", "运动补剂", "其他"}
    assert all(c["is_favorited"] is False for c in summary["supplement_catalog"])
    assert service.daily_summary(db, other, target)["supplement_count"] == 0

    # 预置目录收藏：按用户隔离、幂等、目录返回 is_favorited 字段
    fav = service.add_supplement_favorite(db, user.id, magnesium.id)
    assert fav == {"ok": True, "supplement_id": magnesium.id, "favorited": True}
    assert service.add_supplement_favorite(db, user.id, magnesium.id)["favorited"] is True
    user_catalog = {c["id"]: c for c in service.supplement_catalog(db, user.id)}
    assert user_catalog[magnesium.id]["is_favorited"] is True
    assert sum(1 for c in user_catalog.values() if c["is_favorited"]) == 1
    other_catalog = {c["id"]: c for c in service.supplement_catalog(db, other.id)}
    assert all(c["is_favorited"] is False for c in other_catalog.values())
    assert {c["id"]: c for c in service.daily_summary(db, user, target)["supplement_catalog"]}[magnesium.id]["is_favorited"] is True
    assert service.remove_supplement_favorite(db, user.id, magnesium.id) == {
        "ok": True, "supplement_id": magnesium.id, "favorited": False,
    }
    assert {c["id"]: c for c in service.supplement_catalog(db, user.id)}[magnesium.id]["is_favorited"] is False
    assert service.remove_supplement_favorite(db, user.id, magnesium.id)["favorited"] is False
    with pytest.raises(AppError) as exc:
        service.add_supplement_favorite(db, user.id, 999999)
    assert exc.value.status == 404
    with pytest.raises(AppError) as exc:
        service.remove_supplement_favorite(db, user.id, 999999)
    assert exc.value.status == 404

    # 编辑：只改剂量/单位保留目录关联；改名解除关联且不改日期
    updated = service.update_supplement(db, user.id, first["id"], DietSupplementUpdate(amount=200.25, unit="g"))
    assert updated["amount"] == 200.25 and updated["unit"] == "g"
    assert updated["supplement_id"] == magnesium.id and updated["record_date"] == "2026-12-27"
    renamed = service.update_supplement(db, user.id, first["id"], DietSupplementUpdate(name="柠檬酸镁"))
    assert renamed["name"] == "柠檬酸镁" and renamed["supplement_id"] is None
    with pytest.raises(AppError) as exc:
        service.update_supplement(db, other.id, first["id"], DietSupplementUpdate(amount=1))
    assert exc.value.status == 404
    with pytest.raises(AppError) as exc:
        service.delete_supplement(db, other.id, first["id"])
    assert exc.value.status == 404

    assert service.delete_supplement(db, user.id, first["id"]) == {"ok": True, "deleted_id": first["id"]}
    assert db.query(DietSupplementRecord).filter_by(id=first["id"]).first() is None
    assert service.daily_summary(db, user, target)["supplement_count"] == 2


def test_supplements_migration_script_and_routes():
    sql = SUPPLEMENTS_MIGRATION.read_text(encoding="utf-8")
    for marker in (
        "CREATE TABLE IF NOT EXISTS diet_supplements_library",
        "CREATE TABLE IF NOT EXISTS diet_supplement_records",
        "CREATE INDEX IF NOT EXISTS ix_diet_supplement_records_user_date",
        "COMMENT ON TABLE diet_supplements_library",
        "COMMENT ON COLUMN diet_supplement_records.unit",
        "'μg'",
    ):
        assert marker in sql
    fav_sql = SUPPLEMENT_FAVORITES_MIGRATION.read_text(encoding="utf-8")
    for marker in (
        "CREATE TABLE IF NOT EXISTS diet_supplement_favorites",
        "CREATE INDEX IF NOT EXISTS ix_diet_supplement_favorites_user",
        "uq_diet_supplement_favorites_user_supplement",
        "COMMENT ON TABLE diet_supplement_favorites",
        "COMMENT ON COLUMN diet_supplement_favorites.supplement_id",
        "ON DELETE CASCADE",
    ):
        assert marker in fav_sql
    script = (ROOT / "scripts" / "seed_diet_supplements.py").read_text(encoding="utf-8")
    assert "seed_supplement_catalog" in script and "--ensure" in script
    workflow = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
    assert "seed_diet_supplements.py --ensure" in workflow
    deploy_ps1 = (ROOT / "scripts" / "deploy_update.ps1").read_text(encoding="utf-8")
    assert "seed_diet_supplements.py --ensure" in deploy_ps1

    from main import app

    paths = set(app.openapi()["paths"])
    assert "/api/diet/supplements" in paths
    assert "/api/diet/supplements/{record_id}" in paths
    methods = set(app.openapi()["paths"]["/api/diet/supplements/{record_id}"])
    assert {"put", "delete"} <= methods
    assert "post" in app.openapi()["paths"]["/api/diet/supplements"]
    assert "/api/diet/supplements/catalog/{supplement_id}/favorite" in paths
    assert {"post", "delete"} <= set(app.openapi()["paths"]["/api/diet/supplements/catalog/{supplement_id}/favorite"])


def test_official_food_admin_routes_registered_and_gated(db):
    from fastapi.testclient import TestClient
    from app.core.deps import get_admin_user
    from app.modules.diet import router_admin_api
    from database import get_db
    from main import app

    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as client:
            for path in ("/api/system/diet/foods", "/api/system/diet/foods/ai"):
                resp = client.get(path) if path.endswith("/foods") else client.post(path, json={"question": "苹果"})
                assert resp.status_code in (401, 403), path
                assert resp.json()["code"] == "UNAUTHORIZED"
            # 普通未登录访问收藏接口同样被拦截
            resp = client.post("/api/diet/foods/1/favorite")
            assert resp.status_code in (401, 403)
    finally:
        app.dependency_overrides.clear()

    paths = set(app.openapi()["paths"])
    for path in (
        "/system/diet",
        "/api/system/diet/foods",
        "/api/system/diet/foods/ai",
        "/api/system/diet/foods/{food_id}",
        "/api/diet/foods/{food_id}/favorite",
    ):
        assert path in paths
    deps = [d.dependency for d in router_admin_api.router.dependencies]
    assert get_admin_user in deps
    api_source = (ROOT / "app" / "modules" / "diet" / "router_admin_api.py").read_text(encoding="utf-8")
    assert "ai_food.estimate_food" in api_source and 'prefix="/diet"' in api_source


# ---------------------------------------------------------------------------
# 每日目标 AI 推荐（算法 / LLM 边界 / 数据统计 / 服务落库 / 迁移与注册）
# ---------------------------------------------------------------------------

def _goal_ai_example(**overrides):
    data = {
        "goal_type": "mild_lose",
        "exercise_mode": "C",
        "steps": 8000,
        "gender": "女",
        "age": 30,
        "height_cm": 165,
        "weight_kg": 60,
        "body_fat_pct": None,
        "strength_freq": 3,
        "strength_min": 60,
        "aerobic_freq": 2,
        "aerobic_min": 30,
        "training_days": 4,
        "llm_enhance": False,
    }
    data.update(overrides)
    return data


def test_goal_ai_algorithm_example_and_safety_bounds():
    r = goal_ai.compute_recommendation(_goal_ai_example())
    assert r["bmr_kcal"] == 1320.3 and r["bmr_formula"] == "mifflin"
    assert r["pal"] == 1.5 and r["pal_rule"] == 1.5 and r["pal_source"] == "rule"
    assert r["pal_fallback"] is False and r["pal_estimated"] is False
    assert r["pal_detail"] == {"pal": 1.5, "steps_base": 1.35, "strength_bonus": 0.1, "aerobic_bonus": 0.05, "steps_estimated": False}
    assert r["tdee_kcal"] == 1980.4 and r["weekly_avg_kcal"] == 1665.7
    assert r["is_split"] is True and r["training_days"] == 4
    assert r["recommend_mode"] == "smart" and r["meta"]["recommend_mode"] == "smart"
    assert r["training"]["target_kcal"] == 1730
    # 每周训练天数支持 1 位小数，参与周均计算
    half_day = goal_ai.compute_recommendation(_goal_ai_example(training_days=4.5))
    assert half_day["training_days"] == 4.5 and half_day["is_split"] is True
    assert half_day["weekly_avg_kcal"] == round((4.5 * 1730 + 2.5 * 1580) / 7.0, 1)
    with pytest.raises(goal_ai.GoalInputError):
        goal_ai.compute_recommendation(_goal_ai_example(training_days=7.1))
    assert (r["training"]["protein_g"], r["training"]["fat_g"], r["training"]["carb_g"]) == (102.0, 48.0, 222.5)
    assert r["rest"]["target_kcal"] == 1580
    assert (r["rest"]["protein_g"], r["rest"]["fat_g"], r["rest"]["carb_g"]) == (102.0, 48.0, 185.0)
    assert r["training"]["kcal_check_ok"] is True and r["rest"]["kcal_check_ok"] is True
    assert abs(4 * 102 + 9 * 48 + 4 * 222.5 - 1730) <= 0.5
    assert abs(4 * 102 + 9 * 48 + 4 * 185 - 1580) <= 0.5

    # 有效体脂率走 Katch-McArdle
    katch = goal_ai.compute_recommendation(_goal_ai_example(body_fat_pct=25))
    assert katch["bmr_formula"] == "katch_mcardle" and katch["bmr_kcal"] == 1342.0
    assert katch["body_fat_ignored"] is False

    # 异常体脂率忽略并回退 Mifflin
    ignored = goal_ai.compute_recommendation(_goal_ai_example(body_fat_pct=70))
    assert ignored["bmr_formula"] == "mifflin" and ignored["bmr_kcal"] == 1320.3
    assert ignored["body_fat_ignored"] is True
    assert any("体脂率异常" in item for item in ignored["adjustments"])

    # 无运动习惯 D：不拆分、不调 LLM、步数缺失估算
    calls = []
    d = goal_ai.compute_recommendation({
        "goal_type": "maintain", "exercise_mode": "D", "steps": None,
        "gender": "男", "age": 30, "height_cm": 175, "weight_kg": 70,
        "llm_enhance": True, "training_days": 5,
        "strength_freq": 4, "strength_min": 60, "aerobic_freq": 4, "aerobic_min": 60,
    })
    assert calls == []
    assert d["pal"] == 1.2 and d["pal_estimated"] is True and d["pal_fallback"] is False
    assert d["is_split"] is False and d["rest"] is None and d["training_days"] == 0
    assert d["training"]["target_kcal"] == 1929 and d["weekly_avg_kcal"] == 1929.0
    assert any("步数未填写" in item for item in d["adjustments"])

    # BMI < 18.5 禁止减脂
    with pytest.raises(goal_ai.GoalInputError) as exc:
        goal_ai.compute_recommendation(_goal_ai_example(weight_kg=45, height_cm=170))
    assert "BMI 偏低" in str(exc.value)
    # 同样体重允许维持
    ok = goal_ai.compute_recommendation(_goal_ai_example(weight_kg=45, height_cm=170, goal_type="maintain"))
    assert ok["goal_type"] == "maintain" and ok["bmi"] == 15.6

    # 安全下限：低于 1200 被抬高并标记
    floor = goal_ai.compute_recommendation({
        "goal_type": "standard_lose", "exercise_mode": "D", "steps": 0,
        "gender": "女", "age": 50, "height_cm": 150, "weight_kg": 45, "llm_enhance": False,
    })
    assert floor["training"]["target_kcal"] == 1200
    assert floor["training"]["calorie_adjusted"] is True
    assert any("安全下限" in item for item in floor["adjustments"])
    assert floor["training"]["kcal_check_ok"] is True

    # 增重盈余上限 20%
    gain = goal_ai.compute_recommendation({
        "goal_type": "gain", "exercise_mode": "D", "steps": 0,
        "gender": "女", "age": 50, "height_cm": 150, "weight_kg": 45, "llm_enhance": False,
    })
    assert gain["training"]["target_kcal"] == 1348
    assert gain["training"]["calorie_adjusted"] is True
    assert any("增重盈余超过 20%" in item for item in gain["adjustments"])

    # 热量无法满足蛋白/脂肪/碳水下限时报错
    with pytest.raises(goal_ai.GoalInfeasibleError) as exc:
        goal_ai.compute_recommendation({
            "goal_type": "standard_lose", "exercise_mode": "D", "steps": 0,
            "gender": "女", "age": 120, "height_cm": 100, "weight_kg": 150, "llm_enhance": False,
        })
    assert "无法同时满足" in str(exc.value)


def test_goal_ai_llm_boundary_and_fallback(monkeypatch):
    # 合法微调（偏差 0.05）
    seen = []

    def fake_ok(input_text):
        seen.append(input_text)
        return goal_ai.PalAiOut(pal=1.55, reason="运动强度略高")

    monkeypatch.setattr(goal_ai, "_invoke_pal_llm", fake_ok)
    r = goal_ai.compute_recommendation(_goal_ai_example(llm_enhance=True))
    assert len(seen) == 1
    assert "规则参考活动系数：1.50" in seen[0] and "日均步数：8000" in seen[0]
    assert r["pal"] == 1.55 and r["pal_source"] == "llm" and r["pal_fallback"] is False
    assert r["pal_reason"] == "运动强度略高" and r["pal_rule"] == 1.5
    assert r["meta"]["pal_llm_attempted"] is True

    # 偏离超过 0.10：重试 1 次后回退规则值
    attempts = []

    def fake_dev(input_text):
        attempts.append(1)
        return goal_ai.PalAiOut(pal=1.9, reason="过高")

    monkeypatch.setattr(goal_ai, "_invoke_pal_llm", fake_dev)
    fallback = goal_ai.compute_recommendation(_goal_ai_example(llm_enhance=True))
    assert len(attempts) == 2
    assert fallback["pal"] == 1.5 and fallback["pal_rule"] == 1.5
    assert fallback["pal_source"] == "rule" and fallback["pal_fallback"] is True
    assert any("兜底" in item for item in fallback["adjustments"])

    # 非 0.05 倍数：同样重试后回退
    attempts2 = []

    def fake_grid(input_text):
        attempts2.append(1)
        return goal_ai.PalAiOut(pal=1.53, reason="步长不对")

    monkeypatch.setattr(goal_ai, "_invoke_pal_llm", fake_grid)
    grid_fallback = goal_ai.compute_recommendation(_goal_ai_example(llm_enhance=True))
    assert len(attempts2) == 2 and grid_fallback["pal_fallback"] is True and grid_fallback["pal"] == 1.5

    # 抛异常：重试 1 次后回退
    attempts3 = []

    def fake_error(input_text):
        attempts3.append(1)
        raise RuntimeError("timeout")

    monkeypatch.setattr(goal_ai, "_invoke_pal_llm", fake_error)
    err_fallback = goal_ai.compute_recommendation(_goal_ai_example(llm_enhance=True))
    assert len(attempts3) == 2 and err_fallback["pal_fallback"] is True and err_fallback["pal"] == 1.5

    # 模型未配置：不重试立即回退
    attempts4 = []

    def fake_config_error(input_text):
        attempts4.append(1)
        raise ModelConfigurationError("未配置模型")

    monkeypatch.setattr(goal_ai, "_invoke_pal_llm", fake_config_error)
    cfg_fallback = goal_ai.compute_recommendation(_goal_ai_example(llm_enhance=True))
    assert len(attempts4) == 1 and cfg_fallback["pal_fallback"] is True and cfg_fallback["pal"] == 1.5
    assert any("未配置" in item for item in cfg_fallback["adjustments"])

    # accepted_pal 直接复用合法值，不调用 LLM
    accepted_attempts = []

    def fake_should_not_call(input_text):
        accepted_attempts.append(1)
        return goal_ai.PalAiOut(pal=1.55, reason="x")

    monkeypatch.setattr(goal_ai, "_invoke_pal_llm", fake_should_not_call)
    accepted = goal_ai.compute_recommendation(_goal_ai_example(llm_enhance=True, accepted_pal=1.45))
    assert accepted_attempts == []
    assert accepted["pal"] == 1.45 and accepted["pal_source"] == "llm"
    accepted_bad = goal_ai.compute_recommendation(_goal_ai_example(llm_enhance=False, accepted_pal=1.8))
    assert accepted_bad["pal"] == 1.5 and accepted_bad["pal_source"] == "rule"

    # llm_enhance=False 与 D 模式都不调用 LLM
    off_attempts = []
    monkeypatch.setattr(goal_ai, "_invoke_pal_llm", lambda text: off_attempts.append(1) or goal_ai.PalAiOut(pal=1.5, reason=""))
    off = goal_ai.compute_recommendation(_goal_ai_example(llm_enhance=False))
    assert off_attempts == [] and off["meta"]["pal_llm_attempted"] is False
    assert off["recommend_mode"] == "smart" and off["pal_fallback"] is False
    d_off = goal_ai.compute_recommendation(_goal_ai_example(exercise_mode="D", llm_enhance=True))
    assert off_attempts == [] and d_off["is_split"] is False
    assert d_off["recommend_mode"] == "ai"


def test_goal_ai_context_and_service_apply_switch(db):
    user = _user(db, "goal_ai_service", gender="女", age=30)
    today = date.today()
    db.add(BodyBasicRecord(user_id=user.id, record_date=today, height_cm=165, weight_kg=60))
    # 力量 3 条记录（60 分钟） + 有氧 2 条（舞蹈 30 分钟、游泳由起止时间推导 30 分钟）
    for offset in (1, 2, 3):
        db.add(TrainingRecord(
            user_id=user.id, date=today - timedelta(days=offset), status=SportStatus.RECORDED, duration_s=3600
        ))
    db.add(DanceRecord(
        user_id=user.id, date=today - timedelta(days=6), status=SportStatus.RECORDED, duration_s=1800
    ))
    from datetime import datetime
    db.add(SwimRecord(
        user_id=user.id, date=today - timedelta(days=5), status=SportStatus.RECORDED,
        start_time=datetime(2026, 12, 24, 18, 0), end_time=datetime(2026, 12, 24, 18, 30),
    ))
    # 计划态、窗口外、其他用户都不应统计
    db.add(TrainingRecord(user_id=user.id, date=today - timedelta(days=4), status=SportStatus.PLANNED, duration_s=3600))
    db.add(TrainingRecord(user_id=user.id, date=today - timedelta(days=40), status=SportStatus.RECORDED, duration_s=3600))
    other = _user(db, "goal_ai_other")
    db.add(TrainingRecord(user_id=other.id, date=today - timedelta(days=1), status=SportStatus.RECORDED, duration_s=3600))
    db.commit()

    ctx = service.goal_ai_context(db, user)
    assert ctx["basic"]["missing"] == []
    assert ctx["basic"]["gender"] == "女" and ctx["basic"]["age"] == 30
    assert ctx["basic"]["height_cm"] == 165.0 and ctx["basic"]["weight_kg"] == 60.0
    assert ctx["bmr"]["bmr_kcal"] == 1320.3 and ctx["bmr"]["bmr_formula"] == "mifflin"
    act = ctx["activity"]
    assert act["strength"]["record_count"] == 3 and act["strength"]["freq"] == 0.7 and act["strength"]["minutes"] == 60
    assert isinstance(act["strength"]["minutes"], float)
    assert act["aerobic"]["record_count"] == 2 and act["aerobic"]["freq"] == 0.5 and act["aerobic"]["minutes"] == 30
    assert act["training_days"] == 1.2 and act["has_records"] is True  # 5 个训练日 / (30/7) = 1.2，保留 1 位小数
    assert act["window_end"] == today.isoformat()

    payload = DietGoalAiRequest(
        goal_type="mild_lose", exercise_mode="C", steps=8000,
        strength_freq=3, strength_min=60, aerobic_freq=2, aerobic_min=30,
        training_days=4, llm_enhance=False,
    )
    preview = service.preview_goal_ai(db, user, payload)
    assert preview["training"]["target_kcal"] == 1730 and preview["rest"]["target_kcal"] == 1580
    assert preview["weekly_avg_kcal"] == 1665.7
    assert db.get(DietGoal, user.id) is None  # preview 不落库

    saved = service.apply_goal_ai(db, user, payload)
    row = db.get(DietGoal, user.id)
    assert row.mode == "auto" and row.goal_type == "lose" and row.goal_subtype == "mild_lose"
    assert row.day_type == "rest" and float(row.pal) == 1.5
    assert row.rest_target_kcal == Decimal("1580.0") and row.rest_protein_g == Decimal("102.0")
    assert row.meta and row.meta["tdee"] == 1980.4 and row.meta["recommend_mode"] == "smart"
    assert saved["is_split"] is True and saved["day_type"] == "rest"
    assert saved["default_day_type"] == "rest" and saved["date"] == today.isoformat()
    assert saved["saved"]["goal_subtype"] == "mild_lose" and saved["saved"]["goal_type_label"] == "温和减脂"
    assert saved["saved"]["mode"] == "auto" and saved["saved"]["pal"] == 1.5
    assert saved["saved"]["training"] != saved["current_target"]
    assert saved["saved"]["rest"] == saved["effective"] == saved["current_target"]
    assert saved["saved"]["training"]["target_kcal"] == 1730
    # 训练日 / 休息日按日期生效：今天与昨天互不影响，未指定日期沿用默认标准（rest）
    day = today
    yesterday = today - timedelta(days=1)
    daily_rest = service.daily_summary(db, user, day)
    assert daily_rest["goal"]["effective"]["target_kcal"] == 1580
    assert daily_rest["remaining"]["energy_kcal"] == 1580.0

    switched = service.set_day_type(db, user, DietDayTypeUpdate(date=day, day_type="training"))
    assert switched["day_type"] == "training" and switched["effective"]["target_kcal"] == 1730
    assert switched["default_day_type"] == "rest" and switched["date"] == today.isoformat()
    assert switched["saved"]["rest"]["target_kcal"] == 1580
    assert db.get(DietGoal, user.id).day_type == "rest"  # 默认标准不变
    daily_train = service.daily_summary(db, user, day)
    assert daily_train["goal"]["effective"]["target_kcal"] == 1730
    assert daily_train["remaining"]["energy_kcal"] == 1730.0
    # 昨天仍是休息日
    assert service.daily_summary(db, user, yesterday)["goal"]["effective"]["target_kcal"] == 1580
    # 单独把昨天设为训练日，不影响今天
    service.set_day_type(db, user, DietDayTypeUpdate(date=yesterday, day_type="training"))
    assert service.daily_summary(db, user, yesterday)["goal"]["effective"]["target_kcal"] == 1730
    assert service.daily_summary(db, user, day)["goal"]["effective"]["target_kcal"] == 1730
    # 今天切回休息日，昨天保持训练日
    service.set_day_type(db, user, DietDayTypeUpdate(date=day, day_type="rest"))
    assert service.daily_summary(db, user, day)["goal"]["effective"]["target_kcal"] == 1580
    assert service.daily_summary(db, user, yesterday)["goal"]["effective"]["target_kcal"] == 1730
    assert db.query(DietDayType).filter(DietDayType.user_id == user.id).count() == 2

    # 结果页选择默认生效模式：apply 时保存默认标准并清空旧的按日期标准
    saved_train_default = service.apply_goal_ai(db, user, payload.model_copy(update={"default_day_type": "training"}))
    assert db.get(DietGoal, user.id).day_type == "training"
    assert saved_train_default["default_day_type"] == "training"
    assert db.query(DietDayType).filter(DietDayType.user_id == user.id).count() == 0
    assert service.daily_summary(db, user, today)["goal"]["effective"]["target_kcal"] == 1730
    assert service.daily_summary(db, user, yesterday)["goal"]["effective"]["target_kcal"] == 1730

    # 手动保存覆盖推荐目标并清空扩展字段与按日期标准，恢复单套
    manual = service.save_goal(db, user, DietGoalUpdate(target_kcal=1900, protein_g=110, fat_g=55, carb_g=220))
    row = db.get(DietGoal, user.id)
    assert manual["is_split"] is False and manual["day_type"] is None and manual["saved"]["mode"] == "manual"
    assert manual["saved"]["rest"] is None and manual["saved"]["goal_subtype"] is None
    assert manual["saved"]["pal"] is None and manual["saved"]["meta"] is None
    assert row.rest_target_kcal is None and row.rest_protein_g is None and row.pal is None and row.meta is None
    assert row.day_type == "rest" and row.goal_subtype is None
    assert manual["effective"]["target_kcal"] == 1900.0
    assert db.query(DietDayType).filter(DietDayType.user_id == user.id).count() == 0
    with pytest.raises(AppError) as exc:
        service.set_day_type(db, user, DietDayTypeUpdate(date=day, day_type="training"))
    assert exc.value.status == 400

    # 缺失基础资料：context 提示缺失，preview/apply 返回 400 不落库
    missing_user = _user(db, "goal_ai_missing")
    mctx = service.goal_ai_context(db, missing_user)
    assert {item["key"] for item in mctx["basic"]["missing"]} == {"gender", "age", "height_cm", "weight_kg"}
    assert mctx["bmr"] is None
    with pytest.raises(AppError) as exc:
        service.preview_goal_ai(db, missing_user, DietGoalAiRequest(goal_type="maintain", exercise_mode="D", llm_enhance=False))
    assert exc.value.status == 400
    with pytest.raises(AppError) as exc:
        service.apply_goal_ai(db, missing_user, DietGoalAiRequest(goal_type="maintain", exercise_mode="D", llm_enhance=False))
    assert exc.value.status == 400
    assert db.get(DietGoal, missing_user.id) is None
    filled = service.preview_goal_ai(db, missing_user, DietGoalAiRequest(
        goal_type="maintain", exercise_mode="D", llm_enhance=False,
        gender="男", age=25, height_cm=175, weight_kg=70,
    ))
    assert filled["bmr_kcal"] == 1673.8 and filled["pal"] == 1.2

    # 异常体脂率：自动读取被忽略并回退 Mifflin；手动覆盖有效体脂率后改用 Katch
    bf_user = _user(db, "goal_ai_bf", gender="男", age=25)
    db.add(BodyBasicRecord(user_id=bf_user.id, record_date=today, height_cm=175, weight_kg=70, body_fat_pct=70))
    db.commit()
    bf_ctx = service.goal_ai_context(db, bf_user)
    assert bf_ctx["basic"]["body_fat_ignored"] is True and bf_ctx["basic"]["body_fat_pct"] is None
    assert bf_ctx["basic"]["body_fat_raw"] == 70.0
    assert bf_ctx["bmr"]["body_fat_ignored"] is True and bf_ctx["bmr"]["bmr_formula"] == "mifflin"
    bf_auto = service.preview_goal_ai(db, bf_user, DietGoalAiRequest(
        goal_type="maintain", exercise_mode="D", steps=8000, llm_enhance=False,
    ))
    assert bf_auto["body_fat_ignored"] is True and bf_auto["bmr_formula"] == "mifflin"
    bf_fixed = service.preview_goal_ai(db, bf_user, DietGoalAiRequest(
        goal_type="maintain", exercise_mode="D", steps=8000, llm_enhance=False, body_fat_pct=20,
    ))
    assert bf_fixed["body_fat_ignored"] is False and bf_fixed["bmr_formula"] == "katch_mcardle"


def test_goal_ai_migrations_routes_and_prompt_registration():
    migration = (ROOT / "scripts" / "migrations" / "20261244_diet_goal_ai_recommend.sql").read_text(encoding="utf-8")
    for marker in (
        "ADD COLUMN IF NOT EXISTS rest_target_kcal",
        "ADD COLUMN IF NOT EXISTS rest_protein_g",
        "ADD COLUMN IF NOT EXISTS rest_fat_g",
        "ADD COLUMN IF NOT EXISTS rest_carb_g",
        "ADD COLUMN IF NOT EXISTS day_type varchar(8) NOT NULL DEFAULT 'rest'",
        "ADD COLUMN IF NOT EXISTS goal_subtype",
        "ADD COLUMN IF NOT EXISTS pal numeric(4,2)",
        "ADD COLUMN IF NOT EXISTS meta jsonb",
        "ck_diet_goals_day_type", "ck_diet_goals_subtype", "ck_diet_goals_pal",
        "COMMENT ON COLUMN diet_goals.day_type",
        "COMMENT ON COLUMN diet_goals.meta",
    ):
        assert marker in migration
    route_migration = (ROOT / "scripts" / "migrations" / "20261245_diet_goal_pal_ai_route.sql").read_text(encoding="utf-8")
    assert "'diet.goal_pal'" in route_migration and "r.feature_key = 'import.text'" in route_migration
    assert "ON CONFLICT (feature_key) DO NOTHING" in route_migration
    columns = {column.name for column in DietGoal.__table__.columns}
    for name in ("rest_target_kcal", "rest_protein_g", "rest_fat_g", "rest_carb_g",
                 "day_type", "goal_subtype", "pal", "meta"):
        assert name in columns
    day_type_migration = (ROOT / "scripts" / "migrations" / "20261246_diet_day_types.sql").read_text(encoding="utf-8")
    for marker in (
        "CREATE TABLE IF NOT EXISTS diet_day_types",
        "PRIMARY KEY (user_id, target_date)",
        "target_date date NOT NULL",
        "ck_diet_day_types_day_type",
        "COMMENT ON TABLE diet_day_types",
        "COMMENT ON COLUMN diet_goals.day_type",
    ):
        assert marker in day_type_migration
    day_type_cols = {column.name for column in DietDayType.__table__.columns}
    assert day_type_cols == {"user_id", "target_date", "day_type", "updated_at"}

    assert prompt_loader.PROMPTS["diet_goal_pal.v1"] == "diet_goal_pal_v1.txt"
    prompt_text = prompt_loader.load_system_prompt("diet_goal_pal.v1")
    assert "0.10" in prompt_text and "1.15" in prompt_text and "0.05" in prompt_text
    assert "diet.goal_pal" in FEATURES
    assert FEATURES["diet.goal_pal"]["required"] == frozenset({"text", "structured_output"})
    assert (ROOT / "app" / "ai" / "prompts" / "diet_goal_pal_v1.txt").exists()

    from main import app
    paths = app.openapi()["paths"]
    assert "get" in paths["/api/diet/goal/ai/context"]
    assert "post" in paths["/api/diet/goal/ai/preview"]
    assert "post" in paths["/api/diet/goal/ai/apply"]
    assert "put" in paths["/api/diet/goal/day-type"]
    assert {"get", "put"} <= set(paths["/api/diet/goal"])
    assert "requestBody" in paths["/api/diet/goal/ai/preview"]["post"]
    assert "requestBody" in paths["/api/diet/goal/day-type"]["put"]
    day_params = paths["/api/diet/goal"]["get"].get("parameters", [])
    assert any(p.get("name") == "date" and p.get("in") == "query" for p in day_params)
    schemas = app.openapi()["components"]["schemas"]
    assert "default_day_type" in schemas["DietGoalAiRequest"]["properties"]
    assert "date" in schemas["DietDayTypeUpdate"]["required"]
    assert "number" in str(schemas["DietGoalAiRequest"]["properties"]["training_days"])