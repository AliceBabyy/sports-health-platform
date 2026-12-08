"""AI 助手游泳计划修改工具单测：字段更新、多行练习计划、状态与身份边界。"""
from datetime import date

import pytest
from pydantic import ValidationError

from app.core.exceptions import AppError
from app.modules.agent.tools.catalog import tool_options
from app.modules.agent.tools.swim_actions import (
    UpdateSwimPlansIn,
    _user_id,
    update_swim_plans,
)
from app.modules.swim import service as swim_service
from app.modules.swim.schemas import SwimRecordIn
from scripts.seed_agent_personas import TRAINING_COACH_TOOLS

U1, U2 = 1, 2
DAY = date(2030, 1, 2)


def _plan(db, user_id=U1, **kw):
    base = {
        "date": DAY,
        "status": "planned",
        "distance_m": 1000,
        "duration_min": 30,
        "main_stroke": "freestyle",
        "practice_plan": "热身 200m\n主项 4×200m",
        "remark": "原备注",
    }
    base.update(kw)
    return swim_service.create_record(db, user_id, SwimRecordIn(**base))


def test_update_practice_plan_keeps_multiline_and_other_fields(db):
    row = _plan(db)
    result = update_swim_plans(db, U1, UpdateSwimPlansIn(
        swim_id=row.id,
        practice_plan="热身 400m 自由泳\n主项 4×400m，组间休息 30 秒\n放松 200m",
        main_stroke="自由泳",
    ))

    assert result["status"] == "updated"
    assert result["changed"] == ["practice_plan"]
    db.refresh(row)
    assert row.practice_plan == "热身 400m 自由泳\n主项 4×400m，组间休息 30 秒\n放松 200m"
    assert row.main_stroke == "freestyle"
    assert row.remark == "原备注"
    assert row.distance_m == 1000


def test_update_date_distance_duration_and_clear_text(db):
    row = _plan(db)
    result = update_swim_plans(db, U1, UpdateSwimPlansIn(
        swim_id=row.id,
        date="2030-01-03",
        distance_m=2000,
        duration_min=45,
        duration_sec=30,
        practice_plan="",
        remark="",
    ))

    assert result["status"] == "updated"
    assert set(result["changed"]) == {
        "date", "distance_m", "duration_s", "practice_plan", "remark",
    }
    db.refresh(row)
    assert row.date == date(2030, 1, 3)
    assert row.distance_m == 2000
    assert row.duration_s == 2730
    assert row.practice_plan is None and row.remark is None


def test_no_change_does_not_write(db):
    row = _plan(db)
    result = update_swim_plans(db, U1, UpdateSwimPlansIn(
        swim_id=row.id, practice_plan="热身 200m\n主项 4×200m",
    ))
    assert result["status"] == "no_change"
    assert result["changed"] == []


def test_only_planned_can_be_updated_and_owner_is_required(db):
    recorded = swim_service.create_record(db, U1, SwimRecordIn(
        date=DAY, status="recorded", distance_m=1000, duration_min=30,
    ))
    with pytest.raises(AppError) as exc:
        update_swim_plans(db, U1, UpdateSwimPlansIn(swim_id=recorded.id, remark="x"))
    assert "游泳记录" in str(exc.value)

    plan = _plan(db)
    with pytest.raises(AppError) as exc:
        update_swim_plans(db, U2, UpdateSwimPlansIn(swim_id=plan.id, remark="x"))
    assert "不存在" in str(exc.value)


def test_invalid_stroke_and_schema_boundaries(db):
    row = _plan(db)
    with pytest.raises(AppError):
        update_swim_plans(db, U1, UpdateSwimPlansIn(swim_id=row.id, main_stroke="狗刨"))
    with pytest.raises(ValidationError):
        UpdateSwimPlansIn(swim_id=row.id, status="planned")
    with pytest.raises(ValidationError):
        UpdateSwimPlansIn(swim_id=row.id, user_id=1)
    with pytest.raises(ValidationError):
        UpdateSwimPlansIn(swim_id=row.id, practice_plan="x" * 2001)
    with pytest.raises(ValidationError):
        UpdateSwimPlansIn(swim_id=row.id, distance_m=0)


def test_user_id_from_config():
    assert _user_id({"configurable": {"user_id": 7}}) == 7
    with pytest.raises(AppError):
        _user_id(None)


def test_tool_registered_as_write_and_training_coach_granted():
    options = {item["name"]: item for item in tool_options()}
    assert options["update_swim_plans"]["kind"] == "write"
    assert options["update_swim_plans"]["label"] == "修改游泳计划"
    assert "update_swim_plans" in TRAINING_COACH_TOOLS
