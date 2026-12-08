"""V2.0 model boundary, prompt validation, and probe authorization."""
from importlib.resources import files
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.ai.models import registry
from app.ai.models.registry import ModelConfigurationError, get_model
from app.ai.prompts.loader import PROMPTS, load_prompt, registered_prompt_files
from app.core.deps import get_current_user
from app.modules.electronic_trainer.router_api import ProbeOut
from database import get_db
from main import app


def test_model_registry_requires_database_configuration(monkeypatch):
    """运行时不使用代码内置清单：没有数据库配置就必须明确报错。"""
    monkeypatch.setattr(registry, "get_snapshot", lambda force=False: registry.Snapshot())
    with pytest.raises(ModelConfigurationError):
        get_model("qwen3.8-flash")
    with pytest.raises(ModelConfigurationError):
        get_model("unknown")


def test_sport_import_prompts_only_take_date_variables():
    for prompt_id in ("sport_import_training.v4", "sport_import_swim.v2", "sport_import_dance.v1"):
        prompt = load_prompt(prompt_id, today="2026-11-10", weekday="二")
        assert len(prompt.invoke({"input_text": "今天练了胸"}).messages) == 2
        with pytest.raises(ValueError):
            load_prompt(prompt_id, today="2026-11-10")


def test_prompt_version_and_variables():
    prompt = load_prompt("foundation_probe.v1", purpose="check")
    assert len(prompt.invoke({"input_text": "ping"}).messages) == 2
    with pytest.raises(ValueError):
        load_prompt("foundation_probe.v1")
    with pytest.raises(ValueError):
        load_prompt("../config.py", purpose="check")


def test_prompt_registry_and_files_are_in_sync():
    """所有注册提示词都必须是真实文件，目录里也不得留无注册的废弃提示词。"""
    prompt_files = {
        item.name for item in files("app.ai.prompts").iterdir()
        if item.name.endswith(".txt")
    }
    assert registered_prompt_files() == prompt_files


def test_probe_requires_login():
    app.dependency_overrides[get_db] = lambda: None
    try:
        with TestClient(app) as client:
            assert client.get("/api/electronic-trainer/models").status_code == 401
            assert client.post("/api/electronic-trainer/probe", json={"text": "ping"}).status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_probe_uses_structured_runtime(monkeypatch):
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
    monkeypatch.setattr(
        "app.modules.electronic_trainer.router_api.resolve_model",
        lambda *args, **kwargs: SimpleNamespace(alias="qwen3.8-flash"),
    )
    monkeypatch.setattr(
        "app.modules.electronic_trainer.router_api.invoke_structured",
        lambda **kwargs: ProbeOut(answer="ok"),
    )
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/electronic-trainer/probe",
                json={"model": "qwen3.8-flash", "text": "ping"},
            )
        assert response.status_code == 200
        assert response.json() == {
            "model": "qwen3.8-flash",
            "prompt_version": "foundation_probe.v1",
            "answer": "ok",
        }
    finally:
        app.dependency_overrides.clear()
