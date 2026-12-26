"""状态记录 service：多表 CRUD、跨表合并分页、当日聚合、月历阶段复用周期推算。

口径：
- 五类（食欲 / 肌肉疼痛 / 炎症 / 情绪 / 恢复）各一张表，同用户同类同一天一行（唯一约束在模型层）。
- 评分按类型区分：食欲为 level（五档单选键，可空）；肌肉疼痛 / 炎症 / 恢复为 star（0~5 可空）；情绪为 state（四象限多选键数组，可空）。
- 跨表列表：各类型表分别查询后在内存按日期倒序、id 倒序合并分页；个人日记量级可接受。
- 月历阶段复用 cycle.service.calendar_month 的八阶段推算，三档归并：
  经期（menstrual）/ 卵泡期·排卵期（follicular、follicular_pre、ovulation_day、follicular_post）/ 黄体期（luteal_*）。
  男性与未填性别账号、或无月经记录时不展示阶段（phase 置空）。
"""
import calendar as _calendar
from datetime import date, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.access import is_female
from app.core.exceptions import AppError
from app.modules.cycle import service as cycle_service
from app.modules.state_record.models import (
    APPETITE_LEVELS,
    MOOD_STATES,
    QUICK_STATE_TYPES,
    STATE_MODELS,
    STATE_TYPES,
    STATE_TYPE_LABELS,
    TYPE_APPETITE,
    TYPE_MOOD,
    StateQuickView,
    mood_state_text,
)

# 八阶段 → 状态记录三档分组
PHASE_GROUP_MAP = {
    "menstrual": "menses",
    "follicular": "foll",
    "follicular_pre": "foll",
    "ovulation_day": "foll",
    "follicular_post": "foll",
    "luteal_early": "luteal",
    "luteal_mid": "luteal",
    "luteal_late": "luteal",
}


def _model(type_key: str):
    model = STATE_MODELS.get(type_key)
    if model is None:
        raise AppError(400, "记录类型不合法")
    return model


def to_dict(row, type_key: str) -> dict:
    """记录对象：食欲返回 level/level_label，情绪返回 state/state_labels，其余返回 star。"""
    level = None
    level_label = None
    if type_key == TYPE_MOOD:
        keys = [k for k in (getattr(row, "state", None) or []) if k in MOOD_STATES]
        star = None
    elif type_key == TYPE_APPETITE:
        keys = []
        star = None
        raw_level = getattr(row, "level", None)
        if raw_level in APPETITE_LEVELS:
            level = raw_level
            level_label = APPETITE_LEVELS[raw_level]
    else:
        keys = []
        star = getattr(row, "star", None)
    return {
        "id": row.id,
        "type": type_key,
        "type_label": STATE_TYPE_LABELS[type_key],
        "date": row.date.isoformat(),
        "star": star,
        "level": level,
        "level_label": level_label,
        "state": keys,
        "state_labels": [mood_state_text(k) for k in keys],
        "remark": row.remark,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def list_records(
    db: Session,
    user_id: int,
    page: int = 1,
    page_size: int = 10,
    type_filter: str | None = None,
    exclude_types: str | None = None,
) -> dict:
    """跨表合并分页：日期倒序、id 倒序；exclude 为逗号分隔的记录类型白名单排除项。"""
    page = max(1, int(page))
    page_size = max(1, min(100, int(page_size)))
    if type_filter and type_filter not in STATE_MODELS:
        raise AppError(400, "记录类型不合法")
    excluded: set[str] = set()
    if exclude_types:
        excluded = {t.strip() for t in exclude_types.split(",") if t.strip()}
        if any(t not in STATE_MODELS for t in excluded):
            raise AppError(400, "排除的记录类型不合法")
    if type_filter:
        types = [] if type_filter in excluded else [type_filter]
    else:
        types = [t for t in STATE_TYPES if t not in excluded]
    rows = []
    for t in types:
        rows.extend(db.query(STATE_MODELS[t]).filter(STATE_MODELS[t].user_id == user_id).all())
    rows.sort(key=lambda r: (r.date, r.id), reverse=True)
    total = len(rows)
    start = (page - 1) * page_size
    page_rows = rows[start:start + page_size]
    return {
        "list": [to_dict(r, t) for r, t in ((row, _infer_type(row)) for row in page_rows)],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size if total else 0,
    }


def _infer_type(row) -> str:
    for t, model in STATE_MODELS.items():
        if isinstance(row, model):
            return t
    raise AppError(500, "未知记录类型")


def get_by_date(db: Session, user_id: int, day: date) -> dict:
    """当日各记录项：{type: dict|None}。"""
    result: dict[str, dict | None] = {t: None for t in STATE_TYPES}
    for t in STATE_TYPES:
        model = STATE_MODELS[t]
        row = db.query(model).filter(model.user_id == user_id, model.date == day).first()
        if row is not None:
            result[t] = to_dict(row, t)
    return result


def quick_prompts(db: Session, user_id: int, day: date) -> dict[str, bool]:
    """快捷入口提示标记：当天未填且未点开过 → True；已有记录或已点开 → False。

    仅覆盖手机端有独立入口的三类（食欲 / 心情 / 肌肉疼痛）。
    """
    prompts = {}
    for type_key in QUICK_STATE_TYPES:
        model = STATE_MODELS[type_key]
        has_record = db.query(model.id).filter(
            model.user_id == user_id, model.date == day
        ).first() is not None
        prompts[type_key] = not has_record
    if any(prompts.values()):
        viewed_types = {
            row.type
            for row in db.query(StateQuickView.type).filter(
                StateQuickView.user_id == user_id,
                StateQuickView.date == day,
                StateQuickView.type.in_(QUICK_STATE_TYPES),
            ).all()
        }
        for type_key in viewed_types:
            if type_key in prompts:
                prompts[type_key] = False
    return prompts


def mark_quick_viewed(db: Session, user_id: int, type_key: str, day: date) -> dict:
    """记录用户点开某类快捷记录弹窗（幂等）：点开即不再提示，不论是否保存填写内容。"""
    if type_key not in QUICK_STATE_TYPES:
        raise AppError(400, "快捷记录类型不合法")
    now = datetime.now()
    row = db.query(StateQuickView).filter(
        StateQuickView.user_id == user_id,
        StateQuickView.type == type_key,
        StateQuickView.date == day,
    ).first()
    if row is not None:
        row.viewed_at = now
        db.commit()
    else:
        db.add(StateQuickView(user_id=user_id, type=type_key, date=day, viewed_at=now))
        try:
            db.commit()
        except IntegrityError:
            # 并发首次点开：唯一键冲突时回退为更新已有行
            db.rollback()
            row = db.query(StateQuickView).filter(
                StateQuickView.user_id == user_id,
                StateQuickView.type == type_key,
                StateQuickView.date == day,
            ).first()
            if row is not None:
                row.viewed_at = now
                db.commit()
    return {"ok": True, "type": type_key, "date": day.isoformat(), "viewed_at": now.isoformat(timespec="seconds")}


def get_one(db: Session, user_id: int, type_key: str, record_id: int):
    model = _model(type_key)
    return db.query(model).filter(model.id == record_id, model.user_id == user_id).first()


def _assert_unique(db: Session, user_id: int, type_key: str, day: date, exclude_id: int | None = None) -> None:
    model = _model(type_key)
    q = db.query(model.id).filter(model.user_id == user_id, model.date == day)
    if exclude_id is not None:
        q = q.filter(model.id != exclude_id)
    if q.first():
        raise AppError(409, "该日期已有同类型记录")


def _payload_values(data) -> dict:
    """按类型取评分字段：食欲落 level，情绪落 state，其余类型落 star。"""
    values = {"date": data.date, "remark": data.remark}
    if data.type == TYPE_MOOD:
        values["state"] = list(data.state) if data.state else None
    elif data.type == TYPE_APPETITE:
        values["level"] = data.level
    else:
        values["star"] = data.star
    return values


def create_record(db: Session, user_id: int, data) -> dict:
    _assert_unique(db, user_id, data.type, data.date)
    model = _model(data.type)
    row = model(user_id=user_id, **_payload_values(data))
    db.add(row)
    db.commit()
    db.refresh(row)
    return to_dict(row, data.type)


def update_record(db: Session, user_id: int, record_id: int, data) -> dict | None:
    row = get_one(db, user_id, data.type, record_id)
    if row is None:
        return None
    _assert_unique(db, user_id, data.type, data.date, exclude_id=record_id)
    for field, value in _payload_values(data).items():
        setattr(row, field, value)
    db.commit()
    db.refresh(row)
    return to_dict(row, data.type)


def delete_record(db: Session, user_id: int, type_key: str, record_id: int) -> bool:
    row = get_one(db, user_id, type_key, record_id)
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True


def batch_delete(db: Session, user_id: int, items: list[dict]) -> dict:
    """跨表批量删除：按类型分组，返回成功删除的 [{id, type}]。"""
    deleted: list[dict] = []
    skipped: list[dict] = []
    grouped: dict[str, list[int]] = {}
    for item in items:
        grouped.setdefault(item["type"], []).append(item["id"])
    for type_key, ids in grouped.items():
        model = _model(type_key)
        unique_ids = list(dict.fromkeys(ids))
        rows = db.query(model).filter(model.user_id == user_id, model.id.in_(unique_ids)).all()
        found = {row.id for row in rows}
        for row in rows:
            db.delete(row)
        for rid in unique_ids:
            if rid in found:
                deleted.append({"id": rid, "type": type_key})
            else:
                skipped.append({"id": rid, "type": type_key})
    db.commit()
    return {"deleted": deleted, "skipped": skipped}


def calendar_with_records(db: Session, user, year: int, month: int) -> dict:
    """月历：周期阶段、当日状态类型及本月概览；非女性账号不暴露周期阶段。"""
    cal = cycle_service.calendar_month(db, user.id, year, month)
    has_cycle = bool(cal["overview"]["has_records"]) and is_female(user.gender)

    last_day = _calendar.monthrange(year, month)[1]
    month_start = date(year, month, 1)
    month_end = date(year, month, last_day)
    type_counts = {key: 0 for key in STATE_TYPES}
    types_by_date: dict[str, list[str]] = {}
    for type_key in STATE_TYPES:
        model = STATE_MODELS[type_key]
        rows = (
            db.query(model.date)
            .filter(model.user_id == user.id, model.date >= month_start, model.date <= month_end)
            .all()
        )
        type_counts[type_key] = len(rows)
        for row in rows:
            day_key = row[0].isoformat()
            types_by_date.setdefault(day_key, []).append(type_key)

    days = []
    period_days = 0
    for d in cal["days"]:
        phase_key = d["phase_key"] if has_cycle else None
        record_types = types_by_date.get(d["date"], [])
        if has_cycle and d.get("period_state") == "recorded":
            period_days += 1
        days.append(
            {
                "date": d["date"],
                "phase_key": phase_key,
                "phase_group": PHASE_GROUP_MAP.get(phase_key) if phase_key else None,
                "phase_label": d["phase_label"] if phase_key else None,
                "has_record": bool(record_types),
                "record_types": record_types,
            }
        )
    return {
        "year": year,
        "month": month,
        "cycle_enabled": is_female(user.gender),
        "has_cycle": has_cycle,
        "days": days,
        "summary": {
            "record_days": sum(1 for day in days if day["has_record"]),
            "record_count": sum(type_counts.values()),
            "type_counts": type_counts,
            "period_days": period_days,
        },
    }
