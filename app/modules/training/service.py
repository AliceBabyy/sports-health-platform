"""健身训练 service：id 维度 CRUD、状态机（planned → recorded 一键完成训练）、历史。

2026-11 整改：一日可多个训练计划/记录，一律按 training_id 定位（不再按 (user_id, date) 唯一）。
2026-11-04 整改：started_at/saved_at 改名 start_time/end_time（DateTime），新增 duration_s（训练时长，秒）；
起止时间与训练时长仅记录态填写；填了起止时间且未手填时长时，按 end_time-start_time 自动推导。
- status 为 planned/recorded；历史记录仍可编辑与删除。
"""
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.constants import TR_STATUS_PLANNED, TR_STATUS_RECORDED, today_local
from app.core.exceptions import AppError
from app.core.sport_ops import batch_delete, require_recorded
from app.modules.training.models import (
    TrainingNote,
    TrainingRecord,
    TrainingRecordItem,
    TrainingRecordItemGroup,
)


def _derive_duration_s(start_time, end_time, duration_s):
    """时长口径：手填 duration_s 优先；否则起止时间齐备时自动推导（秒，>0）。"""
    if duration_s is not None:
        return duration_s
    if start_time and end_time:
        secs = (end_time - start_time).total_seconds()
        return int(secs) if secs > 0 else None
    return None


def _group_dict(group: TrainingRecordItemGroup) -> dict:
    return {
        "id": group.id,
        "sort": group.sort,
        "weight_kg": float(group.weight_kg) if group.weight_kg is not None else None,
        "sets": group.sets,
        "reps": group.reps,
    }


def _item_dict(item: TrainingRecordItem) -> dict:
    return {
        "id": item.id,
        "sort": item.sort,
        "exercise_name": item.exercise_name,
        "remark": item.remark,
        "groups": [_group_dict(g) for g in item.groups],
    }


def _reps_number(reps: str | None) -> int | None:
    """reps 字符串化兼容：取首个数字段（如 '12'→12、'10+8'→10、空→None）。"""
    if reps is None:
        return None
    m = ""
    for ch in str(reps).strip():
        if ch.isdigit():
            m += ch
        elif m:
            break
    return int(m) if m else None


def _group_volume(group: TrainingRecordItemGroup) -> float:
    """单行负荷容量 = 重量 × 组数 × 每组个数（三者齐备才计入；reps 取首个数字段）。"""
    if group.weight_kg is None or group.sets is None:
        return 0.0
    reps = _reps_number(group.reps)
    if reps is None:
        return 0.0
    return float(group.weight_kg) * group.sets * reps


def plan_to_dict(plan: TrainingRecord | None) -> dict | None:
    if plan is None:
        return None
    items = plan.items if plan.items is not None else []
    groups = [g for item in items for g in item.groups]
    total_volume = sum(_group_volume(g) for g in groups)
    return {
        "id": plan.id,
        "date": plan.date.isoformat(),
        "status": plan.status,
        "remark": plan.remark,
        "warm_up": plan.warm_up,
        "start_time": plan.start_time.isoformat() if plan.start_time else None,
        "end_time": plan.end_time.isoformat() if plan.end_time else None,
        "duration_s": plan.duration_s,
        "avg_heart_rate": plan.avg_heart_rate,
        "max_heart_rate": plan.max_heart_rate,
        "calories": float(plan.calories) if plan.calories is not None else None,
        "item_count": len(items),
        "total_sets": sum((g.sets or 0) for g in groups),
        "total_volume": round(total_volume, 1),
        "items": [_item_dict(i) for i in items],
        "note": (
            {
                "id": plan.note.id,
                "rating": plan.note.rating,
                "best_movement": plan.note.best_movement,
                "notes": plan.note.notes,
                "next_steps": plan.note.next_steps,
                "status_text": plan.note.status_text,  # 旧版自由文本，仅历史数据
            }
            if plan.note
            else None
        ),
    }


# ---------- 练后心得（1:1，2026-11） ----------

def get_note(db: Session, user_id: int, training_id: int) -> TrainingNote | None:
    plan = get_plan(db, user_id, training_id)
    return plan.note if plan else None


def upsert_note(db: Session, user_id: int, training_id: int, *, rating, best_movement, notes, next_steps):
    """心得 upsert：计划归属校验 → 有则改、无则建。rating 限定 1~5。"""
    plan = get_plan_or_404(db, user_id, training_id)
    require_recorded(plan)
    if rating is not None and not (1 <= rating <= 5):
        raise AppError(400, "自我评估需为 1~5 星")
    note = plan.note
    if note is None:
        note = TrainingNote(training_id=plan.id)
        plan.note = note
    note.rating = rating
    note.best_movement = best_movement or None
    note.notes = notes or None
    note.next_steps = next_steps or None
    db.commit()
    db.refresh(note)
    return note


# ---------- 查询 ----------

def get_plan(db: Session, user_id: int, training_id: int) -> TrainingRecord | None:
    """按 training_id 取单个计划（校验归属）。"""
    return (
        db.query(TrainingRecord)
        .filter(TrainingRecord.id == training_id, TrainingRecord.user_id == user_id)
        .first()
    )


def get_plan_or_404(db: Session, user_id: int, training_id: int) -> TrainingRecord:
    plan = get_plan(db, user_id, training_id)
    if plan is None:
        raise AppError(404, "训练计划不存在")
    return plan


def get_plans_by_date(db: Session, user_id: int, date: date) -> list[TrainingRecord]:
    """某日全部计划/记录（按创建顺序，即 id 升序）。"""
    return (
        db.query(TrainingRecord)
        .filter(TrainingRecord.user_id == user_id, TrainingRecord.date == date)
        .order_by(TrainingRecord.id.asc())
        .all()
    )


# ---------- 写（id 维度 CRUD） ----------

def replace_items(plan: TrainingRecord, items_payload) -> None:
    """整体替换计划明细；动作名称、备注与各行负荷按统一契约落库，三项全空的负荷行丢弃。"""
    plan.items.clear()
    for idx, payload in enumerate(items_payload):
        item = TrainingRecordItem(
            sort=idx + 1,
            exercise_name=payload.exercise_name,
            remark=payload.remark or None,
        )
        group_sort = 0
        for group in payload.groups or []:
            if group.weight_kg is None and group.sets is None and not group.reps:
                continue
            group_sort += 1
            item.groups.append(
                TrainingRecordItemGroup(
                    sort=group_sort,
                    weight_kg=group.weight_kg,
                    sets=group.sets,
                    reps=group.reps or None,
                )
            )
        plan.items.append(item)


def create_plan(
    db: Session,
    user_id: int,
    date: date,
    items_payload,
    remark: str | None = None,
    warm_up: str | None = None,
    status: str = TR_STATUS_PLANNED,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    duration_s: int | None = None,
    avg_heart_rate: int | None = None,
    max_heart_rate: int | None = None,
    calories=None,
    auto_end_time: bool = True,
) -> TrainingRecord:
    """新建计划/记录（TR-03）：一日可多个，无需查重；status 可指定（导入数据直接落 recorded，2026-11-04）。

    起止时间/时长计划态与记录态均可落库（均可空）。
    auto_end_time=True 时记录态未给结束时间取当前时刻（手动新建沿用）；导入三处（Excel/JSON/AI）传 False，
    结束时间没填就保持为空，页面显示「—」（2026-11-10）。
    """
    plan = TrainingRecord(user_id=user_id, date=date, status=status, remark=remark or None,
                          warm_up=warm_up or None)
    plan.start_time = start_time
    plan.end_time = end_time or (
        datetime.now() if (status == TR_STATUS_RECORDED and auto_end_time) else None
    )
    plan.duration_s = _derive_duration_s(start_time, plan.end_time, duration_s)
    # 心率与热量计划态/记录态均可落库（均可空，2026-11-10 起前端与导入均可填）
    plan.avg_heart_rate = avg_heart_rate
    plan.max_heart_rate = max_heart_rate
    plan.calories = calories
    db.add(plan)
    db.flush()
    replace_items(plan, items_payload)
    db.commit()
    db.refresh(plan)
    return plan


def update_plan(
    db: Session,
    user_id: int,
    training_id: int,
    date: date,
    items_payload,
    remark: str | None = None,
    warm_up: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    duration_s: int | None = None,
    avg_heart_rate: int | None = None,
    max_heart_rate: int | None = None,
    calories=None,
    status: str | None = None,
) -> TrainingRecord:
    """编辑计划/记录（TR-03，含页面内「+ 追加一行」的落库路径）。

    2026-11-04 起放开 recorded 锁定：训练历史中的记录数据允许编辑（改动作明细/备注/归属日期）。
    2026-12-25 起可选 status：按计划训练结束时随编辑一并把 planned 更新为 recorded（记录态不可改回计划）。
    """
    plan = get_plan_or_404(db, user_id, training_id)
    if status is not None:
        if status not in (TR_STATUS_PLANNED, TR_STATUS_RECORDED):
            raise AppError(400, "训练状态不合法")
        if plan.status == TR_STATUS_RECORDED and status == TR_STATUS_PLANNED:
            raise AppError(400, "训练记录不能改回计划")
        plan.status = status
    plan.date = date
    plan.remark = remark or None
    plan.warm_up = warm_up or None
    plan.start_time = start_time
    plan.end_time = end_time
    if plan.status == TR_STATUS_RECORDED and plan.end_time is None:
        plan.end_time = datetime.now()
    plan.duration_s = _derive_duration_s(start_time, plan.end_time, duration_s)
    # 心率与热量计划态/记录态均可编辑（均可空，2026-11-10 起前端可填）
    plan.avg_heart_rate = avg_heart_rate
    plan.max_heart_rate = max_heart_rate
    plan.calories = calories
    replace_items(plan, items_payload)
    db.commit()
    db.refresh(plan)
    return plan


def delete_plan(db: Session, user_id: int, training_id: int) -> bool:
    """删除计划/记录（级联删 items/note）。2026-11-04 起放开 recorded 锁定，历史记录可删。"""
    plan = get_plan(db, user_id, training_id)
    if plan is None:
        return False
    db.delete(plan)
    db.commit()
    return True


def batch_delete_plans(db: Session, user_id: int, training_ids: list[int]) -> dict:
    return batch_delete(db, TrainingRecord, user_id, training_ids)


# ---------- 状态机（planned → recorded 一键完成训练） ----------

def complete_plan(db: Session, user_id: int, training_id: int) -> TrainingRecord:
    """一键完成训练（2026-11-03 替代原计时记录模式）：planned → recorded，写 end_time（不强制写起止/时长）。

    2026-11-04 起移除「仅当日」限制：任意日期的计划均可标记为完成训练；
    起止时间与训练时长可在记录编辑弹窗里补录。
    """
    plan = get_plan_or_404(db, user_id, training_id)
    if plan.status == TR_STATUS_RECORDED:
        raise AppError(400, "该计划已是训练记录，请勿重复完成")
    plan.status = TR_STATUS_RECORDED
    plan.end_time = datetime.now()
    db.commit()
    db.refresh(plan)
    return plan


def copy_plan_to_date(db: Session, user_id: int, training_id: int, target_date: date) -> TrainingRecord:
    """一键复用：以某计划/记录的动作明细与备注为模板，在目标日期新建一个 planned 计划（2026-11-04）。

    用于训练历史「一键设为当日计划」：复用以前练过的内容，today 新建计划。
    """
    src = get_plan_or_404(db, user_id, training_id)
    plan = TrainingRecord(user_id=user_id, date=target_date, status=TR_STATUS_PLANNED,
                          remark=src.remark, warm_up=src.warm_up)
    db.add(plan)
    db.flush()
    for i in src.items:
        new_item = TrainingRecordItem(sort=i.sort, exercise_name=i.exercise_name, remark=i.remark)
        for g in i.groups:
            new_item.groups.append(
                TrainingRecordItemGroup(sort=g.sort, weight_kg=g.weight_kg, sets=g.sets, reps=g.reps)
            )
        plan.items.append(new_item)
    db.commit()
    db.refresh(plan)
    return plan


def history(db: Session, user_id: int, page: int = 1, page_size: int = 10):
    """Training plans and records, newest date and ID first."""
    from app.core.pagination import paginate

    q = db.query(TrainingRecord).filter(TrainingRecord.user_id == user_id)
    return paginate(q, page, page_size, order_by=(TrainingRecord.date.desc(), TrainingRecord.id.desc()))


def _week_minutes(plan: TrainingRecord) -> int:
    """周视图分钟口径：与总览一致，duration_s 优先，缺失时按 recorded 的起止时间推导。"""
    if plan.status != TR_STATUS_RECORDED:
        return 0
    return int(_derive_duration_s(plan.start_time, plan.end_time, plan.duration_s) or 0) // 60


def week(db: Session, user_id: int, anchor: date) -> dict:
    """周视图（2026-12-05）：ISO 周七日逐日返回完整训练对象，供健身页日/周切换。"""
    from app.core.sport_week import build_week

    return build_week(
        db, user_id, TrainingRecord, anchor, plan_to_dict,
        minutes_of=_week_minutes,
        kcal_of=lambda r: float(r.calories) if r.calories is not None else 0.0,
    )


def stats(db: Session, user_id: int) -> dict:
    """健身档案（2026-11-04，仿舞蹈档案）：本周/本月累计训练次数与训练时长，仅统计记录态。

    周口径：ISO 周（周一起始）；跨年边界用 isocalendar 的 (year, week) 统一判定。
    时长口径：手填 duration_s 优先，否则按起止时间推导（同 _derive_duration_s）。
    """
    rows = (
        db.query(TrainingRecord)
        .filter(TrainingRecord.user_id == user_id, TrainingRecord.status == TR_STATUS_RECORDED)
        .all()
    )
    now = datetime.now()
    iso = now.isocalendar()  # (year, week, weekday)
    week_count = 0
    week_duration_s = 0
    month_count = 0
    month_duration_s = 0
    for r in rows:
        dur = _derive_duration_s(r.start_time, r.end_time, r.duration_s) or 0
        d = r.date
        if d.isocalendar()[:2] == iso[:2]:
            week_count += 1
            week_duration_s += dur
        if d.year == now.year and d.month == now.month:
            month_count += 1
            month_duration_s += dur
    return {
        "week_count": week_count,
        "week_duration_s": week_duration_s,
        "month_count": month_count,
        "month_duration_s": month_duration_s,
    }
