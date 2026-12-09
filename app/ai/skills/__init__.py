"""技能包目录：`app/ai/skills/<包>/SKILL.md` 与可选的 `references/`。

对外只暴露固定入口，调用方不直接拼路径。
"""
from .loader import (
    SKILLS_ROOT,
    InvalidSkillPackage,
    SkillPackage,
    get_package,
    list_packages,
    load_instructions,
    read_source,
    standalone_packages,
)

__all__ = [
    "SKILLS_ROOT",
    "InvalidSkillPackage",
    "SkillPackage",
    "get_package",
    "list_packages",
    "load_instructions",
    "read_source",
    "standalone_packages",
]
