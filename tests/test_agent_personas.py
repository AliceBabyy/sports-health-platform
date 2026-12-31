"""多角色（Persona）数据层、管理、会话绑定与预留接缝测试。"""
import asyncio
import uuid
from datetime import datetime, timedelta

import pytest

from app.core.exceptions import AppError
from app.modules.agent import service
from app.modules.agent.models import (
    AgentConversation,
    AgentPersona,
    AgentPersonaVersion,
)
from app.modules.agent.personas.definition import (
    PersonaInvalid,
    parse_persona_definition,
    validate_definition,
)
from app.modules.agent.personas.management import (
    PersonaValidationError,
    bindable_persona,
    create_persona,
    delete_persona,
    get_persona,
    save_persona,
    set_status,
)
from app.modules.agent.personas.runtime import (
    DEFAULT_PERSONA_BLOCK,
    render_persona_block,
    resolve_for_conversation,
)
from app.modules.agent.tools import policy
from app.ai.prompts.loader import PROMPTS, load_system_prompt
from app.modules.auth.models import User
from config import settings


def _user(db, username="persona_u1"):
    user = User(username=username, password_hash="x", display_name=username)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _payload(name="我的教练", key="my_coach", prompt="你是用户的训练搭档，关注动作质量。"):
    return {
        "name": name, "key": key, "description": "训练搭档",
        "definition": {"schema_version": 1, "prompt": prompt},
    }


def _create_platform(db, key="nutrition", name="营养师", prompt="你是营养师。"):
    persona = AgentPersona(
        scope="system", owner_user_id=None, persona_key=key, name=name,
        description="平台角色", status="active", current_version_no=1,
    )
    db.add(persona)
    db.flush()
    db.add(AgentPersonaVersion(
        persona_id=persona.id, version_no=1, definition={"schema_version": 1, "prompt": prompt},
        definition_hash="h", published_at=None,
    ))
    db.commit()
    db.refresh(persona)
    return persona


def _bind_conversation(db, user, persona):
    version = db.query(AgentPersonaVersion).filter(
        AgentPersonaVersion.persona_id == persona.id,
        AgentPersonaVersion.version_no == persona.current_version_no,
    ).first()
    row = AgentConversation(
        user_id=user.id, thread_id=uuid.uuid4(), persona_id=persona.id,
        persona_version_no=version.version_no,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_parse_persona_definition_rules(monkeypatch):
    with pytest.raises(PersonaInvalid) as err:
        parse_persona_definition({"schema_version": 1, "prompt": "   "})
    assert err.value.errors[0]["field"] == "prompt"

    with pytest.raises(PersonaInvalid):
        parse_persona_definition({"schema_version": 2, "prompt": "ok"})
    with pytest.raises(PersonaInvalid) as extra:
        parse_persona_definition({"schema_version": 1, "prompt": "ok", "tools": ["x"]})
    assert "tools" in extra.value.errors[0]["reason"]

    monkeypatch.setattr(settings, "agent_persona_max_chars", 5)
    with pytest.raises(PersonaInvalid):
        parse_persona_definition({"schema_version": 1, "prompt": "123456"})

    parsed = parse_persona_definition({"schema_version": 1, "prompt": "  你好  "})
    assert parsed.prompt == "你好"


def test_create_persona_versions_and_quota(db, monkeypatch):
    u1 = _user(db)
    persona = create_persona(db, u1.id, _payload())
    assert persona.scope == "user" and persona.status == "active"
    assert persona.current_version_no == 1

    version = db.query(AgentPersonaVersion).filter_by(persona_id=persona.id, version_no=1).first()
    assert version.published_at is not None

    save_persona(db, u1.id, persona.id, _payload())
    assert persona.current_version_no == 1

    save_persona(db, u1.id, persona.id, _payload(prompt="你是用户的营养搭档。"))
    assert persona.current_version_no == 2
    assert db.query(AgentPersonaVersion).filter_by(persona_id=persona.id).count() == 2

    monkeypatch.setattr(settings, "agent_persona_max_per_user", 1)
    with pytest.raises(PersonaValidationError) as err:
        create_persona(db, u1.id, _payload(name="第二个", key="second"))
    assert any("最多创建" in e["reason"] for e in err.value.errors)


def test_persona_permissions_platform_readonly_and_shadow(db):
    u1 = _user(db, "persona_perm_u1")
    u2 = _user(db, "persona_perm_u2")
    platform = _create_platform(db)

    with pytest.raises(AppError) as readonly:
        set_status(db, u1.id, platform.id, "disabled")
    assert readonly.value.status == 403

    with pytest.raises(AppError) as forbidden:
        get_persona(db, u2.id, create_persona(db, u1.id, _payload()).id)
    assert forbidden.value.status == 403

    with pytest.raises(PersonaValidationError) as shadow:
        create_persona(db, u2.id, _payload(name="营养师", key="nutrition"))
    fields = {e["field"] for e in shadow.value.errors}
    assert {"key", "name"} <= fields


def test_delete_persona_blocks_when_conversation_uses_it(db):
    u1 = _user(db, "persona_del_u1")
    persona = create_persona(db, u1.id, _payload())
    _bind_conversation(db, u1, persona)

    with pytest.raises(AppError) as used:
        delete_persona(db, u1.id, persona.id)
    assert used.value.status == 409

    db.query(AgentConversation).filter(AgentConversation.persona_id == persona.id).delete()
    db.commit()
    delete_persona(db, u1.id, persona.id)
    assert db.get(AgentPersona, persona.id) is None


def test_delete_persona_cascade_removes_conversations_and_threads(db):
    u1 = _user(db, "persona_cascade_u1")
    persona = create_persona(db, u1.id, _payload())
    conv1 = _bind_conversation(db, u1, persona)
    conv2 = _bind_conversation(db, u1, persona)
    thread_ids = {str(conv1.thread_id), str(conv2.thread_id)}

    class Saver:
        def __init__(self):
            self.deleted = []

        async def adelete_thread(self, thread_id):
            self.deleted.append(thread_id)

    saver = Saver()
    with pytest.raises(AppError) as blocked:
        asyncio.run(service.delete_persona_and_conversations(
            db, u1.id, persona.id, {"saver": saver}, delete_conversations=False
        ))
    assert blocked.value.status == 409
    assert db.get(AgentPersona, persona.id) is not None

    deleted = asyncio.run(service.delete_persona_and_conversations(
        db, u1.id, persona.id, {"saver": saver}, delete_conversations=True
    ))
    assert deleted == 2
    assert set(saver.deleted) == thread_ids
    assert db.get(AgentPersona, persona.id) is None
    assert db.query(AgentConversation).filter(
        AgentConversation.persona_id == persona.id
    ).count() == 0


def test_conversation_binding_snapshot_and_status(db):
    u1 = _user(db, "persona_conv_u1")
    u2 = _user(db, "persona_conv_u2")
    persona = create_persona(db, u1.id, _payload(prompt="版本一人设"))
    conv = _bind_conversation(db, u1, persona)

    resolved = resolve_for_conversation(db, conv, u1.id)
    assert resolved is not None and resolved.version_no == 1
    assert resolved.prompt == "版本一人设"

    save_persona(db, u1.id, persona.id, _payload(prompt="版本二人设"))
    assert persona.current_version_no == 2
    # 老会话固定创建时的版本，不随角色改版漂移
    assert resolve_for_conversation(db, conv, u1.id).prompt == "版本一人设"

    set_status(db, u1.id, persona.id, "disabled")
    with pytest.raises(AppError) as disabled:
        bindable_persona(db, u1.id, persona.id)
    assert disabled.value.status == 400
    # 已绑定会话按快照继续可用
    assert resolve_for_conversation(db, conv, u1.id) is not None

    with pytest.raises(AppError) as foreign:
        bindable_persona(db, u2.id, persona.id)
    assert foreign.value.status == 403


def test_service_create_conversation_carries_persona(db):
    u1 = _user(db, "persona_svc_u1")
    persona = create_persona(db, u1.id, _payload())
    conv = service.create_conversation(db, u1.id, None, persona.id)
    assert conv["kind"] == "persona"
    assert conv["persona_id"] == persona.id
    assert conv["persona_name"] == "我的教练"
    assert conv["persona_version_no"] == 1

    normal = service.create_conversation(db, u1.id, None)
    assert normal["kind"] == "default" and normal["persona_id"] is None


def test_create_conversation_reuses_untouched_empty_conversation(db, monkeypatch):
    """同类会话最多只留一个空会话：重复新建复用同一条，产生过消息的会话不再被复用。"""
    monkeypatch.setattr(service, "_validate_model", lambda model_name: None)
    u1 = _user(db, "empty_conv_u1")
    first = service.create_conversation(db, u1.id, "qwen3.8-flash")
    again = service.create_conversation(db, u1.id, None)
    assert again["id"] == first["id"]
    assert again["thread_id"] == first["thread_id"]
    assert again["model_name"] == "qwen3.8-flash"

    row = db.get(AgentConversation, first["id"])
    row.last_message_at = datetime.now()
    db.commit()
    fresh = service.create_conversation(db, u1.id, None)
    assert fresh["id"] != first["id"]

    persona = create_persona(db, u1.id, _payload())
    persona_conv = service.create_conversation(db, u1.id, None, persona.id)
    assert persona_conv["persona_id"] == persona.id
    assert persona_conv["id"] != fresh["id"]
    assert service.create_conversation(db, u1.id, None, persona.id)["id"] == persona_conv["id"]


def test_conversation_pin_sorts_first_and_is_user_scoped(db):
    """置顶会话排在未置顶之前；取消置顶后回到最近消息排序；越权操作按 404 拦截。"""
    u1 = _user(db, "pin_conv_u1")
    u2 = _user(db, "pin_conv_u2")
    now = datetime.now()
    made = []
    for offset in (3, 1, 2):
        conv = service.create_conversation(db, u1.id, None)
        row = db.get(AgentConversation, conv["id"])
        row.last_message_at = now - timedelta(minutes=offset)
        db.commit()
        made.append(conv["id"])

    assert [c["id"] for c in service.list_conversations(db, u1.id)] == [made[1], made[2], made[0]]

    pinned = service.set_conversation_pinned(db, u1.id, made[2], True)
    assert pinned["pinned"] is True
    assert [c["id"] for c in service.list_conversations(db, u1.id)][0] == made[2]

    service.set_conversation_pinned(db, u1.id, made[2], False)
    assert [c["id"] for c in service.list_conversations(db, u1.id)] == [made[1], made[2], made[0]]
    assert service.list_conversations(db, u2.id) == []

    with pytest.raises(AppError) as foreign:
        service.set_conversation_pinned(db, u2.id, made[0], True)
    assert foreign.value.status == 404


def test_render_persona_block(db):
    assert render_persona_block(None) == DEFAULT_PERSONA_BLOCK

    u1 = _user(db, "persona_block_u1")
    persona = create_persona(db, u1.id, _payload(prompt="训练建议优先看恢复。"))
    resolved = resolve_for_conversation(db, _bind_conversation(db, u1, persona), u1.id)
    block = render_persona_block(resolved)
    assert "我的教练" in block and "v1" in block
    assert "训练建议优先看恢复。" in block


class _FakeTool:
    def __init__(self, name):
        self.name = name


def test_tool_policy_defaults_all_and_explicit_grants_filter(monkeypatch):
    tools = [_FakeTool("general"), _FakeTool("diet_only")]
    assert policy.tools_for_persona(tools, "nutrition") == tools
    assert policy.tools_for_persona(tools, None) == tools
    assert policy.persona_graph_fingerprint(None) == ""

    # 旧的角色范围映射已清空；即使被外部临时塞回，也不再影响默认可见性。
    monkeypatch.setattr(policy, "TOOL_PERSONA_SCOPES", {"diet_only": frozenset({"nutrition"})})
    assert [t.name for t in policy.tools_for_persona(tools, "nutrition")] == ["general", "diet_only"]
    assert [t.name for t in policy.tools_for_persona(tools, "e_trainer")] == ["general", "diet_only"]
    assert [t.name for t in policy.tools_for_persona(tools, None)] == ["general", "diet_only"]
    assert policy.persona_graph_fingerprint(type("P", (), {"key": "nutrition"})) == ""

    explicit = type("P", (), {
        "key": "nutrition",
        "tool_grants": frozenset({"general"}),
        "skill_grants": None,
    })
    assert [t.name for t in policy.tools_for_persona(tools, explicit)] == ["general"]
    assert policy.persona_graph_fingerprint(explicit).startswith("nutrition:g")


def test_custom_fitness_plan_is_visible_to_all_roles():
    tool_name = "skill_custom_fitness_plan"
    assert policy.tool_visible(tool_name, "training_coach") is True
    assert policy.tool_visible(tool_name, "e_trainer") is True
    assert policy.tool_visible(tool_name, None) is True


def test_platform_persona_prompts_fit_definition_limit():
    """内置角色必须通过与用户角色相同的定义校验，避免种子写入无法被运行时解析的版本。"""
    for prompt_id in (
        "persona_nutrition.v1",
        "persona_e_trainer.v3",
        "persona_training_coach.v8",
        "persona_training_coach_action.v3",
        "persona_training_coach_qa.v1",
        "persona_health_profile_test.v3",
    ):
        errors, _ = validate_definition(
            {"schema_version": 1, "prompt": load_system_prompt(prompt_id)}
        )
        assert not errors, f"{prompt_id}: {errors}"


def test_training_coach_prompt_uses_record_based_window():
    """整体分析按最早记录到今天的真实跨度，不能出现固定周数窗口的措辞。"""
    prompt = load_system_prompt("persona_training_coach.v8")
    assert "最早一条健身记录" in prompt
    assert "8周" not in prompt and "8 周" not in prompt
    assert "skill_tanchengyi_fitness" in prompt
    assert "search_knowledge" in prompt
    assert "get_knowledge_chunks" in prompt


def test_training_coach_prompt_routes_plan_writes_to_skill():
    """写计划只做路由，细节留给技能正文，避免两份提示词漂移。"""
    prompt = load_system_prompt("persona_training_coach.v8")
    assert "skill_custom_fitness_plan" in prompt
    assert "角色层不自己排版计划" in prompt
    assert "最近 2–4 周" in prompt
    assert "最临近的 2 次同部位" in prompt
    assert "相邻 2–3 次同部位" in prompt
    # 动作固定来自用户动作库，由计划技能查询；角色层同时把通用知识路由到内置知识库
    assert "计划的动作来源固定为当前用户已启用的健身动作库" in prompt
    assert "search_knowledge" in prompt
    assert "只问个人训练记录" in prompt
    for leaked in ("exercise_name", "warm_up"):
        assert leaked not in prompt


def test_training_coach_action_prompt_and_grants():
    """健身_行动：聊天 + 行动定位，全部工具/技能都是可用能力，不再限定为只做计划。"""
    from scripts.seed_agent_personas import (
        COACH_ACTION_SKILLS, COACH_ACTION_TOOLS, PLATFORM_PERSONAS,
    )

    prompt = load_system_prompt("persona_training_coach_action.v3")
    assert "健身_行动" in prompt
    assert "聊天" in prompt and "答疑" in prompt
    assert "skill_custom_fitness_plan" in prompt
    assert "skill_tanchengyi_fitness" in prompt
    assert "search_skill_knowledge" in prompt
    assert "最近2个月" in prompt
    # 全部授权工具都属于角色能力，按需使用，不写死“只能做计划”
    for tool_name in COACH_ACTION_TOOLS:
        assert tool_name in prompt, f"提示词未覆盖工具 {tool_name}"
    assert "不是只能用来做计划" in prompt
    for rigid in ("一律走", "角色层不自己排版计划", "也不直接调用"):
        assert rigid not in prompt
    # 计划连续性等细则仍归计划技能，角色提示词不重复承载
    for detail in ("最近 2–4 周", "最临近的 2 次同部位", "相邻 2–3 次同部位", "计划连续性"):
        assert detail not in prompt
    for leaked in ("exercise_name", "warm_up"):
        assert leaked not in prompt

    by_key = {item["key"]: item for item in PLATFORM_PERSONAS}
    action, qa = by_key["training_coach_action"], by_key["training_coach_qa"]
    assert action["name"] == "健身_行动"
    assert action["prompt_id"] == "persona_training_coach_action.v3"
    assert action["tool_grants"] == COACH_ACTION_TOOLS
    assert action["skill_grants"] == COACH_ACTION_SKILLS
    assert action["knowledge_grants"] == []
    assert "search_skill_knowledge" in action["tool_grants"]

    assert qa["prompt_id"] == "persona_training_coach_qa.v1"
    assert qa["skill_grants"] == ["tanchengyi_fitness"]


def test_training_coach_qa_prompt_and_grants():
    """问答版：只读/交互工具 + 知识库，不含任何写入工具。"""
    from app.modules.agent.tools.catalog import tool_options
    from scripts.seed_agent_personas import COACH_QA_KNOWLEDGE, COACH_QA_SKILLS, COACH_QA_TOOLS, PLATFORM_PERSONAS

    prompt = load_system_prompt("persona_training_coach_qa.v1")
    assert "只负责答疑" in prompt
    assert "search_knowledge" in prompt
    assert "get_knowledge_chunks" in prompt
    assert "search_skill_knowledge" in prompt
    assert "tanchengyi_fitness" in prompt
    assert "get_training_library" in prompt
    assert "最近2个月" in prompt
    assert "知识库是参考之一" in prompt and "不是每条回答都必须依赖" in prompt
    assert "用你自身已有的通用知识补充完整" in prompt
    assert "不要只回一句“知识库没找到”就结束" in prompt
    assert "skill_custom_fitness_plan" not in prompt
    assert "create_training_plans" not in prompt

    kinds = {item["name"]: item["kind"] for item in tool_options()}
    qa = next(item for item in PLATFORM_PERSONAS if item["key"] == "training_coach_qa")
    write_tools = {name for name, kind in kinds.items() if kind == "write"}
    assert set(qa["tool_grants"]) == set(COACH_QA_TOOLS)
    assert set(qa["tool_grants"]) == {
        "ask_user", "get_body_measurements", "get_cycle_records", "get_fitness_records",
        "get_knowledge_chunks", "get_note_chunks", "get_notes", "get_profile_info",
        "get_skill_chunks", "get_state_records", "get_training_library",
        "get_workout_summary", "search_knowledge", "search_skill_knowledge",
    }
    assert not (set(qa["tool_grants"]) & write_tools)
    assert qa["skill_grants"] == COACH_QA_SKILLS
    assert qa["knowledge_grants"] == sorted(COACH_QA_KNOWLEDGE)
    assert set(qa["knowledge_grants"]) == {
        "fitness_principles", "nutrition_basics", "sex_differences", "sports_nutrition",
    }


def test_nutrition_prompt_and_diet_tool_grants():
    """营养师：显式只读工具 + 饮食目标/记录，不开放写入；提示词允许知识库不足时自行补充。"""
    from app.modules.agent.tools.catalog import tool_options
    from scripts.seed_agent_personas import (
        NUTRITION_KNOWLEDGE, NUTRITION_TOOLS, PLATFORM_PERSONAS,
    )

    prompt = load_system_prompt("persona_nutrition.v1")
    assert "你是用户的营养师" in prompt
    assert "get_diet_goal" in prompt and "get_diet_records" in prompt
    assert "search_knowledge" in prompt
    assert "知识库是参考依据之一" in prompt and "不是每条回答都必须依赖" in prompt
    assert "不要只回一句“知识库没找到”" in prompt
    assert "用户可能问任何问题" in prompt
    assert "不提供疾病诊断" in prompt

    kinds = {item["name"]: item["kind"] for item in tool_options()}
    write_tools = {name for name, kind in kinds.items() if kind == "write"}
    nutrition = next(item for item in PLATFORM_PERSONAS if item["key"] == "nutrition")
    assert nutrition["tool_grants"] == NUTRITION_TOOLS
    assert {"get_diet_goal", "get_diet_records", "get_workout_summary", "search_knowledge"} <= set(
        nutrition["tool_grants"]
    )
    assert not (set(nutrition["tool_grants"]) & write_tools)
    assert nutrition["skill_grants"] == []
    assert nutrition["knowledge_grants"] == NUTRITION_KNOWLEDGE
    assert set(nutrition["knowledge_grants"]) == {"nutrition_basics", "sports_nutrition"}


def test_seed_personas_only_initializes_missing(db):
    """数据库是唯一维护入口：种子对已存在的角色一律跳过，不覆盖页面改过的提示词/授权/状态。"""
    from datetime import datetime

    from app.modules.agent.models import AgentPersona, AgentPersonaVersion
    from scripts.seed_agent_personas import seed as seed_personas

    persona = AgentPersona(
        scope="system", owner_user_id=None, persona_key="nutrition",
        name="管理员改过的营养师", description="页面上的定位", status="disabled",
        sort_order=99, current_version_no=5, tool_grants=["ask_user"],
        skill_grants=[], knowledge_grants=[],
    )
    db.add(persona)
    db.flush()
    db.add(AgentPersonaVersion(
        persona_id=persona.id, version_no=5,
        definition={"schema_version": 1, "prompt": "管理员在页面改过的提示词"},
        definition_hash="custom-hash", created_by=None, published_at=datetime.now(),
    ))
    db.commit()

    seed_personas(db)
    db.expire_all()

    kept = db.query(AgentPersona).filter_by(scope="system", persona_key="nutrition").one()
    assert kept.name == "管理员改过的营养师"
    assert kept.description == "页面上的定位"
    assert kept.status == "disabled"
    assert kept.sort_order == 99
    assert kept.current_version_no == 5
    assert kept.tool_grants == ["ask_user"]
    assert db.query(AgentPersonaVersion).filter_by(persona_id=kept.id).count() == 1
    # 缺失的内置角色仍会按模板补建
    created = db.query(AgentPersona).filter_by(scope="system", persona_key="training_coach_action").one()
    assert created.current_version_no == 1


def test_prompt_v18_persona_block_and_older_removed():
    assert "agent_chat.v7" not in PROMPTS
    assert "agent_chat.v8" not in PROMPTS
    assert "agent_chat.v9" not in PROMPTS
    assert "agent_chat.v10" not in PROMPTS
    assert "agent_chat.v11" not in PROMPTS
    assert "agent_chat.v12" not in PROMPTS
    assert "agent_chat.v13" not in PROMPTS
    assert "agent_chat.v14" not in PROMPTS
    assert "agent_chat.v15" not in PROMPTS
    assert "agent_chat.v16" not in PROMPTS
    assert "agent_chat.v17" not in PROMPTS
    assert "agent_chat.v18" not in PROMPTS
    assert "agent_chat.v19" not in PROMPTS
    assert "agent_chat.v20" not in PROMPTS
    assert "agent_chat.v21" not in PROMPTS
    text = load_system_prompt(
        "agent_chat.v22", today="2026-11-18", weekday="周三", now_time="09:00",
        capabilities="只读工具", persona_block="当前角色：营养师（v1）。", run_mode="常规",
    )
    assert "图片消息：先看图，再回答" in text
    assert "看不到原图时按已有文字作答" in text
    assert "search_knowledge" in text and "get_knowledge_chunks" in text
    assert "内置知识库：先检索，再作答" in text
    assert "知识库是参考依据之一，不是每条回答必须依赖的唯一来源" in text
    assert "再用你自身已有的通用知识补充完整" in text
    assert "不要只回一句“知识库没找到”就结束" in text
    assert "角色设定" in text and "当前角色：营养师（v1）" in text
    assert text.index("规则优先级") > text.index("角色设定")
    assert "本轮模式：常规" in text
    assert "联网搜索" in text
    assert "create_note" in text
    assert "import_sport_records" in text
    assert "create_training_plans" in text
    assert "update_training_plans" in text
    assert "delete_training_plans" in text
    assert "update_training_records" in text
    assert "update_swim_plans" in text
    assert "save_workout_plan" not in text
    assert "get_notes" in text


def test_conversation_persona_pair_constraint(db):
    u1 = _user(db, "persona_ck_u1")
    persona = create_persona(db, u1.id, _payload())
    row = AgentConversation(user_id=u1.id, thread_id=uuid.uuid4(), persona_id=persona.id)
    db.add(row)
    with pytest.raises(Exception):
        db.commit()
    db.rollback()



