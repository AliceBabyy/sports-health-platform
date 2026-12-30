"""Agent 工具目录：管理员勾选角色工具时的稳定清单与展示文案。

只收录实际装配到图里的基础工具、交互工具和受控写工具；技能以 ``skill_<key>``
单独在 skill_grants 中管理，不混进工具白名单。
"""
from __future__ import annotations

from .action_definitions import ACTION_TOOLS
from .definitions import ALL_TOOLS
from .interaction import ASK_TOOL_NAME, ask_user

TOOL_LABELS = {
    "get_workout_summary": "运动汇总",
    "get_fitness_records": "健身记录",
    "get_swim_records": "游泳记录",
    "get_dance_records": "舞蹈记录",
    "get_body_measurements": "身材数据",
    "get_state_records": "状态记录",
    "get_cycle_records": "生理周期",
    "get_notes": "随记",
    "get_note_chunks": "随记块",
    "get_profile_info": "个人资料",
    "search_knowledge": "检索内置知识库",
    "get_knowledge_chunks": "读取知识库块",
    "search_skill_knowledge": "检索技能知识",
    "get_skill_chunks": "读取技能知识块",
    "get_training_library": "查询健身动作库",
    "get_diet_goal": "饮食目标设定",
    "get_diet_records": "饮食记录",
    "create_training_library_item": "新建动作库动作",
    "update_training_library_item": "修改动作库动作",
    "delete_training_library_item": "删除动作库动作",
    "create_training_plans": "新建健身计划",
    "update_training_plans": "修改健身计划",
    "delete_training_plans": "删除健身计划",
    "update_training_records": "修改健身记录",
    "update_swim_plans": "修改游泳计划",
    "save_health_profile_aspect": "保存专项健康档案",
    "import_sport_records": "导入运动记录",
    "create_note": "新建随记",
    "update_note": "修改随记",
    "patch_note": "局部修改随记",
    "ask_user": "向用户提问",
}

# 写入类直接从 ACTION_TOOLS 派生，新增受控写工具不会因为漏登记而掉进只读组
TOOL_KINDS = {
    "ask_user": "interaction",
    **{tool.name: "write" for tool in ACTION_TOOLS},
}


def _description(tool) -> str:
    return (getattr(tool, "description", "") or "").strip().replace("\n", " ")[:200]


def tool_options() -> list[dict]:
    """返回去重后的工具选项，按只读、交互、写入排序。"""
    order = {"read": 0, "interaction": 1, "write": 2}
    seen = set()
    options = []
    for tool in [*ALL_TOOLS, ask_user, *ACTION_TOOLS]:
        name = tool.name
        if name in seen:
            continue
        seen.add(name)
        kind = TOOL_KINDS.get(name, "read")
        options.append({
            "name": name,
            "label": TOOL_LABELS.get(name, name),
            "kind": kind,
            "description": _description(tool),
        })
    return sorted(options, key=lambda item: (order.get(item["kind"], 99), item["name"]))


def tool_names() -> set[str]:
    return {item["name"] for item in tool_options()}


__all__ = ["TOOL_LABELS", "TOOL_KINDS", "ASK_TOOL_NAME", "tool_options", "tool_names"]
