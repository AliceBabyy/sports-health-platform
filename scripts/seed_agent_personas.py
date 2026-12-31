"""平台内置角色种子（仅初始化缺失项）：营养师、电子私教、健康档案测试、健身教练（含行动版/问答版）。

数据库（管理员页面 /system/personas）是唯一维护入口：已存在的内置角色一律跳过，
不覆盖提示词、名称/描述/排序/状态，也不覆盖工具/技能/知识库授权。
这里只在下发新库/空库时按提示词模板创建缺失的角色及 v1。

用法：
    python scripts/seed_agent_personas.py
"""
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.prompts.loader import load_system_prompt
from app.modules.agent.models import AgentPersona, AgentPersonaVersion
from app.modules.agent.personas.definition import validate_definition
from app.modules.profile.aspect_skills import PROFILE_SKILL_KEYS
import models_registry  # noqa: F401  确保 users 等关联表注册到 Base
from database import SessionLocal

PROFILE_TEST_READ_TOOLS = [
    "ask_user",
    "get_profile_info",
    "get_body_measurements",
    "get_workout_summary",
    "get_fitness_records",
    "get_swim_records",
    "get_dance_records",
    "get_state_records",
    "get_cycle_records",
    "save_health_profile_aspect",
]

TRAINING_COACH_TOOLS = [
    "ask_user",
    "get_profile_info",
    "get_body_measurements",
    "get_workout_summary",
    "get_fitness_records",
    "get_swim_records",
    "get_dance_records",
    "get_state_records",
    "get_cycle_records",
    "get_notes",
    "get_note_chunks",
    "search_knowledge",
    "get_knowledge_chunks",
    "get_training_library",
    "create_training_plans",
    "update_training_plans",
    "delete_training_plans",
    "update_training_records",
    "update_swim_plans",
    "import_sport_records",
    "save_health_profile_aspect",
    "create_note",
    "update_note",
    "patch_note",
    "create_training_library_item",
    "update_training_library_item",
    "delete_training_library_item",
]

# 健身_行动：聊天 + 读写动作能力（17 个读写/交互工具 + 两个技能，不勾选任何知识库）
COACH_ACTION_TOOLS = [
    "ask_user",
    "create_training_library_item",
    "create_training_plans",
    "delete_training_library_item",
    "delete_training_plans",
    "get_body_measurements",
    "get_cycle_records",
    "get_fitness_records",
    "get_profile_info",
    "get_state_records",
    "get_training_library",
    "get_workout_summary",
    "import_sport_records",
    "search_skill_knowledge",
    "update_training_library_item",
    "update_training_plans",
    "update_training_records",
]

COACH_ACTION_SKILLS = ["custom_fitness_plan", "tanchengyi_fitness"]

# 健身教练·问答版：只读工具 + 交互工具 ask_user，不勾选任何写入工具
COACH_QA_TOOLS = [
    "ask_user",
    "get_body_measurements",
    "get_cycle_records",
    "get_fitness_records",
    "get_knowledge_chunks",
    "get_note_chunks",
    "get_notes",
    "get_profile_info",
    "get_skill_chunks",
    "get_state_records",
    "get_training_library",
    "get_workout_summary",
    "search_knowledge",
    "search_skill_knowledge",
]

COACH_QA_SKILLS = ["tanchengyi_fitness"]

# 健身教练·问答版：勾选全部内置知识库
COACH_QA_KNOWLEDGE = [
    "fitness_principles",
    "nutrition_basics",
    "sex_differences",
    "sports_nutrition",
]

# 营养师：饮食目标/饮食记录等只读工具 + 交互工具，不开放写入工具
NUTRITION_TOOLS = [
    "ask_user",
    "get_body_measurements",
    "get_cycle_records",
    "get_diet_goal",
    "get_diet_records",
    "get_profile_info",
    "get_skill_chunks",
    "get_state_records",
    "get_workout_summary",
    "search_knowledge",
]

# 营养师：当前页面勾选的两个营养知识库
NUTRITION_KNOWLEDGE = [
    "nutrition_basics",
    "sports_nutrition",
]

PLATFORM_PERSONAS = [
    {
        "key": "nutrition",
        "name": "营养师",
        "description": "围绕饮食结构、热量与体重变化给建议",
        "prompt_id": "persona_nutrition.v1",
        "sort_order": 1,
        "tool_grants": NUTRITION_TOOLS,
        "skill_grants": [],
        "knowledge_grants": NUTRITION_KNOWLEDGE,
    },
    {
        "key": "e_trainer",
        "name": "电子私教",
        "description": "围绕训练计划、动作质量与恢复给建议",
        "prompt_id": "persona_e_trainer.v3",
        "sort_order": 2,
    },
    {
        "key": "training_coach",
        "name": "健身教练",
        "description": "围绕健身档案、形体矫正与训练数据给针对性指导",
        "prompt_id": "persona_training_coach.v8",
        "sort_order": 4,
        "tool_grants": TRAINING_COACH_TOOLS,
        "skill_grants": ["custom_fitness_plan", "profile_fitness", "tanchengyi_fitness"],
    },
    {
        "key": "training_coach_action",
        "name": "健身_行动",
        "description": "陪用户聊健身与答疑，也能直接动手查数据、做计划、维护动作库与训练记录",
        "prompt_id": "persona_training_coach_action.v3",
        "sort_order": 6,
        "tool_grants": COACH_ACTION_TOOLS,
        "skill_grants": COACH_ACTION_SKILLS,
        "knowledge_grants": [],
    },
    {
        "key": "training_coach_qa",
        "name": "健身_问答",
        "description": "只读健身数据与知识库，解答训练原理、动作要点与营养恢复问题",
        "prompt_id": "persona_training_coach_qa.v1",
        "sort_order": 7,
        "tool_grants": COACH_QA_TOOLS,
        "skill_grants": COACH_QA_SKILLS,
        "knowledge_grants": COACH_QA_KNOWLEDGE,
    },
    {
        "key": "health_profile_test",
        "name": "健康档案测试",
        "description": "按专项逐项建立健康档案，回答后写入档案",
        "prompt_id": "persona_health_profile_test.v3",
        "sort_order": 3,
        "tool_grants": PROFILE_TEST_READ_TOOLS,
        "skill_grants": sorted(PROFILE_SKILL_KEYS),
    },
]


def _hash(definition: dict) -> str:
    payload = json.dumps(definition, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def seed(db) -> None:
    for item in PLATFORM_PERSONAS:
        persona = (
            db.query(AgentPersona)
            .filter(AgentPersona.scope == "system", AgentPersona.persona_key == item["key"])
            .first()
        )
        if persona is not None:
            # 已存在的内置角色以数据库（/system/personas 页面维护）为准，种子不再覆盖。
            print(f"已存在，跳过：{persona.name}（{item['key']}，v{persona.current_version_no}）")
            continue

        definition = {"schema_version": 1, "prompt": load_system_prompt(item["prompt_id"])}
        errors, _ = validate_definition(definition)
        if errors:
            raise RuntimeError(
                f"内置角色提示词不合法（{item['key']} / {item['prompt_id']}）：{errors}"
            )
        persona = AgentPersona(
            scope="system", owner_user_id=None, persona_key=item["key"],
            name=item["name"], description=item["description"],
            status="active", sort_order=item["sort_order"], current_version_no=1,
            tool_grants=item.get("tool_grants"),
            skill_grants=item.get("skill_grants"),
            knowledge_grants=item.get("knowledge_grants"),
        )
        db.add(persona)
        db.flush()
        db.add(AgentPersonaVersion(
            persona_id=persona.id, version_no=1, definition=definition,
            definition_hash=_hash(definition), created_by=None, published_at=datetime.now(),
        ))
        db.commit()
        print(f"已创建：{persona.name}（{item['key']}，v1）")


def main() -> None:
    db = SessionLocal()
    try:
        seed(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()

