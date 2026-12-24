"""健身训练 JSON 导入校验（2026-11-04 新增，与 Excel 导入语义一致：失败计划跳过、不阻断其他计划）。

请求格式（与前端导入弹窗 JSON 面板一致；2026-12-24 起动作下用 groups 数组放多行负荷）：
    {"plans": [
        {"date": "2026-11-04", "remark": "练胸", "warm_up": "快走5分钟 + 肩袖激活2组",
         "avg_heart_rate": 132, "max_heart_rate": 168, "calories": 320,
         "items": [{"exercise_name": "杠铃卧推",
                    "groups": [{"weight_kg": 40, "sets": 3, "reps": "10"},
                               {"weight_kg": 45, "sets": 2, "reps": "8"}],
                    "remark": "最后一组需保护"}]},
        ...
    ]}
也兼容旧写法：动作上直接写 weight_kg / sets / reps 时视为只有一行负荷。
"""
from pydantic import ValidationError

from app.modules.training.schemas import JsonImportPlanIn

# 字段内部名 → 错误明细用中文列名（与 Excel 模板表头一致）
FIELD_CN = {
    "date": "计划日期",
    "start_time": "开始时间",
    "end_time": "结束时间",
    "remark": "备注",
    "warm_up": "热身动作",
    "avg_heart_rate": "平均心率",
    "max_heart_rate": "最大心率",
    "calories": "热量",
    "exercise_name": "动作名称",
    "weight_kg": "重量 kg",
    "sets": "组数",
    "reps": "每组个数",
    "groups": "负荷行",
    "items": "动作列表",
}


def validate_json_plans(raw_plans: list) -> tuple[list[JsonImportPlanIn], list[dict]]:
    """逐计划校验 → (有效计划 [JsonImportPlanIn], 错误明细 [{sheet, row, column, reason}])。

    单个计划校验失败只记录该计划错误（含具体动作位置），不阻断其他计划。
    """
    valid: list[JsonImportPlanIn] = []
    errors: list[dict] = []
    for idx, raw in enumerate(raw_plans, start=1):
        if not isinstance(raw, dict):
            errors.append({"sheet": "JSON", "row": idx, "column": "计划", "reason": "计划项必须是对象"})
            continue
        try:
            valid.append(JsonImportPlanIn(**raw))
        except ValidationError as exc:
            for err in exc.errors():
                loc = err.get("loc") or ()
                column, reason = _map_error(loc, err)
                errors.append({"sheet": "JSON", "row": idx, "column": column, "reason": reason})
    return valid, errors


def persist_valid_plans(db, user_id: int, plans: list[JsonImportPlanIn]) -> tuple[list[int], int]:
    """把已校验的计划写成 recorded 训练记录，返回 (记录 id 列表, 动作总数)。

    AI 导入与 JSON 导入共用这一份写入逻辑，避免两条路径的落库语义漂移。
    结束时间未填就留空（auto_end_time=False），不补当前时刻（2026-11-10）。
    """
    from app.modules.training import service  # 局部导入，避免模块加载期循环依赖

    ids: list[int] = []
    items_imported = 0
    for plan_in in plans:
        plan = service.create_plan(
            db, user_id, plan_in.date, plan_in.items, remark=plan_in.remark,
            warm_up=plan_in.warm_up,
            status=service.TR_STATUS_RECORDED,
            start_time=plan_in.start_time, end_time=plan_in.end_time,
            avg_heart_rate=plan_in.avg_heart_rate, max_heart_rate=plan_in.max_heart_rate,
            calories=plan_in.calories,
            auto_end_time=False,
        )
        ids.append(plan.id)
        items_imported += len(plan_in.items)
    return ids, items_imported


def _map_error(loc: tuple, err: dict) -> tuple[str, str]:
    """pydantic 校验错误 → (中文列名, 中文原因)。loc 形如 ('items', 1, 'exercise_name')。"""
    if loc and loc[0] == "items":
        # 动作列表：'items' / ('items', i) / ('items', i, field) / ('items', i, 'groups', j, field)
        if len(loc) == 1:
            return FIELD_CN["items"], "动作列表至少需要 1 条"
        idx = loc[1] + 1
        if len(loc) > 2 and loc[2] == "groups":
            if len(loc) == 3:
                return f"负荷行（第 {idx} 个动作）", "最多 20 行负荷"
            row_no = loc[3] + 1 if isinstance(loc[3], int) else ""
            field = loc[4] if len(loc) > 4 else ""
            column = FIELD_CN.get(field, field or "负荷行") + f"（第 {idx} 个动作第 {row_no} 行）"
        else:
            field = loc[2] if len(loc) > 2 else ""
            if field == "remark":
                column = f"动作备注（第 {idx} 个动作）"
            else:
                column = FIELD_CN.get(field, field) + f"（第 {idx} 个动作）"
    else:
        field = loc[0] if loc else ""
        column = FIELD_CN.get(field, field)

    etype = err.get("type", "")
    if etype == "missing":
        return column, "不能为空"
    if "parsing" in etype or etype in ("date_parsing", "float_parsing", "int_parsing", "bool_parsing", "string_parsing"):
        return column, "日期格式应为 YYYY-MM-DD" if column == "计划日期" else "格式不正确"
    if etype in ("greater_than", "greater_than_equal", "less_than", "less_than_equal"):
        return column, "超出合理范围"
    if etype in ("string_too_long", "too_long"):
        return column, "过长（超过上限）"
    if etype == "string_too_short":
        return column, "不能为空"
    if etype in ("too_short",):
        return column, "至少需要 1 条"
    return column, err.get("msg", "格式不正确")
