"""饮食每日目标：近 30 天运动记录统计（仅记录态；起步 14 天）。

- 抗阻 = training_records；有氧 = swim_records + dance_records；
- 同一天同类多条合并为 1 次（时长相加）；duration_s 缺失时用起止时间差补；
  时长 ≤0 或 >360 分钟的异常记录剔除；
- 统计窗口 = max(最早记录日, 今天 − 29 天) ~ 今天，周数 = 窗口天数 / 7；
- 每周次数 = 训练天数 ÷ 周数（1 位小数），每次时长 = 总时长 ÷ 天数，四舍五入到 5 分钟。
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.modules.dance.models import DanceRecord
from app.modules.diet.constants import (
    ACTIVITY_MAX_SESSION_MINUTES,
    ACTIVITY_MIN_DAYS,
    ACTIVITY_WINDOW_DAYS,
)
from app.modules.swim.models import SwimRecord
from app.modules.training.models import TrainingRecord

_STATUS_RECORDED = "recorded"
# (统计类别, 模型)：training 记为抗阻，游泳与舞蹈记为有氧
_SPORT_MODELS = (
    ("strength", TrainingRecord),
    ("aerobic", SwimRecord),
    ("aerobic", DanceRecord),
)


def _empty_group() -> dict:
    return {"sessions_per_week": 0.0, "minutes_per_session": 0}


def _record_minutes(duration_s, start_time, end_time) -> float | None:
    """单条记录的有效时长（分钟）；补不出来或明显异常返回 None。"""
    if duration_s is not None:
        minutes = float(duration_s) / 60.0
    elif start_time is not None and end_time is not None and end_time > start_time:
        minutes = (end_time - start_time).total_seconds() / 60.0
    else:
        return None
    if minutes <= 0 or minutes > ACTIVITY_MAX_SESSION_MINUTES:
        return None
    return minutes


def activity_stats(db: Session, user_id: int, today: date | None = None) -> dict:
    """统计用户近 30 天（记录态）的抗阻/有氧运动量。

    status: ready（满足起步 14 天可自动统计）/ insufficient（无记录或不足 14 天，需用户自填）。
    """
    today = today or date.today()
    window_start_floor = today - timedelta(days=ACTIVITY_WINDOW_DAYS - 1)
    earliest: date | None = None
    buckets: dict[str, dict[date, float]] = {"strength": {}, "aerobic": {}}

    for kind, model in _SPORT_MODELS:
        first = (
            db.query(func.min(model.date))
            .filter(model.user_id == user_id, model.status == _STATUS_RECORDED)
            .scalar()
        )
        if first is not None and (earliest is None or first < earliest):
            earliest = first
        rows = (
            db.query(model.date, model.duration_s, model.start_time, model.end_time)
            .filter(
                model.user_id == user_id,
                model.status == _STATUS_RECORDED,
                model.date >= window_start_floor,
                model.date <= today,
            )
            .all()
        )
        day_map = buckets[kind]
        for row_date, duration_s, start_time, end_time in rows:
            minutes = _record_minutes(duration_s, start_time, end_time)
            if minutes is None:
                continue
            day_map[row_date] = day_map.get(row_date, 0.0) + minutes

    base = {
        "window_end": today.isoformat(),
        "window_start": window_start_floor.isoformat(),
        "window_days": 0,
        "earliest_date": earliest.isoformat() if earliest else None,
        "record_days": 0,
        "strength": _empty_group(),
        "aerobic": _empty_group(),
    }
    if earliest is None:
        return {**base, "status": "insufficient", "reason": "暂无运动记录，请填写每周运动情况"}
    if (today - earliest).days < ACTIVITY_MIN_DAYS:
        return {**base, "status": "insufficient", "reason": "运动记录不足 2 周，请填写每周运动情况"}

    start = max(earliest, window_start_floor)
    window_days = (today - start).days + 1
    weeks = window_days / 7.0

    def group_of(day_map: dict[date, float]) -> dict:
        day_count = len(day_map)
        if day_count == 0:
            return _empty_group()
        total_minutes = sum(day_map.values())
        sessions = round(day_count / weeks, 1)
        minutes = max(5, int(round(total_minutes / day_count / 5.0) * 5))
        return {"sessions_per_week": sessions, "minutes_per_session": minutes}

    strength = group_of(buckets["strength"])
    aerobic = group_of(buckets["aerobic"])
    return {
        **base,
        "status": "ready",
        "reason": None,
        "window_start": start.isoformat(),
        "window_days": window_days,
        "record_days": len(set(buckets["strength"]) | set(buckets["aerobic"])),
        "strength": strength,
        "aerobic": aerobic,
    }