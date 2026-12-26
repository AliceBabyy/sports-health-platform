"""健康档案专项测试会话的运行时范围：普通 AI 会话不再启用 health_profile_test 角色。

测试会话由 agent_conversations.source='profile_test' 标记，固定绑定一个专项 skill_key：
- 只装配 ask_user + save_health_profile_aspect + 当前专项 skill；
- 不挂内置知识库，不开放其他读写工具；
- 人设段使用固定提示词 health_profile_test.v1，按 profile_test_mode 区分首次填写 / 重新测试。
"""
from dataclasses import dataclass

from app.ai.prompts.loader import load_system_prompt
from app.modules.profile.aspect_skills import skill_name

PROFILE_TEST_SOURCE = "profile_test"
PROFILE_TEST_SCOPE_KEY = "profile_test"
PROFILE_TEST_PROMPT_ID = "health_profile_test.v1"
PROFILE_TEST_TOOL_GRANTS: frozenset[str] = frozenset({"ask_user", "save_health_profile_aspect"})
PROFILE_TEST_MODES = ("create", "retest")


@dataclass(frozen=True)
class ProfileTestScope:
    key: str
    skill_key: str
    mode: str
    tool_grants: frozenset[str] | None
    skill_grants: frozenset[str] | None
    knowledge_grants: frozenset[str] | None


def profile_test_scope(skill_key: str, mode: str | None) -> ProfileTestScope:
    resolved_mode = mode if mode in PROFILE_TEST_MODES else "create"
    return ProfileTestScope(
        key=PROFILE_TEST_SCOPE_KEY,
        skill_key=skill_key,
        mode=resolved_mode,
        tool_grants=PROFILE_TEST_TOOL_GRANTS,
        skill_grants=frozenset({skill_key}),
        knowledge_grants=frozenset(),
    )


def render_profile_test_block(scope: ProfileTestScope) -> str:
    mode_label = "重新测试（清空整套重新测）" if scope.mode == "retest" else "首次测试填写"
    return load_system_prompt(
        PROFILE_TEST_PROMPT_ID,
        skill_name=skill_name(scope.skill_key),
        mode_label=mode_label,
    )