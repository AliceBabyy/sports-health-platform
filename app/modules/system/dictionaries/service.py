"""业务字典统一服务：幂等种子、查询解析、校验与管理端维护。"""
from __future__ import annotations

import re

from sqlalchemy.orm import Session

from app.core.exceptions import AppError

from .models import DictItem, DictType
from .registry import SPEC_MAP, SPECS, DictTypeSpec

_CODE_RE = re.compile(r"^[0-9A-Za-z_.\-\u4e00-\u9fff]+$")


def _spec(type_key: str) -> DictTypeSpec:
    spec = SPEC_MAP.get((type_key or "").strip())
    if not spec:
        raise AppError(404, "字典类型不存在")
    return spec


def _item_dict(row: DictItem, parent_code: str | None = None) -> dict:
    return {
        "id": row.id,
        "code": row.code,
        "label": row.label,
        "name": row.label,
        "parent_id": row.parent_id,
        "parent_code": parent_code,
        "sort_order": row.sort_order,
        "enabled": bool(row.enabled),
        "locked": bool(row.locked),
        "extra": row.extra or {},
    }


def ensure_seeded(db: Session, *, commit: bool = True) -> None:
    """按注册表幂等补齐字典类型与初始项。"""
    changed = False
    for spec in SPECS:
        dict_type = db.query(DictType).filter(DictType.type_key == spec.key).first()
        if not dict_type:
            dict_type = DictType(
                type_key=spec.key,
                name=spec.name,
                description=spec.description,
                hierarchical=spec.hierarchical,
                max_depth=spec.max_depth,
            )
            db.add(dict_type)
            db.flush()
            changed = True
        rows = db.query(DictItem).filter(DictItem.type_id == dict_type.id).all()
        by_code: dict[tuple[int, str], DictItem] = {}
        for row in rows:
            by_code.setdefault((row.parent_id, row.code), row)
        root_by_code = {row.code: row for row in rows if row.parent_id == 0}
        for seed in spec.items:
            parent_id = 0
            if seed.parent_code:
                parent = root_by_code.get(seed.parent_code)
                if not parent:
                    raise AppError(500, f"字典 {spec.key} 的初始项缺少父项：{seed.parent_code}")
                parent_id = parent.id
            if (parent_id, seed.code) in by_code:
                continue
            row = DictItem(
                type_id=dict_type.id,
                parent_id=parent_id,
                code=seed.code,
                label=seed.label,
                sort_order=seed.sort_order,
                enabled=True,
                locked=True,
                extra=seed.extra,
            )
            db.add(row)
            db.flush()
            by_code[(parent_id, seed.code)] = row
            if parent_id == 0:
                root_by_code.setdefault(seed.code, row)
            changed = True
    if changed and commit:
        db.commit()


def _get_type(db: Session, type_key: str) -> DictType:
    ensure_seeded(db)
    spec = _spec(type_key)
    row = db.query(DictType).filter(DictType.type_key == spec.key).first()
    if not row:
        raise AppError(404, "字典类型不存在")
    return row


def list_types(db: Session) -> list[dict]:
    ensure_seeded(db)
    specs = {spec.key: spec for spec in SPECS}
    rows = db.query(DictType).order_by(DictType.id.asc()).all()
    result = []
    for row in rows:
        spec = specs.get(row.type_key)
        if not spec:
            continue
        count = db.query(DictItem).filter(DictItem.type_id == row.id).count()
        result.append(
            {
                "type_key": row.type_key,
                "name": spec.name,
                "description": spec.description,
                "module": spec.module,
                "hierarchical": spec.hierarchical,
                "max_depth": spec.max_depth,
                "item_count": count,
            }
        )
    return result


def list_items(db: Session, type_key: str, *, include_disabled: bool = True) -> list[dict]:
    dict_type = _get_type(db, type_key)
    query = db.query(DictItem).filter(DictItem.type_id == dict_type.id)
    if not include_disabled:
        query = query.filter(DictItem.enabled.is_(True))
    rows = query.order_by(DictItem.parent_id.asc(), DictItem.sort_order.asc(), DictItem.id.asc()).all()
    by_id = {row.id: row for row in rows}
    result = []
    for row in rows:
        parent = by_id.get(row.parent_id)
        result.append(_item_dict(row, parent.code if parent else None))
    return result


def tree(db: Session, type_key: str, *, include_disabled: bool = False) -> list[dict]:
    """树形字典；扁平字典返回单层列表（children 为空数组）。"""
    items = list_items(db, type_key, include_disabled=include_disabled)
    nodes: dict[int, dict] = {}
    ordered: list[dict] = []
    for item in items:
        node = {
            **item,
            "children": [],
        }
        nodes[item["id"]] = node
        ordered.append(node)
    roots: list[dict] = []
    for node in ordered:
        if node["parent_id"] and node["parent_id"] in nodes:
            nodes[node["parent_id"]]["children"].append(node)
        else:
            roots.append(node)
    return roots


def options(db: Session, type_key: str, *, include_disabled: bool = False) -> list[dict]:
    return [
        {"value": item["code"], "label": item["label"]}
        for item in list_items(db, type_key, include_disabled=include_disabled)
    ]


def flat_map(db: Session, type_key: str, *, include_disabled: bool = True) -> dict[str, str]:
    return {
        item["code"]: item["label"]
        for item in list_items(db, type_key, include_disabled=include_disabled)
    }


def _candidate_items(db: Session, type_key: str, parent_code: str | None = None) -> list[DictItem]:
    dict_type = _get_type(db, type_key)
    query = db.query(DictItem).filter(DictItem.type_id == dict_type.id)
    if parent_code is not None:
        parent = (
            db.query(DictItem)
            .filter(DictItem.type_id == dict_type.id, DictItem.parent_id == 0, DictItem.code == parent_code)
            .first()
        )
        if not parent:
            return []
        query = query.filter(DictItem.parent_id == parent.id)
    else:
        query = query.filter(DictItem.parent_id == 0)
    return query.order_by(DictItem.sort_order.asc(), DictItem.id.asc()).all()


def resolve_code(
    db: Session,
    type_key: str,
    value: str | None,
    *,
    parent_code: str | None = None,
    allow_disabled: bool = False,
) -> str | None:
    """按 code 或 label 解析为稳定 code；找不到返回 None。"""
    text = str(value or "").strip()
    if not text:
        return None
    candidates = _candidate_items(db, type_key, parent_code)
    for row in candidates:
        if row.code == text and (allow_disabled or row.enabled):
            return row.code
    for row in candidates:
        if row.label == text and (allow_disabled or row.enabled):
            return row.code
    # 历史数据可能引用已停用的编码；编辑/导入时允许显式放行，默认不选停用项。
    if allow_disabled:
        return None
    return None


def require_code(
    db: Session,
    type_key: str,
    value: str | None,
    *,
    parent_code: str | None = None,
    field: str = "选项",
) -> str:
    code = resolve_code(db, type_key, value, parent_code=parent_code)
    if code is None:
        raise AppError(400, f"{field}不合法")
    return code


def get_label(db: Session, type_key: str, code: str | None, *, fallback: str | None = None) -> str:
    text = str(code or "")
    if not text:
        return fallback or ""
    label_map = flat_map(db, type_key)
    return label_map.get(text, fallback if fallback is not None else text)


def label_maps(db: Session, type_key: str) -> tuple[dict[str, str], dict[tuple[str, str], str]]:
    """返回 (根项 code->label, (父 code, 子 code)->label)。"""
    items = list_items(db, type_key, include_disabled=True)
    root = {item["code"]: item["label"] for item in items if not item["parent_id"]}
    leaf = {
        (item["parent_code"], item["code"]): item["label"]
        for item in items
        if item["parent_code"]
    }
    return root, leaf


def create_item(db: Session, type_key: str, data: dict) -> dict:
    dict_type = _get_type(db, type_key)
    spec = _spec(type_key)
    label = str(data.get("label") or "").strip()
    if not label:
        raise AppError(400, "名称不能为空")
    if len(label) > 128:
        raise AppError(400, "名称不能超过 128 个字符")
    code = str(data.get("code") or "").strip()
    if not code:
        raise AppError(400, "编码不能为空")
    if len(code) > 64 or not _CODE_RE.match(code):
        raise AppError(400, "编码只能包含中文、字母、数字、下划线、点和短横线，且不超过 64 个字符")
    parent_id = 0
    parent_code = str(data.get("parent_code") or "").strip() or None
    if parent_code:
        if not spec.hierarchical or spec.max_depth < 2:
            raise AppError(400, "该字典不支持多级分类")
        parent = (
            db.query(DictItem)
            .filter(DictItem.type_id == dict_type.id, DictItem.parent_id == 0, DictItem.code == parent_code)
            .first()
        )
        if not parent:
            raise AppError(400, "父级分类不存在")
        parent_id = parent.id
    duplicate = (
        db.query(DictItem)
        .filter(DictItem.type_id == dict_type.id, DictItem.parent_id == parent_id, DictItem.code == code)
        .first()
    )
    if duplicate:
        raise AppError(409, "同一分类下编码已存在")
    duplicate_label = (
        db.query(DictItem)
        .filter(DictItem.type_id == dict_type.id, DictItem.parent_id == parent_id, DictItem.label == label)
        .first()
    )
    if duplicate_label:
        raise AppError(409, "同一分类下名称已存在")
    row = DictItem(
        type_id=dict_type.id,
        parent_id=parent_id,
        code=code,
        label=label,
        sort_order=int(data.get("sort_order") or 0),
        enabled=bool(data.get("enabled", True)),
        locked=False,
        extra={},
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _item_dict(row, parent_code)


def update_item(db: Session, type_key: str, item_id: int, data: dict) -> dict:
    dict_type = _get_type(db, type_key)
    row = (
        db.query(DictItem)
        .filter(DictItem.id == item_id, DictItem.type_id == dict_type.id)
        .first()
    )
    if not row:
        raise AppError(404, "字典项不存在")
    if "code" in data and str(data["code"] or "").strip() not in ("", row.code):
        raise AppError(400, "编码创建后不可修改")
    if "label" in data:
        label = str(data["label"] or "").strip()
        if not label:
            raise AppError(400, "名称不能为空")
        if len(label) > 128:
            raise AppError(400, "名称不能超过 128 个字符")
        duplicate = (
            db.query(DictItem)
            .filter(
                DictItem.type_id == dict_type.id,
                DictItem.parent_id == row.parent_id,
                DictItem.label == label,
                DictItem.id != row.id,
            )
            .first()
        )
        if duplicate:
            raise AppError(409, "同一分类下名称已存在")
        row.label = label
    if "sort_order" in data and data["sort_order"] is not None:
        row.sort_order = int(data["sort_order"])
    if "enabled" in data and data["enabled"] is not None:
        row.enabled = bool(data["enabled"])
    db.commit()
    db.refresh(row)
    parent = db.query(DictItem).filter(DictItem.id == row.parent_id).first() if row.parent_id else None
    return _item_dict(row, parent.code if parent else None)


def _assert_unused(db: Session, type_key: str, item: dict) -> None:
    """校验业务表是否仍引用该字典项，避免删除在用分类。"""
    code = item["code"]
    parent_code = item.get("parent_code")
    try:
        if type_key == "diet.food_category":
            from app.modules.diet.models import DietFoodsLibrary

            query = db.query(DietFoodsLibrary)
            if parent_code:
                query = query.filter(
                    DietFoodsLibrary.category_l1 == parent_code,
                    DietFoodsLibrary.category_l2 == code,
                )
            else:
                query = query.filter(DietFoodsLibrary.category_l1 == code)
            if query.first():
                raise AppError(409, "该分类下仍有食物，不能删除")
        elif type_key == "diet.supplement_category":
            from app.modules.diet.models import DietSupplementLibrary

            if db.query(DietSupplementLibrary).filter(DietSupplementLibrary.category == code).first():
                raise AppError(409, "该分组下仍有补剂，不能删除")
        elif type_key == "diet.supplement_unit":
            from app.modules.diet.models import DietSupplementLibrary, DietSupplementRecord

            if (
                db.query(DietSupplementLibrary).filter(DietSupplementLibrary.unit == code).first()
                or db.query(DietSupplementRecord).filter(DietSupplementRecord.unit == code).first()
            ):
                raise AppError(409, "该单位仍被补剂或记录使用，不能删除")
        elif type_key.startswith("training."):
            from app.modules.training_library.models import TrainingLibraryItem

            field = {
                "training.category": "category",
                "training.body_part": "body_part",
                "training.movement_pattern": "movement_pattern",
                "training.popularity": "popularity",
            }[type_key]
            column = getattr(TrainingLibraryItem, field)
            if db.query(TrainingLibraryItem).filter(column == code).first():
                raise AppError(409, "该选项仍被动作使用，不能删除")
        elif type_key == "knowledge.category":
            from app.modules.knowledge.models import KnowledgeBase

            if db.query(KnowledgeBase).filter(KnowledgeBase.category == code).first():
                raise AppError(409, "该分类下仍有知识库，不能删除")
    except AppError:
        raise
    except Exception:
        # 领域表尚未创建时（如迁移前）不阻塞字典初始化；实际删除时业务表已存在。
        return


def delete_item(db: Session, type_key: str, item_id: int) -> dict:
    dict_type = _get_type(db, type_key)
    row = (
        db.query(DictItem)
        .filter(DictItem.id == item_id, DictItem.type_id == dict_type.id)
        .first()
    )
    if not row:
        raise AppError(404, "字典项不存在")
    if row.locked:
        raise AppError(403, "系统内置项不能删除，可改为停用")
    if db.query(DictItem).filter(DictItem.parent_id == row.id).first():
        raise AppError(409, "请先删除该分类下的子分类")
    parent = db.query(DictItem).filter(DictItem.id == row.parent_id).first() if row.parent_id else None
    item = _item_dict(row, parent.code if parent else None)
    _assert_unused(db, type_key, item)
    db.delete(row)
    db.commit()
    return {"ok": True, "id": item_id}