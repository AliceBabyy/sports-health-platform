"""平台技能种子（仅初始化缺失项）：减重分析、游泳复盘、10 个健康档案专项、目录内提示词技能。

数据库（管理员页面 /system/skills）是唯一维护入口：
- 已存在的代码技能只同步 ``kind`` 与代码版本（定义由代码注册，页面只读）；
- 已存在的提示词技能一律跳过，不覆盖提示词正文、元数据与状态，只补建缺失项。
目录型技能（``app/ai/skills/<包>/SKILL.md``）的正文仅作为首次创建时的初始模板；
``managed_by: code`` 的包只是代码技能的指令正文，不单独注册。

用法：
    python scripts/seed_agent_skills.py
"""
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.skills import standalone_packages
from app.modules.agent.models import AgentSkill, AgentSkillVersion
from app.modules.agent.skills.definition import parse_prompt_definition
from app.modules.agent.skills.platform import CODE_SKILLS
from database import SessionLocal


def _definition_hash(definition: dict) -> str:
    payload = json.dumps(definition, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _seed_prompt_skills(db) -> None:
    for key, package in standalone_packages().items():
        skill = (
            db.query(AgentSkill)
            .filter(AgentSkill.scope == "system", AgentSkill.skill_key == key)
            .first()
        )
        if skill is not None:
            if skill.kind != "prompt":
                raise RuntimeError(f"平台提示词技能键 {key} 已被其他类型占用")
            # 已存在的提示词技能以数据库（/system/skills 页面维护）为准，种子不再覆盖正文与元数据。
            print(f"已存在，跳过：{skill.name}（{key}，v{skill.current_version_no}）")
            continue

        definition = {"schema_version": 1, "prompt": package.body}
        parse_prompt_definition(definition)
        new_hash = _definition_hash(definition)
        skill = AgentSkill(
            scope="system", owner_user_id=None, skill_key=key, name=package.name,
            description=package.description, kind="prompt", category=package.category,
            status="active", slash_alias=package.slash_alias, current_version_no=1,
        )
        db.add(skill)
        db.flush()
        db.add(AgentSkillVersion(
            skill_id=skill.id, version_no=1, definition=definition,
            definition_hash=new_hash, created_by=None, published_at=datetime.now(),
        ))
        db.commit()
        print(f"已创建：{skill.name}（{key}，v1）")


def seed(db) -> None:
    for key, code in CODE_SKILLS.items():
        skill = (
            db.query(AgentSkill)
            .filter(AgentSkill.scope == "system", AgentSkill.skill_key == key)
            .first()
        )
        if skill is None:
            skill = AgentSkill(
                scope="system", owner_user_id=None, skill_key=key, name=code.name,
                description=code.description, kind="code", category=code.category,
                status="active", current_version_no=code.version,
                slash_alias=code.slash_alias,
            )
            db.add(skill)
            db.flush()
        else:
            # 代码技能的定义仍随代码版本更新；名称、描述、分类、别名与状态
            # 已可在 /system/skills 维护，种子不再覆盖，避免管理员改动被重置。
            skill.kind = "code"
            skill.current_version_no = code.version
            if skill.status in ("draft", "archived", None):
                skill.status = "active"

        version = (
            db.query(AgentSkillVersion)
            .filter(AgentSkillVersion.skill_id == skill.id,
                    AgentSkillVersion.version_no == code.version)
            .first()
        )
        if version is None:
            version = AgentSkillVersion(
                skill_id=skill.id, version_no=code.version,
                definition={"kind": "code", "code_key": key},
                definition_hash="", created_by=None, published_at=datetime.now(),
            )
            db.add(version)
        else:
            version.definition = {"kind": "code", "code_key": key}
            version.published_at = version.published_at or datetime.now()
        db.commit()
        print(f"已就绪：{skill.name}（{key}）")

    _seed_prompt_skills(db)


def main() -> None:
    db = SessionLocal()
    try:
        seed(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
