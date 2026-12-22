"""Agent 受控写工具装配：健身计划 CRUD、健身记录修改、游泳计划修改、运动记录导入、健康档案与随记。

与只读工具（definitions.py）严格区分：写操作边界由代码强制，不依赖提示词：
- user_id 从 RunnableConfig 注入，模型不可填、不可伪造；
- 健身计划只能新建 planned、修改/删除 planned；健身记录只能修改 recorded；
- 游泳计划只能修改 planned，不能把记录改回计划；
- 运动记录导入只写 recorded，复用三运动 AI 导入的 normalize / validate / persist；
- 动作明细经 Pydantic 严格校验（extra=forbid），约束与训练模块 PlanItemIn 对齐；
- 健康档案工具复用档案落库逻辑，随记修改复用 notes service；
- 同一日期已有完全相同的 planned 计划时不重复创建，返回 already_exists，防止工具循环重复落库。
"""
from .health_profile_actions import save_health_profile_aspect
from .note_actions import create_note_tool, patch_note_tool, update_note_tool
from .sport_import_actions import import_sport_records
from .swim_actions import update_swim_plans_tool
from .training_actions import (
    create_training_plans_tool,
    delete_training_plans_tool,
    update_training_plans_tool,
    update_training_records_tool,
)
from .training_library_actions import (
    create_training_library_item_tool,
    delete_training_library_item_tool,
    update_training_library_item_tool,
)

ACTION_TOOLS = [
    create_training_plans_tool,
    update_training_plans_tool,
    delete_training_plans_tool,
    update_training_records_tool,
    update_swim_plans_tool,
    import_sport_records,
    save_health_profile_aspect,
    create_note_tool,
    update_note_tool,
    patch_note_tool,
    create_training_library_item_tool,
    update_training_library_item_tool,
    delete_training_library_item_tool,
]
