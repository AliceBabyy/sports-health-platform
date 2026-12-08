"""运动模块周视图（2026-12-05）：ISO 周窗口、逐日计划/记录、仅记录计分钟；2026-12-05 日/周合并为周视图常驻 + 选中日详情。"""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from app.core.constants import TR_STATUS_PLANNED, TR_STATUS_RECORDED, monday_of
from app.core.deps import get_current_user
from app.modules.auth.models import User
from app.modules.dance import service as dance_service
from app.modules.dance.schemas import DanceRecordIn
from app.modules.swim import service as swim_service
from app.modules.swim.schemas import SwimRecordIn
from app.modules.training import service as training_service
from app.modules.training.schemas import PlanItemIn
from database import get_db
from main import app

USER = 1
ANCHOR = date(2026, 12, 2)          # 周三，所在周为 11-30（周一）~ 12-06（周日）
MONDAY = monday_of(ANCHOR)
ITEM = PlanItemIn(exercise_name="杠铃深蹲", body_part="腿", weight_kg=70, sets=5, reps="8")


@pytest.fixture()
def client(db):
    user = User(id=11, username="week", password_hash="unused", display_name="Week")
    db.add(user)
    db.commit()

    def fake_user(request: Request):
        request.state.user = user
        return user

    app.dependency_overrides[get_current_user] = fake_user
    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_training_week_bounds_and_counts(db):
    training_service.create_plan(db, USER, MONDAY, [ITEM])                     # 计划
    recorded = training_service.create_plan(db, USER, MONDAY + timedelta(days=2), [ITEM])
    recorded.status = TR_STATUS_RECORDED
    recorded.duration_s = 2700
    recorded.remark = "练腿日"
    db.commit()
    # 下周一不得进入本周；本周周日必须包含（区间右端闭合）
    training_service.create_plan(db, USER, MONDAY + timedelta(days=6), [ITEM])
    training_service.create_plan(db, USER, MONDAY + timedelta(days=7), [ITEM])

    res = training_service.week(db, USER, ANCHOR)
    assert res["granularity"] == "week"
    assert res["start"] == MONDAY.isoformat()
    assert res["end"] == (MONDAY + timedelta(days=6)).isoformat()
    assert len(res["days"]) == 7
    assert [d["weekday"] for d in res["days"]] == ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

    day0 = res["days"][0]
    assert day0["plans"] == 1 and day0["records"] == 0 and day0["minutes"] == 0
    assert day0["list"][0]["status"] == TR_STATUS_PLANNED
    assert day0["list"][0]["items"][0]["exercise_name"] == "杠铃深蹲"

    day2 = res["days"][2]
    assert day2["plans"] == 0 and day2["records"] == 1 and day2["minutes"] == 45
    assert day2["list"][0]["remark"] == "练腿日"

    # 汇总只含本周：2 计划 + 1 记录，计划态不计时长；下周一的计划被排除
    assert res["stats"] == {"plans": 2, "records": 1, "minutes": 45, "kcal": 0.0}
    assert res["days"][6]["plans"] == 1   # 周日（end）包含在区间内


def test_swim_and_dance_week_counts(db):
    swim_service.create_record(
        db, USER,
        SwimRecordIn(date=MONDAY, status=TR_STATUS_PLANNED, distance_m=1000),
    )
    swim_service.create_record(
        db, USER,
        SwimRecordIn(date=MONDAY + timedelta(days=1), status=TR_STATUS_RECORDED,
                     distance_m=1500, duration_s=1800, calories=Decimal("120")),
    )
    dance_service.create_record(
        db, USER,
        DanceRecordIn(date=MONDAY + timedelta(days=3), status=TR_STATUS_RECORDED,
                      dance_type="爵士", stars=4, duration_s=3600, calories=Decimal("200")),
    )

    sw = swim_service.week(db, USER, ANCHOR)
    assert sw["days"][0]["plans"] == 1 and sw["days"][0]["list"][0]["distance_m"] == 1000
    assert sw["days"][1]["records"] == 1 and sw["days"][1]["minutes"] == 30
    assert sw["days"][1]["kcal"] == 120.0
    assert sw["stats"] == {"plans": 1, "records": 1, "minutes": 30, "kcal": 120.0}

    da = dance_service.week(db, USER, ANCHOR)
    assert da["days"][3]["records"] == 1 and da["days"][3]["minutes"] == 60
    assert da["days"][3]["list"][0]["dance_type"] == "爵士"
    assert da["stats"] == {"plans": 0, "records": 1, "minutes": 60, "kcal": 200.0}


@pytest.mark.parametrize("prefix,payload", [
    ("/api/training", {"date": "2026-12-01", "status": "recorded",
                       "items": [{"exercise_name": "深蹲"}], "duration_s": 1800}),
    ("/api/swim-records", {"date": "2026-12-01", "status": "recorded",
                           "distance_m": 800, "duration_s": 1800}),
    ("/api/dance-records", {"date": "2026-12-01", "status": "recorded",
                            "dance_type": "爵士", "stars": 4, "duration_s": 3600}),
])
def test_week_api_smoke(client, prefix, payload):
    created = client.post(prefix, json=payload)
    assert created.status_code == 200, created.text
    res = client.get(prefix + "/week", params={"date": "2026-12-02"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["start"] == "2026-11-30" and body["end"] == "2026-12-06"
    assert body["days"][1]["records"] == 1
    assert body["stats"]["records"] == 1


def test_page_period_week_context(monkeypatch):
    from app.core import sport_week
    from app.core.sport_week import normalize_granularity, page_period

    # 固定“今天”为锚点日，避免用当前系统日期跑测试时 in_period 随日期漂移
    monkeypatch.setattr(sport_week, "today_local", lambda: ANCHOR)
    period = page_period(ANCHOR, "week")
    assert normalize_granularity("month") == "day"
    assert period["granularity"] == "week"
    assert period["period_start"] == "2026-11-30"
    assert period["period_end"] == "2026-12-06"
    assert period["prev_date"] == "2026-11-25"
    assert period["next_date"] == "2026-12-09"
    assert period["period_label"] == "11月30日 – 12月06日"
    assert period["in_period"] is True    # 2026-12-05 落在该周
    assert page_period(ANCHOR - timedelta(days=14), "week")["in_period"] is False


def test_sport_pages_render_merged_week_and_day(client):
    """三运动页固定周视图在上、选中日详情在下，不再出现日/周切换。"""
    for path in ("/training", "/swim", "/dance"):
        res = client.get(path, params={"date": "2026-12-02"})
        assert res.status_code == 200, (path, res.text)
        html = res.text
        assert 'id="weekPanel"' in html and 'id="dayPanel"' in html
        assert 'id="granularitySeg"' not in html and "sw-seg" not in html
        assert 'id="dayDateLabel"' in html

