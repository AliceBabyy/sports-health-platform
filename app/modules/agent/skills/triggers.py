"""技能触发词提示：命中 SKILL.md front matter 的 ``triggers`` 时，本轮系统提示点名该技能。

模型选工具主要看技能描述，描述写得再全也可能被忽略；这里按用户原话做一次
确定性匹配，把“本轮该用哪个技能”直接写进系统提示，不依赖模型自觉，
也不改技能正文。只匹配本会话可用技能，且斜杠调用（已由服务端执行）不重复提示。
"""
from __future__ import annotations

from app.ai.skills import get_package

from .registry import ResolvedSkill

MAX_HINTS = 2


def trigger_hint(skills: list[ResolvedSkill], text: str) -> str:
    content = (text or "").strip()
    if not content or content.startswith("/"):
        return ""
    lowered = content.lower()
    if len(lowered) > 200:
        lowered = lowered[:200]
    hints: list[str] = []
    for skill in skills:
        package = get_package(skill.key)
        if package is None or not package.triggers:
            continue
        matched = [term for term in package.triggers if term in lowered]
        if not matched:
            continue
        hints.append(
            f"- 命中「{'、'.join(matched[:3])}」：先调用 {skill.tool_name}（{skill.name}）"
            "取回技能指令与知识块再回答，不要只凭通用常识作答。"
        )
        if len(hints) >= MAX_HINTS:
            break
    if not hints:
        return ""
    return "## 本轮触发提示\n" + "\n".join(hints)
