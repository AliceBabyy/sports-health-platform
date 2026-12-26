"""状态记录单测：多表 CRUD、跨表合并分页、当日聚合、跨表批量删除、月历阶段归并与有记录标记。"""
from datetime import date
from types import SimpleNamespace

import pytest

from app.core.exceptions import AppError
from app.modules.state_record import service
from app.modules.state_record.schemas import StateRecordIn

U1 = 1


def _payload(day: str, type_key: str, star=None, remark=None, state=None, level=None) -> StateRecordIn:
    return StateRecordIn(
        date=date.fromisoformat(day), type=type_key, star=star, level=level, state=state, remark=remark
    )


def test_create_and_get_by_date(db):
    service.create_record(db, U1, _payload("2026-11-10", "appetite", remark="胃口正常", level="normal"))
    service.create_record(db, U1, _payload("2026-11-10", "myalgia", 2, "大腿酸胀"))
    service.create_record(db, U1, _payload("2026-11-10", "inflammation", None, None))

    day = service.get_by_date(db, U1, date(2026, 11, 10))
    assert day["appetite"]["level"] == "normal"
    assert day["appetite"]["level_label"] == "食欲正常"
    assert day["appetite"]["star"] is None
    assert day["appetite"]["type_label"] == "食欲"
    assert day["myalgia"]["remark"] == "大腿酸胀"
    assert day["inflammation"]["star"] is None  # 未评星可空
    assert day["inflammation"]["remark"] is None

    empty = service.get_by_date(db, U1, date(2026, 11, 11))
    assert empty == {
        "appetite": None, "myalgia": None, "inflammation": None,
        "mood": None, "recovery": None,
    }


def test_same_type_same_day_unique(db):
    service.create_record(db, U1, _payload("2026-11-10", "appetite", remark="第一次", level="normal"))
    with pytest.raises(AppError) as exc:
        service.create_record(db, U1, _payload("2026-11-10", "appetite", remark="重复", level="high"))
    assert exc.value.status == 409
    # 不同类型同日不冲突
    service.create_record(db, U1, _payload("2026-11-10", "myalgia", 1, "疼痛"))


def test_list_merges_state_tables_and_sorts(db):
    service.create_record(db, U1, _payload("2026-11-08", "appetite", level="normal"))
    service.create_record(db, U1, _payload("2026-11-10", "myalgia", 2))
    service.create_record(db, U1, _payload("2026-11-09", "inflammation", 4))

    res = service.list_records(db, U1)
    assert res["total"] == 3
    assert [r["date"] for r in res["list"]] == ["2026-11-10", "2026-11-09", "2026-11-08"]
    assert [r["type"] for r in res["list"]] == ["myalgia", "inflammation", "appetite"]

    filtered = service.list_records(db, U1, type_filter="appetite")
    assert filtered["total"] == 1
    assert filtered["list"][0]["type"] == "appetite"

    with pytest.raises(AppError) as exc:
        service.list_records(db, U1, type_filter="unknown")
    assert exc.value.status == 400


def test_list_records_exclude_types_for_mobile(db):
    service.create_record(db, U1, _payload("2026-11-08", "appetite", level="normal"))
    service.create_record(db, U1, _payload("2026-11-09", "mood", state=["positive_high"]))
    service.create_record(db, U1, _payload("2026-11-10", "myalgia", 2))
    service.create_record(db, U1, _payload("2026-11-11", "inflammation", 4))
    service.create_record(db, U1, _payload("2026-11-12", "recovery", 3))

    res = service.list_records(db, U1, exclude_types="appetite,mood,myalgia")
    assert res["total"] == 2
    assert [r["type"] for r in res["list"]] == ["recovery", "inflammation"]
    # 指定类型被排除时返回空；排除参数非法抛 400
    assert service.list_records(db, U1, type_filter="mood", exclude_types="mood")["total"] == 0
    with pytest.raises(AppError) as exc:
        service.list_records(db, U1, exclude_types="unknown")
    assert exc.value.status == 400


def test_list_pagination(db):
    for i in range(12):
        levels = ("none", "low", "normal", "slightly_high", "high")
        service.create_record(db, U1, _payload(f"2026-11-{i + 1:02d}", "appetite", level=levels[i % 5]))
    first = service.list_records(db, U1, page=1, page_size=10)
    second = service.list_records(db, U1, page=2, page_size=10)
    assert first["total"] == 12 and first["pages"] == 2
    assert len(first["list"]) == 10 and len(second["list"]) == 2
    # 日期倒序：第二页内 11-02 在前、11-01 最早
    assert [r["date"] for r in second["list"]] == ["2026-11-02", "2026-11-01"]


def test_update_record(db):
    row = service.create_record(db, U1, _payload("2026-11-10", "appetite", remark="旧描述", level="low"))
    updated = service.update_record(db, U1, row["id"], _payload("2026-11-10", "appetite", remark="新描述", level="high"))
    assert updated["level"] == "high"
    assert updated["level_label"] == "食欲亢奋"
    assert updated["remark"] == "新描述"

    # 类型定位错误（另一张表无此 id）→ None
    missing = service.update_record(db, U1, row["id"], _payload("2026-11-10", "myalgia", 3))
    assert missing is None


def test_appetite_levels_and_rules(db):
    """食欲用五档 level 单选：可空、中文标签、拒绝 star/state、非法档位 422。"""
    from pydantic import ValidationError

    from app.modules.state_record.models import APPETITE_LEVELS, APPETITE_LEVEL_KEYS

    assert APPETITE_LEVEL_KEYS == ("none", "low", "normal", "slightly_high", "high")
    assert APPETITE_LEVELS["none"] == "无食欲"
    assert APPETITE_LEVELS["high"] == "食欲亢奋"

    row = service.create_record(db, U1, _payload("2026-11-10", "appetite", level="none", remark="几乎没胃口"))
    assert row["level"] == "none"  # 明确最低档，不得被当成未评
    assert row["level_label"] == "无食欲"
    assert row["star"] is None

    day = service.get_by_date(db, U1, date(2026, 11, 10))
    assert day["appetite"]["level"] == "none"

    updated = service.update_record(db, U1, row["id"], _payload("2026-11-10", "appetite", level="slightly_high"))
    assert updated["level"] == "slightly_high"
    assert updated["level_label"] == "食欲略高"

    blank = service.create_record(db, U1, _payload("2026-11-11", "appetite", remark="只写备注"))
    assert blank["level"] is None and blank["level_label"] is None

    with pytest.raises(ValidationError):
        _payload("2026-11-10", "appetite", star=4)
    with pytest.raises(ValidationError):
        _payload("2026-11-10", "appetite", level="very_low")
    with pytest.raises(ValidationError):
        _payload("2026-11-10", "myalgia", level="normal")
    with pytest.raises(ValidationError):
        _payload("2026-11-10", "mood", level="normal")


def test_star_out_of_range_rejected():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        _payload("2026-11-10", "myalgia", 6)
    with pytest.raises(ValidationError):
        _payload("2026-11-10", "myalgia", -1)


def test_mood_record_uses_multi_state(db):
    """情绪记录用四象限多选 state：可建、可读、可改，star 恒为 null，同类型同日唯一。"""
    row = service.create_record(
        db, U1, _payload("2026-11-10", "mood", remark="心情平稳", state=["positive_low"])
    )
    assert row["type"] == "mood"
    assert row["type_label"] == "情绪"
    assert row["star"] is None
    assert row["state"] == ["positive_low"]
    assert row["state_labels"] == ["积极低唤醒（放松、冷静）"]

    day = service.get_by_date(db, U1, date(2026, 11, 10))
    assert day["mood"]["id"] == row["id"]
    assert day["mood"]["state"] == ["positive_low"]
    assert day["mood"]["remark"] == "心情平稳"

    # 多选：可同时选中多个象限，顺序按点选顺序保留
    updated = service.update_record(
        db, U1, row["id"],
        _payload("2026-11-10", "mood", state=["negative_high", "negative_low"]),
    )
    assert updated["state"] == ["negative_high", "negative_low"]
    assert updated["state_labels"] == ["消极高唤醒（焦虑、易怒、敏感）", "消极低唤醒（无聊、疲惫、低落）"]
    assert updated["remark"] is None

    with pytest.raises(AppError) as exc:
        service.create_record(db, U1, _payload("2026-11-10", "mood", state=["positive_high"]))
    assert exc.value.status == 409


def test_mood_state_rules(db):
    """情绪只收 state：拒绝 star；空数组按未评落库；重复键去重；非法键 422。"""
    from pydantic import ValidationError

    from app.modules.state_record.models import MOOD_STATE_KEYS, MOOD_STATES

    assert MOOD_STATE_KEYS == ("positive_high", "positive_low", "negative_high", "negative_low")
    assert MOOD_STATES["negative_low"] == "消极低唤醒"

    with pytest.raises(ValidationError):
        _payload("2026-11-10", "mood", 4)
    with pytest.raises(ValidationError):
        _payload("2026-11-10", "appetite", state=["positive_high"])
    with pytest.raises(ValidationError):
        _payload("2026-11-10", "mood", state=["unknown"])

    deduped = _payload("2026-11-10", "mood", state=["negative_high", "negative_high", "negative_low"])
    assert deduped.state == ["negative_high", "negative_low"]

    row = service.create_record(db, U1, _payload("2026-11-10", "mood", state=[]))
    assert row["state"] == []
    assert row["star"] is None

    empty = service.get_by_date(db, U1, date(2026, 11, 10))
    assert empty["mood"]["state"] == []
    assert empty["mood"]["state_labels"] == []


def test_list_includes_mood_and_type_filter(db):
    service.create_record(db, U1, _payload("2026-11-10", "appetite", level="slightly_high"))
    service.create_record(db, U1, _payload("2026-11-09", "mood", state=["negative_low"], remark="略低落"))

    all_rows = service.list_records(db, U1)
    assert all_rows["total"] == 2
    assert {r["type"] for r in all_rows["list"]} == {"appetite", "mood"}

    filtered = service.list_records(db, U1, type_filter="mood")
    assert filtered["total"] == 1
    assert filtered["list"][0]["type_label"] == "情绪"
    assert filtered["list"][0]["state"] == ["negative_low"]


def test_recovery_record_roundtrip_and_daily(db):
    """恢复记录与其余记录项同构：可建、可读、可改，0 分为合法最低分。"""
    row = service.create_record(db, U1, _payload("2026-11-10", "recovery", 4, "睡眠充足，精力恢复"))
    assert row["type"] == "recovery"
    assert row["type_label"] == "恢复"
    assert row["star"] == 4

    day = service.get_by_date(db, U1, date(2026, 11, 10))
    assert day["recovery"]["id"] == row["id"]
    assert day["recovery"]["remark"] == "睡眠充足，精力恢复"

    updated = service.update_record(db, U1, row["id"], _payload("2026-11-10", "recovery", 0, "仍感疲惫"))
    assert updated["star"] == 0

    with pytest.raises(AppError) as exc:
        service.create_record(db, U1, _payload("2026-11-10", "recovery", 3, "重复"))
    assert exc.value.status == 409


def test_state_types_cover_all_records():
    from app.modules.state_record.models import STATE_MODELS, STATE_TYPE_LABELS, STATE_TYPES
    assert STATE_TYPES == ("appetite", "myalgia", "inflammation", "mood", "recovery")
    assert set(STATE_MODELS) == set(STATE_TYPES)
    assert STATE_TYPE_LABELS["mood"] == "情绪"
    assert STATE_TYPE_LABELS["recovery"] == "恢复"


def test_delete_record(db):
    row = service.create_record(db, U1, _payload("2026-11-10", "appetite", level="normal"))
    assert service.delete_record(db, U1, "appetite", row["id"]) is True
    assert service.delete_record(db, U1, "appetite", row["id"]) is False


def test_batch_delete_cross_tables(db):
    a = service.create_record(db, U1, _payload("2026-11-10", "appetite", level="normal"))
    m = service.create_record(db, U1, _payload("2026-11-10", "myalgia", 2))
    i = service.create_record(db, U1, _payload("2026-11-10", "inflammation", 1))

    result = service.batch_delete(db, U1, [
        {"id": a["id"], "type": "appetite"},
        {"id": m["id"], "type": "myalgia"},
        {"id": 9999, "type": "inflammation"},  # 不存在 → skipped
    ])
    deleted = {(x["id"], x["type"]) for x in result["deleted"]}
    assert deleted == {(a["id"], "appetite"), (m["id"], "myalgia")}
    assert result["skipped"] == [{"id": 9999, "type": "inflammation"}]

    remaining = service.get_by_date(db, U1, date(2026, 11, 10))
    assert remaining["appetite"] is None
    assert remaining["myalgia"] is None
    assert remaining["inflammation"]["id"] == i["id"]


def test_phase_group_map_covers_eight_phases():
    assert service.PHASE_GROUP_MAP["menstrual"] == "menses"
    assert service.PHASE_GROUP_MAP["follicular"] == "foll"
    assert service.PHASE_GROUP_MAP["follicular_pre"] == "foll"
    assert service.PHASE_GROUP_MAP["ovulation_day"] == "foll"
    assert service.PHASE_GROUP_MAP["follicular_post"] == "foll"
    assert service.PHASE_GROUP_MAP["luteal_early"] == "luteal"
    assert service.PHASE_GROUP_MAP["luteal_mid"] == "luteal"
    assert service.PHASE_GROUP_MAP["luteal_late"] == "luteal"


def test_calendar_marks_records_and_blank_phase_without_cycle(db):
    service.create_record(db, U1, _payload("2026-11-10", "appetite", level="normal"))
    user = SimpleNamespace(id=U1, gender="女")
    cal = service.calendar_with_records(db, user, 2026, 11)
    by_date = {d["date"]: d for d in cal["days"]}
    assert by_date["2026-11-10"]["has_record"] is True
    assert by_date["2026-11-09"]["has_record"] is False
    # 无月经记录 → 阶段置空，不展示
    assert by_date["2026-11-10"]["phase_key"] is None
    assert by_date["2026-11-10"]["phase_group"] is None

    male = SimpleNamespace(id=U1, gender="男")
    male_cal = service.calendar_with_records(db, male, 2026, 11)
    assert male_cal["cycle_enabled"] is False
    assert all(d["phase_key"] is None for d in male_cal["days"])

    unknown = SimpleNamespace(id=U1, gender=None)
    unknown_cal = service.calendar_with_records(db, unknown, 2026, 11)
    assert unknown_cal["cycle_enabled"] is False
    assert all(d["phase_key"] is None for d in unknown_cal["days"])
    assert cal["cycle_enabled"] is True


def test_quick_state_prompts_and_mark_viewed(db):
    """手机端快捷入口：当天未填且未点开才提示；已有记录或点开过即不提示；按天独立。"""
    day = date(2026, 12, 26)
    assert service.quick_prompts(db, U1, day) == {
        "appetite": True, "mood": True, "myalgia": True,
    }

    # 已有当天记录 → 对应项不提示
    service.create_record(db, U1, _payload("2026-12-26", "appetite", level="normal"))
    assert service.quick_prompts(db, U1, day) == {
        "appetite": False, "mood": True, "myalgia": True,
    }

    # 点开弹窗即不再提示（不论是否保存内容）
    res = service.mark_quick_viewed(db, U1, "mood", day)
    assert res["ok"] is True and res["type"] == "mood" and res["date"] == "2026-12-26"
    assert service.quick_prompts(db, U1, day) == {
        "appetite": False, "mood": False, "myalgia": True,
    }

    # 幂等重复点开
    service.mark_quick_viewed(db, U1, "mood", day)
    assert service.quick_prompts(db, U1, day)["mood"] is False

    # 其他日期独立计算，不受今天点开影响
    assert service.quick_prompts(db, U1, date(2026, 12, 27)) == {
        "appetite": True, "mood": True, "myalgia": True,
    }

    # 填过当天记录后即使已点开过也不再提示；删掉记录后因点开过仍不提示
    service.create_record(db, U1, _payload("2026-12-26", "mood", state=["positive_low"]))
    service.mark_quick_viewed(db, U1, "myalgia", day)
    assert service.quick_prompts(db, U1, day)["myalgia"] is False
    mood_id = service.get_by_date(db, U1, day)["mood"]["id"]
    service.delete_record(db, U1, "mood", mood_id)
    assert service.quick_prompts(db, U1, day)["mood"] is False

    with pytest.raises(AppError) as exc:
        service.mark_quick_viewed(db, U1, "inflammation", day)
    assert exc.value.status == 400
