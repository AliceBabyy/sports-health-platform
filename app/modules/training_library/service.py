"""健身动作库 service：官方动作（全局一份）+ 用户自定义动作 + 用户启用/收藏状态。

口径：
- 用户可见范围 = 官方动作（`owner_user_id IS NULL`）+ 自己创建的动作（`owner_user_id == user_id`）；
- 官方动作只读：用户只能查看详情、启用/停用与收藏；修改内容/图片/删除由管理员接口负责；
- 用户自定义动作可编辑、可删除，同一用户自定义动作内名称唯一，且不能与官方动作重名（重名 409）；
- 启用/收藏存 `training_library_user_state`，没有状态行按默认 `enabled=True, favorited=False`；
- 三类视图：`all` 全部动作 / `favorites` 收藏动作 / `mine` 我的自定义动作；
- 官方动作初始数据由 `seed_data.INITIAL_EXERCISES` 幂等写入（`scripts/seed_training_library.py`）。
"""
from __future__ import annotations

import logging

from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Query, Session

from app.core.exceptions import AppError
from app.modules.training_library import media
from app.modules.system.dictionaries import service as dict_service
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
    TrainingLibraryUserState,
)
from app.modules.training_library.schemas import (
    AdminTrainingLibraryCreate,
    AdminTrainingLibraryUpdate,
    TrainingLibraryCreate,
    TrainingLibraryUpdate,
)
from app.modules.training_library.seed_data import INITIAL_EXERCISES

logger = logging.getLogger(__name__)

_ESCAPE = "\\"
DEFAULT_PAGE_SIZE = 100
MAX_PAGE_SIZE = 200
MAX_EQUIPMENT_FILTER_ITEMS = 50
SCOPES = ("all", "favorites", "mine")
STATE_FIELDS = ("enabled", "favorited")
CONTENT_FIELDS = (
    "name", "alias", "category", "popularity", "body_part", "movement_pattern",
    "target_muscles", "equipment", "steps", "cues", "common_mistakes",
    "alternatives", "notes",
)

# 器械类型筛选白名单：前端下拉与 AI 工具共用；非白名单值仍按器械关键词模糊匹配。
EQUIPMENT_TYPES = (
    "自重", "哑铃", "杠铃", "绳索", "固定器械", "弹力带", "史密斯机", "壶铃",
    "负重", "曲杠", "倒蹬机", "药球", "辅助器械", "瑜伽垫", "健腹轮",
    "单杠", "双杠", "六角杠", "战绳",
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
    "曲杠": ("曲杠", "曲杆"),
    "倒蹬机": ("倒蹬机", "腿举机"),
    "药球": ("药球",),
    "辅助器械": ("辅助器械", "辅助引体机"),
    "瑜伽垫": ("瑜伽垫",),
    "健腹轮": ("健腹轮",),
    "单杠": ("单杠",),
    "双杠": ("双杠", "臂屈伸架"),
    "六角杠": ("六角杠",),
    "战绳": ("战绳",),
}

FILTER_OPTIONS = {
    "body_parts": list(BODY_PARTS),
    "categories": list(CATEGORIES),
    "movement_patterns": list(MOVEMENT_PATTERNS),
    "equipment_types": list(EQUIPMENT_TYPES),
}


def filter_options(db: Session) -> dict:
    """选项兼容旧字段（名称列表），另附 value/label 结构与当前字典一致的 code。"""
    body_parts = dict_service.options(db, "training.body_part")
    categories = dict_service.options(db, "training.category")
    movement_patterns = dict_service.options(db, "training.movement_pattern")
    popularity = dict_service.options(db, "training.popularity")
    return {
        "body_parts": [item["label"] for item in body_parts],
        "categories": [item["label"] for item in categories],
        "movement_patterns": [item["label"] for item in movement_patterns],
        "equipment_types": list(EQUIPMENT_TYPES),
        "body_parts_options": body_parts,
        "categories_options": categories,
        "movement_patterns_options": movement_patterns,
        "popularity_options": popularity,
    }


def _dict_labels(db: Session) -> dict[str, dict[str, str]]:
    return {
        "category": dict_service.flat_map(db, "training.category"),
        "popularity": dict_service.flat_map(db, "training.popularity"),
        "body_part": dict_service.flat_map(db, "training.body_part"),
        "movement_pattern": dict_service.flat_map(db, "training.movement_pattern"),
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


def _clean_fields(db: Session, data: dict, *, partial: bool) -> dict:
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
    if "category" in data:
        cleaned["category"] = dict_service.require_code(
            db, "training.category", data["category"], field="分类"
        )
    if "popularity" in data:
        raw_popularity = str(data["popularity"] or "").strip()
        if not raw_popularity:
            raise AppError(400, "常用程度不能为空")
        cleaned["popularity"] = dict_service.require_code(
            db, "training.popularity", raw_popularity, field="常用程度"
        )
    if "body_part" in data:
        cleaned["body_part"] = dict_service.require_code(
            db, "training.body_part", data["body_part"], field="部位"
        )
    if "movement_pattern" in data:
        raw_pattern = str(data["movement_pattern"] or "").strip()
        if raw_pattern:
            cleaned["movement_pattern"] = dict_service.require_code(
                db, "training.movement_pattern", raw_pattern, field="动作模式"
            )
        else:
            cleaned["movement_pattern"] = ""
    if "enabled" in data:
        cleaned["enabled"] = bool(data["enabled"])
    if "favorited" in data:
        cleaned["favorited"] = bool(data["favorited"])

    if partial:
        if "name" in cleaned and not cleaned["name"]:
            raise AppError(400, "动作名称不能为空")
    else:
        if not cleaned.get("name"):
            raise AppError(400, "动作名称不能为空")
        if not cleaned.get("category"):
            cleaned["category"] = dict_service.require_code(
                db, "training.category", "力量", field="分类"
            )
        if not cleaned.get("body_part"):
            raise AppError(400, "部位不合法")
    return cleaned


def to_dict(
    row: TrainingLibraryItem,
    *,
    enabled: bool = True,
    favorited: bool = False,
    labels: dict[str, dict[str, str]] | None = None,
) -> dict:
    official = row.owner_user_id is None
    images = row.images if isinstance(row.images, list) else []
    label_map = labels or {}
    category_code = row.category or "力量"
    popularity_code = (row.popularity or "") if official else ""
    body_part_code = row.body_part or ""
    pattern_code = row.movement_pattern or ""
    return {
        "id": row.id,
        "name": row.name or "",
        "alias": row.alias or "",
        "category": label_map.get("category", {}).get(category_code, category_code),
        "category_code": category_code,
        "popularity": label_map.get("popularity", {}).get(popularity_code, popularity_code),
        "popularity_code": popularity_code,
        "body_part": label_map.get("body_part", {}).get(body_part_code, body_part_code),
        "body_part_code": body_part_code,
        "movement_pattern": label_map.get("movement_pattern", {}).get(pattern_code, pattern_code),
        "movement_pattern_code": pattern_code,
        "target_muscles": row.target_muscles or "",
        "equipment": row.equipment or "",
        "steps": row.steps or "",
        "cues": row.cues or "",
        "common_mistakes": row.common_mistakes or "",
        "alternatives": row.alternatives or "",
        "notes": row.notes or "",
        "images": media.images_payload(images),
        "enabled": bool(enabled),
        "favorited": bool(favorited),
        "is_official": official,
        "editable": not official,
        "deletable": not official,
        "source": row.source or ("official" if official else "user"),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _visible_query(db: Session, user_id: int) -> Query:
    """用户可见动作 + 当前用户状态的外连接查询（返回 (item, state)）。"""
    return (
        db.query(TrainingLibraryItem, TrainingLibraryUserState)
        .outerjoin(
            TrainingLibraryUserState,
            and_(
                TrainingLibraryUserState.item_id == TrainingLibraryItem.id,
                TrainingLibraryUserState.user_id == user_id,
            ),
        )
        .filter(
            or_(
                TrainingLibraryItem.owner_user_id.is_(None),
                TrainingLibraryItem.owner_user_id == user_id,
            )
        )
    )


def _enabled_expr():
    return func.coalesce(TrainingLibraryUserState.enabled, True)


def _favorited_expr():
    return func.coalesce(TrainingLibraryUserState.favorited, False)


def _apply_common_filters(
    db: Session,
    query: Query,
    *,
    q: str = "",
    body_part: str = "",
    category: str = "",
    movement_pattern: str = "",
    popularity: str = "",
    equipment: str | list[str] | tuple[str, ...] | None = "",
) -> Query:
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
        code = dict_service.resolve_code(db, "training.body_part", body_part, allow_disabled=True)
        if not code:
            raise AppError(400, "部位筛选不合法")
        query = query.filter(TrainingLibraryItem.body_part == code)
    category = (category or "").strip()
    if category:
        code = dict_service.resolve_code(db, "training.category", category, allow_disabled=True)
        if not code:
            raise AppError(400, "分类筛选不合法")
        query = query.filter(TrainingLibraryItem.category == code)
    movement_pattern = (movement_pattern or "").strip()
    if movement_pattern:
        code = dict_service.resolve_code(
            db, "training.movement_pattern", movement_pattern, allow_disabled=True
        )
        if not code:
            raise AppError(400, "动作模式筛选不合法")
        query = query.filter(TrainingLibraryItem.movement_pattern == code)
    popularity = (popularity or "").strip()
    if popularity:
        code = dict_service.resolve_code(db, "training.popularity", popularity, allow_disabled=True)
        if not code:
            raise AppError(400, "主流程度筛选不合法")
        query = query.filter(
            TrainingLibraryItem.owner_user_id.is_(None),
            TrainingLibraryItem.popularity == code,
        )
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
    return query


def _user_counts(db: Session, user_id: int) -> dict:
    base = _visible_query(db, user_id)
    all_count = base.count()
    favorites = base.filter(_favorited_expr().is_(True)).count()
    mine = base.filter(TrainingLibraryItem.owner_user_id == user_id).count()
    enabled = base.filter(_enabled_expr().is_(True)).count()
    return {
        "all": all_count,
        "favorites": favorites,
        "mine": mine,
        "enabled": enabled,
        "disabled": all_count - enabled,
    }


def list_items(
    db: Session,
    user_id: int,
    *,
    scope: str = "all",
    q: str = "",
    body_part: str = "",
    category: str = "",
    movement_pattern: str = "",
    popularity: str = "",
    equipment: str | list[str] | tuple[str, ...] | None = "",
    enabled: bool | None = None,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> dict:
    """分页列出当前用户可见动作；启用项排前，其余按 id 升序。

    scope：all 全部动作（官方 + 我的）/ favorites 收藏动作 / mine 我的自定义动作。
    """
    scope = (scope or "all").strip()
    if scope not in SCOPES:
        raise AppError(400, "视图筛选不合法")
    page = max(1, int(page))
    page_size = max(1, min(MAX_PAGE_SIZE, int(page_size)))

    query = _visible_query(db, user_id)
    if scope == "favorites":
        query = query.filter(_favorited_expr().is_(True))
    elif scope == "mine":
        query = query.filter(TrainingLibraryItem.owner_user_id == user_id)
    query = _apply_common_filters(
        db,
        query,
        q=q,
        body_part=body_part,
        category=category,
        movement_pattern=movement_pattern,
        popularity=popularity,
        equipment=equipment,
    )
    if enabled is not None:
        query = query.filter(_enabled_expr().is_(bool(enabled)))

    total = query.count()
    pairs = (
        query.order_by(_enabled_expr().desc(), TrainingLibraryItem.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "list": [_pair_to_dict(row, state, _dict_labels(db)) for row, state in pairs],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size if total else 0,
        "keyword": (q or "").strip(),
        "scope": scope,
        "counts": _user_counts(db, user_id),
        "options": filter_options(db),
    }


def _pair_to_dict(
    row: TrainingLibraryItem,
    state: TrainingLibraryUserState | None,
    labels: dict[str, dict[str, str]] | None = None,
) -> dict:
    return to_dict(
        row,
        enabled=bool(state.enabled) if state is not None else True,
        favorited=bool(state.favorited) if state is not None else False,
        labels=labels,
    )


def _get_pair(db: Session, user_id: int, item_id: int) -> tuple[TrainingLibraryItem, TrainingLibraryUserState | None]:
    pair = _visible_query(db, user_id).filter(TrainingLibraryItem.id == item_id).first()
    if pair is None:
        raise AppError(404, "动作不存在")
    return pair[0], pair[1]


def get_item(db: Session, user_id: int, item_id: int) -> dict:
    row, state = _get_pair(db, user_id, item_id)
    return _pair_to_dict(row, state, _dict_labels(db))


def _ensure_unique_name(db: Session, user_id: int, name: str, exclude_id: int | None = None) -> None:
    """用户自定义动作不能与自己已有动作或官方动作重名。"""
    query = _visible_query(db, user_id).filter(TrainingLibraryItem.name == name)
    if exclude_id is not None:
        query = query.filter(TrainingLibraryItem.id != exclude_id)
    if query.first() is not None:
        raise AppError(409, f"动作库中已存在同名动作：{name}")


def create_item(
    db: Session, user_id: int, payload: TrainingLibraryCreate, *, source: str = "user"
) -> dict:
    data = _clean_fields(db, payload.model_dump(), partial=False)
    data.pop("popularity", None)
    enabled = bool(data.pop("enabled", True))
    data.pop("favorited", None)
    _ensure_unique_name(db, user_id, data["name"])
    row = TrainingLibraryItem(
        owner_user_id=user_id, source=source, images=[], **data
    )
    db.add(row)
    try:
        db.flush()
        if not enabled:
            db.add(
                TrainingLibraryUserState(user_id=user_id, item_id=row.id, enabled=False, favorited=False)
            )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, f"动作库中已存在同名动作：{data['name']}") from None
    db.refresh(row)
    return to_dict(row, enabled=enabled, favorited=False, labels=_dict_labels(db))


def update_item(db: Session, user_id: int, item_id: int, payload: TrainingLibraryUpdate) -> dict:
    row, state = _get_pair(db, user_id, item_id)
    data = _clean_fields(db, payload.model_dump(exclude_unset=True), partial=True)
    data.pop("popularity", None)
    content = {k: v for k, v in data.items() if k not in STATE_FIELDS}
    state_changes = {k: v for k, v in data.items() if k in STATE_FIELDS}

    if content and row.owner_user_id is None:
        raise AppError(403, "官方动作内容由管理员维护，只能启用/停用或收藏")
    if content:
        if "name" in content and content["name"] != row.name:
            _ensure_unique_name(db, user_id, content["name"], exclude_id=row.id)
        for field, value in content.items():
            setattr(row, field, value)
    if state_changes:
        if state is None:
            state = TrainingLibraryUserState(
                user_id=user_id, item_id=row.id, enabled=True, favorited=False
            )
            db.add(state)
        if "enabled" in state_changes:
            state.enabled = bool(state_changes["enabled"])
        if "favorited" in state_changes:
            state.favorited = bool(state_changes["favorited"])
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, f"动作库中已存在同名动作：{content.get('name', row.name)}") from None
    db.refresh(row)
    if state is not None:
        db.refresh(state)
    return to_dict(
        row,
        enabled=bool(state.enabled) if state is not None else True,
        favorited=bool(state.favorited) if state is not None else False,
        labels=_dict_labels(db),
    )


def delete_item(db: Session, user_id: int, item_id: int) -> dict:
    row, _ = _get_pair(db, user_id, item_id)
    if row.owner_user_id is None:
        raise AppError(403, "官方动作由管理员维护，不能删除")
    images = list(row.images or [])
    db.query(TrainingLibraryUserState).filter(TrainingLibraryUserState.item_id == row.id).delete(
        synchronize_session=False
    )
    db.delete(row)
    db.commit()
    _cleanup_orphan_images(db, images)
    return {"ok": True, "deleted_id": item_id}


def _cleanup_orphan_images(db: Session, keys: list[str]) -> None:
    """删除不再被任何动作引用的图片文件；失败只记日志，不影响主流程。"""
    candidates = [k for k in keys if k]
    if not candidates:
        return
    used: set[str] = set()
    for (images,) in db.query(TrainingLibraryItem.images).all():
        if isinstance(images, list):
            used.update(images)
    for key in candidates:
        if key in used:
            continue
        try:
            media.delete_image(key)
        except Exception:  # noqa: BLE001
            logger.exception("清理动作图片失败 key=%s", key)


# ---------------------------------------------------------------------------
# 管理员接口：维护官方动作（owner_user_id IS NULL）及图片
# ---------------------------------------------------------------------------

def _official_query(db: Session) -> Query:
    return db.query(TrainingLibraryItem).filter(TrainingLibraryItem.owner_user_id.is_(None))


def _get_official_row(db: Session, item_id: int) -> TrainingLibraryItem:
    row = _official_query(db).filter(TrainingLibraryItem.id == item_id).first()
    if row is None:
        raise AppError(404, "官方动作不存在")
    return row


def _official_counts(db: Session) -> dict:
    images_list = [row[0] for row in _official_query(db).with_entities(TrainingLibraryItem.images).all()]
    return {
        "total": len(images_list),
        "with_images": sum(1 for imgs in images_list if isinstance(imgs, list) and imgs),
    }


def admin_list_items(
    db: Session,
    *,
    q: str = "",
    body_part: str = "",
    category: str = "",
    movement_pattern: str = "",
    popularity: str = "",
    equipment: str | list[str] | tuple[str, ...] | None = "",
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
) -> dict:
    """管理员列出官方动作（全部官方动作，不分用户）。"""
    page = max(1, int(page))
    page_size = max(1, min(MAX_PAGE_SIZE, int(page_size)))
    query = _apply_common_filters(
        db,
        _official_query(db),
        q=q,
        body_part=body_part,
        category=category,
        movement_pattern=movement_pattern,
        popularity=popularity,
        equipment=equipment,
    )
    total = query.count()
    rows = (
        query.order_by(TrainingLibraryItem.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    labels = _dict_labels(db)
    return {
        "list": [to_dict(row, labels=labels) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size if total else 0,
        "keyword": (q or "").strip(),
        "counts": _official_counts(db),
        "options": filter_options(db),
    }


def admin_get_item(db: Session, item_id: int) -> dict:
    return to_dict(_get_official_row(db, item_id), labels=_dict_labels(db))


def admin_create_item(db: Session, payload: AdminTrainingLibraryCreate) -> dict:
    data = _clean_fields(db, payload.model_dump(), partial=False)
    data.pop("enabled", None)
    data.pop("favorited", None)
    images = list(payload.images or [])
    if _official_query(db).filter(TrainingLibraryItem.name == data["name"]).first() is not None:
        raise AppError(409, f"官方动作库中已存在同名动作：{data['name']}")
    row = TrainingLibraryItem(
        owner_user_id=None, source="official", images=images, **data
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, f"官方动作库中已存在同名动作：{data['name']}") from None
    db.refresh(row)
    return to_dict(row, labels=_dict_labels(db))


def admin_update_item(db: Session, item_id: int, payload: AdminTrainingLibraryUpdate) -> dict:
    row = _get_official_row(db, item_id)
    data = _clean_fields(db, payload.model_dump(exclude_unset=True), partial=True)
    data.pop("enabled", None)
    data.pop("favorited", None)
    old_images = list(row.images or [])
    new_images = list(payload.images) if "images" in payload.model_fields_set and payload.images is not None else None
    if "name" in data and data["name"] != row.name:
        exists = _official_query(db).filter(
            TrainingLibraryItem.name == data["name"], TrainingLibraryItem.id != row.id
        ).first()
        if exists is not None:
            raise AppError(409, f"官方动作库中已存在同名动作：{data['name']}")
    for field, value in data.items():
        setattr(row, field, value)
    if new_images is not None:
        row.images = list(new_images)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, f"官方动作库中已存在同名动作：{data.get('name', row.name)}") from None
    db.refresh(row)
    if new_images is not None:
        removed = [k for k in old_images if k not in new_images]
        _cleanup_orphan_images(db, removed)
    return to_dict(row, labels=_dict_labels(db))


def admin_delete_item(db: Session, item_id: int) -> dict:
    row = _get_official_row(db, item_id)
    images = list(row.images or [])
    db.query(TrainingLibraryUserState).filter(TrainingLibraryUserState.item_id == row.id).delete(
        synchronize_session=False
    )
    db.delete(row)
    db.commit()
    _cleanup_orphan_images(db, images)
    return {"ok": True, "deleted_id": item_id}


def upload_official_image(content: bytes) -> dict:
    """管理员上传官方动作配图：重编码落盘后返回 key 与公开访问 URL。"""
    key = media.save_image(content)
    return {"key": key, "url": media.public_url(key), "thumb_url": media.thumb_url(key)}


def seed_official(db: Session) -> int:
    """把初始动作库幂等写入官方动作（owner_user_id IS NULL, source='official'）；返回新增数量。"""
    existing = {
        row[0] for row in _official_query(db).with_entities(TrainingLibraryItem.name).all()
    }
    created = 0
    for item in INITIAL_EXERCISES:
        if item["name"] in existing:
            continue
        db.add(
            TrainingLibraryItem(
                owner_user_id=None,
                name=item["name"],
                alias=item["alias"],
                category=item["category"],
                popularity=item["popularity"],
                body_part=item["body_part"],
                movement_pattern=item["movement_pattern"],
                target_muscles=item["target_muscles"],
                equipment=item["equipment"],
                steps=item["steps"],
                cues=item["cues"],
                common_mistakes=item["common_mistakes"],
                alternatives=item["alternatives"],
                notes=item["notes"],
                images=[],
                source="official",
            )
        )
        created += 1
    if created:
        db.commit()
    return created