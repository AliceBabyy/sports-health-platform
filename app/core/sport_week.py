"""运动模块统一的周窗口与聚合（2026-12-05，2026-12-05 合并日/周）。

健身/游泳/舞蹈页面统一为「周视图在上 + 选中日详情在下」：
- 周口径固定为 ISO 周（周一 00:00 ~ 周日），锚点日落在哪一周就取哪一周；
- 七日逐日返回该运动全部计划/记录（完整对象，可直接打开编辑弹窗），页面常驻展示；
- 日汇总与周汇总只把 recorded 计入时长与热量，planned 单独计数；
- 页面路由的区间标签、前后步进也由这里统一生成，避免三个模块各写一套。
"""
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.core.constants import TR_STATUS_PLANNED, TR_STATUS_RECORDED, monday_of, today_local

WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
GRANULARITIES = ("day", "week")


def normalize_granularity(value: str | None) -> str:
    """只接受 day / week，其余（含空值）回落到 day。"""
    return value if value in GRANULARITIES else "day"


def week_bounds(anchor: date) -> tuple[date, date, list[date]]:
    """锚点日所在 ISO 周：返回 (周一, 周日, 七日列表)。"""
    start = monday_of(anchor)
    end = start + timedelta(days=6)
    return start, end, [start + timedelta(days=i) for i in range(7)]


def page_period(anchor: date, granularity: str) -> dict:
    """页面头部周期上下文：标题区间、前后步进日、今天是否落在区间内。

    周视图步进 ±7 天并保留当前星期；日视图步进 ±1 天。
    """
    granularity = normalize_granularity(granularity)
    today = today_local()
    if granularity == "week":
        start, end, _ = week_bounds(anchor)
        label = f"{start.month}月{start.day:02d}日 – {end.month}月{end.day:02d}日"
        return {
            "granularity": "week",
            "period_start": start.isoformat(),
            "period_end": end.isoformat(),
            "period_label": label,
            "prev_date": (anchor - timedelta(days=7)).isoformat(),
            "next_date": (anchor + timedelta(days=7)).isoformat(),
            "in_period": start <= today <= end,
        }
    return {
        "granularity": "day",
        "period_start": anchor.isoformat(),
        "period_end": anchor.isoformat(),
        "period_label": f"{anchor.month}月{anchor.day:02d}日",
        "prev_date": (anchor - timedelta(days=1)).isoformat(),
        "next_date": (anchor + timedelta(days=1)).isoformat(),
        "in_period": anchor == today,
    }


def _default_minutes(row) -> int:
    return int(row.duration_s or 0) // 60


def _default_kcal(row) -> float:
    return float(row.calories) if getattr(row, "calories", None) is not None else 0.0


def build_week(
    db: Session,
    user_id: int,
    model,
    anchor: date,
    serialize,
    *,
    minutes_of=None,
    kcal_of=None,
) -> dict:
    """按 ISO 周聚合单个运动模块。

    serialize(row) 返回该模块已有的完整对象（训练对象 / 游泳对象 / 舞蹈对象）；
    minutes_of(row) / kcal_of(row) 只在 recorded 行上调用，未传时按 duration_s / calories 取默认口径。
    """
    start, end, days = week_bounds(anchor)
    rows = (
        db.query(model)
        .filter(model.user_id == user_id, model.date >= start, model.date <= end)
        .order_by(model.date.asc(), model.id.asc())
        .all()
    )
    grouped: dict[date, list] = {d: [] for d in days}
    for row in rows:
        grouped.setdefault(row.date, []).append(row)

    out_days = []
    stats = {"plans": 0, "records": 0, "minutes": 0, "kcal": 0.0}
    for day in days:
        plans = records = minutes = 0
        kcal = 0.0
        items = []
        for row in grouped.get(day, []):
            status = getattr(row, "status", None) or TR_STATUS_RECORDED
            if status == TR_STATUS_PLANNED:
                plans += 1
            else:
                records += 1
                minutes += (minutes_of or _default_minutes)(row)
                kcal += (kcal_of or _default_kcal)(row)
            items.append(serialize(row))
        out_days.append(
            {
                "date": day.isoformat(),
                "weekday": WEEKDAY_CN[day.weekday()],
                "plans": plans,
                "records": records,
                "minutes": int(minutes),
                "kcal": round(kcal, 1),
                "list": items,
            }
        )
        stats["plans"] += plans
        stats["records"] += records
        stats["minutes"] += minutes
        stats["kcal"] += kcal

    stats["minutes"] = int(stats["minutes"])
    stats["kcal"] = round(stats["kcal"], 1)
    return {
        "granularity": "week",
        "date": anchor.isoformat(),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "days": out_days,
        "stats": stats,
    }
