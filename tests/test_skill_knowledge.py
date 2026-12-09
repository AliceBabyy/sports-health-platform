"""技能知识库：索引、增量复用、关键词检索、块级续读、自动检索与触发词。"""
import asyncio
import contextlib

import pytest

from app.ai import skills as skill_packages
from app.core.exceptions import AppError
from app.modules.agent.models import AgentSkill
from app.modules.agent.skills.registry import ResolvedSkill
from app.modules.agent.skills.triggers import trigger_hint
from app.modules.agent.tools import skill_knowledge as skill_tools
from app.modules.agent.tools.skill_definitions import _attach_knowledge
from app.modules.skills_knowledge import embedding, index
from app.modules.skills_knowledge.models import SkillChunk, SkillKnowledgeFile
from app.modules.skills_knowledge.search import clear_cache, read_chunks, search

SKILL_MD = """---
name: demo-skill
display_name: 演示技能
description: 用于技能知识库测试。
category: fitness
triggers:
  - 三分化
  - 推拉腿
---

# 演示技能

按需检索知识库。
"""

A_MD = """# 训练总览

本篇介绍三分化训练的整体安排。

## 推拉腿

推日练胸肩三头，拉日练背二头，腿日练下肢。

### 推日

卧推 4 组 6~8 次，注意肩胛收紧。

## 手臂

二头弯举肘部固定，避免借力。
"""

B_MD = """# 饮食

训练后补充蛋白质和碳水，优先吃正餐。
"""


def _make_package(root, name="demo", files=None, skill_name=None):
    package_dir = root / name
    (package_dir / "references").mkdir(parents=True)
    (package_dir / "SKILL.md").write_text(
        SKILL_MD.replace("demo-skill", skill_name or "demo-skill"), encoding="utf-8"
    )
    files = {"a.md": A_MD, "b.md": B_MD} if files is None else files
    for filename, text in files.items():
        (package_dir / "references" / filename).write_text(text, encoding="utf-8")
    return package_dir


@pytest.fixture()
def demo_skills(tmp_path, monkeypatch):
    root = tmp_path / "skills"
    root.mkdir()
    _make_package(root, "demo")
    _make_package(root, "empty", files={}, skill_name="empty-skill")
    monkeypatch.setattr(skill_packages.loader, "SKILLS_ROOT", root)
    monkeypatch.setattr(index, "schedule_index", lambda skill_key: None)
    return root


@pytest.fixture(autouse=True)
def _clean_cache():
    clear_cache()
    yield
    clear_cache()


def _resolved(key="demo_skill", name="演示技能", kind="prompt") -> ResolvedSkill:
    return ResolvedSkill(
        id=1, key=key, name=name, description="演示", category="fitness",
        kind=kind, scope="system", version_no=1, definition={},
    )


def _chunk_ids(db):
    rows = db.query(SkillChunk).filter(SkillChunk.skill_key == "demo_skill").all()
    return {(row.source, row.text_hash): row.id for row in rows}


def test_index_builds_then_skips_unchanged(db, demo_skills):
    first = index.index_skill(db, "demo_skill", embed=False)
    assert first["files"] == 2
    assert first["chunks"] >= 3
    assert sorted(first["rebuilt"]) == ["a.md", "b.md"]

    second = index.index_skill(db, "demo_skill", embed=False)
    assert second["rebuilt"] == []
    assert sorted(second["skipped"]) == ["a.md", "b.md"]
    assert db.query(SkillKnowledgeFile).filter_by(skill_key="demo_skill").count() == 2


def test_index_reuses_unchanged_chunk_ids(db, demo_skills):
    index.index_skill(db, "demo_skill", embed=False)
    before = _chunk_ids(db)

    path = demo_skills / "demo" / "references" / "a.md"
    path.write_text(A_MD + "\n## 新增章节\n\n这是一段全新的追加内容。\n", encoding="utf-8")
    result = index.index_skill(db, "demo_skill", embed=False)
    assert result["rebuilt"] == ["a.md"]
    after = _chunk_ids(db)

    common = set(before) & set(after)
    assert common
    for key in common:
        assert before[key] == after[key]


def test_search_keyword_hits_heading(db, demo_skills):
    index.index_skill(db, "demo_skill", embed=False)
    result = search(db, "demo_skill", "推拉腿")

    assert result["ok"] is True
    assert result["mode"] == "keyword"
    assert result["retrieval"]["index"] == "ready"
    assert result["count"] >= 1
    top = result["chunks"][0]
    assert top["source"] == "a.md"
    assert "推拉腿" in top["heading_path"]
    assert top["chunk_id"] is not None
    assert top["matched_by"] == "keyword"


def test_search_source_filter_and_budget(db, demo_skills, monkeypatch):
    from config import settings

    index.index_skill(db, "demo_skill", embed=False)
    result = search(db, "demo_skill", "补充蛋白质", source="b.md")
    assert result["count"] >= 1
    assert {item["source"] for item in result["chunks"]} == {"b.md"}

    monkeypatch.setattr(settings, "skill_rag_max_chars", 8)
    truncated = search(db, "demo_skill", "三分化")
    assert truncated["retrieval"]["truncated"] is True
    assert truncated["chunks"][0]["chars"] <= 8


def test_search_rejects_bad_input(db, demo_skills):
    index.index_skill(db, "demo_skill", embed=False)
    with pytest.raises(AppError):
        search(db, "demo_skill", "   ")
    with pytest.raises(AppError):
        search(db, "no_such_skill", "三分化")
    with pytest.raises(AppError):
        search(db, "demo_skill", "三分化", source="secret.md")


def test_search_skill_without_references(db, demo_skills):
    result = search(db, "empty_skill", "随便问问")
    assert result["mode"] == "empty"
    assert result["count"] == 0
    assert result["references"] == []


def test_search_stale_index_falls_back_to_memory(db, demo_skills):
    index.index_skill(db, "demo_skill", embed=False)
    path = demo_skills / "demo" / "references" / "b.md"
    path.write_text(B_MD + "\n补剂只是补充。\n", encoding="utf-8")

    result = search(db, "demo_skill", "蛋白质")
    assert result["retrieval"]["index"] == "building"
    assert result["count"] >= 1
    assert result["chunks"][0]["chunk_id"] is None


def test_read_chunks_by_ids_and_neighbors(db, demo_skills):
    index.index_skill(db, "demo_skill", embed=False)
    ids = [row.id for row in db.query(SkillChunk).filter_by(skill_key="demo_skill")
           .order_by(SkillChunk.source, SkillChunk.ordinal).limit(2)]

    picked = read_chunks(db, "demo_skill", chunk_ids=ids)
    assert [item["chunk_id"] for item in picked["chunks"]] == ids

    neighbors = read_chunks(
        db, "demo_skill", source="a.md", ordinal=1
    )
    assert neighbors["mode"] == "neighbors"
    assert 1 <= neighbors["count"] <= 3

    with pytest.raises(AppError):
        read_chunks(db, "demo_skill", chunk_ids=[999999])


def test_tools_require_active_skill(db, demo_skills, monkeypatch):
    monkeypatch.setattr(skill_tools, "SessionLocal", lambda: contextlib.nullcontext(db))
    index.index_skill(db, "demo_skill", embed=False)

    with pytest.raises(AppError):
        asyncio.run(skill_tools.search_skill_knowledge.ainvoke(
            {"skill": "demo_skill", "query": "三分化"}
        ))

    db.add(AgentSkill(
        scope="system", owner_user_id=None, skill_key="demo_skill", name="演示技能",
        description="演示", kind="prompt", category="fitness", status="active",
        current_version_no=1,
    ))
    db.commit()

    result = asyncio.run(skill_tools.search_skill_knowledge.ainvoke(
        {"skill": "demo-skill", "query": "三分化"}
    ))
    assert result["count"] >= 1

    chunk_id = result["chunks"][0]["chunk_id"]
    detail = asyncio.run(skill_tools.get_skill_chunks.ainvoke(
        {"skill": "demo_skill", "chunk_ids": [chunk_id]}
    ))
    assert detail["chunks"][0]["chunk_id"] == chunk_id


def test_prefer_keyword_skips_embedding(db, demo_skills, monkeypatch):
    index.index_skill(db, "demo_skill", embed=False)

    def _boom(*args, **kwargs):
        raise AssertionError("关键词强命中时不应再发 embedding 请求")

    monkeypatch.setattr(embedding, "semantic_chunk_ids", _boom)
    result = search(db, "demo_skill", "推拉腿", prefer_keyword=True)
    assert result["mode"] == "keyword"
    assert result["retrieval"]["prefer_keyword"] is True
    assert result["retrieval"]["vector_hits"] == 0
    assert result["count"] >= 1


def test_search_result_cache_hits_on_repeat(db, demo_skills):
    index.index_skill(db, "demo_skill", embed=False)
    first = search(db, "demo_skill", "推拉腿")
    second = search(db, "demo_skill", "推拉腿")
    assert not first.get("cached")
    assert second.get("cached") is True
    assert [item["chunk_id"] for item in first["chunks"]] == [
        item["chunk_id"] for item in second["chunks"]
    ]


def test_skill_call_attaches_knowledge_once(db, demo_skills):
    index.index_skill(db, "demo_skill", embed=False)
    result = {"ok": True, "summary": "技能指令", "facts": {}}
    _attach_knowledge(db, _resolved(), result, "三分化怎么排")

    assert result["knowledge"]["count"] >= 1
    assert result["knowledge"]["chunks"][0]["source"] in {"a.md", "b.md"}
    assert result["facts"]["knowledge_chunks"] == result["knowledge"]["count"]
    assert "知识库已自动检索" in result["summary"]


def test_skill_call_without_knowledge_keeps_result(db, demo_skills):
    index.index_skill(db, "empty_skill", embed=False)
    result = {"ok": True, "summary": "技能指令", "facts": {}}
    _attach_knowledge(db, _resolved("empty_skill"), result, "随便问问")
    assert "knowledge" not in result
    assert result["summary"] == "技能指令"


def test_trigger_hint_matches_front_matter_terms(demo_skills):
    hint = trigger_hint([_resolved()], "三分化推拉腿怎么安排")
    assert "skill_demo_skill" in hint
    assert "三分化" in hint

    assert trigger_hint([_resolved()], "我今天心情不错") == ""
    # 斜杠调用已由服务端执行，不再重复提示
    assert trigger_hint([_resolved()], "/演示技能 三分化怎么练") == ""

