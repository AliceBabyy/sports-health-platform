"""内置知识库的角色授权（knowledge_grants）与 Agent 检索工具作用域测试。"""
import asyncio
import contextlib
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.exceptions import AppError
from app.modules.agent import service as agent_service
from app.modules.agent.chat_defaults import default_chat_dict, default_chat_scope, save_default_chat
from app.modules.agent.models import AgentConversation
from app.modules.agent.personas.management import PersonaValidationError
from app.modules.agent.personas.runtime import (
    ResolvedPersona,
    resolve_for_conversation,
)
from app.modules.agent.tools import catalog, definitions, knowledge as knowledge_tools
from app.modules.agent.tools.catalog import tool_options
from app.modules.agent.tools.policy import (
    persona_graph_fingerprint,
    tool_allowed_for_scope,
    tools_for_persona,
)
from app.modules.auth.models import User
from app.modules.knowledge import index, search, service as kb_service
from app.modules.system.personas import service as persona_service
from config import settings

A_MD = """# 训练原理

渐进超负荷是力量增长的核心原则，训练量要逐步增加。

## 卧推

卧推时肩胛后缩下沉，双脚踩实地面，杠铃落点在下胸。

### 常见错误

肘部过度外展会让肩关节压力增大。
"""

B_MD = """# 营养基础

每餐保证蛋白质摄入，训练后补充碳水和蛋白质。

## 蛋白质

力量训练人群每天每公斤体重 1.6~2.2 克蛋白质。
"""


@pytest.fixture(autouse=True)
def _no_background_embed(monkeypatch):
    search.clear_cache()
    monkeypatch.setattr(index, "schedule_embed_document", lambda document_id: None)
    yield
    search.clear_cache()


def _kb(db, key="fitness_principles", name="健身原理", **overrides):
    payload = {
        "kb_key": key,
        "name": name,
        "description": "训练原理与动作要点",
        "category": "fitness",
        "status": "active",
        "sort_order": 0,
    }
    payload.update(overrides)
    created = kb_service.create_kb(db, payload)
    return created


def _doc(db, kb_id, title="训练原理总览", content=A_MD, source="training.md"):
    return kb_service.create_document(
        db, kb_id, title=title, source=source, content=content,
    )


def _persona_payload(**overrides):
    data = {
        "key": "coach_knowledge",
        "name": "知识库测试角色",
        "description": "测试知识库授权",
        "definition": {"schema_version": 1, "prompt": "你是测试角色。"},
        "status": "active",
        "sort_order": 10,
        "tool_grants": ["search_knowledge", "get_knowledge_chunks"],
        "skill_grants": [],
    }
    data.update(overrides)
    return data


def _user(db, username="kb_user"):
    row = User(username=username, password_hash="x", display_name=username)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _call_search(args, kb_keys):
    return asyncio.run(knowledge_tools.search_knowledge.ainvoke(
        args, config={"configurable": {"knowledge_kb_keys": kb_keys}},
    ))


def _call_chunks(args, kb_keys):
    return asyncio.run(knowledge_tools.get_knowledge_chunks.ainvoke(
        args, config={"configurable": {"knowledge_kb_keys": kb_keys}},
    ))


def _search_with_stream(args, kb_keys):
    """在最小 LangGraph 图内执行检索工具，收集 custom 流与工具结果。"""
    from langchain_core.messages import AIMessage
    from langgraph.graph import END, START, StateGraph
    from langgraph.graph.message import MessagesState

    async def run():
        results = []

        async def search_node(state, config):
            tool_config = {"configurable": {
                **(config.get("configurable") or {}),
                "knowledge_kb_keys": kb_keys,
            }}
            result = await knowledge_tools.search_knowledge.ainvoke(args, config=tool_config)
            results.append(result)
            return {"messages": [AIMessage(content="ok")]}

        graph = StateGraph(MessagesState)
        graph.add_node("search", search_node)
        graph.add_edge(START, "search")
        graph.add_edge("search", END)
        app = graph.compile()
        custom = []
        async for mode, data in app.astream({"messages": []}, stream_mode=["custom"]):
            if mode == "custom":
                custom.append(data)
        return custom, results[0]

    return asyncio.run(run())


def test_system_persona_knowledge_grants_roundtrip_validation_and_runtime(db):
    _kb(db)
    _kb(db, key="nutrition_basics", name="营养基础", category="nutrition", sort_order=1)

    created = persona_service.create_system_persona(db, _persona_payload(
        knowledge_grants=["fitness_principles"],
    ), None)
    assert created["knowledge_grants"] == ["fitness_principles"]
    assert created["default_knowledge"] == ["fitness_principles", "nutrition_basics"]
    assert created["effective_knowledge"] == ["fitness_principles"]
    assert created["knowledge_count"] == 1

    # 版本提示词与范围快照：角色会话解析出 knowledge_grants
    user = _user(db)
    conversation = AgentConversation(
        user_id=user.id, thread_id=uuid4(), persona_id=created["id"],
        persona_version_no=1,
    )
    resolved = resolve_for_conversation(db, conversation, user.id)
    assert resolved is not None
    assert resolved.knowledge_grants == frozenset({"fitness_principles"})
    assert agent_service.knowledge_service.kb_keys_for_scope(resolved) == ["fitness_principles"]

    # 空数组 = 不使用知识库；NULL = 全部启用知识库
    empty = persona_service.save_system_persona(
        db, created["id"], _persona_payload(knowledge_grants=[]), None,
    )
    assert empty["knowledge_grants"] == []
    assert empty["effective_knowledge"] == []
    assert empty["knowledge_count"] == 0
    default = persona_service.save_system_persona(
        db, created["id"], _persona_payload(knowledge_grants=None), None,
    )
    assert default["knowledge_grants"] is None
    assert default["effective_knowledge"] == ["fitness_principles", "nutrition_basics"]
    assert default["knowledge_count"] == 2

    with pytest.raises(PersonaValidationError) as exc:
        persona_service.save_system_persona(
            db, created["id"], _persona_payload(knowledge_grants=["not_exists"]), None,
        )
    assert any(item["field"] == "knowledge_grants" for item in exc.value.errors)

    # 角色保存不改动工具白名单指纹（knowledge_grants 走每轮 configurable，不触发重建）
    assert persona_graph_fingerprint(SimpleNamespace(
        key="coach_knowledge",
        tool_grants=["search_knowledge", "get_knowledge_chunks"],
        skill_grants=[],
    )) == persona_graph_fingerprint(SimpleNamespace(
        key="coach_knowledge",
        tool_grants=["search_knowledge", "get_knowledge_chunks"],
        skill_grants=[],
        knowledge_grants=["fitness_principles"],
    ))

    options = persona_service.knowledge_options(db)
    assert [item["key"] for item in options] == ["fitness_principles", "nutrition_basics"]
    assert options[0]["doc_count"] == 0 and options[0]["category_label"] == "健身原理"
    ctx = persona_service.page_context(db)
    assert [item["key"] for item in ctx["knowledge_options"]] == [
        "fitness_principles", "nutrition_basics",
    ]


def test_default_chat_knowledge_grants_and_scope(db):
    _kb(db)
    _kb(db, key="nutrition_basics", name="营养基础", category="nutrition", sort_order=1)

    fresh = default_chat_dict(db)
    assert fresh["knowledge_grants"] is None
    assert fresh["knowledge_count"] == 2
    assert fresh["default_knowledge"] == ["fitness_principles", "nutrition_basics"]
    assert default_chat_scope(db).knowledge_grants is None

    saved = persona_service.save_default_chat_config(db, {
        "tool_grants": ["search_knowledge", "get_knowledge_chunks"],
        "skill_grants": [],
        "knowledge_grants": ["nutrition_basics"],
    }, actor_id=None)
    assert saved["knowledge_grants"] == ["nutrition_basics"]
    assert saved["effective_knowledge"] == ["nutrition_basics"]
    assert saved["knowledge_count"] == 1
    scope = default_chat_scope(db)
    assert scope.knowledge_grants == frozenset({"nutrition_basics"})
    assert agent_service.knowledge_service.kb_keys_for_scope(scope) == ["nutrition_basics"]

    user = _user(db, "default_kb_user")
    conversation = AgentConversation(user_id=user.id, thread_id=uuid4(), title="普通会话")
    persona, resolved_scope = agent_service._resolve_chat_scopes(db, conversation, user.id)
    assert persona is None
    assert resolved_scope.knowledge_grants == frozenset({"nutrition_basics"})

    with pytest.raises(PersonaValidationError) as exc:
        persona_service.save_default_chat_config(db, {
            "tool_grants": None, "skill_grants": None,
            "knowledge_grants": ["not_exists"],
        }, actor_id=None)
    assert any(item["field"] == "knowledge_grants" for item in exc.value.errors)

    # 显式空数组：普通会话不使用任何知识库
    save_default_chat(
        db, tool_grants=None, skill_grants=None, knowledge_grants=[], actor_id=None,
    )
    assert default_chat_scope(db).knowledge_grants == frozenset()


def test_delete_kb_blocked_when_explicitly_granted(db):
    fitness = _kb(db)
    nutrition = _kb(db, key="nutrition_basics", name="营养基础", category="nutrition")
    persona = persona_service.create_system_persona(db, _persona_payload(
        knowledge_grants=["fitness_principles"],
    ), None)

    with pytest.raises(AppError) as exc:
        kb_service.delete_kb(db, fitness["id"])
    assert exc.value.status == 409
    assert "1 个角色" in exc.value.message

    # 未显式引用的知识库可正常删除
    kb_service.delete_kb(db, nutrition["id"])

    persona_service.save_default_chat_config(db, {
        "tool_grants": None, "skill_grants": None,
        "knowledge_grants": ["fitness_principles"],
    }, actor_id=None)
    with pytest.raises(AppError) as exc:
        kb_service.delete_kb(db, fitness["id"])
    assert exc.value.status == 409
    assert "1 个角色" in exc.value.message and "通用对话配置" in exc.value.message

    # 取消勾选（置 NULL 表示全部启用，不再算显式引用）后可删除
    persona_service.save_system_persona(
        db, persona["id"], _persona_payload(knowledge_grants=None), None,
    )
    persona_service.save_default_chat_config(db, {
        "tool_grants": None, "skill_grants": None, "knowledge_grants": None,
    }, actor_id=None)
    kb_service.delete_kb(db, fitness["id"])


def test_knowledge_tools_scope_search_and_reads(db, monkeypatch):
    monkeypatch.setattr(knowledge_tools, "SessionLocal", lambda: contextlib.nullcontext(db))
    fitness = _kb(db)
    nutrition = _kb(db, key="nutrition_basics", name="营养基础", category="nutrition", sort_order=1)
    _doc(db, fitness["id"], title="训练原理总览", content=A_MD)
    _doc(db, nutrition["id"], title="营养基础", content=B_MD, source="nutrition.md")

    # 不限制：两个库都能搜到
    all_hits = _call_search({"query": "卧推 肩胛"}, None)
    assert all_hits["ok"] is True and all_hits["count"] >= 1
    assert all_hits["chunks"][0]["kb_key"] == "fitness_principles"
    assert all_hits["chunks"][0]["kb_name"] == "健身原理"
    assert all_hits["chunks"][0]["document_title"] == "训练原理总览"
    assert "kb_keys" in all_hits and all_hits["trace"]

    # 白名单只要营养库：卧推搜不到，蛋白质能搜到
    filtered = _call_search({"query": "蛋白质"}, ["nutrition_basics"])
    assert filtered["count"] >= 1
    assert {item["kb_key"] for item in filtered["chunks"]} == {"nutrition_basics"}
    denied = _call_search({"query": "卧推 肩胛"}, ["nutrition_basics"])
    assert denied["count"] == 0 and denied["chunks"] == []

    # 指定未授权 kb_key → forbidden；指定已授权 → 正常
    forbidden = _call_search(
        {"query": "蛋白质", "kb_key": "nutrition_basics"}, ["fitness_principles"],
    )
    assert forbidden["ok"] is False and forbidden["status"] == "forbidden"
    scoped = _call_search({"query": "蛋白质", "kb_key": "nutrition_basics"}, None)
    assert scoped["ok"] is True and scoped["count"] >= 1

    # 空授权与缺少 configurable（失败关闭）都不返回内容
    empty_scope = _call_search({"query": "卧推"}, [])
    assert empty_scope["count"] == 0 and empty_scope["chunks"] == []
    missing = asyncio.run(knowledge_tools.search_knowledge.ainvoke({"query": "卧推"}))
    assert missing["count"] == 0 and missing["chunks"] == []

    # 精确读块：允许范围可读，未授权范围返回 not_found
    chunk = filtered["chunks"][0]
    detail = _call_chunks({"chunk_ids": [chunk["chunk_id"]]}, ["nutrition_basics"])
    assert detail["chunks"][0]["chunk_id"] == chunk["chunk_id"]
    assert detail["chunks"][0]["text"]
    blocked = _call_chunks({"chunk_ids": [chunk["chunk_id"]]}, ["fitness_principles"])
    assert blocked["ok"] is False and blocked["status"] == "not_found"

    # 同文档相邻块与按标题取整节
    neighbors = _call_chunks(
        {"document_id": chunk["document_id"], "ordinal": 1}, ["nutrition_basics"],
    )
    assert neighbors["mode"] in ("neighbors", "chunk") and neighbors["count"] >= 1
    heading = _call_chunks(
        {"document_id": chunk["document_id"], "heading": "蛋白质"}, ["nutrition_basics"],
    )
    assert heading["count"] >= 1
    assert all("蛋白质" in (item["heading_path"] or "") for item in heading["chunks"])

    # 参数校验与总开关
    assert _call_search({"query": "   "}, None)["status"] == "invalid"
    assert _call_search({"query": "x" * 301}, None)["status"] == "invalid"
    assert _call_chunks({"ordinal": 1}, None)["status"] == "invalid"
    assert _call_chunks({"heading": "蛋白质"}, None)["status"] == "invalid"
    assert _call_chunks({"chunk_ids": list(range(1, 12))}, None)["status"] == "invalid"
    monkeypatch.setattr(settings, "knowledge_rag_enabled", False)
    assert _call_search({"query": "卧推"}, None)["status"] == "disabled"
    assert _call_chunks({"chunk_ids": [chunk["chunk_id"]]}, None)["status"] == "disabled"


def test_search_knowledge_thinking_reports_kb_names(db, monkeypatch):
    monkeypatch.setattr(knowledge_tools, "SessionLocal", lambda: contextlib.nullcontext(db))
    fitness = _kb(db)
    nutrition = _kb(db, key="nutrition_basics", name="营养基础", category="nutrition", sort_order=1)
    _doc(db, fitness["id"], title="训练原理总览", content=A_MD)
    _doc(db, nutrition["id"], title="营养基础", content=B_MD, source="nutrition.md")

    # 未指定 kb_key：先报全部授权库名，再按命中 chunk 的 kb_name 汇总
    custom, result = _search_with_stream({"query": "卧推 肩胛"}, None)
    thinking = [item["content"] for item in custom if item.get("type") == "thinking"]
    assert thinking[0] == "正在检索知识库：健身原理、营养基础（共 2 个）"
    assert result["ok"] is True and result["count"] >= 1
    assert "已检索知识库：健身原理" in thinking[1]
    assert "正在整理结论" in thinking[1]

    # 指定 kb_key：只报这一个库
    custom, result = _search_with_stream(
        {"query": "蛋白质", "kb_key": "nutrition_basics"}, None,
    )
    thinking = [item["content"] for item in custom if item.get("type") == "thinking"]
    assert thinking[0] == "正在检索知识库：营养基础"
    assert result["count"] >= 1
    assert "已检索知识库：营养基础" in thinking[1]
    assert "健身原理" not in thinking[1]

    # 授权白名单收窄：只报白名单内的库
    custom, _result = _search_with_stream({"query": "蛋白质"}, ["nutrition_basics"])
    thinking = [item["content"] for item in custom if item.get("type") == "thinking"]
    assert thinking[0] == "正在检索知识库：营养基础"

    # 空结果：报已检索的库名并说明未命中
    custom, result = _search_with_stream({"query": "不存在的词汇xyz"}, None)
    thinking = [item["content"] for item in custom if item.get("type") == "thinking"]
    assert result["count"] == 0
    assert "未命中内容" in thinking[1]

    # 未授权 kb_key：不发检索阶段，直接说明未执行原因
    custom, result = _search_with_stream(
        {"query": "蛋白质", "kb_key": "nutrition_basics"}, ["fitness_principles"],
    )
    thinking = [item["content"] for item in custom if item.get("type") == "thinking"]
    assert result["ok"] is False and result["status"] == "forbidden"
    assert thinking and "未授权该知识库" in thinking[0]


def test_agent_node_keeps_knowledge_search_thinking(monkeypatch):
    from langchain_core.messages import ToolMessage
    from app.modules.agent import graph

    calls = []
    monkeypatch.setattr(graph, "get_stream_writer", lambda: (lambda data: calls.append(data)))

    search_state = {"messages": [ToolMessage(
        content="{}", name="search_knowledge", tool_call_id="call_1",
    )]}
    graph._emit_thinking(search_state, graph.RUN_MODE_NORMAL)
    assert calls == []

    other_state = {"messages": [ToolMessage(
        content="{}", name="get_notes", tool_call_id="call_2",
    )]}
    graph._emit_thinking(other_state, graph.RUN_MODE_NORMAL)
    assert calls and calls[0]["content"] == "已拿到工具结果，正在整理结论"


def test_knowledge_tools_registry_policy_and_capability_block(db):
    registered = catalog.tool_names()
    assert "search_knowledge" in registered
    assert "get_knowledge_chunks" in registered
    assert {tool.name for tool in definitions.ALL_TOOLS} >= {
        "search_knowledge", "get_knowledge_chunks",
    }
    options = {item["name"]: item for item in tool_options()}
    assert options["search_knowledge"]["kind"] == "read"
    assert options["get_knowledge_chunks"]["kind"] == "read"
    assert catalog.TOOL_LABELS["search_knowledge"] == "检索内置知识库"
    assert catalog.TOOL_LABELS["get_knowledge_chunks"] == "读取知识库块"
    assert agent_service.BASE_TOOL_LABELS["search_knowledge"] == "检索内置知识库"
    assert agent_service.BASE_TOOL_LABELS["get_knowledge_chunks"] == "读取知识库块"
    meta = agent_service._tool_meta("search_knowledge", [])
    assert meta["label"] == "检索内置知识库" and meta["kind"] == "base"

    tools = list(definitions.ALL_TOOLS)
    restricted = SimpleNamespace(
        key="coach_knowledge",
        tool_grants=["search_knowledge", "get_knowledge_chunks"],
        skill_grants=[],
        knowledge_grants=frozenset({"fitness_principles"}),
    )
    names = [item.name for item in tools_for_persona(tools, restricted)]
    assert names == ["search_knowledge", "get_knowledge_chunks"]
    assert tool_allowed_for_scope("search_knowledge", restricted) is True
    assert tool_allowed_for_scope("get_profile_info", restricted) is False
    assert tool_allowed_for_scope("search_knowledge", None) is True
    no_tools = SimpleNamespace(key="x", tool_grants=[], skill_grants=[], knowledge_grants=None)
    assert [item.name for item in tools_for_persona(tools, no_tools)] == []
    assert tool_allowed_for_scope("search_knowledge", no_tools) is False

    _kb(db)
    _kb(db, key="nutrition_basics", name="营养基础", category="nutrition", sort_order=1)
    _kb(db, key="archived_kb", name="停用库", status="disabled", sort_order=2)

    block = kb_service.capability_block(db, ["fitness_principles"])
    assert "fitness_principles（健身原理）" in block
    assert "nutrition_basics" not in block and "archived_kb" not in block
    assert "search_knowledge" in block

    all_block = kb_service.capability_block(db, None)
    assert "fitness_principles" in all_block and "nutrition_basics" in all_block
    assert "archived_kb" not in all_block

    none_block = kb_service.capability_block(db, [])
    assert "没有已授权的启用知识库" in none_block

    fake_scope = SimpleNamespace(knowledge_grants=frozenset({"fitness_principles"}))
    assert kb_service.runtime_hint(db, fake_scope) == block
    assert kb_service.kb_keys_for_scope(SimpleNamespace(knowledge_grants=None)) is None
    assert kb_service.kb_keys_for_scope(SimpleNamespace()) is None
    assert kb_service.kb_keys_for_scope(fake_scope) == ["fitness_principles"]

    persona = ResolvedPersona(
        id=1, key="coach_knowledge", name="教练", description="", scope="system",
        version_no=1, prompt="p", tool_grants=frozenset({"search_knowledge"}),
        skill_grants=frozenset(), knowledge_grants=frozenset({"fitness_principles"}),
    )
    assert kb_service.kb_keys_for_scope(persona) == ["fitness_principles"]
