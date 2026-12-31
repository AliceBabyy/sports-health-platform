"""Load prompts by fixed ID without accepting arbitrary filesystem paths."""
from importlib.resources import files
from string import Formatter

from langchain_core.prompts import ChatPromptTemplate

# 值一律为 `app/ai/prompts/` 下的文件名；技能正文不走这里，见 app/ai/skills/loader.py。
PROMPTS = {
    "foundation_probe.v1": "foundation_probe_v1.txt",
    "sport_import_training.v5": "sport_import_training_v5.txt",
    "sport_import_swim.v2": "sport_import_swim_v2.txt",
    "sport_import_dance.v1": "sport_import_dance_v1.txt",
    "agent_chat.v22": "agent_chat_v22.txt",
    "persona_nutrition.v1": "persona_nutrition_v1.txt",
    "persona_e_trainer.v3": "persona_e_trainer_v3.txt",
    "persona_training_coach.v8": "persona_training_coach_v8.txt",
    "persona_training_coach_action.v3": "persona_training_coach_action_v3.txt",
    "persona_training_coach_qa.v1": "persona_training_coach_qa_v1.txt",
    "persona_health_profile_test.v3": "persona_health_profile_test_v3.txt",
    "persona_health_profile_test_guard.v3": "persona_health_profile_test_guard_v3.txt",
    "health_profile_test.v1": "health_profile_test_v1.txt",
    "skill_arg_parse.v1": "skill_arg_parse_v1.txt",
    "weekly_report.v1": "weekly_report_v1.txt",
    "monthly_report.v1": "monthly_report_v1.txt",
    "daily_advice.v7": "daily_advice_v7.txt",
    "diet_food_ai.v1": "diet_food_ai_v1.txt",
    "diet_goal_pal.v1": "diet_goal_pal_v1.txt",
    "diet_daily_report.v2": "diet_daily_report_v2.txt",
}


def registered_prompt_files() -> set[str]:
    """PROMPTS 引用到的全部 .txt 文件。"""
    return set(PROMPTS.values())


def _read(filename: str) -> str:
    return files("app.ai.prompts").joinpath(filename).read_text(encoding="utf-8")


def _load_source(prompt_id: str, **variables: str) -> str:
    entry = PROMPTS.get(prompt_id)
    if entry is None:
        raise ValueError("未知提示词版本")
    source = _read(entry)
    expected = {name for _, name, _, _ in Formatter().parse(source) if name}
    if expected != set(variables):
        raise ValueError("提示词变量不匹配")
    return source.format(**variables)


def load_prompt(prompt_id: str, **variables: str) -> ChatPromptTemplate:
    source = _load_source(prompt_id, **variables)
    return ChatPromptTemplate.from_messages([
        ("system", source),
        ("human", "{input_text}"),
    ])


def load_system_prompt(prompt_id: str, **variables: str) -> str:
    """Return rendered system text only (for LangGraph nodes)."""
    return _load_source(prompt_id, **variables)
