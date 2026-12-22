"""健身动作库 service：按用户隔离的增删改查、启停、筛选与初始种子。

口径：
- 所有读写都带 `user_id` 过滤，不能访问或修改其他用户的动作；
- 同一用户内动作名称唯一（`(user_id, name)`），重名返回 409；
- 删除为物理删除，删除后不可恢复；
- `enabled` 只影响 AI 默认查询与页面筛选，不影响动作是否保留在库中；
- 初始动作由 `seed_data.INITIAL_EXERCISES` 复制，只在建号 / 迁移时执行一次，
  用户删空动作库后不会自动补回。
"""
from __future__ import annotations

import logging

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Query, Session

from app.core.exceptions import AppError
from app.modules.training_library.models import (
    ALIAS_MAX_LEN,
    BODY_PARTS,
    CATEGORIES,
    EQUIPMENT_MAX_LEN,
    MOVEMENT_PATTERNS,
    NAME_MAX_LEN,
    TARGET_MUSCLES_MAX_LEN,
    TEXT_MAX_LEN,
    TrainingLibraryItem,
)
from app.modules.training_library.schemas import TrainingLibraryCreate, TrainingLibraryUpdate
from app.modules.training_library.seed_data import INITIAL_EXERCISES

logger = logging.getLogger(__name__)

_ESCAPE = "\\"
DEFAULT_PAGE_SIZE = 100
MAX_PAGE_SIZE = 200
MAX_EQUIPMENT_FILTER_ITEMS = 50

# 器械类型筛选白名单：前端下拉与 AI 工具共用；非白名单值仍按器械关键词模糊匹配。
EQUIPMENT_TYPES = (
    "自重", "哑铃", "杠铃", "绳索", "固定器械", "弹力带", "史密斯机", "壶铃",
    "负重", "健身球", "曲杠", "倒蹬机", "药球", "泡沫轴", "辅助器械", "瑜伽垫",
    "波速球", "健腹轮", "墙面", "单杠", "双杠", "六角杠", "战绳", "固定单车",
    "椭圆机", "踏步机", "滑雪测功仪", "上肢测功仪", "大锤", "轮胎", "门框",
)

# 精编动作的器械描述较长，按标准类型展开别名一起匹配，避免选“固定器械”漏掉“推胸机”等。
EQUIPMENT_TYPE_ALIASES = {
    "自重": ("自重", "徒手"),
    "哑铃": ("哑铃",),
    "杠铃": ("杠铃",),
    "绳索": ("绳索", "龙门架", "拉力器"),
    "固定器械": (
        "固定器械", "推胸机", "下拉机", "划船机", "腿举机", "腿弯举机",
        "腿屈伸机", "提踵机", "臀推机", "肩推机", "反向飞鸟机", "辅助引体机",
        "悬垂举腿架", "臂屈伸架",
    ),
    "弹力带": ("弹力带", "阻力带"),
    "史密斯机": ("史密斯机",),
    "壶铃": ("壶铃",),
    "负重": ("负重",),
    "健身球": ("健身球", "稳定球"),
    "曲杠": ("曲杠", "曲杆"),
    "倒蹬机": ("倒蹬机", "腿举机"),
    "药球": ("药球",),
    "泡沫轴": ("泡沫轴",),
    "辅助器械": ("辅助器械", "辅助引体机"),
    "瑜伽垫": ("瑜伽垫",),
    "波速球": ("波速球",),
    "健腹轮": ("健腹轮",),
    "墙面": ("墙面",),
    "单杠": ("单杠",),
    "双杠": ("双杠", "臂屈伸架"),
    "六角杠": ("六角杠",),
    "战绳": ("战绳",),
    "固定单车": ("固定单车", "动感单车"),
    "椭圆机": ("椭圆机",),
    "踏步机": ("踏步机",),
    "滑雪测功仪": ("滑雪测功仪",),
    "上肢测功仪": ("上肢测功仪",),
    "大锤": ("大锤",),
    "轮胎": ("轮胎",),
    "门框": ("门框",),
}

FILTER_OPTIONS = {
    "body_parts": list(BODY_PARTS),
    "categories": list(CATEGORIES),
    "movement_patterns": list(MOVEMENT_PATTERNS),
    "equipment_types": list(EQUIPMENT_TYPES),
}


def _like_pattern(keyword: str) -> str:
    escaped = (
        keyword.replace(_ESCAPE, _ESCAPE + _ESCAPE)
        .replace("%", _ESCAPE + "%")
        .replace("_", _ESCAPE + "_")
    )
    return f"%{escaped.lower()}%"


def _normalize_equipment_filters(equipment: str | list[str] | tuple[str, ...] | None) -> list[str]:
    """把器械筛选统一成去重后的字符串列表；单字符串与多选列表都兼容。"""
    if equipment is None:
        raw_values: list = []
    elif isinstance(equipment, str):
        raw_values = [equipment]
    elif isinstance(equipment, (list, tuple)):
        raw_values = list(equipment)
    else:
        raise AppError(400, "器械筛选格式不合法")

    values: list[str] = []
    seen: set[str] = set()
    non_empty_count = 0
    for raw in raw_values:
        text = str(raw or "").strip()
        if not text:
            continue
        non_empty_count += 1
        if non_empty_count > MAX_EQUIPMENT_FILTER_ITEMS:
            raise AppError(400, f"器械筛选最多 {MAX_EQUIPMENT_FILTER_ITEMS} 项")
        if len(text) > 80:
            raise AppError(400, "单个器械筛选最多 80 字")
        if text in seen:
            continue
        seen.add(text)
        values.append(text)
    return values


def _clean_text(value: str | None, *, max_len: int, label: str) -> str:
    text = (value or "").strip()
    if len(text) > max_len:
        raise AppError(400, f"{label}最多 {max_len} 字")
    return text


def _clean_fields(data: dict, *, partial: bool) -> dict:
    """统一清洗字符串字段并做服务层长度兜底（Pydantic 已校验，此处防内部调用绕过）。"""
    cleaned: dict = {}
    limits = {
        "name": (NAME_MAX_LEN, "动作名称"),
        "alias": (ALIAS_MAX_LEN, "别名"),
        "target_muscles": (TARGET_MUSCLES_MAX_LEN, "目标肌群"),
        "equipment": (EQUIPMENT_MAX_LEN, "器械"),
        "steps": (TEXT_MAX_LEN, "动作步骤"),
        "cues": (TEXT_MAX_LEN, "关键要点"),
        "common_mistakes": (TEXT_MAX_LEN, "常见错误"),
        "alternatives": (TEXT_MAX_LEN, "替代方案"),
        "notes": (TEXT_MAX_LEN, "备注"),
    }
    for field, (max_len, label) in limits.items():
        if field in data:
            cleaned[field] = _clean_text(data[field], max_len=max_len, label=label)
    for field in ("category", "body_part", "movement_pattern"):
        if field in data:
            cleaned[field] = data[field]
    if "enabled" in data:
        cleaned["enabled"] = bool(data["enabled"])

    if partial:
        if "name" in cleaned and not cleaned["name"]:
            raise AppError(400, "动作名称不能为空")
    else:
        if not cleaned.get("name"):
            raise AppError(400, "动作名称不能为空")
        if cleaned.get("category") not in CATEGORIES:
            raise AppError(400, "分类不合法")
        if cleaned.get("body_part") not in BODY_PARTS:
            raise AppError(400, "部位不合法")
        if cleaned.get("movement_pattern", "") not in ("", *MOVEMENT_PATTERNS):
            raise AppError(400, "动作模式不合法")
    if "category" in cleaned and cleaned["category"] not in CATEGORIES:
        raise AppError(400, "分类不合法")
    if "body_part" in cleaned and cleaned["body_part"] not in BODY_PARTS:
        raise AppError(400, "部位不合法")
    if "movement_pattern" in cleaned and cleaned["movement_pattern"] not in ("", *MOVEMENT_PATTERNS):
        raise AppError(400, "动作模式不合法")
    return cleaned


def to_dict(row: TrainingLibraryItem) -> dict:
    return {
        "id": row.id,
        "name": row.name or "",
        "alias": row.alias or "",
        "category": row.category or "力量",
        "body_part": row.body_part or "",
        "movement_pattern": row.movement_pattern or "",
        "target_muscles": row.target_muscles or "",
        "equipment": row.equipment or "",
        "steps": row.steps or "",
        "cues": row.cues or "",
        "common_mistakes": row.common_mistakes or "",
        "alternatives": row.alternatives or "",
        "notes": row.notes or "",
        "enabled": bool(row.enabled),
        "source": row.source or "user",
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _base_query(db: Session, user_id: int) -> Query:
    return db.query(TrainingLibraryItem).filter(TrainingLibraryItem.user_id == user_id)


def _counts(db: Session, user_id: int) -> dict:
    total = _base_query(db, user_id).count()
    enabled = _base_query(db, user_id).filter(TrainingLibraryItem.enabled.is_(True)).count()
    return {"total": total, "enabled": enabled, "disabled": total - enabled}


def list_items(
    db: Session,
    user_id: int,
    *,
    q: str = "",
    body_part: str = "",
    category: str = "",
    movement_pattern: str = "",
    equipment: str | list[str] | tuple[str, ...] | None = "",
    enabled: bool | None = None,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> dict:
    """分页列出当前用户动作；启用项排在前面，其余按 id 升序。"""
    page = max(1, int(page))
    page_size = max(1, min(MAX_PAGE_SIZE, int(page_size)))
    query = _base_query(db, user_id)

    keyword = (q or "").strip()
    if keyword:
        pattern = _like_pattern(keyword)
        query = query.filter(
            or_(
                func.lower(TrainingLibraryItem.name).like(pattern, escape=_ESCAPE),
                func.lower(TrainingLibraryItem.alias).like(pattern, escape=_ESCAPE),
                func.lower(TrainingLibraryItem.target_muscles).like(pattern, escape=_ESCAPE),
                func.lower(TrainingLibraryItem.equipment).like(pattern, escape=_ESCAPE),
                func.lower(TrainingLibraryItem.movement_pattern).like(pattern, escape=_ESCAPE),
            )
        )
    body_part = (body_part or "").strip()
    if body_part:
        if body_part not in BODY_PARTS:
            raise AppError(400, "部位筛选不合法")
        query = query.filter(TrainingLibraryItem.body_part == body_part)
    category = (category or "").strip()
    if category:
        if category not in CATEGORIES:
            raise AppError(400, "分类筛选不合法")
        query = query.filter(TrainingLibraryItem.category == category)
    movement_pattern = (movement_pattern or "").strip()
    if movement_pattern:
        if movement_pattern not in MOVEMENT_PATTERNS:
            raise AppError(400, "动作模式筛选不合法")
        query = query.filter(TrainingLibraryItem.movement_pattern == movement_pattern)
    equipment_values = _normalize_equipment_filters(equipment)
    if equipment_values:
        aliases: list[str] = []
        seen_aliases: set[str] = set()
        for value in equipment_values:
            for alias in EQUIPMENT_TYPE_ALIASES.get(value, (value,)):
                if alias not in seen_aliases:
                    seen_aliases.add(alias)
                    aliases.append(alias)
        # 多选器械之间取并集：命中任意一个所选器械类型/关键词即返回。
        query = query.filter(
            or_(
                *[
                    func.lower(TrainingLibraryItem.equipment).like(_like_pattern(alias), escape=_ESCAPE)
                    for alias in aliases
                ]
            )
        )
    if enabled is not None:
        query = query.filter(TrainingLibraryItem.enabled.is_(bool(enabled)))

    total = query.count()
    rows = (
        query.order_by(TrainingLibraryItem.enabled.desc(), TrainingLibraryItem.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "list": [to_dict(row) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size if total else 0,
        "keyword": keyword,
        "counts": _counts(db, user_id),
        "options": FILTER_OPTIONS,
    }


def get_item(db: Session, user_id: int, item_id: int) -> dict:
    row = _base_query(db, user_id).filter(TrainingLibraryItem.id == item_id).first()
    if row is None:
        raise AppError(404, "动作不存在")
    return to_dict(row)


def _get_row(db: Session, user_id: int, item_id: int) -> TrainingLibraryItem:
    row = _base_query(db, user_id).filter(TrainingLibraryItem.id == item_id).first()
    if row is None:
        raise AppError(404, "动作不存在")
    return row


def _ensure_unique_name(db: Session, user_id: int, name: str, exclude_id: int | None = None) -> None:
    query = _base_query(db, user_id).filter(TrainingLibraryItem.name == name)
    if exclude_id is not None:
        query = query.filter(TrainingLibraryItem.id != exclude_id)
    if query.first() is not None:
        raise AppError(409, f"动作库中已存在同名动作：{name}")


def create_item(
    db: Session, user_id: int, payload: TrainingLibraryCreate, *, source: str = "user"
) -> dict:
    data = _clean_fields(payload.model_dump(), partial=False)
    _ensure_unique_name(db, user_id, data["name"])
    row = TrainingLibraryItem(user_id=user_id, source=source, **data)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, f"动作库中已存在同名动作：{data['name']}") from None
    db.refresh(row)
    return to_dict(row)


def update_item(db: Session, user_id: int, item_id: int, payload: TrainingLibraryUpdate) -> dict:
    row = _get_row(db, user_id, item_id)
    data = _clean_fields(payload.model_dump(exclude_unset=True), partial=True)
    if not data:
        return to_dict(row)
    if "name" in data and data["name"] != row.name:
        _ensure_unique_name(db, user_id, data["name"], exclude_id=row.id)
    for field, value in data.items():
        setattr(row, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, f"动作库中已存在同名动作：{data.get('name', row.name)}") from None
    db.refresh(row)
    return to_dict(row)


def delete_item(db: Session, user_id: int, item_id: int) -> dict:
    row = _get_row(db, user_id, item_id)
    db.delete(row)
    db.commit()
    return {"ok": True, "deleted_id": item_id}


def seed_for_user(db: Session, user_id: int) -> int:
    """把初始动作库幂等复制给指定用户；返回本次新增数量。"""
    existing = {
        row[0] for row in _base_query(db, user_id).with_entities(TrainingLibraryItem.name).all()
    }
    created = 0
    for item in INITIAL_EXERCISES:
        if item["name"] in existing:
            continue
        db.add(
            TrainingLibraryItem(
                user_id=user_id,
                name=item["name"],
                alias=item["alias"],
                category=item["category"],
                body_part=item["body_part"],
                movement_pattern=item["movement_pattern"],
                target_muscles=item["target_muscles"],
                equipment=item["equipment"],
                steps=item["steps"],
                cues=item["cues"],
                common_mistakes=item["common_mistakes"],
                alternatives=item["alternatives"],
                notes=item["notes"],
                enabled=True,
                source="initial",
            )
        )
        created += 1
    if created:
        db.commit()
    return created


def seed_for_user_safe(db: Session, user_id: int) -> int:
    """建号后补种子：失败只记日志，不让动作库初始化阻断账号创建主流程。"""
    try:
        return seed_for_user(db, user_id)
    except Exception:  # pragma: no cover - 仅在数据库异常时触发
        db.rollback()
        logger.exception("初始化用户动作库失败：user_id=%s", user_id)
        return 0