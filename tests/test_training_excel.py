"""健身训练 Excel 导入单测（2026-11-04 新增：模板生成 / 解析 / 行级校验 / 按日期分组建记录）。

2026-11-04 改版：导入数据 status 直接为 recorded（训练记录，写 end_time），不再经 planned。
2026-11-07 改版：模板新增可选「开始时间 / 结束时间」两列（HH:MM），未填时长时按起止推导。
"""
from datetime import date, datetime
from io import BytesIO

import pytest
from openpyxl import Workbook, load_workbook

from app.core.constants import TR_STATUS_RECORDED
from app.modules.training import excel_io, service
from app.modules.training.schemas import PlanItemIn

USER = 1

HEADERS = excel_io.HEADERS


def _make_workbook(rows: list[list], *, has_warm_up: bool = False) -> bytes:
    """按模板表头构造 xlsx 内容（第一行表头，后续为数据行）。

    2026-12-07 模板在「备注」后新增「热身动作」列：历史 fixture 默认按旧 15 列传入，
    这里补一个空热身值；需要测热身动作时传 has_warm_up=True 并按 16 列书写。
    """
    buf = BytesIO()
    wb = Workbook()
    ws = wb.active
    ws.title = excel_io.SHEET_NAME
    ws.append(HEADERS)
    for r in rows:
        if not has_warm_up:
            r = list(r) + [None] * (len(HEADERS) - 1 - len(r))
            r = r[:3] + [None] + r[3:]
        ws.append(r)
    wb.save(buf)
    return buf.getvalue()


def test_template_build_and_parse_back():
    """模板可生成：非空 xlsx，读回表头与模板一致，且含「填写说明」sheet。"""
    buf = excel_io.build_template()
    data = buf.getvalue()
    assert len(data) > 1000
    wb = load_workbook(BytesIO(data), read_only=True)
    try:
        assert wb.sheetnames == [excel_io.SHEET_NAME, excel_io.HELP_SHEET]
        ws = wb[excel_io.SHEET_NAME]
        header = next(ws.iter_rows(values_only=True))
        assert list(header) == HEADERS
    finally:
        wb.close()


def test_parse_requires_sheet_and_columns():
    """结构性错误：缺「训练计划」sheet、缺日期列、缺动作名称列均抛 ValueError。"""
    buf = BytesIO()
    wb = Workbook()
    ws = wb.active
    ws.title = "别的表"
    ws.append(["随便"])
    wb.save(buf)
    with pytest.raises(ValueError, match="缺少工作表"):
        excel_io.parse_workbook(buf.getvalue())

    def _make_with_header(header: list) -> bytes:
        b = BytesIO()
        w = Workbook()
        s = w.active
        s.title = excel_io.SHEET_NAME
        s.append(header)
        s.append(["值"] * len(header))
        w.save(b)
        return b.getvalue()

    with pytest.raises(ValueError, match="计划日期"):
        excel_io.parse_workbook(_make_with_header(["备注", "动作名称", "重量 kg", "组数", "每组个数"]))

    with pytest.raises(ValueError, match="动作名称"):
        excel_io.parse_workbook(_make_with_header(["计划日期", "训练组编号", "备注", "重量 kg", "组数", "每组个数"]))


def test_import_groups_rows_by_date_and_group(db):
    """同一天可导入多条训练，各动作按训练组编号关联主记录。

    2026-11-04 起导入落 recorded：status=recorded、end_time 写入；同日期可多次导入再建记录。
    """
    content = _make_workbook([
        ['2026-11-05', 'A', '练腿', '深蹲', '腰带', 60, 4, '10'],
        ['2026-11-05', 'A', None, '腿举', None, 80, 3, '12'],
        ['2026-11-05', 'A', None, '拉伸', None, None, None, None],
        ['2026-11-05', 'B', '晚间', '慢跑', None, None, None, None],
        ['2026-11-06', 'A', '练胸', '卧推', '最后一组需保护', 40, 3, '10+8+6'],
        ['2026-11-06', 'A', None, '飞鸟', None, None, 3, '12'],
    ])
    parsed = excel_io.parse_workbook(content)
    valid, errors = excel_io.validate_rows(parsed)
    assert not errors

    groups: dict[tuple[date, str], list[dict]] = {}
    for row in valid:
        groups.setdefault((row["date"], row["group_key"]), []).append(row)
    assert sorted(groups) == [(date(2026, 11, 5), "A"), (date(2026, 11, 5), "B"), (date(2026, 11, 6), "A")]
    assert len(groups[(date(2026, 11, 5), "A")]) == 3

    created = []
    for (day, _group), rows in groups.items():
        remark = next((r["remark"] for r in rows if r["remark"]), None)
        items = []
        for r in rows:
            groups = ([] if (r["weight_kg"] is None and r["sets"] is None and not r["reps"])
                      else [{"weight_kg": r["weight_kg"], "sets": r["sets"], "reps": r["reps"]}])
            # 相邻同名动作合并为同一动作的多行负荷（与 router_api Excel 导入规则一致）
            if items and items[-1].exercise_name == r["exercise_name"]:
                items[-1].groups.extend(groups)
                if not items[-1].remark and r["item_remark"]:
                    items[-1].remark = r["item_remark"]
            else:
                items.append(PlanItemIn(exercise_name=r["exercise_name"], remark=r["item_remark"],
                                        groups=groups))
        created.append(service.create_plan(db, USER, day, items, remark=remark, status=TR_STATUS_RECORDED))

    p1, p_mid, p2 = created
    assert p1.date == date(2026, 11, 5) and p1.status == TR_STATUS_RECORDED and p1.end_time is not None
    assert p1.remark == "练腿"
    assert [i.exercise_name for i in p1.items] == ["深蹲", "腿举", "拉伸"]
    assert [i.sort for i in p1.items] == [1, 2, 3]
    assert p_mid.date == p1.date and p_mid.id != p1.id and p_mid.items[0].exercise_name == "慢跑"
    assert p2.date == date(2026, 11, 6) and p2.remark == "练胸"
    assert p2.items[0].groups[0].reps == "10+8+6" and float(p2.items[0].groups[0].weight_kg) == 40
    assert p1.items[0].remark == "腰带"
    assert p2.items[0].remark == "最后一组需保护"
    # 同日期多计划：再导一次会再建一条，不覆盖
    service.create_plan(db, USER, date(2026, 11, 5), [PlanItemIn(exercise_name="额外动作")], remark=None, status=TR_STATUS_RECORDED)
    assert len(service.get_plans_by_date(db, USER, date(2026, 11, 5))) == 3


def test_validate_rejects_bad_rows_keeps_good():
    """行级校验：日期为空/格式错、动作名空、组数 0 报错，好行不受影响；重量不再做范围限值。"""
    content = _make_workbook([
        [None, 'A', None, '动作A', None, 60, 4, '10'],
        ['2026-13-99', 'A', None, '动作B', None, 60, 4, '10'],
        ['2026-11-05', 'A', None, None, None, 60, 4, '10'],
        ['2026-11-05', 'A', None, '动作C', None, 1500, 4, '10'],
        ['2026-11-05', 'A', None, '动作D', None, 60, 0, '10'],
        ['2026-11-05', 'A', None, '动作E', None, 60.25, 4, '10'],
    ])
    parsed = excel_io.parse_workbook(content)
    valid, errors = excel_io.validate_rows(parsed)
    assert len(valid) == 2 and {v["exercise_name"] for v in valid} == {"动作C", "动作E"}
    assert valid[1]["weight_kg"] == 60.25           # 两位小数原样保留
    reasons = {e["row"]: e["reason"] for e in errors}
    assert reasons[2] == "计划日期不能为空"
    assert "日期格式" in reasons[3]
    assert reasons[4] == "动作名称不能为空"
    assert "超出合理范围" in reasons[6]


def test_import_parses_times_and_derives_duration(db):
    """开始/结束时间列可留空；填了按计划日期拼成 datetime，训练时长按起止推导。"""
    content = _make_workbook([
        ['2026-11-05', 'A', None, '深蹲', None, 60, 4, '10', '19:00', '20:00'],
        ['2026-11-05', 'A', None, '腿举', None, 80, 3, '12', None, None],
    ])
    parsed = excel_io.parse_workbook(content)
    valid, errors = excel_io.validate_rows(parsed)
    assert not errors
    assert valid[0]["start_time"] == datetime(2026, 11, 5, 19, 0)
    assert valid[0]["end_time"] == datetime(2026, 11, 5, 20, 0)
    assert valid[1]["start_time"] is None          # 同组后续行可留空，取首个非空值

    plan = service.create_plan(
        db, USER, date(2026, 11, 5), [PlanItemIn(exercise_name="深蹲")],
        status=TR_STATUS_RECORDED,
        start_time=valid[0]["start_time"], end_time=valid[0]["end_time"],
    )
    assert plan.duration_s == 3600


def test_import_rejects_reversed_times():
    content = _make_workbook([
        ['2026-11-05', 'A', None, '深蹲', None, 60, 4, '10', '20:00', '19:00'],
    ])
    valid, errors = excel_io.validate_rows(excel_io.parse_workbook(content))
    assert valid == []
    assert errors[0]["column"] == "结束时间"


def test_import_parses_heart_rate_and_calories(db):
    """平均心率 / 最大心率 / 热量列可留空；填了按训练组取首个非空值并落库。"""
    content = _make_workbook([
        ['2026-11-06', 'A', None, '深蹲', None, 60, 4, '10', None, None, 132, 168, 320],
        ['2026-11-06', 'A', None, '腿举', None, 80, 3, '12', None, None, None, None, None],
    ])
    parsed = excel_io.parse_workbook(content)
    valid, errors = excel_io.validate_rows(parsed)
    assert not errors
    assert valid[0]["avg_heart_rate"] == 132 and valid[0]["max_heart_rate"] == 168
    assert valid[0]["calories"] == 320
    assert valid[1]["avg_heart_rate"] is None      # 同组后续行留空

    plan = service.create_plan(
        db, USER, date(2026, 11, 6), [PlanItemIn(exercise_name="深蹲")],
        status=TR_STATUS_RECORDED,
        avg_heart_rate=valid[0]["avg_heart_rate"], max_heart_rate=valid[0]["max_heart_rate"],
        calories=valid[0]["calories"],
    )
    assert plan.avg_heart_rate == 132 and plan.max_heart_rate == 168
    assert float(plan.calories) == 320.0


def test_import_reads_warm_up_column():
    """「热身动作」列位于备注之后；同组多行取首个非空值，与备注互不影响。"""
    content = _make_workbook([
        ['2026-11-08', 'A', '练背', '快走5分钟 + 肩袖激活2组', '高位下拉', None, 50, 4, '10'],
        ['2026-11-08', 'A', None, None, '划船', None, 40, 3, '12'],
    ], has_warm_up=True)
    valid, errors = excel_io.validate_rows(excel_io.parse_workbook(content))
    assert not errors
    assert valid[0]["warm_up"] == "快走5分钟 + 肩袖激活2组"
    assert valid[0]["remark"] == "练背"
    assert valid[1]["warm_up"] is None


def test_import_rejects_out_of_range_heart_rate():
    content = _make_workbook([
        ['2026-11-06', 'A', None, '深蹲', None, 60, 4, '10', None, None, 400, 420, None],
    ])
    valid, errors = excel_io.validate_rows(excel_io.parse_workbook(content))
    assert valid == []
    assert any(e["column"] == "平均心率 bpm" for e in errors)


def test_import_api_groups_metrics_by_training_group(db):
    """导入接口按 (日期, 训练组编号) 分组：心率/热量取该组首个非空值，同组后续行留空不覆盖。"""
    from fastapi.testclient import TestClient

    from app.core.deps import get_current_user
    from app.modules.auth.models import User
    from database import get_db
    from main import app

    user = User(id=9, username="xlsx", password_hash="unused", display_name="Xlsx")
    db.add(user)
    db.commit()
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as client:
            content = _make_workbook([
                ['2026-11-07', 'A', '练腿', '快走5分钟 + 髋部激活', '深蹲', None, 60, 4, '10', '19:00', '20:00', 128, 165, 300],
                ['2026-11-07', 'A', '练腿', None, '腿举', '保护腰', 80, 3, '12', None, None, None, None, None],
            ], has_warm_up=True)
            resp = client.post("/api/training/import",
                               files={"file": ("plan.xlsx", content,
                                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
            assert resp.status_code == 200
            data = resp.json()
            assert data["imported"] == 1 and not data["failed"]
            plan = service.get_plan(db, user.id, data["created_ids"][0])
            assert plan.avg_heart_rate == 128 and plan.max_heart_rate == 165
            assert float(plan.calories) == 300.0
            assert plan.duration_s == 3600
            assert plan.warm_up == "快走5分钟 + 髋部激活"
            assert [item.remark for item in plan.items] == [None, "保护腰"]
    finally:
        app.dependency_overrides.clear()


def test_import_api_merges_adjacent_same_exercise_rows(db):
    """2026-12-24：同一训练组内相邻同名动作行合并为同一动作的多行负荷；隔着别的动作则不合并。"""
    from fastapi.testclient import TestClient

    from app.core.deps import get_current_user
    from app.modules.auth.models import User
    from database import get_db
    from main import app

    user = User(id=10, username="xlsx2", password_hash="unused", display_name="Xlsx2")
    db.add(user)
    db.commit()
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as client:
            content = _make_workbook([
                ['2026-11-08', 'A', '练胸', None, '杠铃卧推', '需保护', 60, 3, '10'],
                ['2026-11-08', 'A', None, None, '杠铃卧推', '后行备注', 70, 2, '8'],
                ['2026-11-08', 'A', None, None, '哑铃飞鸟', None, 15, 3, '12'],
                ['2026-11-08', 'A', None, None, '杠铃卧推', None, 65, 2, '10'],
            ], has_warm_up=True)
            resp = client.post("/api/training/import",
                               files={"file": ("plan.xlsx", content,
                                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
            assert resp.status_code == 200
            data = resp.json()
            assert data["imported"] == 1 and data["items_imported"] == 3
            plan = service.get_plan(db, user.id, data["created_ids"][0])
            assert [i.exercise_name for i in plan.items] == ["杠铃卧推", "哑铃飞鸟", "杠铃卧推"]
            first = plan.items[0]
            assert [float(g.weight_kg) for g in first.groups] == [60.0, 70.0]
            assert [g.sets for g in first.groups] == [3, 2]
            assert [g.reps for g in first.groups] == ["10", "8"]
            assert first.remark == "需保护"           # 动作备注取首个非空
            assert len(plan.items[2].groups) == 1     # 被其他动作隔开，不合并
    finally:
        app.dependency_overrides.clear()


def test_parse_skips_blank_rows_and_ignores_unknown_columns():
    """空行跳过、未知列忽略、整行空白不产生错误。"""
    content = _make_workbook([
        [None, None, None, None, None, None, None, None, None, None, None, None, None],
        ['2026-11-05', 'A', None, '有效动作', None, 60, 4, '10'],
    ])
    wb = load_workbook(BytesIO(content))
    ws = wb[excel_io.SHEET_NAME]
    ws["O3"] = "未知列的值"   # 当前 14 列表头之外的第 15 列，应被忽略
    buf = BytesIO()
    wb.save(buf)
    parsed = excel_io.parse_workbook(buf.getvalue())
    valid, errors = excel_io.validate_rows(parsed)
    assert len(valid) == 1 and valid[0]["exercise_name"] == "有效动作"
    assert not errors

