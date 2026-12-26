"""健康档案专项测试会话：每次测试 = 开启一次会话并调用对应专项 skill。

- 会话 source=profile_test，不出现在 AI 会话列表；不绑定任何平台角色；
- 测试页只渲染 ask_user 问题卡片，保存走现有 save_health_profile_aspect；
- mode=create：空档案首次测试填写；mode=retest：清空整套重新测试（保存时整体替换旧档案）。
"""
from __future__ import annotations

from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.access import is_female
from app.core.exceptions import AppError
from app.modules.agent.models import AgentConversation
from app.modules.agent.profile_test import (
    PROFILE_TEST_MODES,
    PROFILE_TEST_SCOPE_KEY,
    PROFILE_TEST_SOURCE,
)
from app.modules.auth.models import User
from app.modules.profile.aspect_skills import PROFILE_SKILL_MAP, skill_female_only


def test_page_title(skill_key: str) -> str:
    item = PROFILE_SKILL_MAP.get(skill_key)
    if item is None:
        return "健康档案测试"
    return f"{item['slash_alias']}测试"


def create_test_conversation(
    db: Session, user: User, skill_key: str, mode: str = "create"
) -> AgentConversation:
    skill = PROFILE_SKILL_MAP.get(skill_key)
    if skill is None:
        raise AppError(400, "未知的档案专项")
    if mode not in PROFILE_TEST_MODES:
        raise AppError(400, "测试模式不合法")
    if skill_female_only(skill_key) and not is_female(user.gender):
        raise AppError(403, "生理期档案仅适用于女性用户")

    # 同一专项、同一模式还没发过消息的空测试会话直接复用，避免连续点击堆出空会话
    existing = (
        db.query(AgentConversation)
        .filter(
            AgentConversation.user_id == user.id,
            AgentConversation.source == PROFILE_TEST_SOURCE,
            AgentConversation.profile_skill_key == skill_key,
            AgentConversation.profile_test_mode == mode,
            AgentConversation.last_message_at.is_(None),
        )
        .order_by(AgentConversation.id.desc())
        .first()
    )
    if existing is not None:
        return existing

    row = AgentConversation(
        user_id=user.id,
        thread_id=uuid4(),
        title=test_page_title(skill_key),
        source=PROFILE_TEST_SOURCE,
        profile_skill_key=skill_key,
        profile_test_mode=mode,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_test_conversation(
    db: Session, user_id: int, conversation_id: int
) -> AgentConversation:
    row = (
        db.query(AgentConversation)
        .filter(
            AgentConversation.id == conversation_id,
            AgentConversation.user_id == user_id,
            AgentConversation.source == PROFILE_TEST_SOURCE,
        )
        .first()
    )
    if row is None or not row.profile_skill_key:
        raise AppError(404, "测试会话不存在")
    return row


__all__ = [
    "PROFILE_TEST_SCOPE_KEY",
    "create_test_conversation",
    "get_test_conversation",
    "test_page_title",
]