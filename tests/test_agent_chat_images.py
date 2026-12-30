"""AI 会话图片理解：消息 schema、附图归属/用途校验、vision 门禁、多模态消息构造与历史 turns。"""
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import ValidationError

from app.ai.models import registry
from app.ai.models.registry import ModelConfig, ProviderConfig, RouteConfig, Snapshot
from app.core.exceptions import AppError
from app.modules.agent import graph as agent_graph
from app.modules.agent import service
from app.modules.agent.schemas import EditIn, MessageIn
from app.modules.file.models import FileRecord

ROOT = Path(__file__).resolve().parents[1]


def _file(db, user_id, purpose="chat_image", key="k"):
    row = FileRecord(
        user_id=user_id,
        purpose=purpose,
        storage_key=f"{key}.webp",
        thumb_key=f"{key}-thumb.webp",
        mime="image/webp",
        size_bytes=10,
        width=8,
        height=8,
        sha256="0" * 64,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row.id


def _snapshot(vision=False):
    caps = {"text", "tools"} | ({"vision"} if vision else set())
    provider = ProviderConfig(
        id=1, provider_key="addzero", name="AddZero", base_url="https://company-ai.lyokm.cn",
        api_key_env="A_AI_API_KEY", api_key_cipher=None, timeout_seconds=30.0,
        max_retries=0, extra_headers={}, status="active",
    )
    model = ModelConfig(
        id=1, alias="deepseek-v4.1-flash", provider_id=1, upstream_name="deepseek-flash",
        capabilities=frozenset(caps), structured_method="function_calling",
        timeout_seconds=20.0, extra_body={}, params={},
        selectable_for_chat=True, status="active", sort_order=0,
    )
    route = RouteConfig(
        feature_key="agent.chat", model_alias="deepseek-v4.1-flash", timeout_seconds=30.0,
        params_override={}, enabled=True,
    )
    return Snapshot(providers={1: provider}, models={"deepseek-v4.1-flash": model},
                    routes={"agent.chat": route})


# ---------- 入参 schema ----------

def test_message_schema_allows_pure_image_and_dedupes():
    msg = MessageIn(content="  ", images=[3, 1, 3], client_msg_id="c1")
    assert msg.content == "" and msg.images == [3, 1]
    edited = EditIn(content="改一下", images=[], client_msg_id="c2", message_id="m-1")
    assert edited.images == [] and edited.message_id == "m-1"


def test_message_schema_rejects_empty_and_too_many_images():
    with pytest.raises(ValidationError):
        MessageIn(content="   ", images=[], client_msg_id="c1")
    with pytest.raises(ValidationError):
        MessageIn(content="看图", images=[1, 2, 3, 4], client_msg_id="c1")
    with pytest.raises(ValidationError):
        EditIn(content="", images=[], client_msg_id="c2")


# ---------- 服务层校验 ----------

def test_validate_images_checks_owner_and_purpose(db):
    own = _file(db, 1, purpose="chat_image", key="a")
    wrong = _file(db, 1, purpose="avatar", key="b")
    other = _file(db, 2, purpose="chat_image", key="c")
    assert service._validate_images(db, 1, [own]) == [own]
    with pytest.raises(AppError) as exc:
        service._validate_images(db, 1, [wrong])
    assert exc.value.status == 400 and "用途" in exc.value.message
    with pytest.raises(AppError) as exc:
        service._validate_images(db, 1, [other])
    assert exc.value.status == 404
    with pytest.raises(AppError) as exc:
        service._validate_images(db, 1, [own] * 4)
    assert exc.value.status == 400 and "最多附带" in exc.value.message


def test_vision_gate_rejects_model_without_vision(monkeypatch):
    monkeypatch.setattr(registry, "get_snapshot", lambda force=False: _snapshot(vision=False))
    with pytest.raises(AppError) as exc:
        service._require_vision_model(None)
    assert exc.value.status == 400 and "不支持图片" in exc.value.message


def test_vision_gate_passes_vision_model_and_slash_images_rejected(monkeypatch):
    monkeypatch.setattr(registry, "get_snapshot", lambda force=False: _snapshot(vision=True))
    service._require_vision_model(None)
    payload = MessageIn(content="/减重分析 最近两周", images=[1], client_msg_id="c1")
    with pytest.raises(AppError) as exc:
        service._check_images_allowed(payload, [1])
    assert exc.value.status == 400 and "斜杠命令" in exc.value.message


# ---------- 多模态消息构造 ----------

def test_last_human_images_and_attach_only_last_user_message():
    messages = [
        HumanMessage(content="上一轮", additional_kwargs={"images": [1]}),
        AIMessage(content="好的"),
        HumanMessage(content="这图里是什么", additional_kwargs={"images": [7, 8]}),
    ]
    assert agent_graph._last_human_images(messages) == [7, 8]
    trimmed = [
        {"role": "user", "content": "上一轮"},
        {"role": "assistant", "content": "好的"},
        {"role": "user", "content": "这图里是什么"},
    ]
    out = agent_graph._attach_images(trimmed, ["data:image/webp;base64,AAA"])
    assert out[0]["content"] == "上一轮"
    assert out[2]["content"] == [
        {"type": "text", "text": "这图里是什么"},
        {"type": "image_url", "image_url": {"url": "data:image/webp;base64,AAA"}},
    ]


def test_attach_images_with_pure_image_message():
    trimmed = [{"role": "user", "content": ""}]
    out = agent_graph._attach_images(trimmed, ["data:image/webp;base64,BBB"])
    assert out[0]["content"] == [{"type": "image_url", "image_url": {"url": "data:image/webp;base64,BBB"}}]


def test_attach_images_handles_trimmed_base_messages():
    """真实链路：trim_messages 会把 dict 还原成 BaseMessage，图片块不能丢。"""
    from langchain_core.messages import convert_to_openai_messages
    from langchain_core.messages.utils import trim_messages

    messages = [
        HumanMessage(content="上一轮", additional_kwargs={"images": [1]}),
        AIMessage(content="好的"),
        HumanMessage(content="这图里是什么", additional_kwargs={"images": [7]}),
        AIMessage(content="稍等"),
        HumanMessage(content="", additional_kwargs={"images": [9]}),
    ]
    trimmed = trim_messages(
        convert_to_openai_messages(messages),
        max_tokens=20,
        strategy="last",
        token_counter=len,
        start_on="human",
        include_system=True,
    )
    out = agent_graph._attach_images(trimmed, ["data:image/webp;base64,CCC"])
    assert isinstance(out[-1], HumanMessage)
    assert out[-1].content == [{"type": "image_url", "image_url": {"url": "data:image/webp;base64,CCC"}}]
    assert out[0].content == "上一轮"


def test_build_turns_returns_user_images():
    messages = [
        HumanMessage(content="", additional_kwargs={"images": [4, 6]}, id="m1"),
        AIMessage(content="左红右蓝", id="m2"),
    ]
    turns = service.build_turns(messages, [])
    assert len(turns) == 1 and turns[0]["user"] == "" and turns[0]["images"] == [4, 6]
    plain = service.build_turns([HumanMessage(content="你好", id="m3"), AIMessage(content="嗨", id="m4")], [])
    assert plain[0]["images"] == []


# ---------- 页面资源 ----------

def test_templates_and_static_include_image_entry():
    desktop = (ROOT / "app" / "templates" / "agent" / "index.html").read_text(encoding="utf-8")
    mobile = (ROOT / "app" / "templates" / "mobile" / "agent" / "index.html").read_text(encoding="utf-8")
    for text in (desktop, mobile):
        assert 'id="btnPickImage"' in text and 'id="chatAttach"' in text and "VISION_MODELS" in text
    js = (ROOT / "app" / "static" / "js" / "agent.js").read_text(encoding="utf-8")
    assert 'CHAT_IMAGE_PURPOSE = "chat_image"' in js and "modelSupportsVision" in js
    assert '"/file/upload"' in js and "payload.images" in js
    for css in (
        ROOT / "app" / "static" / "css" / "pages" / "agent.css",
        ROOT / "app" / "static" / "mobile" / "css" / "pages" / "agent.css",
    ):
        assert ".msg-images" in css.read_text(encoding="utf-8")