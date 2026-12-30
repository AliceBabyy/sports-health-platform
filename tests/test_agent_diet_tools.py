"""营养师饮食只读工具：只查当前用户、按范围汇总，且不开放写入。"""
import asyncio
from datetime import date, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.core.exceptions import AppError
from app.modules.agent.tools import catalog, definitions
from app.modules.agent.tools import diet as diet_tools
from app.modules.auth.models import User
from app.modules.diet.models import DietGoal, DietRecord


class _SessionCtx:
    def __init__(self, session):
        self.session = session

    def __enter__(self):
        return self.session

    def __exit__(self, exc_type, exc, tb):
        return False


def _ctx(db, monkeypatch):
    monkeypatch.setattr(diet_tools, "SessionLocal", lambda: _SessionCtx(db))


def _run(tool, payload=None, user_id=1):
    return asyncio.run(tool.ainvoke(payload or {}, config={"configurable": {"user_id": user_id}}))


def _user(db, username: str) -> User:
    row = User(username=username, password_hash="x", display_name=username, role="普通用户")
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _record(db, user_id: int, day: date, meal: str, name: str, kcal: float, protein: float = 0,
            fat: float = 0, carb: float = 0) -> DietRecord:
    row = DietRecord(
        user_id=user_id,
        record_date=day,
        meal_type=meal,
        food_name=name,
        amount_g=Decimal("100"),
        unit_name="克",
        unit_count=Decimal("1"),
        energy_kcal=Decimal(str(kcal)),
        protein_g=Decimal(str(protein)),
        fat_g=Decimal(str(fat)),
        carb_g=Decimal(str(carb)),
        fiber_g=None,
        sodium_mg=None,
        note="",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_diet_tools_registered_as_read_only():
    names = {tool.name for tool in definitions.ALL_TOOLS}
    assert {"get_diet_goal", "get_diet_records"} <= names

    options = {item["name"]: item for item in catalog.tool_options()}
    assert options["get_diet_goal"]["kind"] == "read"
    assert options["get_diet_records"]["kind"] == "read"
    assert options["get_diet_goal"]["label"] == "饮食目标设定"
    assert options["get_diet_records"]["label"] == "饮食记录"


def test_nutrition_prompt_guides_knowledge_trigger_and_precise_query():
    from app.ai.prompts.loader import load_system_prompt

    prompt = load_system_prompt("persona_nutrition.v1")
    assert len(prompt) <= 3000
    assert "先调用 search_knowledge 再组织回答" in prompt
    assert "个人记录加评价/建议类问题" in prompt
    assert "核心主题词 + 具体维度" in prompt
    assert "kb_key=\"nutrition_basics\"" in prompt
    assert "kb_key=\"sports_nutrition\"" in prompt
    assert "最多换一组更具体的词" in prompt
    assert "不要只回一句“知识库没找到”" in prompt


def test_get_diet_goal_returns_saved_and_effective_target(db, monkeypatch):
    user = _user(db, "diet_goal_user")
    _ctx(db, monkeypatch)

    data = _run(diet_tools.get_diet_goal, user_id=user.id)
    assert data["has_goal"] is False
    assert data["saved"] is None
    assert data["current_target"] is None
    assert data["is_split"] is False

    db.add(DietGoal(
        user_id=user.id,
        mode="manual",
        activity_level="light",
        goal_type="maintain",
        target_kcal=Decimal("1800"),
        protein_g=Decimal("110"),
        fat_g=Decimal("55"),
        carb_g=Decimal("210"),
        day_type="rest",
    ))
    db.commit()

    data = _run(
        diet_tools.get_diet_goal,
        {"target_date": date(2026, 12, 30)},
        user_id=user.id,
    )
    assert data["has_goal"] is True
    assert data["date"] == "2026-12-30"
    assert data["saved"]["mode"] == "manual"
    assert data["current_target"]["target_kcal"] == 1800.0
    assert data["current_target"]["protein_g"] == 110.0
    assert data["current_target"]["fat_g"] == 55.0
    assert data["current_target"]["carb_g"] == 210.0
    assert "尚未设置饮食目标" in data["note"]


def test_get_diet_records_filters_user_date_meal_and_aggregates(db, monkeypatch):
    owner = _user(db, "diet_owner")
    other = _user(db, "diet_other")
    _ctx(db, monkeypatch)
    today = date.today()
    yesterday = today - timedelta(days=1)
    old_day = today - timedelta(days=5)

    _record(db, owner.id, today, "breakfast", "鸡蛋", 300, 20, 10, 2)
    _record(db, owner.id, today, "lunch", "米饭", 400, 8, 1, 88)
    _record(db, owner.id, yesterday, "snack", "酸奶", 150, 9, 4, 12)
    _record(db, owner.id, old_day, "dinner", "旧记录", 600, 30, 20, 50)
    _record(db, other.id, today, "breakfast", "别人的早餐", 999, 99, 99, 99)

    data = _run(diet_tools.get_diet_records, {"days_back": 2}, user_id=owner.id)
    assert data["total"] == 3
    assert data["count"] == 3
    assert [day["date"] for day in data["days"]] == [today.isoformat(), yesterday.isoformat()]
    today_sum = data["days"][0]
    assert today_sum["record_count"] == 2
    assert today_sum["intake"]["energy_kcal"] == 700.0
    assert today_sum["intake"]["protein_g"] == 28.0
    assert today_sum["intake"]["fat_g"] == 11.0
    assert today_sum["intake"]["carb_g"] == 90.0
    assert today_sum["intake"]["fiber_g"] == 0.0
    assert today_sum["meals"]["breakfast"]["record_count"] == 1
    assert today_sum["meals"]["breakfast"]["energy_kcal"] == 300.0
    assert today_sum["meals"]["lunch"]["energy_kcal"] == 400.0
    assert today_sum["meals"]["dinner"]["record_count"] == 0
    assert data["meal_labels"]["snack"] == "加餐"

    snacks = _run(
        diet_tools.get_diet_records, {"days_back": 2, "meal_type": "snack"}, user_id=owner.id,
    )
    assert snacks["total"] == 1
    assert snacks["records"][0]["food_name"] == "酸奶"

    limited = _run(
        diet_tools.get_diet_records,
        {"start_date": today, "end_date": today, "limit": 1},
        user_id=owner.id,
    )
    assert limited["total"] == 2
    assert limited["count"] == 1
    assert limited["records"][0]["food_name"] == "米饭"
    assert limited["days"][0]["intake"]["energy_kcal"] == 400.0


def test_get_diet_records_rejects_invalid_args_and_missing_user(db, monkeypatch):
    _ctx(db, monkeypatch)
    for params in (
        {"start_date": date.today()},
        {"days_back": 0},
        {"limit": 0},
    ):
        with pytest.raises(AppError):
            _run(diet_tools.get_diet_records, params)
    with pytest.raises(ValidationError):
        _run(diet_tools.get_diet_records, {"meal_type": "brunch"})

    with pytest.raises(AppError):
        _run(diet_tools.get_diet_goal, user_id=None)
    with pytest.raises(AppError):
        _run(diet_tools.get_diet_goal, user_id=9999)