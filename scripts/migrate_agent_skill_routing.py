"""把「技能触发优化」同步到数据库（幂等，可重复执行）。

做两件事：

1. 平台提示词技能 ``tanchengyi_fitness`` 的名称/描述/别名/分类按 ``SKILL.md`` 同步一次，
   让模型看到“什么时候该用我”的描述；正文版本仍由 ``scripts/seed_agent_skills.py`` 管理。
2. ``training_coach`` 角色的提示词升级到 ``persona_training_coach.v7``（写计划只做路由，
   并强制传递“按分化与最近两次同部位覆盖排动作、相邻 2–3 次不能完全重复”的要求），内容没变时不新增版本。

用法：
    python scripts/migrate_agent_skill_routing.py
"""
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.prompts.loader import load_system_prompt
from app.ai.skills import standalone_packages
from app.modules.agent.models import AgentPersona, AgentPersonaVersion, AgentSkill
from app.modules.agent.personas.definition import validate_definition
import models_registry  # noqa: F401  确保 users 等关联表注册到 Base
from database import SessionLocal

PERSONA_KEY = "training_coach"
PROMPT_ID = "persona_training_coach.v7"
SYNC_SKILL_KEYS = ("tanchengyi_fitness", "custom_fitness_plan")


def _hash(definition: dict) -> str:
    payload = json.dumps(definition, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _sync_skill_meta(db) -> None:
    packages = standalone_packages()
    for key in SYNC_SKILL_KEYS:
        package = packages.get(key)
        if package is None:
            raise RuntimeError(f"技能包不存在：{key}")
        row = (
            db.query(AgentSkill)
            .filter(AgentSkill.scope == "system", AgentSkill.skill_key == key)
            .first()
        )
        if row is None:
            raise RuntimeError(f"平台技能未入库，请先跑 scripts/seed_agent_skills.py：{key}")
        row.name = package.name
        row.description = package.description
        row.category = package.category
        row.slash_alias = package.slash_alias
        db.commit()
        print(f"技能元数据已同步：{row.name}（{key}，description {len(row.description)} 字）")


def _sync_persona_prompt(db) -> None:
    definition = {"schema_version": 1, "prompt": load_system_prompt(PROMPT_ID)}
    errors, _ = validate_definition(definition)
    if errors:
        raise RuntimeError(f"角色提示词不合法（{PROMPT_ID}）：{errors}")
    digest = _hash(definition)
    persona = (
        db.query(AgentPersona)
        .filter(AgentPersona.scope == "system", AgentPersona.persona_key == PERSONA_KEY)
        .first()
    )
    if persona is None:
        raise RuntimeError(f"内置角色不存在，请先跑 scripts/seed_agent_personas.py：{PERSONA_KEY}")
    latest = (
        db.query(AgentPersonaVersion)
        .filter(AgentPersonaVersion.persona_id == persona.id)
        .order_by(AgentPersonaVersion.version_no.desc())
        .first()
    )
    if latest is not None and latest.definition_hash == digest:
        latest.definition = definition
        latest.published_at = latest.published_at or datetime.now()
        persona.current_version_no = latest.version_no
        db.commit()
        print(f"角色提示词已是最新：{persona.name} v{latest.version_no}")
        return
    next_no = (latest.version_no + 1) if latest else 1
    version = AgentPersonaVersion(
        persona_id=persona.id, version_no=next_no, definition=definition,
        definition_hash=digest, created_by=None, published_at=datetime.now(),
    )
    db.add(version)
    persona.current_version_no = next_no
    db.commit()
    print(f"角色提示词已升级：{persona.name} v{next_no}")


def main() -> None:
    db = SessionLocal()
    try:
        _sync_skill_meta(db)
        _sync_persona_prompt(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
