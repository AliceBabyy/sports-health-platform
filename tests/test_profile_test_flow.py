"""健康档案专项测试流程：测试会话、角色/技能下线收敛、重新测试整体替换与前端契约。"""
from pathlib import Path

import pytest

from app.core.exceptions import AppError
from app.core.security import hash_password
from app.modules.agent.models import AgentConversation
from app.modules.agent.profile_test import PROFILE_TEST_SOURCE, profile_test_scope, render_profile_test_block
from app.modules.auth.models import User
from app.modules.profile import service as profile_service
from app.modules.profile import test_sessions
from app.modules.profile.aspect_skills import PROFILE_SKILL_MAP

ROOT = Path(__file__).resolve().parents[1]


def _user(db, name="pt_user", gender="女") -> User:
    user = User(
        username=name,
        password_hash=hash_password("pass123456"),
        display_name="测试用户",
        gender=gender,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _questions(labels=None, aspects=None):
    labels = labels or ["工作日几点下班？", "平时运动频率？", "最近压力来自哪里？"]
    aspects = aspects or ["lifestyle"] * len(labels)
    return [
        {
            "key": f"q{i + 1}", "aspect": aspects[i], "label": label,
            "hint": "", "placeholder": "", "max_length": 200,
        }
        for i, label in enumerate(labels)
    ]


def test_create_test_conversation_binds_skill_and_reuses_empty(db):
    user = _user(db)
    row = test_sessions.create_test_conversation(db, user, "profile_lifestyle", "create")
    assert row.source == PROFILE_TEST_SOURCE
    assert row.profile_skill_key == "profile_lifestyle"
    assert row.profile_test_mode == "create"
    alias = PROFILE_SKILL_MAP["profile_lifestyle"]["slash_alias"]
    assert row.title == f"{alias}测试"

    # 同专项同模式的空会话直接复用，不堆出重复空会话
    again = test_sessions.create_test_conversation(db, user, "profile_lifestyle", "create")
    assert again.id == row.id
    # 换模式或换专项是新的测试会话
    retest = test_sessions.create_test_conversation(db, user, "profile_lifestyle", "retest")
    assert retest.id != row.id and retest.profile_test_mode == "retest"
    other = test_sessions.create_test_conversation(db, user, "profile_diet", "create")
    assert other.id != row.id and other.profile_skill_key == "profile_diet"

    # 已发过消息的空会话不再被复用
    from datetime import datetime
    row.last_message_at = datetime.now()
    db.commit()
    fresh = test_sessions.create_test_conversation(db, user, "profile_lifestyle", "create")
    assert fresh.id != row.id


def test_create_test_conversation_validates_skill_and_gender(db):
    male = _user(db, name="pt_male", gender="男")
    with pytest.raises(AppError) as exc:
        test_sessions.create_test_conversation(db, male, "not_a_skill", "create")
    assert exc.value.status == 400
    with pytest.raises(AppError) as exc:
        test_sessions.create_test_conversation(db, male, "profile_cycle", "create")
    assert exc.value.status == 403
    with pytest.raises(AppError) as exc:
        test_sessions.create_test_conversation(db, male, "profile_diet", "bad_mode")
    assert exc.value.status == 400


def test_get_test_conversation_checks_owner_and_source(db):
    owner = _user(db, name="pt_owner")
    other = _user(db, name="pt_other")
    row = test_sessions.create_test_conversation(db, owner, "profile_diet", "create")
    assert test_sessions.get_test_conversation(db, owner.id, row.id).id == row.id
    with pytest.raises(AppError) as exc:
        test_sessions.get_test_conversation(db, other.id, row.id)
    assert exc.value.status == 404

    normal = AgentConversation(user_id=owner.id, thread_id=__import__("uuid").uuid4(), title="普通会话")
    db.add(normal)
    db.commit()
    with pytest.raises(AppError):
        test_sessions.get_test_conversation(db, owner.id, normal.id)


def test_profile_test_scope_grants_only_ask_save_and_current_skill():
    scope = profile_test_scope("profile_diet", "retest")
    assert scope.key == "profile_test"
    assert scope.mode == "retest"
    assert scope.tool_grants == frozenset({"ask_user", "save_health_profile_aspect"})
    assert scope.skill_grants == frozenset({"profile_diet"})
    assert scope.knowledge_grants == frozenset()
    block = render_profile_test_block(scope)
    assert "重新测试（清空整套重新测）" in block
    assert "饮食档案" in block
    assert "首次测试填写" in render_profile_test_block(profile_test_scope("profile_diet", "create"))


def test_retest_save_replaces_whole_aspect(db):
    user = _user(db)
    first = profile_service.save_health_profile_aspect(
        db, user.id, "profile_lifestyle", _questions(), {"q1": "18:30 下班", "q2": "每周三次"},
    )
    assert first["status"] == "created"
    old_set_id = first["set_id"]

    replaced = profile_service.save_health_profile_aspect(
        db, user.id, "profile_lifestyle",
        _questions(["新的第一题？", "新的第二题？", "新的第三题？"]),
        {"q1": "新答案一", "q2": "新答案二", "q3": "新答案三"},
        replace=True,
    )
    assert replaced["status"] == "replaced"
    assert replaced["set_id"] != old_set_id
    assert replaced["question_count"] == 3
    view = profile_service.get_health_profile(db, user.id)
    sets = [s for s in view.sets if s["skill_key"] == "profile_lifestyle"]
    assert len(sets) == 1 and sets[0]["set_id"] == replaced["set_id"]
    assert [q["label"] for q in sets[0]["questions"]] == ["新的第一题？", "新的第二题？", "新的第三题？"]
    # 其他专项不受影响
    profile_service.save_health_profile_aspect(
        db, user.id, "profile_diet", _questions(aspects=["diet"] * 3), {"q1": "外卖"},
    )
    profile_service.save_health_profile_aspect(
        db, user.id, "profile_lifestyle", _questions(), {"q1": "仅一项"}, replace=True,
    )
    diet_sets = [s for s in profile_service.get_health_profile(db, user.id).sets if s["skill_key"] == "profile_diet"]
    assert len(diet_sets) == 1


def test_profile_test_frontend_contract():
    desktop_hp = (ROOT / "app/templates/profile/health_profile.html").read_text(encoding="utf-8")
    mobile_hp = (ROOT / "app/templates/mobile/profile/health_profile.html").read_text(encoding="utf-8")
    for html in (desktop_hp, mobile_hp):
        assert 'data-action="test"' in html and "测试并填写" in html
        assert 'data-action="open">手动填写' in html
        assert 'id="hpRetest"' in html and "重新测试" in html
        assert "health_profile.js?v=20261226a" in html

    hp_js = (ROOT / "app/static/js/health_profile.js").read_text(encoding="utf-8")
    assert "/api/profile/health-profile/test-sessions" in hp_js
    assert "mode: mode" in hp_js and "'retest'" in hp_js

    # 手机端：入口从「我的」迁到首页底部；返回 fallback 指向首页
    body_home = (ROOT / "app/templates/mobile/body/index.html").read_text(encoding="utf-8")
    assert 'class="home-entry-row health-entry-row"' in body_home
    assert 'href="/profile/health-profile"' in body_home
    me_home = (ROOT / "app/templates/mobile/profile/home.html").read_text(encoding="utf-8")
    assert "/profile/health-profile" not in me_home
    assert "me-quick is-single" in me_home
    mobile_app_js = (ROOT / "app/static/mobile/js/app.js").read_text(encoding="utf-8")
    assert "'/profile/health-profile': '/body'" in mobile_app_js

    # 答题页：桌面与手机两套模板 + 共用脚本（无底部输入框，只渲染 ask_user 卡片）
    for rel, css in (
        ("app/templates/profile/health_test.html", "/static/css/pages/health_test.css"),
        ("app/templates/mobile/profile/health_test.html", "/static/mobile/css/pages/health_test.css"),
    ):
        html = (ROOT / rel).read_text(encoding="utf-8")
        assert 'id="quizApp"' in html and 'id="quizBody"' in html
        assert "/static/js/health_test.js" in html
        assert css in html
        assert "test_conversation_id" in html and "test_slash_alias" in html
        assert (ROOT / "app" / css.lstrip("/")).exists()

    quiz_js = (ROOT / "app/static/js/health_test.js").read_text(encoding="utf-8")
    assert "/ask-update" in quiz_js
    assert "skip_ask" in quiz_js
    assert "save_health_profile_aspect" in quiz_js
    assert "'/' + slashAlias" in quiz_js
    assert "/api/profile/health-profile/test-sessions" in quiz_js

    mobile_quiz_css = (ROOT / "app/static/mobile/css/pages/health_test.css").read_text(encoding="utf-8")
    assert 'body[data-active="health_profile_test"] .m-topbar' in mobile_quiz_css
    assert 'body[data-active="health_profile_test"] .bottom-tabs' in mobile_quiz_css

    # 路由：测试会话接口与答题页均已注册
    profile_api = (ROOT / "app/modules/profile/router_api.py").read_text(encoding="utf-8")
    assert '"/health-profile/test-sessions"' in profile_api
    profile_pages = (ROOT / "app/modules/profile/router_pages.py").read_text(encoding="utf-8")
    assert '"/profile/health-profile/test/{conversation_id}"' in profile_pages
    assert '"health_profile_test"' in profile_pages