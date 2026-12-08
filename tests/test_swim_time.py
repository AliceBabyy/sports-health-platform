"""游泳时长（2026-12-05）：分钟 + 秒录入、后端换算、Excel / JSON 导入与旧数据兼容。"""
from datetime import date, datetime
from io import BytesIO

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from app.core.deps import get_current_user
from app.modules.auth.models import User
from app.modules.swim import excel_io, json_import, service
from app.modules.swim.schemas import SwimRecordIn
from database import get_db
from main import app

USER = 1


@pytest.fixture()
def client(db):
    user = User(id=71, username="swimtime", password_hash="unused", display_name="Swim")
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


def _workbook(headers: list, rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = excel_io.SHEET_NAME
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_template_has_minute_second_columns_without_times():
    ws = load_workbook(excel_io.build_template())[excel_io.SHEET_NAME]
    headers = [c.value for c in ws[1]]
    assert "时长(分)" in headers and "时长(秒)" in headers
    assert "开始时间" not in headers and "结束时间" not in headers
    assert "练习计划" in headers


def test_excel_parses_minute_and_second():
    content = _workbook(excel_io.HEADERS, [["2026-11-03", 1500, 40, 30, "自由泳"]])
    valid, errors = excel_io.validate_rows(excel_io.parse_workbook(content))
    assert errors == []
    row = valid[0]
    assert row["duration_s"] == 2430          # 40 分 30 秒
    assert row["main_stroke"] == "freestyle"
    assert row["start_time"] is None and row["end_time"] is None


def test_excel_parses_practice_plan_multiline():
    plan = "热身 200m 自由泳\n主项 4×400m，组间休息 30 秒"
    content = _workbook(excel_io.HEADERS, [["2026-11-03", 1500, 40, 30, "自由泳", None, None, None, None, None, None, None, plan]])
    valid, errors = excel_io.validate_rows(excel_io.parse_workbook(content))
    assert errors == []
    assert valid[0]["practice_plan"] == plan


def test_json_accepts_practice_plan_multiline():
    plan = "热身 200m\n主项 4×200m"
    valid, errors = json_import.validate_json_records([
        {"date": "2026-11-03", "distance_m": 1500, "duration_min": 40, "practice_plan": plan},
    ])
    assert errors == []
    assert valid[0]["practice_plan"] == plan


def test_excel_minute_only_still_works():
    content = _workbook(["日期", "距离(m)", "时长(分)", "主泳姿"], [["2026-11-03", 1500, 40, "自由泳"]])
    valid, errors = excel_io.validate_rows(excel_io.parse_workbook(content))
    assert errors == []
    assert valid[0]["duration_s"] == 2400


def test_excel_legacy_minute_header_still_imports():
    content = _workbook(
        ["日期", "距离(m)", "时长(分钟)", "主泳姿", "备注"],
        [["2026-11-03", 1500, 40, "自由泳", "旧模板"]],
    )
    valid, errors = excel_io.validate_rows(excel_io.parse_workbook(content))
    assert errors == []
    assert valid[0]["start_time"] is None
    assert valid[0]["duration_s"] == 2400


def test_excel_legacy_time_columns_still_derive_duration():
    content = _workbook(
        ["日期", "开始时间", "结束时间", "距离(m)", "时长(分钟)", "主泳姿"],
        [["2026-11-03", "19:00", "19:40", 1500, None, "自由泳"]],
    )
    valid, errors = excel_io.validate_rows(excel_io.parse_workbook(content))
    assert errors == []
    row = valid[0]
    assert row["start_time"] == datetime(2026, 11, 3, 19, 0)
    assert row["duration_s"] == 2400


def test_excel_rejects_reversed_legacy_times():
    content = _workbook(
        ["日期", "开始时间", "结束时间", "距离(m)"],
        [["2026-11-03", "20:00", "19:00", 1500]],
    )
    valid, errors = excel_io.validate_rows(excel_io.parse_workbook(content))
    assert valid == []
    assert errors[0]["column"] == "结束时间"


def test_json_accepts_minute_and_second():
    valid, errors = json_import.validate_json_records([
        {"date": "2026-11-03", "distance_m": 1500, "duration_min": 40, "duration_sec": 30},
    ])
    assert errors == []
    assert valid[0]["duration_s"] == 2430
    assert valid[0]["start_time"] is None and valid[0]["end_time"] is None


def test_json_legacy_times_still_derive_duration():
    valid, errors = json_import.validate_json_records([
        {"date": "2026-11-03", "start_time": "19:00", "end_time": "19:40", "distance_m": 1500},
    ])
    assert errors == []
    assert valid[0]["start_time"] == datetime(2026, 11, 3, 19, 0)
    assert valid[0]["duration_s"] == 2400


def test_service_composes_duration_from_parts(db):
    row = service.create_record(db, USER, SwimRecordIn(
        date=date(2026, 11, 3), status="recorded", distance_m=1500,
        duration_min=40, duration_sec=30,
    ))
    assert row.duration_s == 2430
    assert not hasattr(row, "duration_min")
    assert not hasattr(row, "duration_sec")


def test_service_keeps_manual_seconds(db):
    row = service.create_record(db, USER, SwimRecordIn(
        date=date(2026, 11, 3), status="recorded", distance_m=1500, duration_s=1800,
    ))
    assert row.duration_s == 1800


def test_api_accepts_minute_second_and_max_heart_rate(client, db):
    """回归：表单按分/秒提交时必须能落库，且最高心率贯通接口与展示字段。"""
    payload = {
        "date": "2026-11-03", "status": "recorded", "distance_m": 1500,
        "duration_min": 40, "duration_sec": 30, "max_heart_rate": 168,
        "practice_plan": "热身 200m\n主项 4×400m",
    }
    created = client.post("/api/swim-records", json=payload)
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["duration_s"] == 2430
    assert body["max_heart_rate"] == 168
    assert body["practice_plan"] == "热身 200m\n主项 4×400m"

    daily = client.get("/api/swim-records/daily", params={"date": "2026-11-03"})
    assert daily.status_code == 200
    assert daily.json()["list"][0]["max_heart_rate"] == 168
    assert daily.json()["list"][0]["practice_plan"] == "热身 200m\n主项 4×400m"

    stats = client.get("/api/swim-records/stats")
    assert stats.status_code == 200
    assert stats.json()["max_heart_rate"] == 168

    page = client.get("/swim", params={"date": "2026-11-03"})
    assert page.status_code == 200
    assert 'name="max_heart_rate"' in page.text
    assert "最高心率" in page.text
    assert 'name="practice_plan"' in page.text
    assert "<textarea" in page.text and "练习计划" in page.text


def test_excel_and_json_import_max_heart_rate():
    content = _workbook(excel_io.HEADERS, [["2026-11-03", 1500, 40, 30, "自由泳", 135, 168]])
    valid, errors = excel_io.validate_rows(excel_io.parse_workbook(content))
    assert errors == []
    assert valid[0]["max_heart_rate"] == 168

    valid, errors = json_import.validate_json_records([
        {"date": "2026-11-03", "distance_m": 1500, "duration_min": 40,
         "duration_sec": 30, "max_heart_rate": 168},
    ])
    assert errors == []
    assert valid[0]["max_heart_rate"] == 168
