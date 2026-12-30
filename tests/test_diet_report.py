"""昨日饮食报告（AI）：事实组装、输出清洗硬约束、状态机、到期扫描、接口与迁移/提示词基线。"""
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import models_registry  # noqa: F401
from app.ai.models.registry import FEATURES
from app.ai.prompts import loader as prompt_loader
from app.ai.runtime.invoke import AIServiceError
from app.core.constants import today_local
from app.core.exceptions import AppError
from app.modules.auth.models import User
from app.modules.diet.models import DietRecord, DietSupplementRecord
from app.modules.diet_report import ai, facts, service
from app.modules.diet_report.models import (
    STATUS_FAILED,
    STATUS_GENERATING,
    STATUS_READY,
    DietDailyReport as ReportRow,
)
from app.modules.diet_report.schemas import DietDailyReport, NutrientItem

TODAY = date(2026, 12, 30)
YESTERDAY = date(2026, 12, 29)


def _user(uid=1, gender="女", age=28):
    return SimpleNamespace(id=uid, gender=gender, age=age)


def _goal(day_type="training"):
    return {
        "day_type": day_type,
        "saved": {"goal_type_label": "减脂"},
        "effective": {"target_kcal": 1800, "protein_g": 120, "fat_g": 55, "carb_g": 200},
    }


def _record(db, day=YESTERDAY, meal="lunch", name="米饭", energy=300, protein=6, fat=1, carb=66,
            fiber=1, amount=200, extra=None, user_id=1, sodium=None):
    row = DietRecord(
        user_id=user_id,
        record_date=day,
        meal_type=meal,
        food_name=name,
        amount_g=amount,
        energy_kcal=energy,
        protein_g=protein,
        fat_g=fat,
        carb_g=carb,
        fiber_g=fiber,
        sodium_mg=sodium,
        extra_nutrients=extra or {},
    )
    db.add(row)
    db.commit()
    return row


def _raw(**kw):
    data = {
        "summary": "热量基本达标，蛋白质偏少，脂肪略高。",
        "macro": {
            "items": [
                {"key": "energy_kcal", "level": "达标", "comment": "和平时差不多"},
                {"key": "protein_g", "level": "偏少", "comment": "集中在午晚餐"},
                {"key": "carb_g", "level": "达标", "comment": "主食量合适"},
                {"key": "fat_g", "level": "略高", "comment": "油炸偏多"},
            ]
        },
        "groups": [
            {
                "key": "essential",
                "verdict": "大体够用",
                "summary": "钙和维生素 C 有摄入，其余没特别突出。",
                "items": [
                    {"name": "钙", "role": "骨骼和牙齿的主要成分", "level": "偏少", "amount_text": "约 486 mg",
                     "note": "奶制品不多", "confidence": "high", "source": "library"},
                    {"name": "维D", "role": "帮助钙吸收", "level": "无法判断", "amount_text": "",
                     "note": "", "confidence": "low", "source": "ai"},
                ],
            },
            {
                "key": "conditionally_essential",
                "verdict": "不用刻意补",
                "summary": "日常饮食基本能覆盖。",
                "items": [
                    {"name": "胆碱", "role": "参与神经递质合成", "level": "有摄入", "amount_text": "约 300 mg",
                     "note": "鸡蛋里较多", "confidence": "medium", "source": "ai"},
                ],
            },
            {
                "key": "beneficial",
                "verdict": "有亮点",
                "summary": "膳食纤维还行。",
                "items": [
                    {"name": "膳食纤维", "role": "促进排便", "level": "适中", "amount_text": "",
                     "note": "主食偏细", "confidence": None, "source": "library"},
                ],
            },
            {"key": "other", "verdict": "", "summary": "", "items": []},
        ],
        "highlights": ["午餐有蔬菜和主食搭配"],
        "suggestions": [{"title": "加一份奶", "detail": "早餐加 250 ml 牛奶，补一点钙和蛋白质。"}],
        "caveats": ["部分食物无食物库关联，数值为估算。"],
    }
    data.update(kw)
    return DietDailyReport(**data)


def test_sodium_in_pool_and_upper_limit_sanitize(db, monkeypatch):
    # 无钠记录时不进池，避免把「未知」当 0
    _record(db, name="米饭", sodium=None)
    data = facts.build_facts(db, _user(), YESTERDAY)
    assert "sodium" not in data["micros"]

    db.delete(db.query(DietRecord).first())
    db.commit()
    _record(db, name="外卖盖饭", sodium=2600)
    data = facts.build_facts(db, _user(), YESTERDAY)
    assert data["micros"]["sodium"]["amount"] == 2600
    assert data["micros"]["sodium"]["direction"] == "upper"
    assert data["micros"]["sodium"]["ref"] == 2000

    raw = _raw()
    raw.groups[0].items.extend([
        NutrientItem(name="钠", role="随便写的", level="偏高", amount_text="约 100 mg",
                     note="外卖偏多", confidence="high", source="ai"),
    ])
    content, _warnings = ai.sanitize(raw, data)
    sodium_items = [i for i in content["groups"][0]["items"] if i["name"] == "钠"]
    assert len(sodium_items) == 1
    assert sodium_items[0]["level"] == "偏高"
    assert "2,600" in sodium_items[0]["amount_text"]
    assert sodium_items[0]["ref_text"] == "建议每日不超过 2,000 mg"
    assert sodium_items[0]["source"] == "library"
    assert len(sodium_items[0]["role"]) <= 24

    low_raw = _raw()
    low_raw.groups[0].items = [NutrientItem(name="钠", role="", level="偏少", amount_text="", note="", confidence=None, source="ai")]
    low_content, low_warnings = ai.sanitize(low_raw, data)
    low_sodium = [i for i in low_content["groups"][0]["items"] if i["name"] == "钠"]
    assert low_sodium and low_sodium[0]["level"] == "适中"
    assert any("钠不按偏低评价" in w for w in low_warnings)


# ---------- 事实层 ----------
def test_build_facts_empty(db):
    data = facts.build_facts(db, _user(), YESTERDAY)
    assert data["date"] == YESTERDAY.isoformat()
    assert data["completeness"]["has_record"] is False
    assert data["meals"] == []
    assert data["micros"] == {}
    assert data["goal"] is None


def test_build_facts_micros_and_supplement_merge(db, monkeypatch):
    monkeypatch.setattr(facts, "goal_info", lambda *a, **k: _goal())
    _record(
        db,
        meal="breakfast",
        name="牛奶",
        energy=330,
        protein=16,
        fat=18,
        carb=24,
        extra={"Ca": 52, "Fe": 0.2, "vitaminC": 5, "K": 150, "vitaminETotal": 1.2},
    )
    _record(db, meal="lunch", name="米饭", energy=300, protein=6, fat=1, carb=66, extra={"Ca": 10, "vitaminC": 0})
    db.add(DietSupplementRecord(user_id=1, record_date=YESTERDAY, name="钙片", amount=500, unit="mg"))
    db.add(DietSupplementRecord(user_id=1, record_date=YESTERDAY, name="维生素D3", amount=400, unit="IU"))
    db.commit()

    data = facts.build_facts(db, _user(gender="女"), YESTERDAY)
    assert data["completeness"]["has_record"] is True
    assert data["completeness"]["meal_count"] == 2
    assert data["completeness"]["missing_meals"] == ["晚餐", "加餐"]
    assert data["intake"]["energy_kcal"] == 630.0
    assert data["intake"]["fiber_g"] == 2.0
    assert data["goal"]["target_kcal"] == 1800
    assert data["goal"]["day_type"] == "training"
    ca = data["micros"]["calcium"]
    assert ca["library_amount"] == 62.0
    assert ca["supplement_amount"] == 500.0
    assert ca["amount"] == 562.0
    assert ca["source"] == "mixed"
    assert ca["ref"] == 800
    assert data["micros"]["iron"]["source"] == "library"
    assert data["micros"]["vitamin_c"]["amount"] == 5.0
    # 维生素 D 补剂不可换算且不在食物库，只保留在补剂清单里交给模型
    assert "vitamin_d" not in data["micros"]
    assert any(s["name"] == "维生素D3" for s in data["supplements"])
    assert data["meals"][0]["meal_label"] == "早餐"


# ---------- 清洗硬约束 ----------
def _facts_for_sanitize(db, monkeypatch):
    monkeypatch.setattr(facts, "goal_info", lambda *a, **k: _goal())
    _record(
        db,
        meal="breakfast",
        name="牛奶",
        energy=330,
        protein=16,
        fat=18,
        carb=24,
        extra={"Ca": 52, "vitaminC": 10},
        amount=200,
        fiber=2,
    )
    db.add(DietSupplementRecord(user_id=1, record_date=YESTERDAY, name="钙片", amount=500, unit="mg"))
    db.commit()
    return facts.build_facts(db, _user(), YESTERDAY)


def test_sanitize_uses_code_numbers_and_fixed_macro(db, monkeypatch):
    data = _facts_for_sanitize(db, monkeypatch)
    raw = _raw()
    content, warnings = ai.sanitize(raw, data)
    assert [i["key"] for i in content["macro"]["items"]] == ["energy_kcal", "protein_g", "carb_g", "fat_g"]
    energy = content["macro"]["items"][0]
    assert energy["intake"] == 330.0 and energy["target"] == 1800.0
    assert energy["unit"] == "kcal"
    # 库核算项：数字与来源以库为准，confidence 强制清空
    calcium = content["groups"][0]["items"][0]
    assert calcium["name"] == "钙"
    assert calcium["amount_text"] == "约 552 mg"  # 52 库 + 500 补剂
    assert calcium["ref_text"] == "建议每日摄入约 800 mg"
    assert calcium["source"] == "mixed"
    assert calcium["confidence"] is None
    assert calcium["level_tone"] == "warn"
    # 名称别名归一
    vd = content["groups"][0]["items"][1]
    assert vd["name"] == "维生素 D"
    assert vd["confidence"] == "low"
    assert vd["source"] == "ai"
    # 膳食纤维在库中（2g），以库为准
    fiber = content["groups"][2]["items"][0]
    assert fiber["amount_text"] == "约 2 g"
    assert fiber["source"] == "library"


def test_sanitize_summary_limits_and_non_macro_fallback(db, monkeypatch):
    data = _facts_for_sanitize(db, monkeypatch)
    content, _ = ai.sanitize(_raw(summary="热量达标，蛋白质偏少，钙和维生素C也都还可以，脂肪稍微高了点。"), data)
    assert len(content["summary"]) <= 50
    assert "钙" not in content["summary"] and "维生素" not in content["summary"]
    assert content["summary"] == "热量偏少，蛋白质偏少，碳水偏少，脂肪偏少。" or len(content["summary"]) <= 50

    content2, warnings = ai.sanitize(_raw(summary="今天吃了蔬菜，钙不太够。" + "很长" * 30), data)
    assert "钙" not in content2["summary"]
    assert len(content2["summary"]) <= 50


def test_sanitize_role_fallback_banned_words_and_caps(db, monkeypatch):
    data = _facts_for_sanitize(db, monkeypatch)
    many_items = [
        {"name": f"营养素{i}", "role": "可以预防疾病", "level": "充足", "amount_text": "",
         "note": "你缺乏这个", "confidence": "high", "source": "ai"}
        for i in range(10)
    ]
    # 前两项用词典里有作用的常见项，其余没有词典应被隐藏
    many_items[0].update({"name": "铁", "role": "预防贫血"})
    many_items[1].update({"name": "叶酸", "role": "预防出生缺陷"})
    raw = _raw(
        groups=[
            {"key": "essential", "verdict": "必须达标", "summary": "缺乏很多", "items": many_items},
            {"key": "conditionally_essential", "verdict": "", "summary": "", "items": []},
            {"key": "beneficial", "verdict": "", "summary": "", "items": []},
            {"key": "other", "verdict": "", "summary": "", "items": []},
        ],
        highlights=["可以预防感冒", "睡眠规律"],
        suggestions=[{"title": "治愈贫血", "detail": "多喝水"}, {"title": "加点坚果", "detail": "饭后吃一小把。"}],
        caveats=["必须检测一下"],
    )
    content, warnings = ai.sanitize(raw, data)
    essential = content["groups"][0]
    assert essential["verdict"] == ""
    assert essential["summary"] == ""
    names = [i["name"] for i in essential["items"]]
    assert names == ["铁", "叶酸"]
    assert essential["items"][0]["role"] == ai.ROLE_DICT["铁"]
    assert essential["items"][0]["note"] == ""
    assert content["highlights"] == ["睡眠规律"]
    assert [s["title"] for s in content["suggestions"]] == ["加点坚果"]
    # caveats 全部命中禁用词 → 回退默认说明 + 不完整记录说明
    assert any("仅供" in c or "参考" in c for c in content["caveats"])
    assert any(w for w in warnings)


def test_sanitize_caps_items_and_hides_unknown_role(db, monkeypatch):
    data = _facts_for_sanitize(db, monkeypatch)
    items = [
        {"name": name, "role": "", "level": "有摄入", "amount_text": "", "note": "",
         "confidence": "medium", "source": "ai"}
        for name in ("胆碱", "精氨酸", "谷氨酰胺", "咖啡因", "硝酸盐", "益生菌", "益生元", "多酚类", "短链脂肪酸", "未知提取物")
    ]
    raw = _raw(
        groups=[
            {"key": "essential", "verdict": "", "summary": "", "items": []},
            {"key": "conditionally_essential", "verdict": "", "summary": "", "items": []},
            {"key": "beneficial", "verdict": "", "summary": "", "items": items},
            {"key": "other", "verdict": "", "summary": "", "items": []},
        ]
    )
    content, _ = ai.sanitize(raw, data)
    beneficial = content["groups"][2]
    assert len(beneficial["items"]) == ai.MAX_ITEMS_PER_GROUP
    assert "未知提取物" not in [i["name"] for i in beneficial["items"]]
    # other 没有记录时 items 为空数组
    assert content["groups"][3]["items"] == []


def test_sanitize_without_goal_all_unknown(db, monkeypatch):
    monkeypatch.setattr(facts, "goal_info", lambda *a, **k: {"effective": None, "saved": None})
    _record(db, meal="lunch")
    data = facts.build_facts(db, _user(), YESTERDAY)
    content, _ = ai.sanitize(_raw(), data)
    assert all(i["level"] == "无法判断" and i["target"] is None for i in content["macro"]["items"])
    assert "目标" in content["summary"]


# ---------- 状态机 / 读接口 / 入口 ----------
def _ready_row(db, day=YESTERDAY, summary="热量基本达标，蛋白质偏少。", data_hash="old"):
    row = ReportRow(
        user_id=1,
        report_date=day,
        status=STATUS_READY,
        content={"summary": summary, "macro": {"items": []}, "groups": []},
        facts={},
        data_hash=data_hash,
        generated_at=service._now(),
        attempts=1,
    )
    db.add(row)
    db.commit()
    return row


def test_generate_and_read_flow_with_mock_ai(db, monkeypatch):
    monkeypatch.setattr(service, "today_local", lambda: TODAY)
    monkeypatch.setattr(facts, "goal_info", lambda *a, **k: _goal())
    _record(db, meal="breakfast", extra={"Ca": 50})
    user = _user()

    # 没记录的日子不能生成
    with pytest.raises(AppError) as exc:
        service.generate(db, user, date(2026, 12, 28))
    assert exc.value.status == 400
    # 今天不能生成
    with pytest.raises(AppError) as exc:
        service.generate(db, user, TODAY)
    assert exc.value.status == 400

    calls = {"n": 0}

    def fake_generate_report(facts_data, model_name=None):
        calls["n"] += 1
        content, warnings = ai.sanitize(_raw(), facts_data)
        return content, {"model": "fake", "prompt_version": ai.PROMPT_ID, "elapsed_ms": 5, "warnings": warnings}

    monkeypatch.setattr(ai, "generate_report", fake_generate_report)
    first = service.generate(db, user, YESTERDAY)
    assert first["status"] == STATUS_READY
    assert first["unread"] is True
    assert first["stale"] is False
    assert first["report"]["summary"]
    assert service.generate(db, user, YESTERDAY)["status"] == STATUS_READY
    assert calls["n"] == 1  # 同日复用，不重复调模型

    viewed = service.mark_viewed(db, user, YESTERDAY)
    assert viewed["unread"] is False
    assert calls["n"] == 1
    assert len(service.read(db, user, YESTERDAY)["report"]["macro"]["items"]) == 4

    # 记录变了 → stale
    _record(db, meal="dinner", name="鸡胸肉", energy=200, protein=30, fat=3, carb=0)
    assert service.read(db, user, YESTERDAY)["stale"] is True
    # 重新生成后恢复
    refreshed = service.generate(db, user, YESTERDAY, force=True)
    assert refreshed["stale"] is False and refreshed["unread"] is True
    assert calls["n"] == 2


def test_generate_failure_marks_failed_and_can_retry(db, monkeypatch):
    monkeypatch.setattr(service, "today_local", lambda: TODAY)
    monkeypatch.setattr(facts, "goal_info", lambda *a, **k: _goal())
    _record(db)
    user = _user()

    def boom(*a, **k):
        raise AIServiceError("模型超时")

    monkeypatch.setattr(ai, "generate_report", boom)
    with pytest.raises(AppError) as exc:
        service.generate(db, user, YESTERDAY)
    assert exc.value.status == 502
    payload = service.read(db, user, YESTERDAY)
    assert payload["status"] == STATUS_FAILED
    assert payload["error"]["code"] == "AI_FAILED"
    row = db.query(ReportRow).filter_by(user_id=1, report_date=YESTERDAY).first()
    assert row.attempts == 1


def test_generate_conflict_while_fresh_generating(db, monkeypatch):
    monkeypatch.setattr(service, "today_local", lambda: TODAY)
    monkeypatch.setattr(facts, "goal_info", lambda *a, **k: _goal())
    _record(db)
    db.add(ReportRow(
        user_id=1, report_date=YESTERDAY, status=STATUS_GENERATING, facts={}, attempts=1,
        updated_at=datetime.now(),
    ))
    db.commit()
    with pytest.raises(AppError) as exc:
        service.generate(db, _user(), YESTERDAY)
    assert exc.value.status == 409
    # 卡死超 5 分钟允许重试
    row = db.query(ReportRow).first()
    row.updated_at = datetime.now() - timedelta(minutes=10)
    db.commit()
    monkeypatch.setattr(ai, "generate_report", lambda f, model_name=None: (
        ai.sanitize(_raw(), f)[0], {"model": "fake", "prompt_version": ai.PROMPT_ID, "elapsed_ms": 1, "warnings": []}
    ))
    assert service.generate(db, _user(), YESTERDAY)["status"] == STATUS_READY


def test_entry_states(db, monkeypatch):
    monkeypatch.setattr(service, "today_local", lambda: TODAY)
    monkeypatch.setattr(facts, "goal_info", lambda *a, **k: _goal())
    user = _user()
    # 无记录
    assert service.entry(db, user)["subtitle"] == "昨天没有饮食记录"
    assert service.entry(db, user)["has_record"] is False
    # 有记录未生成
    _record(db, meal="breakfast", energy=520, extra={"Ca": 40})
    e = service.entry(db, user)
    assert e["status"] == "none" and e["has_record"] is True
    assert "01:00" in e["subtitle"]
    # ready 未读
    row = _ready_row(db, summary="热量基本达标，蛋白质偏少。", data_hash=service.data_hash(facts.build_facts(db, user, YESTERDAY)))
    e = service.entry(db, user)
    assert e["status"] == STATUS_READY and e["unread"] is True
    assert "12月29日" in e["subtitle"] and "520 kcal" in e["subtitle"] and "蛋白质偏少" in e["subtitle"]
    service.mark_viewed(db, user, YESTERDAY)
    assert service.entry(db, user)["unread"] is False
    # failed
    row.status = STATUS_FAILED
    db.commit()
    assert "失败" in service.entry(db, user)["subtitle"]


def test_generate_due_skips_and_isolates_failures(db, monkeypatch):
    monkeypatch.setattr(service, "today_local", lambda: TODAY)
    monkeypatch.setattr(facts, "goal_info", lambda *a, **k: _goal())
    from config import settings
    monkeypatch.setattr(settings, "diet_report_auto_enabled", True)
    monkeypatch.setattr(settings, "diet_report_max_attempts", 3)

    active = User(id=1, username="u1", password_hash="x", display_name="甲", status="启用", role="普通用户", gender="女", age=28)
    inactive = User(id=2, username="u2", password_hash="x", display_name="乙", status="停用", role="普通用户")
    no_record = User(id=3, username="u3", password_hash="x", display_name="丙", status="启用", role="普通用户")
    db.add_all([active, inactive, no_record])
    db.commit()
    _record(db, user_id=1, meal="lunch")

    monkeypatch.setattr(ai, "generate_report", lambda f, model_name=None: (
        ai.sanitize(_raw(), f)[0], {"model": "fake", "prompt_version": ai.PROMPT_ID, "elapsed_ms": 1, "warnings": []}
    ))
    res = service.generate_due(db, YESTERDAY)
    assert res["generated"] == 1
    row = db.query(ReportRow).filter_by(user_id=1, report_date=YESTERDAY).first()
    assert row.status == STATUS_READY
    # 二次扫描跳过已 ready
    assert service.generate_due(db, YESTERDAY)["generated"] == 0

    # 开关关闭时不跑
    row.status = STATUS_FAILED
    row.attempts = 1
    db.commit()
    monkeypatch.setattr(settings, "diet_report_auto_enabled", False)
    assert service.generate_due(db, YESTERDAY)["generated"] == 0
    # 失败达上限跳过
    monkeypatch.setattr(settings, "diet_report_auto_enabled", True)
    row.attempts = 3
    db.commit()
    assert service.generate_due(db, YESTERDAY)["generated"] == 0


# ---------- 接口 / 页面 / 注册表 / 提示词 / 迁移 ----------
def test_timezone_aware_datetimes_in_reuse_and_stale_checks():
    now_aware = datetime.now(timezone.utc)
    assert service._since(now_aware - timedelta(seconds=20)).total_seconds() < 60
    assert service._since(datetime.now() - timedelta(seconds=20)).total_seconds() < 60
    assert service._is_stale_generating(SimpleNamespace(updated_at=now_aware - timedelta(minutes=1))) is False
    assert service._is_stale_generating(SimpleNamespace(updated_at=now_aware - timedelta(minutes=10))) is True


def test_api_routes_and_auth(db, monkeypatch):
    from fastapi.testclient import TestClient
    from app.core.deps import get_current_user
    from main import app
    from database import get_db

    paths = app.openapi()["paths"]
    assert "/api/diet/report" in paths
    assert "get" in paths["/api/diet/report"]
    assert {"post"} <= set(paths["/api/diet/report/regenerate"])
    assert {"post"} <= set(paths["/api/diet/report/viewed"])
    assert "/diet/report" in paths

    app.dependency_overrides[get_db] = lambda: db
    try:
        with TestClient(app) as client:
            assert client.get("/api/diet/report").status_code in (401, 403)
            assert client.post("/api/diet/report/regenerate", json={"date": "2026-12-29"}).status_code in (401, 403)
            assert client.post("/api/diet/report/viewed", json={}).status_code in (401, 403)
    finally:
        app.dependency_overrides.clear()


def test_api_read_and_regenerate_with_override(db, monkeypatch):
    from fastapi.testclient import TestClient
    from app.core.deps import get_current_user
    from main import app
    from database import get_db

    user = _user()
    monkeypatch.setattr(service, "today_local", lambda: TODAY)
    monkeypatch.setattr(facts, "goal_info", lambda *a, **k: _goal())
    _record(db, meal="lunch")
    monkeypatch.setattr(ai, "generate_report", lambda f, model_name=None: (
        ai.sanitize(_raw(), f)[0], {"model": "fake", "prompt_version": ai.PROMPT_ID, "elapsed_ms": 1, "warnings": []}
    ))
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        with TestClient(app) as client:
            r = client.get(f"/api/diet/report?date={YESTERDAY.isoformat()}")
            assert r.status_code == 200
            body = r.json()
            assert body["status"] == "none" and body["facts_summary"]["has_record"] is True
            assert body["report"] is None

            r = client.post("/api/diet/report/regenerate", json={"date": YESTERDAY.isoformat()})
            assert r.status_code == 200
            body = r.json()
            assert body["status"] == "ready" and body["unread"] is True

            r = client.post("/api/diet/report/viewed", json={"date": YESTERDAY.isoformat()})
            assert r.status_code == 200 and r.json()["unread"] is False

            # 今天及未来不能生成（400）
            future = (TODAY + timedelta(days=1)).isoformat()
            r = client.post("/api/diet/report/regenerate", json={"date": future})
            assert r.status_code == 400
            assert r.json()["error"] == "只能生成昨天及更早的饮食报告"

            # 非 JSON 的页面路由存在（页面模板内容在下方模板基线中校验）
            assert "/diet/report" in app.openapi()["paths"]
    finally:
        app.dependency_overrides.clear()


def test_ai_feature_scheduler_prompt_and_migration():
    assert "diet.daily_report" in FEATURES
    assert {"text", "structured_output"} <= FEATURES["diet.daily_report"]["required"]
    assert "diet_daily_report.v2" in prompt_loader.PROMPTS
    text = prompt_loader.load_system_prompt(
        "diet_daily_report.v2", report_date="2026-12-29", weekday="周二", gender_label="女"
    )
    assert "不超过 50 字" in text
    assert "预防" in text  # 明确禁用功效承诺

    from app.modules.system.scheduler.registry import REGISTRY
    assert "diet_report.daily" in REGISTRY
    job = REGISTRY["diet_report.daily"]
    assert job.default_trigger_type == "cron" and job.default_trigger_expr == "0 1 * * *"
    assert job.lock_scope == "diet_report"
    assert "diet_report.scan" in REGISTRY

    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    sql = (root / "scripts" / "migrations" / "20261249_diet_daily_reports.sql").read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS diet_daily_reports" in sql
    assert "COMMENT ON TABLE diet_daily_reports" in sql
    assert "ADD COLUMN IF NOT EXISTS extra_nutrients" in sql
    assert "COMMENT ON COLUMN diet_records.extra_nutrients" in sql
    # 桌面与手机模板均存在并引用资源
    desktop = (root / "app" / "templates" / "diet" / "report.html").read_text(encoding="utf-8")
    mobile = (root / "app" / "templates" / "mobile" / "diet" / "report.html").read_text(encoding="utf-8")
    assert "/static/js/diet_report.js" in desktop and "/static/js/diet_report.js" in mobile
    assert "/static/css/pages/diet_report.css" in desktop
    assert "/static/mobile/css/pages/diet_report.css" in mobile
    # 饮食页入口注入
    diet_tpl = (root / "app" / "templates" / "diet" / "index.html").read_text(encoding="utf-8")
    mdiet_tpl = (root / "app" / "templates" / "mobile" / "diet" / "index.html").read_text(encoding="utf-8")
    assert "report-entry" in diet_tpl and "diet_report_entry" in diet_tpl
    assert "report-entry" in mdiet_tpl and "diet_report_entry" in mdiet_tpl