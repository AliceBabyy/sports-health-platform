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
        "training.body_part",
        "training.movement_pattern",
        "knowledge.category",
    } <= keys

    tree = dict_service.tree(db, "diet.food_category")
    assert tree[0]["code"] == "主食谷薯"
    assert any(child["code"] == "米及米制品" for child in tree[0]["children"])

    # 模拟一条按稳定 code 存储的食物
    food = DietFoodsLibrary(
        owner_user_id=None,
        name="字典测试米饭",
        name_norm="字典测试米饭",
        english_name="",
        category_l1="主食谷薯",
        category_l2="米及米制品",
        source="custom",
    )
    db.add(food)
    db.commit()

    item = next(
        it
        for it in dict_service.list_items(db, "diet.food_category")
        if it["parent_code"] == "主食谷薯" and it["code"] == "米及米制品"
    )
    updated = dict_service.update_item(db, "diet.food_category", item["id"], {"label": "米饭面点"})
    assert updated["code"] == "米及米制品" and updated["label"] == "米饭面点"

    # 找到该小类所属大类的编码用于筛选，并验证展示名称实时来自字典
    result = diet_search.browse_foods(db, 1, category_l1="主食谷薯", category_l2="米及米制品", page_size=100)
    matched = next(row for row in result["list"] if row["name"] == "字典测试米饭")
    assert matched["category_l1"] == "主食谷薯"
    assert matched["category_l2"] == "米饭面点"
    assert matched["category_l2_code"] == "米及米制品"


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
        {"code": "test_snack", "label": "测试零食", "parent_code": "零食甜点", "sort_order": 99},
    )
    assert created["parent_code"] == "零食甜点" and created["locked"] is False

    # 重复编码 / 重复名称 / 非法编码
    with pytest.raises(AppError) as exc:
        dict_service.create_item(
            db, "diet.food_category", {"code": "test_snack", "label": "另一个", "parent_code": "零食甜点"}
        )
    assert exc.value.status == 409
    with pytest.raises(AppError) as exc:
        dict_service.create_item(db, "diet.food_category", {"code": "bad code", "label": "坏", "parent_code": "零食甜点"})
    assert exc.value.status == 400
    # 编码创建后不可改
    with pytest.raises(AppError) as exc:
        dict_service.update_item(db, "diet.food_category", created["id"], {"code": "changed"})
    assert exc.value.status == 400

    # 自定义项可停用、可删除
    disabled = dict_service.update_item(db, "diet.food_category", created["id"], {"enabled": False})
    assert disabled["enabled"] is False
    assert dict_service.resolve_code(db, "diet.food_category", "test_snack", parent_code="零食甜点") is None
    assert (
        dict_service.resolve_code(
            db, "diet.food_category", "test_snack", parent_code="零食甜点", allow_disabled=True
        )
        == "test_snack"
    )
    assert dict_service.delete_item(db, "diet.food_category", created["id"])["ok"] is True

    # 系统内置项不可删除
    locked = next(it for it in dict_service.list_items(db, "diet.food_category") if it["code"] == "饮品")
    with pytest.raises(AppError) as exc:
        dict_service.delete_item(db, "diet.food_category", locked["id"])
    assert exc.value.status == 403


def test_dictionary_unit_drives_supplement_validation(db):
    created = dict_service.create_item(
        db, "diet.supplement_unit", {"code": "滴", "label": "滴", "sort_order": 99}
    )
    assert created["code"] == "滴"
    options = dict_service.options(db, "diet.supplement_unit")
    assert any(o["value"] == "滴" and o["label"] == "滴" for o in options)