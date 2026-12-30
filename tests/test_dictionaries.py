"""业务字典：种子、解析、改名不刷业务表、管理与引用保护。"""
import pytest

from app.core.exceptions import AppError
from app.modules.diet import search as diet_search
from app.modules.diet.models import DietFoodsLibrary
from app.modules.system.dictionaries import service as dict_service


def test_dictionary_seed_types_items_and_rename_keeps_food_relation(db):
    types = dict_service.list_types(db)
    keys = {item["type_key"] for item in types}
    assert {
        "diet.food_category",
        "diet.supplement_category",
        "diet.supplement_unit",
        "training.category",
        "training.popularity",
        "training.body_part",
        "training.movement_pattern",
        "knowledge.category",
    } <= keys

    tree = dict_service.tree(db, "diet.food_category")
    assert tree[0]["code"] == "staple_grains" and tree[0]["label"] == "主食谷薯"
    assert any(child["code"] == "rice_products" and child["label"] == "米及米制品" for child in tree[0]["children"])
    # 食物分类所有编码统一为英文 snake_case，展示名称仍为中文 label
    import re

    flat_codes = [node["code"] for node in tree] + [
        child["code"] for node in tree for child in node["children"]
    ]
    assert all(re.fullmatch(r"[a-z][a-z0-9_]*", code) for code in flat_codes)
    assert len(flat_codes) == len(set(flat_codes)) == 50

    # 模拟一条按稳定 code 存储的食物
    food = DietFoodsLibrary(
        owner_user_id=None,
        name="字典测试米饭",
        name_norm="字典测试米饭",
        english_name="",
        category_l1="staple_grains",
        category_l2="rice_products",
        source="custom",
    )
    db.add(food)
    db.commit()

    item = next(
        it
        for it in dict_service.list_items(db, "diet.food_category")
        if it["parent_code"] == "staple_grains" and it["code"] == "rice_products"
    )
    updated = dict_service.update_item(db, "diet.food_category", item["id"], {"label": "米饭面点"})
    assert updated["code"] == "rice_products" and updated["label"] == "米饭面点"

    # 筛选兼容中文 label，展示名称实时来自字典，code 保持英文稳定值
    result = diet_search.browse_foods(db, 1, category_l1="staple_grains", category_l2="rice_products", page_size=100)
    matched = next(row for row in result["list"] if row["name"] == "字典测试米饭")
    assert matched["category_l1"] == "主食谷薯"
    assert matched["category_l2"] == "米饭面点"
    assert matched["category_l1_code"] == "staple_grains"
    assert matched["category_l2_code"] == "rice_products"


def test_dictionary_crud_validation_and_delete_protection(db):
    # 支持新增大类（不选所属大类）
    new_root = dict_service.create_item(
        db, "diet.food_category", {"code": "test_drink", "label": "测试饮品类"}
    )
    assert new_root["parent_code"] is None and new_root["locked"] is False
    assert dict_service.delete_item(db, "diet.food_category", new_root["id"])["ok"] is True

    # 新增二级分类
    created = dict_service.create_item(
        db,
        "diet.food_category",
        {"code": "test_snack", "label": "测试零食", "parent_code": "snacks_desserts", "sort_order": 99},
    )
    assert created["parent_code"] == "snacks_desserts" and created["locked"] is False

    # 重复编码 / 重复名称 / 非法编码
    with pytest.raises(AppError) as exc:
        dict_service.create_item(
            db, "diet.food_category", {"code": "test_snack", "label": "另一个", "parent_code": "snacks_desserts"}
        )
    assert exc.value.status == 409
    with pytest.raises(AppError) as exc:
        dict_service.create_item(db, "diet.food_category", {"code": "bad code", "label": "坏", "parent_code": "snacks_desserts"})
    assert exc.value.status == 400
    # 编码创建后不可改
    with pytest.raises(AppError) as exc:
        dict_service.update_item(db, "diet.food_category", created["id"], {"code": "changed"})
    assert exc.value.status == 400

    # 自定义项可停用、可删除
    disabled = dict_service.update_item(db, "diet.food_category", created["id"], {"enabled": False})
    assert disabled["enabled"] is False
    assert dict_service.resolve_code(db, "diet.food_category", "test_snack", parent_code="snacks_desserts") is None
    assert (
        dict_service.resolve_code(
            db, "diet.food_category", "test_snack", parent_code="snacks_desserts", allow_disabled=True
        )
        == "test_snack"
    )
    assert dict_service.delete_item(db, "diet.food_category", created["id"])["ok"] is True

    # 系统内置项不可删除
    locked = next(it for it in dict_service.list_items(db, "diet.food_category") if it["code"] == "beverages")
    with pytest.raises(AppError) as exc:
        dict_service.delete_item(db, "diet.food_category", locked["id"])
    assert exc.value.status == 403


def test_food_category_english_code_migration_sql():
    from pathlib import Path

    sql = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "migrations"
        / "20261248_diet_food_category_english_codes.sql"
    ).read_text(encoding="utf-8")
    # 子类 41 条 + 大类 9 条 + 食物库映射 41 条
    assert sql.count("('主食谷薯', '米及米制品'") == 2
    assert "('饮品', '酒类', 'beverages', 'alcoholic_drinks')" in sql
    assert "('其他', '其他', 'other', 'miscellaneous')" in sql
    assert "SET code = mapping.l2_new" in sql and "SET code = mapping.l1_new" in sql
    assert "UPDATE diet_foods_library AS food" in sql
    assert "AND child.parent_id = parent.id" in sql


def test_dictionary_unit_drives_supplement_validation(db):
    created = dict_service.create_item(
        db, "diet.supplement_unit", {"code": "滴", "label": "滴", "sort_order": 99}
    )
    assert created["code"] == "滴"
    options = dict_service.options(db, "diet.supplement_unit")
    assert any(o["value"] == "滴" and o["label"] == "滴" for o in options)


def test_training_popularity_dictionary_seed_rename_and_delete_protection(db):
    from app.modules.training_library.models import TrainingLibraryItem

    options = dict_service.options(db, "training.popularity")
    assert [(o["value"], o["label"]) for o in options] == [
        ("3_star", "★★★ 最主流"),
        ("2_star", "★★ 常见"),
        ("1_star", "★ 小众"),
    ]
    three = next(it for it in dict_service.list_items(db, "training.popularity") if it["code"] == "3_star")
    assert three["extra"] == {"stars": 3} and three["locked"] is True

    # 字典项改名即时反映在动作常用程度展示上（业务表仍存 code）
    renamed = dict_service.update_item(db, "training.popularity", three["id"], {"label": "三星主流"})
    assert renamed["label"] == "三星主流"
    assert dict_service.get_label(db, "training.popularity", "3_star") == "三星主流"

    # 自定义常用程度项被官方动作引用时不可删除
    custom = dict_service.create_item(
        db, "training.popularity", {"code": "test_pop", "label": "测试档", "sort_order": 99}
    )
    db.add(
        TrainingLibraryItem(
            owner_user_id=None,
            name="字典常用程度测试动作",
            category="力量",
            popularity="test_pop",
            body_part="胸",
            source="official",
        )
    )
    db.commit()
    with pytest.raises(AppError) as exc:
        dict_service.delete_item(db, "training.popularity", custom["id"])
    assert exc.value.status == 409
    # 系统内置项（即使无引用）由 locked 保护，只能停用
    one = next(it for it in dict_service.list_items(db, "training.popularity") if it["code"] == "1_star")
    with pytest.raises(AppError) as exc:
        dict_service.delete_item(db, "training.popularity", one["id"])
    assert exc.value.status == 403