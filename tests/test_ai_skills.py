"""技能包目录：SKILL.md 解析、独立技能扫描与参考文档白名单。"""
import pytest

from app.ai import skills as skill_packages
from app.ai.skills import (
    InvalidSkillPackage,
    get_package,
    list_packages,
    load_instructions,
    read_source,
    standalone_packages,
)

SKILL_MD = """---
name: demo-skill
display_name: 演示技能
description: 用于测试的技能包。
category: fitness
slash_alias: 演示
---

# 演示技能

先读 `references/a.md`。
"""


def test_all_packages_parse_and_keys_are_unique():
    packages = list_packages()
    assert "custom_fitness_plan" in packages
    assert "tanchengyi_fitness" in packages
    # 代码技能的指令正文包不参与独立技能注册
    assert get_package("profile_goal").managed_by == "code"
    assert "profile_goal" not in standalone_packages()
    assert packages["custom_fitness_plan"].standalone


def test_tanchengyi_package_ships_references():
    package = get_package("tanchengyi-fitness-main")
    assert package is not None
    assert package.key == "tanchengyi_fitness"
    assert package.name == "谭成义健身"
    assert "three-split.md" in package.references
    body = load_instructions("tanchengyi_fitness")
    assert "知识索引" in body
    assert "references/three-split.md" in body


def test_tanchengyi_package_declares_triggers():
    package = get_package("tanchengyi_fitness")
    assert "三分化" in package.triggers
    assert "泵感" in package.triggers
    assert all(term == term.lower() for term in package.triggers)


def test_plan_package_routes_rotation_and_tools():
    """计划技能要靠触发词被点名，正文给出轮换规则和写库工具，不写在角色提示词里。"""
    package = get_package("custom_fitness_plan")
    assert "排计划" in package.triggers and "改计划" in package.triggers
    text = load_instructions("custom_fitness_plan")
    assert "10 天" in text and "主项" in text
    assert "最近 2–4 周" in text and "同部位" in text
    assert "整套照搬" in text and "没覆盖到的肌群" in text
    # 动作池固定为用户已启用的健身动作库，不再从知识库或模型记忆补库外动作
    assert "动作来源硬规则" in text and "库外动作" in text
    assert "get_training_library" in text
    assert "search_skill_knowledge" not in text
    for tool_name in ("create_training_plans", "update_training_plans", "delete_training_plans"):
        assert tool_name in text


def test_read_source_only_serves_registered_files():
    text = read_source("tanchengyi_fitness", "three-split.md")
    assert "三分化" in text or "推拉腿" in text
    assert read_source("tanchengyi_fitness", "SKILL.md").startswith("---")

    with pytest.raises(InvalidSkillPackage):
        read_source("tanchengyi_fitness", "../SKILL.md")
    with pytest.raises(InvalidSkillPackage):
        read_source("tanchengyi_fitness", "missing.md")
    with pytest.raises(InvalidSkillPackage):
        read_source("no_such_skill", "three-split.md")


def test_package_requires_front_matter(tmp_path, monkeypatch):
    root = tmp_path / "skills"
    broken = root / "broken"
    broken.mkdir(parents=True)
    (broken / "SKILL.md").write_text("# 没有 front matter\n", encoding="utf-8")
    monkeypatch.setattr(skill_packages.loader, "SKILLS_ROOT", root)

    with pytest.raises(InvalidSkillPackage):
        list_packages()
    assert list_packages(strict=False) == {}
    assert get_package("broken") is None


def test_package_metadata_validation(tmp_path, monkeypatch):
    root = tmp_path / "skills"
    bad_key = root / "bad-key"
    bad_key.mkdir(parents=True)
    (bad_key / "SKILL.md").write_text(
        SKILL_MD.replace("name: demo-skill", "name: Demo Skill"), encoding="utf-8"
    )
    monkeypatch.setattr(skill_packages.loader, "SKILLS_ROOT", root)

    with pytest.raises(InvalidSkillPackage):
        list_packages()


def test_reference_folder_is_whitelisted(tmp_path, monkeypatch):
    """references/ 之外的包内文件不能被当作参考文档读取。"""
    root = tmp_path / "skills"
    package_dir = root / "demo"
    package_dir.mkdir(parents=True)
    (package_dir / "SKILL.md").write_text(SKILL_MD, encoding="utf-8")
    (package_dir / "secret.md").write_text("secret", encoding="utf-8")
    refs = package_dir / "references"
    refs.mkdir()
    (refs / "a.md").write_text("A", encoding="utf-8")
    monkeypatch.setattr(skill_packages.loader, "SKILLS_ROOT", root)

    assert get_package("demo_skill").references == ("a.md",)
    with pytest.raises(InvalidSkillPackage):
        read_source("demo_skill", "secret.md")
