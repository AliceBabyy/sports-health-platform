"""健身训练单测（TR，2026-11 整改：id 维度 CRUD / 一日多计划；2026-11-03：移除计时记录模式，改「完成训练」一键转 recorded）。"""
from datetime import date, datetime

import pytest

from app.core.constants import TR_STATUS_PLANNED, TR_STATUS_RECORDED, today_local
from app.core.exceptions import AppError
from app.modules.training import service
from app.modules.training.schemas import PlanItemIn

USER = 1

ITEM = PlanItemIn(exercise_name="杠铃深蹲", weight_kg=70, sets=5, reps="8")
ITEM_MIX = PlanItemIn(exercise_name="杠铃卧推", weight_kg=40, sets=3, reps="10+8+6")
ITEM_EMPTY = PlanItemIn(exercise_name="拉伸放松", weight_kg=None, sets=None, reps=None)


def _today():
    return today_local()


def test_create_and_get_plan(db):
    plan = service.create_plan(db, USER, _today(), [ITEM])
    assert plan.status == TR_STATUS_PLANNED
    assert service.get_plan(db, USER, plan.id) is plan
    data = service.plan_to_dict(plan)
    assert data["item_count"] == 1
    assert "body_parts_summary" not in data
    assert data["items"][0]["exercise_name"] == "杠铃深蹲"
    assert data["total_volume"] == 70 * 5 * 8
    group = data["items"][0]["groups"][0]
    assert group["weight_kg"] == 70 and group["sets"] == 5 and group["reps"] == "8"
    assert data["total_sets"] == 5


def test_weight_accepts_any_number_two_decimals(db):
    """重量：任意数值、保留两位小数；已删除的部位与目标重量禁止传入。"""
    from pydantic import ValidationError

    item = PlanItemIn(exercise_name="哑铃飞鸟", weight_kg=1000.55, sets=3, reps="12")
    plan = service.create_plan(db, USER, _today(), [item], status=TR_STATUS_RECORDED)
    db.refresh(plan)
    data = service.plan_to_dict(plan)
    assert data["items"][0]["groups"][0]["weight_kg"] == 1000.55
    assert set(data["items"][0]) == {"id", "exercise_name", "groups", "remark", "sort"}
    assert set(data["items"][0]["groups"][0]) == {"id", "sort", "weight_kg", "sets", "reps"}
    with pytest.raises(ValidationError):
        PlanItemIn(exercise_name="卧推", body_part="胸")
    with pytest.raises(ValidationError):
        PlanItemIn(exercise_name="卧推", target_weight_kg=50)


def test_heart_rate_and_calories_persist_in_plan_state(db):
    """计划态同样保存心率/热量；编辑计划时可覆盖（此前仅记录态落库）。"""
    plan = service.create_plan(db, USER, _today(), [ITEM],
                               avg_heart_rate=120, max_heart_rate=155, calories=280)
    assert plan.status == TR_STATUS_PLANNED
    assert plan.avg_heart_rate == 120 and plan.max_heart_rate == 155
    assert float(plan.calories) == 280

    edited = service.update_plan(db, USER, plan.id, _today(), [ITEM],
                                 avg_heart_rate=125, max_heart_rate=160, calories=300)
    assert edited.avg_heart_rate == 125 and edited.max_heart_rate == 160
    assert float(edited.calories) == 300


def test_create_plan_schema_status(db):
    """「＋ 新建记录」入口：PlanCreateIn.status 允许 planned/recorded，非法值被 pydantic 拒绝。"""
    from pydantic import ValidationError

    from app.modules.training.schemas import PlanCreateIn

    rec = PlanCreateIn(date=date(2026, 11, 4), items=[ITEM], status="recorded")
    assert rec.status == "recorded"
    default = PlanCreateIn(date=date(2026, 11, 4), items=[ITEM])
    assert default.status == "planned"
    with pytest.raises(ValidationError):
        PlanCreateIn(date=date(2026, 11, 4), items=[ITEM], status="done")


def test_planned_keeps_timing(db):
    """2026-11-07 统一口径：计划态也可落起止时间与时长（均可空），未手填时长按起止推导。"""
    day = date(2026, 11, 7)
    start, end = datetime(2026, 11, 7, 19, 0), datetime(2026, 11, 7, 20, 0)
    plan = service.create_plan(db, USER, day, [ITEM], start_time=start, end_time=end)
    data = service.plan_to_dict(plan)
    assert data["status"] == TR_STATUS_PLANNED
    assert data["start_time"] == start.isoformat() and data["end_time"] == end.isoformat()
    assert data["duration_s"] == 3600
    # 编辑计划同样可清空时间
    edited = service.update_plan(db, USER, plan.id, day, [ITEM])
    assert edited.start_time is None and edited.end_time is None and edited.duration_s is None


def test_multi_plans_same_day(db):
    """一日可多个计划，按 id 区分（不再有 (user_id, date) 唯一约束）。"""
    p1 = service.create_plan(db, USER, _today(), [ITEM])
    p2 = service.create_plan(db, USER, _today(), [ITEM_MIX])
    p3 = service.create_plan(db, USER, _today(), [ITEM_EMPTY])
    assert len({p1.id, p2.id, p3.id}) == 3
    plans = service.get_plans_by_date(db, USER, _today())
    assert [p.id for p in plans] == [p1.id, p2.id, p3.id]
    # 归属校验：其他用户查不到
    assert service.get_plan(db, 999, p1.id) is None


def test_update_plan_edits_items(db):
    plan = service.create_plan(db, USER, _today(), [ITEM])
    plan2 = service.update_plan(db, USER, plan.id, _today(), [ITEM_MIX, ITEM_EMPTY])
    assert plan2.id == plan.id
    data = service.plan_to_dict(plan2)
    assert data["item_count"] == 2
    assert [item["exercise_name"] for item in data["items"]] == ["杠铃卧推", "拉伸放松"]
    # 编辑后仍可查询
    data2 = service.plan_to_dict(service.get_plan(db, USER, plan.id))
    assert data2["items"][0]["groups"][0]["reps"] == "10+8+6"


def test_update_plan_can_change_date(db):
    """2026-11-04 起编辑可改归属日期：planned 挪期、recorded 记录改期（补录/修正）。"""
    plan = service.create_plan(db, USER, date(2026, 11, 10), [ITEM])
    moved = service.update_plan(db, USER, plan.id, date(2026, 11, 11), [ITEM], remark="挪到明天")
    assert moved.date == date(2026, 11, 11)
    assert service.get_plan(db, USER, plan.id).date == date(2026, 11, 11)
    # 已记录改期：原日期不再有记录，新日期下有
    done = service.complete_plan(db, USER, plan.id)
    moved_rec = service.update_plan(db, USER, done.id, date(2026, 11, 12), [ITEM])
    assert moved_rec.status == TR_STATUS_RECORDED and moved_rec.date == date(2026, 11, 12)
    assert len(service.get_plans_by_date(db, USER, date(2026, 11, 11))) == 0
    assert len(service.get_plans_by_date(db, USER, date(2026, 11, 12))) == 1


def test_update_recorded_allowed_replaces_items(db):
    """2026-11-04 起已记录可编辑：update 替换动作明细；2026-11-10 起不再有勾选/完成度字段。"""
    plan = service.create_plan(db, USER, _today(), [ITEM])
    service.complete_plan(db, USER, plan.id)
    plan2 = service.update_plan(db, USER, plan.id, _today(), [ITEM_MIX, ITEM_EMPTY])
    assert plan2.id == plan.id
    data = service.plan_to_dict(plan2)
    assert data["item_count"] == 2
    assert data["items"][0]["exercise_name"] == "杠铃卧推"
    assert "completed_count" not in data              # 完成度字段已移除
    assert "checked" not in data["items"][0]          # 动作明细不再带勾选状态
    assert data["status"] == TR_STATUS_RECORDED
    assert data["date"] == _today().isoformat()   # 改期不丢失（此处日期未变）


def test_update_plan_can_transition_planned_to_recorded(db):
    """2026-12-25：按计划训练结束保存时，编辑原计划并随内容转为 recorded；记录不可改回计划。"""
    plan = service.create_plan(db, USER, date(2026, 12, 25), [ITEM], remark="胸部计划")
    start = datetime(2026, 12, 25, 9, 0, 0)
    end = datetime(2026, 12, 25, 9, 45, 0)
    saved = service.update_plan(
        db, USER, plan.id, date(2026, 12, 25), [ITEM_MIX], remark="实际完成",
        warm_up="快走5分钟", start_time=start, end_time=end, duration_s=2700,
        status=TR_STATUS_RECORDED,
    )
    assert saved.id == plan.id
    assert saved.status == TR_STATUS_RECORDED
    data = service.plan_to_dict(saved)
    assert data["remark"] == "实际完成" and data["warm_up"] == "快走5分钟"
    assert data["duration_s"] == 2700
    assert data["item_count"] == 1 and data["items"][0]["exercise_name"] == "杠铃卧推"
    # 不带 status 的编辑不改变记录态
    edited = service.update_plan(db, USER, plan.id, date(2026, 12, 25), [ITEM])
    assert edited.status == TR_STATUS_RECORDED
    # 已记录不可改回计划
    with pytest.raises(AppError) as exc:
        service.update_plan(db, USER, plan.id, date(2026, 12, 25), [ITEM], status=TR_STATUS_PLANNED)
    assert exc.value.status == 400


def test_complete_plan_flow(db):
    """完成训练：planned → recorded，写 end_time（不强制写 start_time/时长）；重复完成拒绝；2026-11-04 起不限当日。"""
    plan = service.create_plan(db, USER, _today(), [ITEM])
    assert plan.start_time is None
    done = service.complete_plan(db, USER, plan.id)
    assert done.status == TR_STATUS_RECORDED
    assert done.end_time is not None
    assert done.start_time is None
    data = service.plan_to_dict(done)
    assert data["item_count"] == 1 and data["total_volume"] == 70 * 5 * 8
    # 幂等保护：已记录再次完成拒绝
    with pytest.raises(AppError):
        service.complete_plan(db, USER, plan.id)
    # 2026-11-04 起已记录可修改 / 可删除
    updated = service.update_plan(db, USER, plan.id, _today(), [ITEM_MIX])
    assert updated.status == TR_STATUS_RECORDED
    assert service.delete_plan(db, USER, plan.id) is True
    assert service.get_plan(db, USER, plan.id) is None


def test_other_date_complete_allowed(db):
    """2026-11-04 起移除「仅当日」限制：任意日期的计划均可标记为完成训练。"""
    plan = service.create_plan(db, USER, date(2020, 1, 1), [ITEM])
    done = service.complete_plan(db, USER, plan.id)
    assert done.status == TR_STATUS_RECORDED
    assert done.end_time is not None


def test_delete_and_batch_delete(db):
    p1 = service.create_plan(db, USER, _today(), [ITEM])
    p2 = service.create_plan(db, USER, _today(), [ITEM_MIX])
    p3 = service.create_plan(db, USER, _today(), [ITEM_EMPTY])
    # 单个删除
    assert service.delete_plan(db, USER, p1.id) is True
    assert service.get_plan(db, USER, p1.id) is None
    assert service.delete_plan(db, USER, p1.id) is False  # 不存在返回 False
    # 批量删除选中的计划和记录，未知 id 跳过
    service.complete_plan(db, USER, p3.id)
    res = service.batch_delete_plans(db, USER, [p2.id, p3.id, 999])
    assert set(res["deleted"]) == {p2.id, p3.id}
    assert set(res["skipped"]) == {999}
    assert service.get_plan(db, USER, p2.id) is None
    assert service.get_plan(db, USER, p3.id) is None
    # 重复 id 去重
    res2 = service.batch_delete_plans(db, USER, [p3.id, p3.id])
    assert res2["deleted"] == [] and res2["skipped"] == [p3.id]


def test_history_includes_plans_and_records(db):
    p1 = service.create_plan(db, USER, _today(), [ITEM])
    h = service.history(db, USER)
    assert h["total"] == 1
    service.complete_plan(db, USER, p1.id)
    h = service.history(db, USER)
    assert h["total"] == 1


def test_warm_up_roundtrip_update_and_copy(db):
    """训练级热身动作：新建/编辑返回、复制到新日期都保留；与备注、动作备注互不影响。"""
    item = PlanItemIn(exercise_name="杠铃卧推", sets=3, reps="10", remark="最后一组需保护")
    plan = service.create_plan(db, USER, date(2026, 11, 9), [item],
                               remark="练胸", warm_up="快走5分钟 + 肩袖激活2组")
    data = service.plan_to_dict(plan)
    assert data["warm_up"] == "快走5分钟 + 肩袖激活2组"
    assert data["remark"] == "练胸"
    assert data["items"][0]["remark"] == "最后一组需保护"

    updated = service.update_plan(db, USER, plan.id, date(2026, 11, 9), [item],
                                  remark="练胸", warm_up="划船机5分钟")
    assert service.plan_to_dict(updated)["warm_up"] == "划船机5分钟"

    copied = service.copy_plan_to_date(db, USER, plan.id, date(2026, 11, 10))
    assert copied.warm_up == "划船机5分钟"
    assert copied.remark == "练胸"


def test_item_remark_roundtrip_and_copy(db):
    """动作级备注：新建/编辑返回、复制到新日期都保留；与训练主表备注互不影响。"""
    item = PlanItemIn(exercise_name="杠铃卧推", weight_kg=40,
                      sets=3, reps="10", remark="最后一组需保护")
    plan = service.create_plan(db, USER, date(2026, 11, 4), [item], remark="练胸")
    data = service.plan_to_dict(plan)
    assert data["remark"] == "练胸"
    assert data["items"][0]["remark"] == "最后一组需保护"

    updated = service.update_plan(db, USER, plan.id, date(2026, 11, 4),
                                  [PlanItemIn(exercise_name="杠铃卧推", remark="下次加重")], remark="练胸")
    assert service.plan_to_dict(updated)["items"][0]["remark"] == "下次加重"

    copied = service.copy_plan_to_date(db, USER, plan.id, date(2026, 11, 5))
    assert copied.remark == "练胸"
    assert copied.items[0].remark == "下次加重"


def test_copy_plan_to_date_reuse_old_plan(db):
    """一键设为当日计划（2026-11-04）：以历史记录为模板在目标日期新建 planned 计划，原记录不动。

    支持任意日期计划/记录作为模板。
    """
    src = service.create_plan(db, USER, date(2026, 10, 20), [ITEM, ITEM_MIX], remark="旧计划")
    service.complete_plan(db, USER, src.id)

    new_plan = service.copy_plan_to_date(db, USER, src.id, _today())
    assert new_plan.id != src.id
    assert new_plan.status == TR_STATUS_PLANNED
    assert new_plan.date == _today()
    assert new_plan.remark == "旧计划"                       # 备注复用
    assert [i.exercise_name for i in new_plan.items] == ["杠铃深蹲", "杠铃卧推"]
    assert float(new_plan.items[0].groups[0].weight_kg) == 70
    assert new_plan.items[1].groups[0].reps == "10+8+6"

    # 原记录保持 recorded 不动
    old = service.get_plan(db, USER, src.id)
    assert old.status == TR_STATUS_RECORDED
    assert len(old.items) == 2
    # 非当日 planned 计划也可作为模板复用
    p2 = service.create_plan(db, USER, date(2026, 10, 21), [ITEM_MIX])
    copied = service.copy_plan_to_date(db, USER, p2.id, _today())
    assert copied.items[0].exercise_name == "杠铃卧推"
    assert len(service.get_plans_by_date(db, USER, _today())) == 2


def test_overview_week_includes_training(db):
    """周总览聚合（替代已删除的 week_plans）：训练计划计入 plans，保存记录计入 records。"""
    from app.core.constants import monday_of
    from app.modules.overview import service as overview

    monday = monday_of(_today())
    service.create_plan(db, USER, monday, [ITEM])
    p2 = service.create_plan(db, USER, monday, [ITEM_MIX])
    # 2026-11-04 起「完成训练」不限当日：本周一（≠今天）也可直接转记录
    service.complete_plan(db, USER, p2.id)
    res = overview.aggregate(db, USER, "week", _today())
    assert len(res["days"]) == 7
    day0 = res["days"][0]
    assert day0["date"] == monday.isoformat()
    assert day0["sports"]["fitness"]["plans"] == 1
    assert day0["sports"]["fitness"]["records"] == 1
    assert res["stats"]["plans"] == 1 and res["stats"]["records"] == 1
    assert res["chart"]["labels"] == ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def test_reps_string_mixed_and_volume(db):
    """reps 字符串化：'10+8+6' 参与容量按首个数字段 10 计算；返回原样字符串。"""
    plan = service.create_plan(db, USER, _today(), [ITEM_MIX])
    data = service.plan_to_dict(plan)
    assert data["items"][0]["groups"][0]["reps"] == "10+8+6"
    assert data["total_volume"] == 40 * 3 * 10


def test_nullable_fields_and_zero_volume(db):
    """重量/组数/个数可空：透传 None，容量按 0 计。"""
    plan = service.create_plan(db, USER, _today(), [ITEM_EMPTY])
    data = service.plan_to_dict(plan)
    assert data["items"][0]["groups"] == []          # 三项全空的负荷行不落库
    assert data["total_volume"] == 0
    assert data["total_sets"] == 0


def test_multi_group_items_totals(db):
    """2026-12-24 起一个动作可有多行负荷：组数、容量按全部负荷行累计，行序保留。"""
    from app.modules.training.schemas import ItemGroupIn

    item = PlanItemIn(
        exercise_name="杠铃卧推",
        remark="最后一组力竭",
        groups=[
            ItemGroupIn(weight_kg=60, sets=3, reps="10"),
            ItemGroupIn(),                                    # 空行落库丢弃
            ItemGroupIn(weight_kg=70, sets=2, reps="8+6"),
            ItemGroupIn(weight_kg=0, sets=1, reps="15"),     # 0kg 保留
            ItemGroupIn(reps="40s"),                          # 只填次数也保留
        ],
    )
    plan = service.create_plan(db, USER, _today(), [item])
    data = service.plan_to_dict(plan)
    groups = data["items"][0]["groups"]
    assert [g["sort"] for g in groups] == [1, 2, 3, 4]
    assert [g["weight_kg"] for g in groups] == [60.0, 70.0, 0.0, None]
    assert data["total_sets"] == 3 + 2 + 1
    assert data["total_volume"] == 60 * 3 * 10 + 70 * 2 * 8
    assert data["items"][0]["remark"] == "最后一组力竭"

    # 编辑：整体替换负荷行
    updated = service.update_plan(db, USER, plan.id, _today(), [PlanItemIn(
        exercise_name="杠铃卧推",
        groups=[ItemGroupIn(weight_kg=65, sets=4, reps="8")],
    )])
    data2 = service.plan_to_dict(updated)
    assert len(data2["items"][0]["groups"]) == 1
    assert data2["total_volume"] == 65 * 4 * 8
    assert data2["total_sets"] == 4


def test_stats_week_and_month_aggregation(db):
    """健身档案聚合（仿舞蹈档案）：本周/本月累计训练次数与时长，仅统计记录态。

    期望值用 isocalendar 现算（不写死数量/日期），避免运行日变化导致隐性失败。
    """
    from datetime import timedelta

    now = today_local()
    iso = now.isocalendar()[:2]
    # 本周内两条记录（一条今天、一条本周其他日），本月外一条上月记录
    other_weekday = now - timedelta(days=1) if now.weekday() != 0 else now + timedelta(days=1)
    in_week = service.create_plan(db, USER, now, [ITEM], status=TR_STATUS_RECORDED)
    in_week.duration_s = 1800
    p2 = service.create_plan(db, USER, other_weekday, [ITEM_MIX], status=TR_STATUS_RECORDED)
    p2.duration_s = 3600
    db.commit()
    prev_month = now.replace(day=1) - timedelta(days=3)  # 上月末，不在本月也不在本周
    service.create_plan(db, USER, prev_month, [ITEM], status=TR_STATUS_RECORDED)

    res = service.stats(db, USER)
    # 本周：2 条（今天 + 本周另一日）
    assert res["week_count"] == 2
    assert res["week_duration_s"] == 1800 + 3600
    # 本月：今天必计入；本周另一日跨月时不计入（如周一遇到月末，次日已属次月）
    same_month = (other_weekday.year, other_weekday.month) == (now.year, now.month)
    assert res["month_count"] == 1 + (1 if same_month else 0)
    assert res["month_duration_s"] == 1800 + (3600 if same_month else 0)
    # 跨年边界一致性：本周另一日若属上一年（1 月初），周判定仍按 ISO (year, week) 计算
    assert in_week.date.isocalendar()[:2] == iso or res["week_count"] >= 1
