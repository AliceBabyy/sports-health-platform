"""趋势聚合单测（BD-10~14）：30 天/月/一月半/半年/年五档、锚点窗口均值、null 断线、同日覆盖取最后（4 表：体重在 body_basic_records）、区间前后翻页。"""
from datetime import date, timedelta

import pytest

from app.core.constants import BODY_COLUMNS, today_local
from app.modules.body import trend_service
from app.modules.body.models import BodyBasicRecord

USER = 1


def _add(db, day: date, value: float, metric="weight"):
    db.add(BodyBasicRecord(user_id=USER, record_date=day, **{BODY_COLUMNS[metric]: value}))
    db.commit()


def test_d30_daily_points(db):
    """30 天档：最近 30 天（含今天）逐日 1 点，取当日值、不做窗口均值。"""
    today = today_local()
    start = today - timedelta(days=29)
    _add(db, start, 60.0)
    _add(db, today, 61.0)
    res = trend_service.build_trend(db, USER, "weight", "d30")
    points = res["points"]
    assert res["range"] == "d30"
    assert len(points) == 30
    assert points[0]["date"] == start.isoformat() and points[0]["value"] == 60.0
    assert points[-1]["date"] == today.isoformat() and points[-1]["value"] == 61.0
    assert all(p["value"] is None for p in points[1:-1])


def test_month_points_month_to_date(db):
    """月档：本月 1 号至今天逐日 1 点，不产出未来日期。"""
    today = today_local()
    first = today.replace(day=1)
    _add(db, first, 62.0)
    points = trend_service.build_trend(db, USER, "weight", "month")["points"]
    assert len(points) == today.day
    assert points[0]["date"] == first.isoformat() and points[0]["value"] == 62.0
    assert points[-1]["date"] == today.isoformat()


def test_same_day_multiple_take_last(db):
    """同日重复添加同组 → 覆盖取最后一次值。"""
    today = today_local()
    for v in (60.0, 60.5, 61.0):
        service_upsert(db, today, v)
    points = trend_service.build_trend(db, USER, "weight", "month")["points"]
    target = next(p for p in points if p["date"] == today.isoformat())
    assert target["value"] == 61.0


def service_upsert(db, day: date, value: float, metric="weight"):
    from app.modules.body import service as body_service

    body_service.upsert_group(db, USER, "basic", day, {metric: value})


def test_half_year_window_average(db):
    today = today_local()
    anchor = today.replace(day=1)  # 本月 1 号锚点
    _add(db, anchor, 60.0)
    _add(db, anchor - timedelta(days=5), 61.0)
    points = trend_service.build_trend(db, USER, "weight", "half_year")["points"]
    # 锚点数 = 6 个月 × 3 锚点(1/10/20 号) − 本月已过期的未来锚点（随运行日期变化）
    future = sum(1 for d in (1, 10, 20) if d > today.day)
    assert len(points) == 6 * 3 - future
    first = next(p for p in points if p["date"] == anchor.isoformat())
    assert first["value"] == 60.5  # 锚点窗口 [锚点-10天, 锚点] 内两条取均值


def test_year_window_average_and_null(db):
    today = today_local()
    anchor = today.replace(day=15) if today.day >= 15 else today.replace(day=1)
    if anchor > today:
        anchor = today.replace(day=1)
    _add(db, anchor, 65.0)
    points = trend_service.build_trend(db, USER, "weight", "year")["points"]
    assert len(points) <= 24
    first = next(p for p in points if p["date"] == anchor.isoformat())
    assert first["value"] == 65.0
    # 其余锚点窗口无记录 → null
    for p in points:
        if p["date"] != anchor.isoformat():
            assert p["value"] is None


def test_d45_daily_points(db):
    """一月半档：最近 45 天（含今天）逐日 1 点，取当日值、不做窗口均值。"""
    today = today_local()
    start = today - timedelta(days=44)
    _add(db, start, 60.0)
    _add(db, today, 62.0)
    points = trend_service.build_trend(db, USER, "weight", "d45")["points"]
    assert len(points) == 45
    assert points[0]["date"] == start.isoformat() and points[0]["value"] == 60.0
    assert points[-1]["date"] == today.isoformat() and points[-1]["value"] == 62.0
    # 中间无记录的日期为 null，不被窗口均值填平
    assert all(p["value"] is None for p in points[1:-1])


@pytest.mark.parametrize("range_key", ["week", "two_month", "daily"])
def test_unknown_range_raises(db, range_key):
    with pytest.raises(ValueError):
        trend_service.build_trend(db, USER, "weight", range_key)


def test_d30_anchor_pages_back(db):
    """30 天档指定锚点：窗口整体回退 30 天，next_anchor 指回最新窗口。"""
    today = today_local()
    anchor = today - timedelta(days=30)
    _add(db, anchor, 60.0)
    res = trend_service.build_trend(db, USER, "weight", "d30", anchor)
    assert res["anchor"] == anchor.isoformat()
    assert res["points"][0]["date"] == (anchor - timedelta(days=29)).isoformat()
    assert res["points"][-1]["date"] == anchor.isoformat()
    assert res["points"][-1]["value"] == 60.0
    assert res["prev_anchor"] == (anchor - timedelta(days=30)).isoformat()
    assert res["next_anchor"] == today.isoformat()


def test_month_anchor_previous_month_is_full(db):
    today = today_local()
    prev_end = today.replace(day=1) - timedelta(days=1)
    _add(db, prev_end, 61.0)
    res = trend_service.build_trend(db, USER, "weight", "month", prev_end)
    assert res["points"][0]["date"] == prev_end.replace(day=1).isoformat()
    assert len(res["points"]) == prev_end.day          # 历史月取整月，不只到今天
    assert res["points"][-1]["value"] == 61.0
    assert res["label"] == f"{prev_end.year}年{prev_end.month}月"
    assert res["prev_anchor"] == (prev_end.replace(day=1) - timedelta(days=1)).isoformat()
    assert res["next_anchor"] == today.isoformat()     # 回到最新（本月截至今天）


def test_month_latest_has_no_next(db):
    today = today_local()
    res = trend_service.build_trend(db, USER, "weight", "month")
    assert res["anchor"] == today.isoformat()
    assert res["label"] == f"{today.year}年{today.month}月"
    assert res["next_anchor"] is None
    assert res["prev_anchor"] is not None


def test_half_year_anchor_previous_block(db):
    """半年档回退 6 个月：历史整段含 6×3 个锚点，next 回到最新窗口。"""
    today = today_local()
    prev_end = today.replace(day=1) - timedelta(days=1)
    res = trend_service.build_trend(db, USER, "weight", "half_year", prev_end)
    assert len(res["points"]) == 18
    assert date.fromisoformat(res["points"][0]["date"]).day == 1
    assert res["next_anchor"] == today.isoformat()


def test_year_anchor_previous_block(db):
    today = today_local()
    prev_end = today.replace(day=1) - timedelta(days=1)
    res = trend_service.build_trend(db, USER, "weight", "year", prev_end)
    assert len(res["points"]) == 24
    assert res["next_anchor"] == today.isoformat()


def test_future_anchor_clamped_to_today(db):
    today = today_local()
    res = trend_service.build_trend(db, USER, "weight", "d30", today + timedelta(days=15))
    assert res["anchor"] == today.isoformat()
    assert res["next_anchor"] is None


def test_trend_endpoint_rejects_invalid_anchor(db):
    """接口层：非法格式与未来日期都返回 400，不进入聚合。"""
    from types import SimpleNamespace

    from app.core.exceptions import AppError
    from app.modules.body.router_api import trend as trend_endpoint

    user = SimpleNamespace(id=USER)
    with pytest.raises(AppError):
        trend_endpoint(metric="weight", range="month", anchor="2026-13-01", db=db, user=user)
    with pytest.raises(AppError):
        trend_endpoint(
            metric="weight",
            range="month",
            anchor=(today_local() + timedelta(days=1)).isoformat(),
            db=db,
            user=user,
        )
