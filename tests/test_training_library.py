"""健身动作库（training_library）：种子、CRUD/归属、筛选、AI 读写工具与页面接入。"""
import asyncio
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.exceptions import AppError
from app.core.templating import NAV_GROUPS, templates
from app.modules.agent.tools import action_definitions, catalog, definitions
from app.modules.agent.tools import training_library as library_tools
from app.modules.agent.tools import training_library_actions as action_tools
from app.modules.auth import service as auth_service
from app.modules.auth.models import User
from app.modules.knowledge import source as kb_source
from app.modules.profile.service import delete_account
from app.modules.training_library import service as library_service
from app.modules.training_library.models import (
    BODY_PARTS,
    CATEGORIES,
    MOVEMENT_PATTERNS,
    TrainingLibraryItem,
)
from app.modules.training_library.schemas import TrainingLibraryCreate, TrainingLibraryUpdate
from app.modules.training_library.seed_data import INITIAL_EXERCISES

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "scripts" / "migrations" / "20261222_training_library.sql"
FULL_MIGRATION = ROOT / "scripts" / "migrations" / "20261222_training_library_full_seed.sql"
SEED_COUNT = 1324


class _SessionCtx:
    """把测试 session 包成 with 上下文，避免工具内部关闭共享会话。"""

    def __init__(self, session):
        self.session = session

    def __enter__(self):
        return self.session

    def __exit__(self, exc_type, exc, tb):
        return False


def _user(db, username: str, role: str = "普通用户") -> User:
    row = User(username=username, password_hash="x", display_name=username, role=role)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _ctx(db, monkeypatch):
    monkeypatch.setattr(library_tools, "SessionLocal", lambda: _SessionCtx(db))
    monkeypatch.setattr(action_tools, "SessionLocal", lambda: _SessionCtx(db))


def test_seed_data_complete_and_exercise_kb_removed():
    assert len(INITIAL_EXERCISES) == SEED_COUNT
    names = [item["name"] for item in INITIAL_EXERCISES]
    assert len(set(names)) == SEED_COUNT
    assert {"杠铃卧推", "引体向上", "杠铃深蹲", "臀推与臀桥", "平板支撑", "泡沫轴放松"} <= set(names)
    for item in INITIAL_EXERCISES:
        assert item["category"] in CATEGORIES, item
        assert item["body_part"] in BODY_PARTS, item
        assert item["movement_pattern"] in ("", *MOVEMENT_PATTERNS), item
        assert item["steps"] and item["equipment"], item["name"]
        assert len(item["name"]) <= 100 and len(item["alias"]) <= 160, item["name"]
        assert len(item["target_muscles"]) <= 255 and len(item["equipment"]) <= 160, item["name"]
        assert len(item["steps"]) <= 5000, item["name"]
    # 前 45 条精编动作保留关键要点等内容
    assert all(item["cues"] for item in INITIAL_EXERCISES[:45])
    assert {item["category"] for item in INITIAL_EXERCISES} == set(CATEGORIES)
    assert {item["body_part"] for item in INITIAL_EXERCISES} == set(BODY_PARTS)
    # 每条动作至少能命中一个标准器械类型，供页面按器械类型筛选
    assert set(library_service.EQUIPMENT_TYPES) == set(library_service.EQUIPMENT_TYPE_ALIASES)
    for item in INITIAL_EXERCISES:
        covered = any(
            alias in item["equipment"]
            for equipment_type in library_service.EQUIPMENT_TYPES
            for alias in library_service.EQUIPMENT_TYPE_ALIASES[equipment_type]
        )
        assert covered, (item["name"], item["equipment"])
    # 初始动作库已从内置知识库源目录移除
    assert not (kb_source.KNOWLEDGE_ROOT / "exercise_library").exists()
    assert "exercise_library" not in {p.name for p in kb_source.iter_kb_dirs(kb_source.KNOWLEDGE_ROOT)}


def test_seed_for_user_is_idempotent_and_enabled(db):
    user = _user(db, "seed_user")
    assert library_service.seed_for_user(db, user.id) == SEED_COUNT
    assert library_service.seed_for_user(db, user.id) == 0
    rows = db.query(TrainingLibraryItem).filter_by(user_id=user.id).all()
    assert len(rows) == SEED_COUNT
    assert all(row.enabled is True for row in rows)
    assert all(row.source == "initial" for row in rows)


def test_create_user_seeds_initial_library(db):
    user = auth_service.create_user(db, "new_member", "secret123", "新成员")
    rows = db.query(TrainingLibraryItem).filter_by(user_id=user.id).all()
    assert len(rows) == len(INITIAL_EXERCISES)
    assert rows[0].source == "initial"


def test_purge_account_removes_training_library(db):
    user = auth_service.create_user(db, "purge_member", "secret123", "待注销")
    db.refresh(user)
    assert db.query(TrainingLibraryItem).filter_by(user_id=user.id).count() == len(INITIAL_EXERCISES)
    delete_account(db, user, "purge", "secret123")
    assert db.query(TrainingLibraryItem).filter_by(user_id=user.id).count() == 0
    assert db.get(User, user.id) is None


def test_crud_ownership_filters_and_defaults(db):
    a = _user(db, "owner_a")
    b = _user(db, "owner_b")
    created = library_service.create_item(
        db,
        a.id,
        TrainingLibraryCreate(
            name="  六角杠铃硬拉  ",
            alias=" Trap Bar Deadlift ",
            category="力量",
            body_part="下肢",
            movement_pattern="髋主导",
            target_muscles="臀大肌、股四头肌、腘绳肌",
            equipment="六角杠铃",
            steps="站进杠内，屈髋屈膝握把手，站起。",
            cues="脊柱中立，脚掌均匀发力。",
            common_mistakes="起点塌腰。",
            alternatives="传统硬拉、壶铃硬拉。",
            notes="   ",
        ),
    )
    assert created["name"] == "六角杠铃硬拉"
    assert created["alias"] == "Trap Bar Deadlift"
    assert created["enabled"] is True
    assert created["source"] == "user"
    assert created["notes"] == ""

    with pytest.raises(AppError) as exc:
        library_service.create_item(
            db, a.id, TrainingLibraryCreate(name="六角杠铃硬拉", body_part="下肢")
        )
    assert exc.value.status == 409

    # 其他用户看不到、改不了、删不掉
    with pytest.raises(AppError) as exc:
        library_service.get_item(db, b.id, created["id"])
    assert exc.value.status == 404
    with pytest.raises(AppError) as exc:
        library_service.update_item(db, b.id, created["id"], TrainingLibraryUpdate(enabled=False))
    assert exc.value.status == 404
    with pytest.raises(AppError) as exc:
        library_service.delete_item(db, b.id, created["id"])
    assert exc.value.status == 404

    updated = library_service.update_item(
        db, a.id, created["id"], TrainingLibraryUpdate(enabled=False, cues="先吸气收紧核心。")
    )
    assert updated["enabled"] is False
    assert updated["name"] == "六角杠铃硬拉"
    assert updated["cues"] == "先吸气收紧核心。"

    # 筛选：关键词、部位、分类、状态、器械
    seed_other = _user(db, "owner_c")
    library_service.seed_for_user(db, seed_other.id)
    chest = library_service.list_items(db, seed_other.id, body_part="胸")
    assert chest["total"] >= 6
    assert all(item["body_part"] == "胸" for item in chest["list"])
    stretch = library_service.list_items(db, seed_other.id, category="拉伸与灵活性")
    assert stretch["total"] == 76
    cardio = library_service.list_items(db, seed_other.id, category="有氧")
    assert cardio["total"] == 31 and all(item["category"] == "有氧" for item in cardio["list"])
    neck = library_service.list_items(db, seed_other.id, body_part="颈部")
    assert neck["total"] == 2 and all(item["body_part"] == "颈部" for item in neck["list"])
    # 分页：每页 50 条时共 27 页，第二页与第一页不重复，total 始终为全量
    first_page = library_service.list_items(db, seed_other.id, page=1, page_size=50)
    second_page = library_service.list_items(db, seed_other.id, page=2, page_size=50)
    assert first_page["total"] == SEED_COUNT and first_page["pages"] == 27
    assert len(first_page["list"]) == 50 and len(second_page["list"]) == 50
    assert not ({i["id"] for i in first_page["list"]} & {i["id"] for i in second_page["list"]})
    assert first_page["counts"] == {"total": SEED_COUNT, "enabled": SEED_COUNT, "disabled": 0}
    keyword = library_service.list_items(db, seed_other.id, q="卧推")
    assert keyword["total"] >= 2
    assert all("卧推" in item["name"] for item in keyword["list"])
    assert library_service.list_items(db, seed_other.id, q="%")["total"] == 0
    assert library_service.list_items(db, seed_other.id, enabled=False)["total"] == 0
    assert library_service.list_items(db, seed_other.id, equipment="壶铃")["total"] == 44
    # 器械类型筛选：标准类型展开别名，能同时命中数据集标准值与传统精编描述
    options = library_service.list_items(db, seed_other.id, page_size=1)["options"]
    assert options["equipment_types"] == list(library_service.EQUIPMENT_TYPES)
    fixed = library_service.list_items(db, seed_other.id, equipment="固定器械")
    assert fixed["total"] == 90
    fixed_names = {item["name"] for item in fixed["list"]}
    assert {"器械推胸", "高位下拉", "腿举", "坐姿划船与胸托划船"} <= fixed_names
    cable = library_service.list_items(db, seed_other.id, equipment="绳索")
    assert cable["total"] == 167
    assert {"直臂下压", "面拉", "绳索下压"} <= {item["name"] for item in cable["list"]}
    band = library_service.list_items(db, seed_other.id, equipment="弹力带")
    assert band["total"] == 63
    assert library_service.list_items(db, seed_other.id, equipment="不存在的器械")["total"] == 0
    assert library_service.list_items(db, seed_other.id, equipment="%")["total"] == 0
    # 器械类型多选：多个值取并集（OR），重复值去重，单字符串保持兼容
    dumbbell = library_service.list_items(db, seed_other.id, equipment="哑铃")
    barbell = library_service.list_items(db, seed_other.id, equipment="杠铃")
    assert dumbbell["total"] == 301 and barbell["total"] == 157
    both = library_service.list_items(db, seed_other.id, equipment=["哑铃", "杠铃"])
    assert both["total"] == 453
    assert both["total"] > max(dumbbell["total"], barbell["total"])
    mixed = library_service.list_items(db, seed_other.id, equipment=["固定器械", "绳索"])
    assert mixed["total"] == 256
    assert library_service.list_items(
        db, seed_other.id, equipment=["哑铃", "哑铃", " ", ""]
    )["total"] == 301
    # 多选允许关键词与标准类型混用；超过 50 项或单项超过 80 字返回 400
    assert library_service.list_items(db, seed_other.id, equipment=["门框", "战绳"])["total"] == 2
    with pytest.raises(AppError) as exc:
        library_service.list_items(db, seed_other.id, equipment=["哑铃"] * 51)
    assert exc.value.status == 400
    with pytest.raises(AppError) as exc:
        library_service.list_items(db, seed_other.id, equipment=["器" * 81])
    assert exc.value.status == 400

    # 重名修改（改成自己已有另一个动作的名字）409
    second = library_service.create_item(
        db, a.id, TrainingLibraryCreate(name="辅助动作", body_part="核心")
    )
    with pytest.raises(AppError) as exc:
        library_service.update_item(db, a.id, second["id"], TrainingLibraryUpdate(name="六角杠铃硬拉"))
    assert exc.value.status == 409

    # 更新时校验非法筛选 / 非法字段
    with pytest.raises(AppError) as exc:
        library_service.list_items(db, a.id, body_part="不存在")
    assert exc.value.status == 400
    with pytest.raises(ValidationError):
        TrainingLibraryCreate(name="坏分类", category="不存在", body_part="胸")
    with pytest.raises(ValidationError):
        TrainingLibraryCreate(name="坏部位", category="力量", body_part="不存在")
    accepted = TrainingLibraryCreate(name="颈部测试动作", category="有氧", body_part="颈部")
    assert accepted.category == "有氧" and accepted.body_part == "颈部"
    with pytest.raises(ValidationError):
        TrainingLibraryUpdate()
    with pytest.raises(ValidationError):
        TrainingLibraryUpdate(name=None)

    deleted = library_service.delete_item(db, a.id, created["id"])
    assert deleted == {"ok": True, "deleted_id": created["id"]}
    with pytest.raises(AppError) as exc:
        library_service.get_item(db, a.id, created["id"])
    assert exc.value.status == 404


def test_ai_tools_read_scope_and_write_flow(db, monkeypatch):
    _ctx(db, monkeypatch)
    a = _user(db, "ai_a")
    b = _user(db, "ai_b")
    library_service.seed_for_user(db, a.id)

    def run(tool, payload, uid=a.id):
        return asyncio.run(tool.ainvoke(payload, config={"configurable": {"user_id": uid}}))

    # 读：默认只返回启用项；按部位 / 关键词 / 条数过滤
    chest = run(library_tools.get_training_library, {"body_part": "胸", "limit": 3})
    assert chest["ok"] is True and chest["count"] == 3 and chest["enabled_only"] is True
    assert all(item["body_part"] == "胸" and item["enabled"] for item in chest["items"])
    assert "steps" in chest["items"][0] and "cues" in chest["items"][0]
    keyword = run(library_tools.get_training_library, {"keyword": "卧推"})
    assert keyword["ok"] is True and keyword["count"] >= 2
    invalid = run(library_tools.get_training_library, {"body_part": "不存在"})
    assert invalid["ok"] is False and invalid["status"] == "invalid"

    # 其他用户读不到 A 的动作
    empty_b = run(library_tools.get_training_library, {}, uid=b.id)
    assert empty_b["ok"] is True and empty_b["count"] == 0 and empty_b["total"] == 0

    target = next(item for item in keyword["items"] if item["name"] == "杠铃卧推")
    # 停用后默认读不到，include_disabled=true 才可见
    off = run(action_tools.update_training_library_item_tool, {"item_id": target["id"], "enabled": False})
    assert off["ok"] is True and off["status"] == "updated" and off["changed"] == ["enabled"]
    assert off["item"]["enabled"] is False
    assert all(item["id"] != target["id"] for item in run(library_tools.get_training_library, {"keyword": "杠铃卧推"})["items"])
    shown = run(library_tools.get_training_library, {"keyword": "杠铃卧推", "include_disabled": True})
    assert any(item["id"] == target["id"] and item["enabled"] is False for item in shown["items"])
    assert run(library_tools.get_training_library, {"category": "拉伸与灵活性", "limit": 5})["count"] == 5
    fixed = run(library_tools.get_training_library, {"equipment": "固定器械", "limit": 5})
    assert fixed["ok"] is True and fixed["count"] == 5 and fixed["total"] == 90
    assert fixed["options"]["equipment_types"] == list(library_service.EQUIPMENT_TYPES)
    multi = run(library_tools.get_training_library, {"equipment": ["哑铃", "杠铃"], "include_disabled": True, "limit": 5})
    assert multi["ok"] is True and multi["count"] == 5 and multi["total"] == 453
    too_many = run(library_tools.get_training_library, {"equipment": ["哑铃"] * 51})
    assert too_many["ok"] is False and too_many["status"] == "invalid"

    # 写：新建（默认启用、source=ai），重名冲突
    created = run(
        action_tools.create_training_library_item_tool,
        {
            "name": "绳索面拉",
            "body_part": "肩",
            "movement_pattern": "水平拉",
            "target_muscles": "三角肌后束",
            "equipment": "龙门架",
            "cues": "拉到面部并外旋。",
            "enabled": True,
        },
    )
    assert created["ok"] is True and created["status"] == "created"
    assert created["item"]["source"] == "ai" and created["item"]["enabled"] is True
    item_id = created["item_id"]
    dup = run(action_tools.create_training_library_item_tool, {"name": "绳索面拉", "body_part": "肩"})
    assert dup["ok"] is False and dup["status"] == "conflict"

    # 更新只改传入字段；其他用户不可改 / 删
    edited = run(action_tools.update_training_library_item_tool, {"item_id": item_id, "notes": "轻重量控制"})
    assert edited["ok"] is True and edited["item"]["notes"] == "轻重量控制"
    assert edited["item"]["cues"] == "拉到面部并外旋。"
    forbidden = run(action_tools.update_training_library_item_tool, {"item_id": item_id, "notes": "越权"}, uid=b.id)
    assert forbidden["ok"] is False and forbidden["status"] == "not_found"
    forbidden_del = run(action_tools.delete_training_library_item_tool, {"item_id": item_id}, uid=b.id)
    assert forbidden_del["ok"] is False and forbidden_del["status"] == "not_found"

    # Pydantic 边界：拒绝多余字段（user_id）与空更新
    with pytest.raises(ValidationError):
        action_tools.create_training_library_item_tool.args_schema(
            name="越权动作", body_part="胸", user_id=999
        )
    with pytest.raises(ValidationError):
        action_tools.update_training_library_item_tool.args_schema(item_id=item_id)
    with pytest.raises(ValidationError):
        action_tools.delete_training_library_item_tool.args_schema(item_id=item_id, user_id=999)

    deleted = run(action_tools.delete_training_library_item_tool, {"item_id": item_id})
    assert deleted["ok"] is True and deleted["status"] == "deleted"
    assert run(library_tools.get_training_library, {"keyword": "绳索面拉"})["count"] == 0


def test_ai_tools_require_identity(db, monkeypatch):
    _ctx(db, monkeypatch)
    with pytest.raises(AppError):
        asyncio.run(library_tools.get_training_library.ainvoke({}, config={"configurable": {}}))
    with pytest.raises(AppError):
        asyncio.run(
            action_tools.create_training_library_item_tool.ainvoke(
                {"name": "无身份动作", "body_part": "胸"}, config={"configurable": {}}
            )
        )


def test_tool_registration_labels_and_prompt_v19():
    read_names = {getattr(t, "name", "") for t in definitions.ALL_TOOLS}
    action_names = {getattr(t, "name", "") for t in action_definitions.ACTION_TOOLS}
    assert "get_training_library" in read_names
    assert {"create_training_library_item", "update_training_library_item", "delete_training_library_item"} <= action_names
    assert "get_training_library" not in action_names
    assert catalog.TOOL_LABELS["get_training_library"] == "查询健身动作库"
    assert catalog.TOOL_LABELS["delete_training_library_item"] == "删除动作库动作"

    from app.ai.prompts import loader
    from app.modules.agent import service as agent_service
    from app.modules.agent.graph import AGENT_CHAT_PROMPT_ID

    assert AGENT_CHAT_PROMPT_ID == "agent_chat.v19"
    assert loader.PROMPTS[AGENT_CHAT_PROMPT_ID] == "agent_chat_v19.txt"
    assert "agent_chat.v18" not in loader.PROMPTS
    assert agent_service.BASE_TOOL_LABELS["update_training_library_item"] == "修改动作库动作"
    prompt_text = (ROOT / "app" / "ai" / "prompts" / "agent_chat_v19.txt").read_text(encoding="utf-8")
    assert "健身动作库：排计划前先查，管理动作先确认" in prompt_text
    assert "get_training_library" in prompt_text


def test_migration_sql_contents():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS training_library" in sql
    assert "enabled          boolean      NOT NULL DEFAULT true" in sql
    assert "COMMENT ON TABLE training_library" in sql
    assert "ON CONFLICT (user_id, name) DO NOTHING" in sql
    assert "DELETE FROM knowledge_bases WHERE kb_key = 'exercise_library'" in sql
    assert "knowledge_grants - 'exercise_library'" in sql
    assert "get_training_library" in sql and "delete_training_library_item" in sql
    assert "'杠铃卧推'" in sql and "'泡沫轴放松'" in sql


def test_full_seed_migration_sql_contents():
    sql = FULL_MIGRATION.read_text(encoding="utf-8")
    assert "DROP CONSTRAINT IF EXISTS ck_training_library_category" in sql
    assert "CHECK (category IN ('力量', '有氧', '拉伸与灵活性'))" in sql
    assert "CHECK (body_part IN ('胸', '背', '肩', '手臂', '下肢', '臀部', '核心', '全身', '颈部'))" in sql
    assert "COMMENT ON COLUMN training_library.category" in sql
    assert "ON CONFLICT (user_id, name) DO NOTHING" in sql
    # 只为既有用户补齐新增的 1279 条，前 45 条精编动作保持不动
    assert sql.count("        ('") == SEED_COUNT - 45
    assert "'杠铃卧推'" not in sql
    assert "'3/4仰卧起坐'" in sql and "'手腕滚轴'" in sql


def test_templates_navigation_and_static_assets():
    for rel in (
        "training_library/index.html",
        "mobile/training_library/index.html",
        "mobile/profile/home.html",
    ):
        templates.env.get_template(rel)
    profile_group = next(g for g in NAV_GROUPS if g["key"] == "profile")
    assert profile_group["label"] == "个人信息与档案"
    entry = next(c for c in profile_group["children"] if c["key"] == "training_library")
    assert entry["url"] == "/training-library"
    assert entry["label"] == "健身动作库管理"

    hub = (ROOT / "app" / "templates" / "mobile" / "profile" / "home.html").read_text(encoding="utf-8")
    assert 'href="/training-library"' in hub and "健身动作库管理" in hub
    desktop = (ROOT / "app" / "templates" / "training_library" / "index.html").read_text(encoding="utf-8")
    assert "/static/css/pages/training_library.css" in desktop
    assert "/static/js/training_library.js" in desktop
    assert 'id="tlPager"' in desktop and 'id="tlLoadMore"' in desktop
    assert 'id="tlEquipment"' in desktop and 'id="tlEquipmentBtn"' in desktop and 'id="tlEquipmentMenu"' in desktop
    mobile = (ROOT / "app" / "templates" / "mobile" / "training_library" / "index.html").read_text(encoding="utf-8")
    assert "/static/mobile/css/pages/training_library.css" in mobile
    assert "/static/css/" not in mobile
    assert 'id="tlPager"' in mobile and 'id="tlLoadMore"' in mobile and 'id="tlEquipment"' in mobile
    assert 'id="tlEquipmentBtn"' in mobile and 'id="tlEquipmentMenu"' in mobile
    js = (ROOT / "app" / "static" / "js" / "training_library.js").read_text(encoding="utf-8")
    assert "page_size" in js and "state.pageSize" in js and "refreshLoaded" in js and "tlLoadMore" in js
    assert "equipment_types" in js and "tlEquipmentBtn" in js and "params.append('equipment'" in js
    mobile_css = (ROOT / "app" / "static" / "mobile" / "css" / "pages" / "training_library.css").read_text(encoding="utf-8")
    assert "repeat(2, minmax(0, 1fr))" in mobile_css
    for rel in (
        "app/static/js/training_library.js",
        "app/static/css/pages/training_library.css",
        "app/static/mobile/css/pages/training_library.css",
    ):
        assert (ROOT / rel).stat().st_size > 100
    assert "sh-static-v17" in (ROOT / "app/static/sw.js").read_text(encoding="utf-8")