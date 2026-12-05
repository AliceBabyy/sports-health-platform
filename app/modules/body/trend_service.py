"""趋势聚合服务（BD-10~14）：30 天/月/一月半/半年/年五档，锚点+窗口均值，null 断线。

口径（2026-12-05 增加区间翻页）：
- d30         ：截至锚点的最近 30 天逐日 1 点，取当日记录值（无记录 null）
- month       ：锚点所在月 1 号至锚点逐日 1 点（历史月为整月，本月截至今天）
- d45         ：截至锚点的最近 45 天逐日 1 点
- half_year   ：锚点所在月及前 5 个月，每月 1/10/20 号共 18 锚点，窗口 [锚点-10天, 锚点] 共 11 天取均值
- year        ：锚点所在月及前 11 个月，每月 1/15 号共 24 锚点，窗口 [锚点-15天, 锚点] 共 16 天取均值
锚点 anchor 为窗口末日，缺省为今天；历史区间由 prev_anchor / next_anchor 逐段回退或前进，
next_anchor 为空表示已是最新窗口。同日多条按 BD-02 归一为当日最后一条再参与计算；窗口内无记录 → null。
"""
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.core.constants import (
    HALF_YEAR_ANCHOR_DAYS,
    HALF_YEAR_WINDOW_BACK,
    TREND_DAYS_30,
    TREND_DAYS_45,
    YEAR_ANCHOR_DAYS,
    YEAR_WINDOW_BACK,
    today_local,
)
from app.modules.body.service import normalize_day_values


def _daily_points(day_map: dict[date, float], span: int, end: date) -> list[dict]:
    """以 end 为末点向前共 span 天（含 end）逐日 1 点，取当日记录值。"""
    start = end - timedelta(days=span - 1)
    points = []
    for i in range(span):
        d = start + timedelta(days=i)
        points.append({"date": d.isoformat(), "value": day_map.get(d)})
    return points


def _month_points(day_map: dict[date, float], end: date) -> list[dict]:
    """end 所在月 1 号至 end 逐日 1 点（历史月为整月，本月截至今天）。"""
    first = end.replace(day=1)
    points = []
    for day in range(1, end.day + 1):
        d = first.replace(day=day)
        points.append({"date": d.isoformat(), "value": day_map.get(d)})
    return points


def _window_average(day_map: dict[date, float], anchor: date, back: int) -> float | None:
    values = []
    for i in range(back + 1):  # [锚点-back, 锚点] 含两端共 back+1 天
        v = day_map.get(anchor - timedelta(days=i))
        if v is not None:
            values.append(v)
    if not values:
        return None
    return round(sum(values) / len(values), 2)


def _half_year_points(day_map: dict[date, float], end: date) -> list[dict]:
    points = []
    for month_offset in range(5, -1, -1):  # 6 个月，最旧在前
        year_month = _shift_month(end, -month_offset)
        for day in HALF_YEAR_ANCHOR_DAYS:
            try:
                anchor = year_month.replace(day=day)
            except ValueError:
                continue
            if anchor > end:
                continue  # 窗口末点之后的锚点不产出
            points.append(
                {"date": anchor.isoformat(), "value": _window_average(day_map, anchor, HALF_YEAR_WINDOW_BACK)}
            )
    return points


def _year_points(day_map: dict[date, float], end: date) -> list[dict]:
    points = []
    for month_offset in range(11, -1, -1):  # 12 个月
        year_month = _shift_month(end, -month_offset)
        for day in YEAR_ANCHOR_DAYS:
            try:
                anchor = year_month.replace(day=day)
            except ValueError:
                continue
            if anchor > end:
                continue
            points.append(
                {"date": anchor.isoformat(), "value": _window_average(day_map, anchor, YEAR_WINDOW_BACK)}
            )
    return points


def _shift_month(day: date, offset: int) -> date:
    """将日期平移 offset 个月（保持日，溢出时取当月最后一天）。"""
    month_index = day.year * 12 + (day.month - 1) + offset
    year, month = divmod(month_index, 12)
    month += 1
    from calendar import monthrange

    return date(year, month, min(day.day, monthrange(year, month)[1]))


def _month_last(day: date) -> date:
    from calendar import monthrange

    return day.replace(day=monthrange(day.year, day.month)[1])


def _next_daily_anchor(end: date, span: int, today: date) -> date | None:
    """向后翻一段（仍不越过今天）；已是最新窗口返回 None。"""
    if end >= today:
        return None
    return min(end + timedelta(days=span), today)


def _next_month_anchor(end: date, months: int, today: date) -> date | None:
    """按月步进到下一段的月末；跨入当前月时收口到今天，已是最新窗口返回 None。"""
    candidate = _month_last(_shift_month(end, months))
    if candidate <= end:
        return None
    if candidate < today:
        return candidate
    if end >= today:
        return None
    return today


def _format_span(start: date, end: date) -> str:
    if start.year == end.year:
        return f"{start:%Y.%m.%d} – {end:%m.%d}"
    return f"{start:%Y.%m.%d} – {end:%Y.%m.%d}"


def _format_months(start: date, end: date) -> str:
    if start.year == end.year:
        return f"{start:%Y.%m} – {end:%m}"
    return f"{start:%Y.%m} – {end:%Y.%m}"


def build_trend(
    db: Session,
    user_id: int,
    metric: str,
    range_key: str,
    anchor: date | None = None,
) -> dict:
    """返回该档位、以 anchor（窗口末日，缺省今天）为末点的趋势与前后区间锚点。"""
    day_map = normalize_day_values(db, user_id, metric)
    today = today_local()
    end = min(anchor or today, today)

    if range_key == "d30":
        span = TREND_DAYS_30
        points = _daily_points(day_map, span, end)
        label = _format_span(end - timedelta(days=span - 1), end)
        prev_anchor = end - timedelta(days=span)
        next_anchor = _next_daily_anchor(end, span, today)
    elif range_key == "d45":
        span = TREND_DAYS_45
        points = _daily_points(day_map, span, end)
        label = _format_span(end - timedelta(days=span - 1), end)
        prev_anchor = end - timedelta(days=span)
        next_anchor = _next_daily_anchor(end, span, today)
    elif range_key == "month":
        points = _month_points(day_map, end)
        label = f"{end.year}年{end.month}月"
        prev_anchor = _month_last(_shift_month(end, -1))
        next_anchor = _next_month_anchor(end, 1, today)
    elif range_key == "half_year":
        points = _half_year_points(day_map, end)
        label = _format_months(_shift_month(end, -5), end)
        prev_anchor = _month_last(_shift_month(end, -6))
        next_anchor = _next_month_anchor(end, 6, today)
    elif range_key == "year":
        points = _year_points(day_map, end)
        label = _format_months(_shift_month(end, -11), end)
        prev_anchor = _month_last(_shift_month(end, -12))
        next_anchor = _next_month_anchor(end, 12, today)
    else:
        raise ValueError("不支持的档位")

    return {
        "range": range_key,
        "anchor": end.isoformat(),
        "label": label,
        "prev_anchor": prev_anchor.isoformat() if prev_anchor else None,
        "next_anchor": next_anchor.isoformat() if next_anchor else None,
        "points": points,
    }
