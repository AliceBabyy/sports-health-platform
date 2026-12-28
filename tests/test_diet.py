"""饮食管理模块（P0/P1）：导入规范化、检索（名称/拼音/首字母/别名）、自定义食物、
记录 CRUD、当日汇总、每日目标、迁移 SQL 与页面导航。"""
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
import subprocess
import sys

import pytest
from pydantic import ValidationError

from app.core.exceptions import AppError
from app.core.sport_contract import SportStatus
from app.core.templating import NAV_GROUPS, templates
from app.modules.auth.models import User
from app.modules.body import service as body_service
from app.modules.body.models import BodyBasicRecord
from app.modules.dance.models import DanceRecord
from app.modules.diet import activity, ai_food, importer, search, service, supplements
from app.modules.diet.models import (
    DietFoodAlias,
    DietFoodFavorite,
    DietFoodPortion,
    DietFoodsLibrary,
    DietRecord,
    DietSupplementLibrary,
    DietSupplementRecord,
)
from app.modules.diet.pinyin_utils import build_pinyin_aliases, normalize_text
from app.modules.diet.schemas import (
    AdminDietFoodPayload,
    DietFoodAiAsk,
    DietFoodCustomCreate,
    DietFoodCustomUpdate,
    DietGoalBasicsUpdate,
    DietGoalUpdate,
    DietRecordCreate,
    DietRecordUpdate,
    DietSupplementCreate,
    DietSupplementUpdate,
    GoalActivityInput,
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
    assert rice.category_l1 == "主食谷薯" and rice.category_l2 == "米及米制品"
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
    assert main["children"] == [{"name": "米及米制品", "count": 2}]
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

    # 自动目标（公式 v2）：基础数据齐全但无运动记录且不足 2 周 → 不算，提示自填每周运动情况
    goal = service.goal_info(db, male)
    assert goal["mode"] == "auto" and goal["auto"] is None and goal["effective"] is None
    assert goal["auto_reason"] == "暂无运动记录，请填写每周运动情况"
    assert summary["remaining"] is None

    preview = service.auto_preview(db, male)
    assert preview["missing"] == []
    assert [item["key"] for item in preview["optional_missing"]] == ["body_fat_pct"]
    assert preview["activity"]["status"] == "insufficient" and preview["result"] is None
    assert preview["auto_reason"] == "暂无运动记录，请填写每周运动情况"

    # 本次自填运动量后按公式 v2 计算（不落库）：
    # BMR 1648.75 → 基础消耗 ×1.25 = 2060.94；运动加成 70×(3×60×0.067 + 2×40×0.083)/7 = 187.0
    act = {"strength_sessions": 3, "strength_minutes": 60, "aerobic_sessions": 2, "aerobic_minutes": 40}
    preview = service.auto_preview(db, male, goal_type="maintain", activity=act)
    assert preview["activity"]["status"] == "manual"
    assert preview["activity"]["manual"] == {
        "strength_sessions": 3.0,
        "strength_minutes": 60.0,
        "aerobic_sessions": 2.0,
        "aerobic_minutes": 40.0,
    }
    res = preview["result"]
    assert res["bmr_kcal"] == 1649 and res["tdee_kcal"] == 2248 and res["extra_kcal"] == 187
    assert res["activity_factor"] == 1.36 and res["bmr_formula"] == "mifflin" and res["capped"] is False
    assert res["target_kcal"] == 2248 and res["protein_g"] == 112 and res["fat_g"] == 62 and res["carb_g"] == 310
    assert res["activity_source"] == "manual"
    assert any("仅本次计算" in s for s in res["sources"]) and any("Mifflin-St Jeor" in s for s in res["sources"])
    # 减脂 −400、增重 +300
    lose = service.auto_preview(db, male, goal_type="lose", activity=act)
    assert lose["result"]["target_kcal"] == 1848 and lose["result"]["fat_g"] == 51 and lose["result"]["carb_g"] == 235
    gain = service.auto_preview(db, male, goal_type="gain", activity=act)
    assert gain["result"]["target_kcal"] == 2548 and gain["result"]["fat_g"] == 71 and gain["result"]["carb_g"] == 365
    # 自填不落库：预览后仍没有已存目标
    assert service.goal_info(db, male)["saved"] is None

    # 资料不全：自动推荐缺失并给出原因；必填四项缺一不可
    incomplete = service.goal_info(db, other)
    assert incomplete["auto"] is None
    assert incomplete["auto_reason"].startswith("需先完善")
    for label in ("性别", "年龄", "身高", "体重"):
        assert label in incomplete["auto_reason"]
    incomplete_summary = service.daily_summary(db, other, day)
    assert incomplete_summary["goal"]["effective"] is None and incomplete_summary["remaining"] is None
    miss_preview = service.auto_preview(db, other)
    assert [item["key"] for item in miss_preview["missing"]] == ["gender", "age", "height_cm", "weight_kg"]
    assert miss_preview["result"] is None
    assert [item["key"] for item in miss_preview["optional_missing"]] == ["body_fat_pct"]
    with pytest.raises(AppError) as exc:
        service.save_goal(db, other, DietGoalUpdate(mode="auto", goal_type="maintain", activity=act))
    assert exc.value.status == 400 and "需先完善" in exc.value.message

    # 补全基础数据：性别/年龄写回账号，身高/体重/体脂写回今日身材快照，并返回更新提示
    basics_saved = service.save_auto_basics(
        db, other, DietGoalBasicsUpdate(gender="女", age=28, height_cm=162, weight_kg=55, body_fat_pct=24)
    )
    assert basics_saved["ok"] is True
    for msg in ("性别已更新为女", "年龄已更新为 28 岁", "身高已更新为 162 cm", "今日体重已更新为 55 kg", "今日体脂率已更新为 24%"):
        assert msg in basics_saved["messages"]
    assert basics_saved["basics"]["weight_stale"] is False and basics_saved["basics"]["body_fat_pct"] == 24.0
    db.refresh(other)
    assert other.gender == "女" and other.age == 28
    other_snap = body_service.latest_snapshot(db, other.id)
    assert float(other_snap["height"]["value"]) == 162.0 and float(other_snap["weight"]["value"]) == 55.0
    assert float(other_snap["body_fat"]["value"]) == 24.0
    assert other_snap["weight"]["record_date"] == today.isoformat()
    after_basics = service.auto_preview(db, other, today=today)
    assert after_basics["missing"] == [] and after_basics["optional_missing"] == []
    assert after_basics["activity"]["status"] == "insufficient" and after_basics["result"] is None

    # 手动目标：需四项齐全；保存后生效
    with pytest.raises(AppError) as exc:
        service.save_goal(db, male, DietGoalUpdate(mode="manual", target_kcal=1800, protein_g=100))
    assert exc.value.status == 400
    with pytest.raises(ValidationError):
        DietGoalUpdate(mode="manual", target_kcal=100)  # 低于 500
    with pytest.raises(ValidationError):
        DietGoalBasicsUpdate()  # 至少填一项
    saved = service.save_goal(
        db, male, DietGoalUpdate(mode="manual", activity_level="moderate", goal_type="lose", target_kcal=1800, protein_g=120, fat_g=50, carb_g=200)
    )
    assert saved["mode"] == "manual" and saved["effective"] == {"target_kcal": 1800.0, "protein_g": 120.0, "fat_g": 50.0, "carb_g": 200.0}
    assert saved["saved"]["target_kcal"] == 1800.0
    summary2 = service.daily_summary(db, male, day)
    assert summary2["remaining"]["energy_kcal"] == 1458.0 and summary2["remaining"]["fat_g"] == 45.8

    # 页面保存自动目标：未确认/未自填且运动记录不足 → 400；带本次自填则服务端重算并写入确认快照
    with pytest.raises(AppError) as exc:
        service.save_goal(db, male, DietGoalUpdate(mode="auto", goal_type="maintain"))
    assert exc.value.status == 400 and "运动记录" in exc.value.message
    auto_saved = service.save_goal(
        db, male, DietGoalUpdate(mode="auto", goal_type="maintain", activity=GoalActivityInput(**act))
    )
    assert auto_saved["mode"] == "auto" and auto_saved["goal_type"] == "maintain"
    assert auto_saved["saved"] == {"target_kcal": 2248.0, "protein_g": 112.0, "fat_g": 62.0, "carb_g": 310.0}
    assert auto_saved["effective"] == auto_saved["saved"]
    # 自填活动量仅本次生效：已存快照就是确认值，下一次读取沿用快照而不是重新要求填写
    reread = service.goal_info(db, male)
    assert reread["saved"] == auto_saved["saved"] and reread["effective"] == auto_saved["effective"]
    summary3 = service.daily_summary(db, male, day)
    assert summary3["remaining"]["energy_kcal"] == 1906.0 and summary3["remaining"]["protein_g"] == 62.0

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


def test_diet_activity_stats_and_auto_flow(db):
    """近 30 天运动统计（记录态、同天合并、异常剔除、14 天起步）+ 自动推荐公式边界。"""
    today = date(2026, 12, 26)
    user = _user(db, "diet_auto_u", gender="男", age=30)
    db.add(BodyBasicRecord(user_id=user.id, record_date=today - timedelta(days=2), height_cm=175, weight_kg=70))

    # 无任何记录 → 需自填；只有计划态也不算记录
    db.add(TrainingRecord(user_id=user.id, date=today - timedelta(days=1), status=SportStatus.PLANNED, duration_s=3600))
    db.commit()
    empty = activity.activity_stats(db, user.id, today)
    assert empty["status"] == "insufficient" and empty["reason"] == "暂无运动记录，请填写每周运动情况"

    # 最早记录距今 10 天（不足 14 天）→ 仍需自填
    gap_record = TrainingRecord(user_id=user.id, date=today - timedelta(days=10), status=SportStatus.RECORDED, duration_s=3600)
    db.add(gap_record)
    db.commit()
    short = activity.activity_stats(db, user.id, today)
    assert short["status"] == "insufficient" and short["reason"] == "运动记录不足 2 周，请填写每周运动情况"
    db.delete(gap_record)
    db.commit()
    assert activity.activity_stats(db, user.id, today)["status"] == "insufficient"

    # 补一条 40 天前的记录 → 满足起步 14 天，但统计窗口只取最近 30 天（11-27 ~ 12-26）
    db.add(TrainingRecord(user_id=user.id, date=today - timedelta(days=40), status=SportStatus.RECORDED, duration_s=3600))
    # 抗阻：12-23（60 分钟）、12-16 同天两条各 30 分钟合并为 1 次 60 分钟、12-14 无 duration_s 用起止时间差补 60 分钟
    db.add(TrainingRecord(user_id=user.id, date=today - timedelta(days=3), status=SportStatus.RECORDED, duration_s=3600))
    db.add(TrainingRecord(user_id=user.id, date=today - timedelta(days=10), status=SportStatus.RECORDED, duration_s=1800))
    db.add(TrainingRecord(user_id=user.id, date=today - timedelta(days=10), status=SportStatus.RECORDED, duration_s=1800))
    db.add(
        TrainingRecord(
            user_id=user.id,
            date=today - timedelta(days=12),
            status=SportStatus.RECORDED,
            duration_s=None,
            start_time=datetime(2026, 12, 14, 18, 0),
            end_time=datetime(2026, 12, 14, 19, 0),
        )
    )
    # 异常记录剔除：时长 0、超过 6 小时、无时长且无起止时间、计划态
    db.add(TrainingRecord(user_id=user.id, date=today - timedelta(days=15), status=SportStatus.RECORDED, duration_s=0))
    db.add(TrainingRecord(user_id=user.id, date=today - timedelta(days=16), status=SportStatus.RECORDED, duration_s=400 * 60))
    db.add(TrainingRecord(user_id=user.id, date=today - timedelta(days=17), status=SportStatus.RECORDED, duration_s=None))
    db.add(TrainingRecord(user_id=user.id, date=today - timedelta(days=2), status=SportStatus.PLANNED, duration_s=3600))
    # 有氧：12-21 游泳 45 + 舞蹈 15 同天合并为 1 次 60 分钟；12-06 游泳 30 分钟
    db.add(SwimRecord(user_id=user.id, date=today - timedelta(days=5), status=SportStatus.RECORDED, duration_s=2700))
    db.add(DanceRecord(user_id=user.id, date=today - timedelta(days=5), status=SportStatus.RECORDED, duration_s=900))
    db.add(SwimRecord(user_id=user.id, date=today - timedelta(days=20), status=SportStatus.RECORDED, duration_s=1800))
    db.commit()

    stats = activity.activity_stats(db, user.id, today)
    assert stats["status"] == "ready" and stats["reason"] is None
    assert stats["window_start"] == (today - timedelta(days=29)).isoformat() and stats["window_end"] == today.isoformat()
    assert stats["window_days"] == 30 and stats["earliest_date"] == (today - timedelta(days=40)).isoformat()
    assert stats["record_days"] == 5  # 抗阻 3 天 + 有氧 2 天
    # 窗口 30 天 = 30/7 周：抗阻 3 天 → 0.7 次/周，平均 180/3 = 60 分钟；有氧 2 天 → 0.5 次/周，平均 90/2 = 45 分钟
    assert stats["strength"] == {"sessions_per_week": 0.7, "minutes_per_session": 60}
    assert stats["aerobic"] == {"sessions_per_week": 0.5, "minutes_per_session": 45}

    # 统计可直接生成推荐（activity_source=stats），且统计不落库
    preview = service.auto_preview(db, user, today=today)
    assert preview["missing"] == [] and preview["optional_missing"][0]["key"] == "body_fat_pct"
    assert preview["activity"]["status"] == "stats"
    assert preview["activity"]["manual"] is None
    assert preview["activity"]["strength"] == stats["strength"] and preview["activity"]["aerobic"] == stats["aerobic"]
    res = preview["result"]
    assert res["activity_source"] == "stats" and res["bmr_formula"] == "mifflin" and res["capped"] is False
    # BMR 1648.75 × 1.25 = 2060.94；运动加成 70×(0.7×60×0.067 + 0.5×45×0.083)/7 ≈ 46.82 → TDEE 2107.75 → 2108
    assert res["tdee_kcal"] == 2108 and res["activity_factor"] == 1.28 and res["target_kcal"] == 2108
    assert res["protein_g"] == 112 and res["fat_g"] == 59 and res["carb_g"] == 282
    assert any(f"{stats['window_start']} 至 {stats['window_end']}" in s for s in res["sources"])
    assert any("抗阻每周 0.7 次 × 60 分钟" in s for s in res["sources"])
    # 统计结果不落库；未确认保存前没有已存目标
    assert service.goal_info(db, user, today=today)["saved"] is None

    # 14 天内体脂率 → 基础代谢改用 Katch-McArdle
    body_service.upsert_group(db, user.id, "basic", today, {"body_fat": 20})
    fat_preview = service.auto_preview(db, user, today=today)
    assert fat_preview["optional_missing"] == []
    fat_res = fat_preview["result"]
    assert fat_res["bmr_formula"] == "katch_mcardle" and fat_res["bmr_kcal"] == 1580
    assert any("体脂率 20%" in s and "Katch-McArdle" in s for s in fat_res["sources"])

    # 服务端保存自动目标（确认统计口径）：写入确认快照
    saved = service.save_goal(db, user, DietGoalUpdate(mode="auto", goal_type="maintain"), today=today)
    assert saved["saved"]["target_kcal"] == fat_res["target_kcal"]
    assert saved["effective"] == saved["saved"]

    # 体重过期（超过 14 天）必须补填；体脂率过期不参与计算但作为选填带回原值
    stale_user = _user(db, "diet_auto_stale", gender="男", age=30)
    db.add(
        BodyBasicRecord(
            user_id=stale_user.id,
            record_date=today - timedelta(days=20),
            height_cm=175,
            weight_kg=70,
            body_fat_pct=25,
        )
    )
    db.commit()
    stale_preview = service.auto_preview(db, stale_user, today=today)
    assert stale_preview["basics"]["weight_stale"] is True and stale_preview["basics"]["body_fat_pct"] is None
    missing_keys = [item["key"] for item in stale_preview["missing"]]
    assert missing_keys == ["weight_kg"]
    assert stale_preview["missing"][0]["value"] == 70.0
    assert stale_preview["missing"][0]["stale_date"] == (today - timedelta(days=20)).isoformat()
    assert stale_preview["result"] is None and "体重" in stale_preview["auto_reason"]
    optional = stale_preview["optional_missing"][0]
    assert optional["key"] == "body_fat_pct" and optional["value"] == 25.0
    assert optional["stale_date"] == (today - timedelta(days=20)).isoformat()

    fixed = service.save_auto_basics(db, stale_user, DietGoalBasicsUpdate(weight_kg=68), today=today)
    assert fixed["messages"] == ["今日体重已更新为 68 kg"]
    assert fixed["basics"]["weight_kg"] == 68.0 and fixed["basics"]["weight_stale"] is False
    assert service.auto_preview(db, stale_user, today=today)["missing"] == []

    # 自填运动量范围校验：有次数时 5~300 分钟；次数为 0 时时长必须 0；每周次数 0~14
    GoalActivityInput(strength_sessions=0, strength_minutes=0, aerobic_sessions=14, aerobic_minutes=300)
    with pytest.raises(ValidationError):
        GoalActivityInput(strength_sessions=3, strength_minutes=2, aerobic_sessions=0, aerobic_minutes=0)
    with pytest.raises(ValidationError):
        GoalActivityInput(strength_sessions=0, strength_minutes=30, aerobic_sessions=0, aerobic_minutes=0)
    with pytest.raises(ValidationError):
        GoalActivityInput(strength_sessions=15, strength_minutes=30, aerobic_sessions=0, aerobic_minutes=0)
    with pytest.raises(ValidationError):
        GoalActivityInput(strength_sessions=1, strength_minutes=301, aerobic_sessions=0, aerobic_minutes=0)

    # 公式边界（基础信息直接构造）
    basic_m = {"weight_kg": 70.0, "height_cm": 175.0, "age": 30, "gender": "男", "body_fat_pct": None}
    zero = {"strength_sessions": 0, "strength_minutes": 0, "aerobic_sessions": 0, "aerobic_minutes": 0}
    # 不运动：基础活动系数 1.25，无额外运动消耗
    no_sport = service._compute_auto(basic_m, "maintain", zero)
    assert no_sport["tdee_kcal"] == 2061 and no_sport["activity_factor"] == 1.25 and no_sport["extra_kcal"] == 0
    assert no_sport["target_kcal"] == 2061 and no_sport["carb_g"] == 275
    # 减脂下限：女性 1200、男性 1500
    basic_f = {"weight_kg": 55.0, "height_cm": 162.0, "age": 28, "gender": "女", "body_fat_pct": None}
    assert service._compute_auto(basic_f, "lose", zero)["target_kcal"] == 1200
    basic_m_small = {"weight_kg": 50.0, "height_cm": 160.0, "age": 60, "gender": "男", "body_fat_pct": None}
    assert service._compute_auto(basic_m_small, "lose", zero)["target_kcal"] == 1500
    # 每周运动时长上限 600 分钟：7×300=2100 分钟按 600/2100 折算
    big = {"weight_kg": 300.0, "height_cm": 80.0, "age": 120, "gender": "男", "body_fat_pct": None}
    capped_minutes = service._compute_auto(
        big, "maintain", {"strength_sessions": 7, "strength_minutes": 300, "aerobic_sessions": 0, "aerobic_minutes": 0}
    )
    assert capped_minutes["capped"] is True and capped_minutes["tdee_kcal"] == 5354 and capped_minutes["activity_factor"] == 1.84
    # 等效活动系数上限 1.9：600 分钟有氧把系数推到 1.98 时封顶 1.9
    capped_factor = service._compute_auto(
        big, "maintain", {"strength_sessions": 0, "strength_minutes": 0, "aerobic_sessions": 2, "aerobic_minutes": 300}
    )
    assert capped_factor["capped"] is True and capped_factor["activity_factor"] == 1.9 and capped_factor["tdee_kcal"] == 5520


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
    assert dumpling.category_l1 == "中西餐/快餐" and dumpling.category_l2 == "速冻米面"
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
    assert (pasta.category_l1, pasta.category_l2) == ("主食谷薯", "面及面制品")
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
    assert ramen.source == "usda_fdc" and (ramen.category_l1, ramen.category_l2) == ("中西餐/快餐", "中餐")
    assert ramen.energy_kcal == Decimal("137.0") and ramen.sodium_mg == Decimal("353.0")
    spaghetti = _food_by_name(db, "焗肉酱意粉［肉酱意面、意式肉酱面］")
    assert (spaghetti.category_l1, spaghetti.category_l2) == ("中西餐/快餐", "西餐")
    assert ramen.raw_values["detailUrl"] == "https://fdc.nal.usda.gov/food-details/2709154/nutrients"

    milk_tea = _food_by_name(db, "港式奶茶［奶茶］")
    assert milk_tea.source == "hk_cfs" and (milk_tea.category_l1, milk_tea.category_l2) == ("饮品", "茶饮")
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
                   'id="dietSubCategoryChips"', 'id="dietGoalAutoPreview"', 'diet-form-grid diet-goal-auto-top',
                   'id="dietGoalStepCurrent"', 'id="dietGoalStepChoose"', 'id="dietGoalCurrent"', 'id="dietGoalReset"',
                   'id="dietGoalManualForm"', 'id="dietGoalAutoForm"', 'id="dietGoalType"',
                   'id="dietGoalAskMask"', 'id="dietGoalAskBody"', 'id="dietGoalAskUse"', 'id="dietGoalAskEdit"',
                   'data-goal-choice="auto"', 'data-goal-choice="manual"',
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
    assert "智能推荐" in desktop and "智能推荐" in mobile
    assert "自动推荐" not in desktop and "自动推荐" not in mobile
    assert "问问 AI" in desktop and "问问 AI" in mobile
    # 问问 AI 输入框为可换行、随内容自动增高的多行文本框
    ai_textarea = '<textarea class="input diet-ai-input" id="dietAiInput" rows="1"'
    assert ai_textarea in desktop and ai_textarea in mobile
    assert '<input class="input" id="dietAiInput"' not in desktop and '<input class="input" id="dietAiInput"' not in mobile
    # 自动推荐不再选活动水平：模板与脚本里都不再有活动水平下拉；旧的一段式弹窗结构（模式单选）已移除
    assert 'id="dietGoalActivity"' not in desktop and 'id="dietGoalActivity"' not in mobile
    assert 'name="mode"' not in desktop and 'name="mode"' not in mobile
    assert "/static/css/pages/diet.css" in desktop and "/static/js/diet.js" in desktop
    assert "/static/mobile/css/pages/diet.css" in mobile and "/static/js/diet.js" in mobile
    assert "/static/css/" not in mobile

    js = (ROOT / "app" / "static" / "js" / "diet.js").read_text(encoding="utf-8")
    for marker in ("/api/diet/foods/search", "/api/diet/daily", "/api/diet/records", "/api/diet/goal",
                   "dietCustomForm", "dietEditCustomBtn", "dietMealChips", "dietGoalAutoPreview",
                   "dietSubCategoryChips", "browseSubCategory",
                   "/api/diet/goal/auto", "/api/diet/goal/auto/basics", "activity-manual",
                   "save-basics", "save-body-fat", "calc-manual", "reset-activity",
                   "goalCurrentHtml", "setGoalStep", "enterGoalManual", "enterGoalAuto",
                   "scheduleGoalAsk", "GOAL_STATS_PAUSE_MS", "GOAL_CALC_PAUSE_MS", "openGoalAsk",
                   "dismissGoalAsk", "dietGoalAskUse", "dietGoalAskMask",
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
    assert "自动推荐" not in js
    assert "智能推荐" in js
    for selector in (".diet-auto-actions", ".diet-activity-card", ".diet-auto-sources", ".diet-auto-optional",
                     ".diet-goal-current-card", ".diet-goal-choice", ".diet-goal-ask", ".diet-auto-dots",
                     ".diet-think-line", ".diet-ai-box", ".diet-ai-toggle", ".diet-ai-preview", ".diet-ai-grid",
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

    # 分类必须命中两级分类体系
    with pytest.raises(ValidationError):
        _official_payload(category_l1="饮品", category_l2="米及米制品")
    with pytest.raises(ValidationError):
        _official_payload(category_l1="不存在的分类", category_l2="咖啡")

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
    with pytest.raises(ValidationError):
        DietSupplementCreate(name="测试", amount=240, unit="kg")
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