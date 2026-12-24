"""AI 导入韧性：Markdown 代码块、空字符串、磅/kg 换算与结构化方式回退。"""
from datetime import date
from types import SimpleNamespace

from app.ai.runtime.invoke import (
    _candidate_methods,
    _parse_json,
    _structured_with_fallback,
    _strip_json_fences,
)
from app.modules.electronic_trainer.ai_normalize import to_weight_kg
from app.modules.training.ai_profile import AiTrainingOut, normalize


def test_strip_json_fences():
    assert _strip_json_fences('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert _strip_json_fences('``` json\n{"a": 1}\n```') == '{"a": 1}'
    assert _strip_json_fences('说明\n{"a": 1}\n完') == '{"a": 1}'


def test_weight_unit_conversion():
    assert to_weight_kg("17.5kg") == 17.5
    assert to_weight_kg("22.5磅") == 10.21
    assert to_weight_kg("10 lb") == 4.54
    assert to_weight_kg("500g") == 0.5
    assert to_weight_kg("2斤") == 1.0
    assert to_weight_kg(30) == 30.0
    assert to_weight_kg("") is None
    assert to_weight_kg("没有") is None


def test_parse_fenced_json_converts_units_and_blank_fields():
    content = """```json
    {
      "plans": [{
        "date": "2026-12-04",
        "start_time": "",
        "avg_heart_rate": "",
        "calories": "",
        "items": [{
          "exercise_name": "坐式腹部训练机",
          "groups": [
            {"weight_kg": "22.5磅", "sets": "3", "reps": 12},
            {"weight_kg": "25", "sets": 2, "reps": 10}
          ],
          "remark": "最后一组需保护"
        }]
      }],
      "warnings": []
    }
    ```"""
    out = _parse_json(content, AiTrainingOut)
    item = out.plans[0].items[0]
    assert out.plans[0].start_time is None
    assert out.plans[0].avg_heart_rate is None
    assert out.plans[0].calories is None
    g0 = item.groups[0]
    assert g0.weight_kg == 10.21
    assert g0.sets == 3
    assert g0.reps == "12"
    assert item.groups[1].weight_kg == 25.0
    assert item.remark == "最后一组需保护"


def test_normalize_converts_weight_strings_directly():
    raw = {
        "plans": [{
            "date": "2026-12-04",
            "items": [{
                "exercise_name": "侧平举辅助仪",
                "weight_kg": "10磅",
                "sets": "3",
                "reps": "12",
                "remark": "左肩有点紧",
            }],
        }],
        "warnings": [],
    }
    payload, warnings = normalize(raw, date(2026, 12, 4))
    item = payload["plans"][0]["items"][0]
    # 旧平铺写法被折叠成一行负荷；重量字符串同样换算
    assert item["groups"][0]["weight_kg"] == 4.54
    assert item["groups"][0]["sets"] == 3
    assert item["remark"] == "左肩有点紧"
    assert warnings == []


def test_normalize_multiple_groups_and_drops_blank():
    raw = {
        "plans": [{
            "date": "2026-12-04",
            "items": [{
                "exercise_name": "杠铃卧推",
                "groups": [
                    {"weight_kg": "60kg", "sets": 3, "reps": 10},
                    {"weight_kg": None, "sets": None, "reps": None},
                    {"weight_kg": "10磅", "sets": "2", "reps": "8-10"},
                ],
                "remark": "最后一组需保护",
            }],
        }],
        "warnings": [],
    }
    payload, warnings = normalize(raw, date(2026, 12, 4))
    groups = payload["plans"][0]["items"][0]["groups"]
    assert groups[0] == {"weight_kg": 60.0, "sets": 3, "reps": "10"}
    # 全空行在 normalize 阶段丢弃，不进入 payload
    assert len(groups) == 2
    assert groups[1]["weight_kg"] == 4.54 and groups[1]["reps"] == "8-10"
    assert warnings == []


def test_candidate_methods_falls_back_after_json_schema():
    resolved = SimpleNamespace(
        structured_method="json_schema",
        capabilities=frozenset({"text", "structured_output", "tools"}),
    )
    assert _candidate_methods(resolved) == ["json_schema", "function_calling", "json_mode"]

    resolved_no_tools = SimpleNamespace(
        structured_method="json_schema",
        capabilities=frozenset({"text", "structured_output"}),
    )
    assert _candidate_methods(resolved_no_tools) == ["json_schema", "json_mode"]


class _Chain:
    def __init__(self, schema, method):
        self.schema = schema
        self.method = method

    def invoke(self, messages):
        if self.method == "json_schema":
            raise ValueError("模型把 JSON 包进了 ```json")
        return self.schema(plans=[], warnings=[])


class _Chat:
    def __init__(self, raw_content=None):
        self.raw_content = raw_content
        self.raw_calls = 0

    def with_structured_output(self, schema, **kwargs):
        return _Chain(schema, kwargs["method"])

    def invoke(self, messages):
        self.raw_calls += 1
        return SimpleNamespace(content=self.raw_content)


class _FailChain:
    def invoke(self, messages):
        raise ValueError("所有结构化方式都失败")


class _FailChat(_Chat):
    def with_structured_output(self, schema, **kwargs):
        return _FailChain()


def test_structured_falls_back_to_function_calling():
    chat = _Chat()
    resolved = SimpleNamespace(
        chat=chat, alias="fake", structured_method="json_schema",
        capabilities=frozenset({"text", "structured_output", "tools"}),
    )
    result = _structured_with_fallback(resolved, [], AiTrainingOut)
    assert result.plans == []
    assert chat.raw_calls == 0


def test_structured_falls_back_to_raw_json():
    content = '```json\n{"plans": [], "warnings": ["ok"]}\n```'
    chat = _FailChat(raw_content=content)
    resolved = SimpleNamespace(
        chat=chat, alias="fake", structured_method="json_schema",
        capabilities=frozenset({"text", "structured_output"}),
    )
    result = _structured_with_fallback(resolved, [], AiTrainingOut)
    assert result.warnings == ["ok"]
    assert chat.raw_calls == 1
