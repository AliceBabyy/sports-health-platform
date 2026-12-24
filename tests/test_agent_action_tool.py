"""AI 助手健身写工具单测：计划新建/修改/删除、记录修改、边界与身份隔离。

四个工具与只读工具区分：user_id 从 config 注入、状态由代码固定、
计划只写 planned、记录只改 recorded；动作明细整体替换，复用训练模块落库。
"""
from datetime import datetime, timedelta

import pytest
from pydantic import ValidationError

from app.core.constants import TR_STATUS_PLANNED, TR_STATUS_RECORDED, today_local
from app.core.exceptions import AppError
from app.modules.agent.tools.catalog import tool_options
from app.modules.agent.tools.training_actions import (
    CreateTrainingPlansIn,
    DeleteTrainingPlansIn,
    TrainingPlanCreateIn,
    TrainingPlanItemIn,
    UpdateTrainingPlansIn,
    UpdateTrainingRecordsIn,
    _user_id,
    create_training_plans,
    delete_training_plans,
    update_training_plans,
    update_training_records,
)
from app.modules.training import service as training_service
from app.modules.training.models import TrainingRecord

U1, U2 = 1, 2


def _item(**kw):
    base = {"exercise_name": "杠铃深蹲", "weight_kg": 70,
            "sets": 5, "reps": "8", "remark": "注意膝盖"}
    base.update(kw)
    return TrainingPlanItemIn(**base)


def _create(*plans):
    return CreateTrainingPlansIn(plans=list(plans))


def _plan(**kw):
    base = {"items": [_item()], "remark": None}
    base.update(kw)
    return TrainingPlanCreateIn(**base)


def _update_plan(**kw):
    base = {"training_id": 1}
    base.update(kw)
    return UpdateTrainingPlansIn(**base)


def _update_record(**kw):
    base = {"training_id": 1}
    base.update(kw)
    return UpdateTrainingRecordsIn(**base)


# ---------- 入参结构校验 ----------

def test_item_schema_accepts_valid_and_forbids_extra():
    assert _item().exercise_name == "杠铃深蹲"
    with pytest.raises(ValidationError):
        TrainingPlanItemIn(exercise_name="x", bogus=1)


def test_item_bounds():
    with pytest.raises(ValidationError):
        TrainingPlanItemIn(exercise_name="")
    with pytest.raises(ValidationError):
        TrainingPlanItemIn(exercise_name="x" * 129)
    with pytest.raises(ValidationError):
        TrainingPlanItemIn(exercise_name="x", weight_kg=float("nan"))
    with pytest.raises(ValidationError):
        TrainingPlanItemIn(exercise_name="x", weight_kg=-1)
    with pytest.raises(ValidationError):
        TrainingPlanItemIn(exercise_name="x", weight_kg=1001)
    with pytest.raises(ValidationError):
        TrainingPlanItemIn(exercise_name="x", sets=0)
    with pytest.raises(ValidationError):
        TrainingPlanItemIn(exercise_name="x", sets=100)
    with pytest.raises(ValidationError):
        TrainingPlanItemIn(exercise_name="x", groups=[{"weight_kg": -1}])
    with pytest.raises(ValidationError):
        TrainingPlanItemIn(exercise_name="x", groups=[{"sets": 100}])
    multi = TrainingPlanItemIn(exercise_name="卧推", groups=[
        {"weight_kg": 60, "sets": 3, "reps": "10"},
        {"weight_kg": 70, "sets": 2, "reps": "8"},
    ])
    assert len(multi.effective_groups()) == 2
    # 旧平铺字段折叠为单行负荷
    legacy = TrainingPlanItemIn(exercise_name="卧推", weight_kg=60, sets=3, reps="10")
    assert len(legacy.effective_groups()) == 1 and legacy.effective_groups()[0].weight_kg == 60


def test_create_payload_requires_one_to_ten_plans_and_one_item():
    with pytest.raises(ValidationError):
        CreateTrainingPlansIn(plans=[])
    with pytest.raises(ValidationError):
        CreateTrainingPlansIn(plans=[_plan() for _ in range(11)])
    with pytest.raises(ValidationError):
        TrainingPlanCreateIn(items=[])
    assert TrainingPlanCreateIn(items=[_item()], date="2030-01-01").date.isoformat() == "2030-01-01"


def test_update_schemas_forbid_status_and_user_id():
    with pytest.raises(ValidationError):
        UpdateTrainingPlansIn(training_id=1, status="planned")
    with pytest.raises(ValidationError):
        UpdateTrainingRecordsIn(training_id=1, user_id=1)
    with pytest.raises(ValidationError):
        UpdateTrainingRecordsIn(training_id=1, duration_s=-1)
    with pytest.raises(ValidationError):
        UpdateTrainingRecordsIn(training_id=1, avg_heart_rate=0)


def test_user_id_from_config():
    assert _user_id({"configurable": {"user_id": 7}}) == 7
    with pytest.raises(AppError):
        _user_id(None)
    with pytest.raises(AppError):
        _user_id({"configurable": {}})


# ---------- 新建计划 ----------

def test_create_defaults_to_today_planned(db):
    result = create_training_plans(db, U1, _create(_plan()))
    assert result["status"] == "created"
    assert result["created_ids"]
    plan = training_service.get_plan(db, U1, result["created_ids"][0])
    assert plan.status == TR_STATUS_PLANNED
    assert plan.date == today_local()
    assert plan.items[0].exercise_name == "杠铃深蹲"
    assert plan.items[0].remark == "注意膝盖"


def test_create_multiple_plans_and_given_dates(db):
    result = create_training_plans(db, U1, _create(
        _plan(date="2030-01-01", items=[_item(exercise_name="卧推")]),
        _plan(date="2030-01-03", items=[_item(exercise_name="硬拉")]),
    ))
    assert result["status"] == "created"
    assert result["plan_count"] == 2
    assert db.query(TrainingRecord).count() == 2
    dates = sorted(row.date.isoformat() for row in db.query(TrainingRecord).all())
    assert dates == ["2030-01-01", "2030-01-03"]


def test_create_deduplicates_same_date_and_items(db):
    result = create_training_plans(db, U1, _create(_plan(), _plan()))
    assert result["status"] == "mixed"
    assert result["plan_count"] == 1
    assert len(result["existing_ids"]) == 1
    assert db.query(TrainingRecord).count() == 1


def test_create_same_items_other_date_is_new(db):
    first = create_training_plans(db, U1, _create(_plan()))
    second = create_training_plans(db, U1, _create(_plan(date="2030-01-01")))
    assert second["status"] == "created"
    assert second["created_ids"][0] != first["created_ids"][0]


def test_create_user_isolation(db):
    create_training_plans(db, U1, _create(_plan()))
    result = create_training_plans(db, U2, _create(_plan()))
    assert result["status"] == "created"
    assert db.query(TrainingRecord).count() == 2


# ---------- 修改计划 ----------

def test_update_plan_changes_date_remark_warm_up_and_items(db):
    created = create_training_plans(db, U1, _create(
        _plan(remark="原备注", warm_up="快走5分钟")))
    plan_id = created["created_ids"][0]
    assert training_service.get_plan(db, U1, plan_id).warm_up == "快走5分钟"

    result = update_training_plans(db, U1, _update_plan(
        training_id=plan_id, date="2030-02-02", remark="", warm_up="",
        items=[_item(exercise_name="硬拉", sets=3, reps="5", remark="腰带护住")],
    ))
    assert result["status"] == "updated"
    assert set(result["changed"]) == {"date", "remark", "warm_up", "items"}

    plan = training_service.get_plan(db, U1, plan_id)
    assert plan.date.isoformat() == "2030-02-02"
    assert plan.remark is None
    assert plan.warm_up is None
    assert plan.items[0].exercise_name == "硬拉"
    assert plan.items[0].remark == "腰带护住"
    assert plan.status == TR_STATUS_PLANNED


def test_update_plan_no_change(db):
    created = create_training_plans(db, U1, _create(_plan(remark="备注")))
    plan_id = created["created_ids"][0]
    result = update_training_plans(db, U1, _update_plan(
        training_id=plan_id, remark="备注", items=[_item()],
    ))
    assert result["status"] == "no_change"
    assert result["changed"] == []


def test_update_plan_rejects_record(db):
    plan = training_service.create_plan(db, U1, today_local(), [_item()],
                                        status=TR_STATUS_RECORDED, auto_end_time=False)
    with pytest.raises(AppError) as exc:
        update_training_plans(db, U1, _update_plan(training_id=plan.id, remark="x"))
    assert "update_training_records" in str(exc.value)


def test_update_plan_user_isolation(db):
    created = create_training_plans(db, U1, _create(_plan()))
    with pytest.raises(AppError) as exc:
        update_training_plans(db, U2, _update_plan(
            training_id=created["created_ids"][0], remark="x"))
    assert exc.value.status == 404


# ---------- 删除计划 ----------

def test_delete_plans_batch(db):
    created = create_training_plans(db, U1, _create(
        _plan(date="2030-01-01"), _plan(date="2030-01-02"),
    ))
    result = delete_training_plans(db, U1, DeleteTrainingPlansIn(
        training_ids=created["created_ids"]))
    assert result["status"] == "deleted"
    assert sorted(result["deleted"]) == sorted(created["created_ids"])
    assert db.query(TrainingRecord).count() == 0


def test_delete_plans_atomic_when_record_in_batch(db):
    created = create_training_plans(db, U1, _create(_plan(date="2030-01-01")))
    record = training_service.create_plan(db, U1, today_local(), [_item()],
                                          status=TR_STATUS_RECORDED, auto_end_time=False)

    result = delete_training_plans(db, U1, DeleteTrainingPlansIn(
        training_ids=[created["created_ids"][0], record.id]))
    assert result["status"] == "invalid"
    assert result["deleted"] == []
    assert {item["reason"] for item in result["failed"]} == {"not_planned"}
    assert db.query(TrainingRecord).count() == 2


def test_delete_plans_not_found_is_atomic(db):
    created = create_training_plans(db, U1, _create(_plan()))
    result = delete_training_plans(db, U1, DeleteTrainingPlansIn(
        training_ids=[created["created_ids"][0], 999999]))
    assert result["status"] == "invalid"
    assert result["deleted"] == []
    assert db.query(TrainingRecord).count() == 1


def test_delete_plan_user_isolation(db):
    created = create_training_plans(db, U1, _create(_plan()))
    result = delete_training_plans(db, U2, DeleteTrainingPlansIn(
        training_ids=created["created_ids"]))
    assert result["status"] == "invalid"
    assert db.query(TrainingRecord).count() == 1


# ---------- 修改记录 ----------

def _record(db, user_id=U1, day=None, start=None, end=None):
    day = day or today_local()
    start = start or datetime.combine(day, datetime.min.time()).replace(hour=19)
    end = end or start + timedelta(hours=1)
    return training_service.create_plan(
        db, user_id, day, [_item(exercise_name="卧推", weight_kg=40, sets=4, reps="10")],
        remark="原备注", warm_up="快走5分钟", status=TR_STATUS_RECORDED,
        start_time=start, end_time=end, avg_heart_rate=130, calories=300,
    )


def test_update_record_fields_and_preserve_duration(db):
    row = _record(db)
    result = update_training_records(db, U1, _update_record(
        training_id=row.id, remark="改备注", warm_up="肩袖激活2组",
        items=[_item(exercise_name="卧推", weight_kg=45, sets=4, reps="8")],
        avg_heart_rate=140, calories=320,
    ))
    assert result["status"] == "updated"
    assert set(result["changed"]) == {"remark", "warm_up", "items", "avg_heart_rate", "calories"}

    row = training_service.get_plan(db, U1, row.id)
    assert row.status == TR_STATUS_RECORDED
    assert row.remark == "改备注"
    assert row.warm_up == "肩袖激活2组"
    assert row.duration_s == 3600  # 只改备注/动作，不重算时长
    assert float(row.items[0].groups[0].weight_kg) == 45
    assert row.items[0].groups[0].sets == 4
    assert row.avg_heart_rate == 140
    assert float(row.calories) == 320


def test_update_record_time_change_derives_duration(db):
    row = _record(db)
    result = update_training_records(db, U1, _update_record(
        training_id=row.id, start_time="18:30", end_time="20:30",
    ))
    assert result["status"] == "updated"
    assert set(result["changed"]) == {"start_time", "end_time", "duration_s"}
    row = training_service.get_plan(db, U1, row.id)
    assert row.start_time.strftime("%H:%M") == "18:30"
    assert row.end_time.strftime("%H:%M") == "20:30"
    assert row.duration_s == 7200


def test_update_record_date_only_keeps_duration(db):
    row = _record(db)
    result = update_training_records(db, U1, _update_record(
        training_id=row.id, date="2030-03-03"))
    assert result["status"] == "updated"
    assert result["changed"] == ["date"]
    row = training_service.get_plan(db, U1, row.id)
    assert row.date.isoformat() == "2030-03-03"
    assert row.duration_s == 3600


def test_update_record_no_change(db):
    row = _record(db)
    result = update_training_records(db, U1, _update_record(
        training_id=row.id, remark="原备注", avg_heart_rate=130, calories=300,
    ))
    assert result["status"] == "no_change"


def test_update_record_rejects_plan(db):
    plan = training_service.create_plan(db, U1, today_local(), [_item()],
                                        status=TR_STATUS_PLANNED)
    with pytest.raises(AppError) as exc:
        update_training_records(db, U1, _update_record(training_id=plan.id, remark="x"))
    assert "update_training_plans" in str(exc.value)


def test_update_record_user_isolation(db):
    row = _record(db, user_id=U1)
    with pytest.raises(AppError) as exc:
        update_training_records(db, U2, _update_record(training_id=row.id, remark="x"))
    assert exc.value.status == 404


def test_update_record_rejects_end_before_start(db):
    row = _record(db)
    with pytest.raises(AppError):
        update_training_records(db, U1, _update_record(
            training_id=row.id, start_time="20:00", end_time="19:00"))


# ---------- 工具调用入口 ----------

def test_tool_invocation_injects_config_and_preserves_omitted_fields(db, monkeypatch):
    import asyncio
    from contextlib import nullcontext

    from app.modules.agent.tools import training_actions as ta

    monkeypatch.setattr(ta, "SessionLocal", lambda: nullcontext(db))
    config = {"configurable": {"user_id": U1}}

    created = asyncio.run(ta.create_training_plans_tool.ainvoke(
        {"plans": [{"remark": "原备注", "items": [{"exercise_name": "深蹲"}]}]},
        config=config,
    ))
    plan_id = created["created_ids"][0]

    result = asyncio.run(ta.update_training_plans_tool.ainvoke(
        {"training_id": plan_id, "remark": "新备注"}, config=config,
    ))
    assert result["status"] == "updated"
    assert result["changed"] == ["remark"]
    plan = training_service.get_plan(db, U1, plan_id)
    assert plan.remark == "新备注"
    assert plan.items[0].exercise_name == "深蹲"

    record = _record(db)
    result = asyncio.run(ta.update_training_records_tool.ainvoke(
        {"training_id": record.id, "end_time": "21:00"}, config=config,
    ))
    assert result["status"] == "updated"
    assert "end_time" in result["changed"] and "start_time" not in result["changed"]
    record = training_service.get_plan(db, U1, record.id)
    assert record.start_time.strftime("%H:%M") == "19:00"
    assert record.end_time.strftime("%H:%M") == "21:00"
    assert record.duration_s == 7200


def test_tools_registered_as_write_with_labels():
    options = {item["name"]: item for item in tool_options()}
    expected = {
        "create_training_plans": "新建健身计划",
        "update_training_plans": "修改健身计划",
        "delete_training_plans": "删除健身计划",
        "update_training_records": "修改健身记录",
    }
    for name, label in expected.items():
        assert options[name]["kind"] == "write"
        assert options[name]["label"] == label
    assert "save_workout_plan" not in options
