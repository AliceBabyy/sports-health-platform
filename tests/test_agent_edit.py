"""覆盖式编辑：同 id 换文案、删除其后消息、待答与无消息的拒绝（假图实现，不启动服务）。"""
import asyncio
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, ToolMessage

from app.core.exceptions import AppError
from app.modules.agent import service
from app.modules.agent.schemas import EditIn


@pytest.fixture(autouse=True)
def _reset_agent_runtime():
    service._running.clear()
    service._client_msgs.clear()
    service._runs.clear()
    yield
    service._running.clear()
    service._client_msgs.clear()
    service._runs.clear()


def _row(thread_id="thread-x"):
    return SimpleNamespace(
        id=7, user_id=1, thread_id=thread_id, persona_id=None,
        persona_version_no=None, model_name=None, title="新会话", last_message_at=None,
    )


class _GraphState:
    def __init__(self, messages, interrupts=()):
        self.values = {"messages": messages}
        self.interrupts = interrupts


class _FakeGraph:
    """按 LangGraph `add_messages` 的口径写回：RemoveMessage 删除，同 id 原位替换。"""

    def __init__(self, messages, interrupts=()):
        self.messages = list(messages)
        self.interrupts = interrupts
        self.updates = []

    async def aget_state(self, config):
        return _GraphState(self.messages, self.interrupts)

    async def aupdate_state(self, config, values, as_node=None):
        self.updates.append(values)
        for message in values.get("messages", []):
            if isinstance(message, RemoveMessage):
                self.messages = [m for m in self.messages if getattr(m, "id", None) != message.id]
                continue
            for index, existing in enumerate(self.messages):
                if getattr(existing, "id", None) == getattr(message, "id", None):
                    self.messages[index] = message
                    break
            else:
                self.messages.append(message)


def _patch(monkeypatch, row, graph):
    monkeypatch.setattr(service, "get_conversation", lambda db, uid, cid: row)
    monkeypatch.setattr(service, "resolve_for_conversation", lambda db, conv, uid: None)
    monkeypatch.setattr(service, "graph_for_user", lambda db, uid, runtime, persona: graph)
    return {"system_graph": graph, "graphs": {}}


def test_prepare_edit_replaces_last_human_and_drops_tail(monkeypatch, db):
    row = _row()
    graph = _FakeGraph([
        HumanMessage(content="上一轮问题", id="h0"),
        AIMessage(content="上一轮回答", id="a0"),
        HumanMessage(content="旧问题", id="h1"),
        AIMessage(content="", tool_calls=[], id="a1"),
        ToolMessage(content="{}", tool_call_id="c1", name="get_notes", id="t1"),
    ])
    runtime = _patch(monkeypatch, row, graph)

    conv, thread_id = asyncio.run(
        service.prepare_edit(db, 1, 7, runtime, EditIn(content="改过的问题", client_msg_id="c1"))
    )

    assert thread_id == "thread-x"
    assert [m.id for m in graph.messages] == ["h0", "a0", "h1"]
    assert graph.messages[-1].content == "改过的问题"
    assert graph.messages[-1].type == "human"
    # 同一条消息只留下了空间：原位替换而不是追加新 human
    assert len([m for m in graph.messages if m.type == "human"]) == 2
    assert "thread-x" in service._running
    assert service._runs["thread-x"]["user"] == ""


def test_prepare_edit_locates_history_message_and_drops_later_turns(monkeypatch, db):
    row = _row()
    graph = _FakeGraph([
        HumanMessage(content="第一轮", id="h1"),
        AIMessage(content="第一轮回答", id="a1"),
        HumanMessage(content="第二轮", id="h2"),
        AIMessage(content="第二轮回答", id="a2"),
    ])
    runtime = _patch(monkeypatch, row, graph)

    asyncio.run(service.prepare_edit(
        db, 1, 7, runtime,
        EditIn(content="改第一轮", message_id="h1", client_msg_id="c5"),
    ))

    assert [m.id for m in graph.messages] == ["h1"]
    assert graph.messages[0].content == "改第一轮"


def test_prepare_edit_unknown_message_id_returns_404(monkeypatch, db):
    row = _row()
    graph = _FakeGraph([HumanMessage(content="提问", id="h1"), AIMessage(content="回答", id="a1")])
    runtime = _patch(monkeypatch, row, graph)

    with pytest.raises(AppError) as exc:
        asyncio.run(service.prepare_edit(
            db, 1, 7, runtime,
            EditIn(content="改", message_id="missing", client_msg_id="c6"),
        ))
    assert exc.value.status == 404
    assert service._running == set()
    assert graph.updates == []


def test_prepare_edit_message_id_must_point_to_human(monkeypatch, db):
    row = _row()
    graph = _FakeGraph([HumanMessage(content="提问", id="h1"), AIMessage(content="回答", id="a1")])
    runtime = _patch(monkeypatch, row, graph)

    with pytest.raises(AppError) as exc:
        asyncio.run(service.prepare_edit(
            db, 1, 7, runtime,
            EditIn(content="改", message_id="a1", client_msg_id="c7"),
        ))
    assert exc.value.status == 404
    assert service._running == set()


def test_prepare_edit_rejects_pending_ask(monkeypatch, db):
    row = _row()
    graph = _FakeGraph(
        [HumanMessage(content="提问", id="h1")],
        interrupts=[SimpleNamespace(value={"question": "练几天？"})],
    )
    runtime = _patch(monkeypatch, row, graph)

    with pytest.raises(AppError) as exc:
        asyncio.run(service.prepare_edit(db, 1, 7, runtime, EditIn(content="改", client_msg_id="c2")))
    assert exc.value.status == 409
    assert service._running == set()
    assert service._runs == {}
    assert graph.updates == []


def test_prepare_edit_rejects_without_user_message(monkeypatch, db):
    row = _row()
    graph = _FakeGraph([])
    runtime = _patch(monkeypatch, row, graph)

    with pytest.raises(AppError) as exc:
        asyncio.run(service.prepare_edit(db, 1, 7, runtime, EditIn(content="改", client_msg_id="c3")))
    assert exc.value.status == 400
    assert service._running == set()
