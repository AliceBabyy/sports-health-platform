"""系统用户管理：列表筛选统计、新建校验、编辑与管理员保护、重置密码、彻底删除账号数据。"""
from datetime import date, datetime
from uuid import uuid4

import pytest

from app.core.access import ADMIN_ROLE, USER_ROLE
from app.core.exceptions import AppError
from app.core.security import hash_password, verify_password
from app.modules.agent.models import AgentConversation, AgentPersona, AgentPersonaVersion
from app.modules.auth.models import User
from app.modules.body.models import BodyBasicRecord
from app.modules.cycle.models import PeriodSetting
from app.modules.notes.models import Note
from app.modules.profile.models import HealthProfile
from app.modules.system.users import service
from app.modules.system.users.access_log import record_access
from app.modules.system.users.models import UserAccessLog
from app.modules.training.models import TrainingRecord, TrainingRecordItem


def _make_user(db, username, role=USER_ROLE, status="启用", password="secret123"):
    row = User(
        username=username,
        password_hash=hash_password(password),
        display_name=username,
        role=role,
        status=status,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _create_payload(**overrides):
    data = {
        "username": "newuser",
        "password": "secret123",
        "display_name": "新用户",
        "gender": "女",
        "age": 28,
        "role": USER_ROLE,
        "status": "启用",
    }
    data.update(overrides)
    return data


def test_create_list_search_filter_and_summary(db):
    admin = _make_user(db, "admin1", role=ADMIN_ROLE)
    created = service.create_user(db, _create_payload())
    assert created["username"] == "newuser"
    assert created["display_name"] == "新用户"
    assert created["role"] == USER_ROLE
    assert created["status"] == "启用"
    assert verify_password("secret123", db.get(User, created["id"]).password_hash)

    listed = service.list_users(db, current_user_id=admin.id)
    assert listed["total"] == 2
    assert listed["summary"] == {"total": 2, "active": 2, "disabled": 0, "admins": 1, "normal": 1}
    assert next(u for u in listed["list"] if u["id"] == admin.id)["is_self"] is True

    found = service.list_users(db, keyword="newu")
    assert [u["username"] for u in found["list"]] == ["newuser"]
    by_name = service.list_users(db, keyword="新用")
    assert [u["username"] for u in by_name["list"]] == ["newuser"]
    assert service.list_users(db, role=ADMIN_ROLE)["total"] == 1
    assert service.list_users(db, status="停用")["total"] == 0


def test_create_validation(db):
    _make_user(db, "admin1", role=ADMIN_ROLE)
    service.create_user(db, _create_payload())

    for overrides in (
        {"username": "newuser"},
        {"username": "ab"},
        {"username": "bad name"},
        {"password": "123"},
        {"password": "x" * 65},
        {"display_name": "   "},
        {"gender": "未知"},
        {"age": 0},
        {"age": 121},
        {"role": "超级管理员"},
        {"status": "冻结"},
    ):
        with pytest.raises(AppError):
            service.create_user(db, _create_payload(**overrides))

    # 清除可选项、创建管理员、明确停用
    other = service.create_user(db, _create_payload(
        username="boss", display_name="老板", gender=None, age=None,
        role=ADMIN_ROLE, status="停用",
    ))
    assert other["gender"] is None and other["age"] is None
    assert other["role"] == ADMIN_ROLE and other["status"] == "停用"

    with pytest.raises(AppError):
        service.list_users(db, role="bad")
    with pytest.raises(AppError):
        service.list_users(db, status="bad")


def test_update_and_admin_protection(db):
    admin = _make_user(db, "admin1", role=ADMIN_ROLE)
    normal = _make_user(db, "normal1")

    updated = service.update_user(db, admin, normal.id, {
        "display_name": "改名", "gender": "男", "age": 30,
        "role": ADMIN_ROLE, "status": "启用",
    })
    assert updated["display_name"] == "改名"
    assert updated["role"] == ADMIN_ROLE

    # 可把自己降级为普通用户（此时还剩 admin1）
    demoted = service.update_user(db, admin, normal.id, {
        "display_name": "改名", "gender": "男", "age": 30,
        "role": USER_ROLE, "status": "启用",
    })
    assert demoted["role"] == USER_ROLE

    # 自己不能降级、不能停用
    with pytest.raises(AppError):
        service.update_user(db, admin, admin.id, {
            "display_name": "管理员", "gender": None, "age": None,
            "role": USER_ROLE, "status": "启用",
        })
    with pytest.raises(AppError):
        service.update_user(db, admin, admin.id, {
            "display_name": "管理员", "gender": None, "age": None,
            "role": ADMIN_ROLE, "status": "停用",
        })
    with pytest.raises(AppError):
        service.set_status(db, admin, admin.id, "停用")

    # 编辑自己其他资料允许
    me = service.update_user(db, admin, admin.id, {
        "display_name": "管理员改名", "gender": "女", "age": 33,
        "role": ADMIN_ROLE, "status": "启用",
    })
    assert me["display_name"] == "管理员改名" and me["is_self"] is True

    # 启停普通用户
    stopped = service.set_status(db, admin, normal.id, "停用")
    assert stopped["status"] == "停用"
    started = service.set_status(db, admin, normal.id, "启用")
    assert started["status"] == "启用"

    with pytest.raises(AppError):
        service.update_user(db, admin, 99999, {
            "display_name": "x", "gender": None, "age": None,
            "role": USER_ROLE, "status": "启用",
        })


def test_reset_password(db):
    admin = _make_user(db, "admin1", role=ADMIN_ROLE)
    target = _make_user(db, "normal1")
    result = service.reset_password(db, target.id, "brandnew99")
    assert result["ok"] is True
    db.refresh(target)
    assert verify_password("brandnew99", target.password_hash)
    assert not verify_password("secret123", target.password_hash)

    with pytest.raises(AppError):
        service.reset_password(db, target.id, "123")
    with pytest.raises(AppError):
        service.reset_password(db, 99999, "brandnew99")
    assert admin.id != target.id


def test_delete_user_purges_related_data(db):
    admin = _make_user(db, "admin1", role=ADMIN_ROLE)
    target = _make_user(db, "target1")
    other = _make_user(db, "other1")

    for user in (target, other):
        db.add(BodyBasicRecord(user_id=user.id, record_date=date(2026, 1, 1)))
        db.add(PeriodSetting(user_id=user.id))
        plan = TrainingRecord(user_id=user.id, date=date(2026, 1, 1))
        plan.items.append(TrainingRecordItem(exercise_name="深蹲"))
        db.add(plan)
        db.add(Note(user_id=user.id, title="随笔", note_type="sticky", content="内容"))
        db.add(AgentConversation(user_id=user.id, thread_id=uuid4()))
        record_access(db, user.id, "login", method="POST", path="/login", status_code=303)
    persona = AgentPersona(
        scope="user", owner_user_id=target.id, persona_key="my_coach",
        name="我的教练", description="测试角色",
    )
    db.add(persona)
    db.flush()
    db.add(AgentPersonaVersion(
        persona_id=persona.id, version_no=1,
        definition={"schema_version": 1, "prompt": "你好"},
    ))
    db.commit()

    with pytest.raises(AppError):
        service.delete_user(db, admin, admin.id)

    result = service.delete_user(db, admin, target.id)
    assert result == {"ok": True, "deleted_user_id": target.id}
    assert db.get(User, target.id) is None
    for model in (BodyBasicRecord, PeriodSetting, TrainingRecord, Note, AgentConversation, UserAccessLog):
        assert db.query(model).filter_by(user_id=target.id).count() == 0
        if model is not UserAccessLog:
            assert db.query(model).filter_by(user_id=other.id).count() == 1
    assert db.query(UserAccessLog).filter_by(user_id=other.id).count() == 1
    assert db.query(TrainingRecordItem).count() == 1
    assert db.query(AgentPersona).filter_by(owner_user_id=target.id).count() == 0
    assert db.query(AgentPersonaVersion).filter_by(persona_id=persona.id).count() == 0
    assert db.get(User, other.id) is not None


def test_user_detail_aggregates_profile_traces_and_access(db):
    admin = _make_user(db, "admin1", role=ADMIN_ROLE)
    target = _make_user(db, "target1")
    other = _make_user(db, "other1")

    db.add(BodyBasicRecord(
        user_id=target.id, record_date=date(2026, 2, 1),
        height_cm=170, weight_kg=62.5, body_fat_pct=18.0,
    ))
    plan = TrainingRecord(user_id=target.id, date=date(2026, 2, 2), status="recorded", duration_s=1800, calories=220)
    plan.items.append(TrainingRecordItem(exercise_name="深蹲"))
    db.add(plan)
    db.add(Note(user_id=target.id, title="目标随笔", note_type="note", content="写下目标内容"))
    db.add(Note(user_id=target.id, title="便签内容", note_type="sticky", content="便签"))
    db.add(HealthProfile(
        user_id=target.id, set_id="s1", skill_key="profile_diet", aspect="diet",
        local_key="q1", label="每天吃什么？", answer="清淡为主",
        set_generated_at=datetime(2026, 2, 1, 10, 0, 0),
    ))
    db.add(AgentConversation(user_id=target.id, title="我的会话", thread_id=uuid4(), model_name="test-model"))
    db.add(Note(user_id=other.id, title="别人的随记", note_type="note", content="不应出现"))
    db.commit()

    record_access(db, target.id, "login_failed", method="POST", path="/login", status_code=401)
    record_access(db, target.id, "login", method="POST", path="/login", status_code=303)
    record_access(db, target.id, "page", method="GET", path="/body", status_code=200)
    record_access(db, target.id, "page", method="GET", path="/training", status_code=200)

    detail = service.get_user_detail(db, target.id, current_user_id=admin.id, log_page=1, log_page_size=2)
    assert detail["user"]["username"] == "target1"
    assert detail["summary"]["access_total"] == 4
    assert detail["summary"]["login_count"] == 1
    assert detail["summary"]["sport_total"] == 1
    assert detail["summary"]["notes_total"] == 2
    assert detail["access"]["login_failed_count"] == 1
    assert len(detail["access"]["logs"]) == 2
    assert detail["access"]["pages"] == 2
    assert detail["access"]["last_login"] is not None

    assert detail["body"]["counts"]["basic"] == 1
    assert detail["body"]["latest"]["basic"]["weight_kg"] == 62.5
    assert detail["sports"]["training"]["recorded"] == 1
    assert detail["sports"]["training"]["duration_s"] == 1800
    assert detail["sports"]["training"]["recent"][0]["summary"] == "深蹲"
    assert detail["notes"]["note_count"] == 1
    assert detail["notes"]["sticky_count"] == 1
    assert detail["health_profile"]["set_count"] == 1
    assert detail["health_profile"]["answered_count"] == 1
    assert detail["health_profile"]["sets"][0]["questions"][0]["answer"] == "清淡为主"
    assert detail["agent"]["conversation_count"] == 1
    assert detail["agent"]["conversations"][0]["title"] == "我的会话"
    assert any(e["kind"] == "access" for e in detail["timeline"])
    assert len(detail["timeline"]) <= 30

    page2 = service.get_user_detail(db, target.id, log_page=2, log_page_size=2)
    assert len(page2["access"]["logs"]) == 2
    assert page2["access"]["page"] == 2

    with pytest.raises(AppError):
        service.get_user_detail(db, 99999)