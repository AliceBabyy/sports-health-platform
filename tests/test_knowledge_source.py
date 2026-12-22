"""app/ai/knowledge 目录源库：元数据校验、幂等同步与内置资料完整性。"""
import json

import pytest

from app.core.exceptions import AppError
from app.modules.knowledge import index, search, source
from app.modules.knowledge.chunking import MAX_DOC_CHARS
from app.modules.knowledge.models import KnowledgeBase, KnowledgeDocument

DOC_A = """# 训练原理

渐进超负荷是力量增长的核心原则。

## 卧推

卧推动作要点与常见错误说明。
"""

DOC_B = """# 营养基础

每日蛋白质摄入需要结合体重与训练目标。
"""


@pytest.fixture(autouse=True)
def _no_background_embed(monkeypatch):
    search.clear_cache()
    monkeypatch.setattr(index, "schedule_embed_document", lambda document_id: None)
    yield
    search.clear_cache()


def _meta(kb_key, name, category, sort_order=10, **extra):
    data = {
        "kb_key": kb_key,
        "name": name,
        "description": f"{name}描述",
        "category": category,
        "sort_order": sort_order,
    }
    data.update(extra)
    return data


def _write_kb(root, kb_key, meta, docs, *, subdir=""):
    folder = root / kb_key
    if subdir:
        folder = folder / subdir
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "kb.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    for name, text in docs.items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder


def test_sync_creates_bases_and_documents(db, tmp_path):
    _write_kb(
        tmp_path, "fitness_principles",
        _meta("fitness_principles", "健身原理", "fitness", 10),
        {"01-训练原理.md": DOC_A},
    )
    _write_kb(
        tmp_path, "nutrition_basics",
        _meta("nutrition_basics", "营养基础", "nutrition", 20),
        {"01-营养.md": DOC_B},
    )

    result = source.sync_sources(db, tmp_path)
    assert result["bases_created"] == ["fitness_principles", "nutrition_basics"]
    assert len(result["created"]) == 2
    assert result["failed"] == []

    bases = db.query(KnowledgeBase).order_by(KnowledgeBase.kb_key).all()
    assert {item.kb_key for item in bases} == {"fitness_principles", "nutrition_basics"}
    docs = db.query(KnowledgeDocument).all()
    assert {item.source for item in docs} == {"01-训练原理.md", "01-营养.md"}
    fitness = next(item for item in bases if item.kb_key == "fitness_principles")
    assert db.query(KnowledgeDocument).filter_by(kb_id=fitness.id).one().title == "训练原理"


def test_sync_is_idempotent_and_update_flag(db, tmp_path):
    system_dir = _write_kb(
        tmp_path, "fitness_principles",
        _meta("fitness_principles", "健身原理", "fitness", 10),
        {"01-训练原理.md": DOC_A},
    )
    first = source.sync_sources(db, tmp_path)
    assert first["bases_created"] == ["fitness_principles"]
    assert first["created"] == ["fitness_principles/01-训练原理.md"]

    second = source.sync_sources(db, tmp_path)
    assert second["bases_created"] == [] and second["bases_updated"] == []
    assert second["created"] == [] and second["updated"] == []
    assert second["skipped"] == ["fitness_principles/01-训练原理.md"]

    doc = db.query(KnowledgeDocument).one()
    updated_text = DOC_A + "\n## 硬拉\n\n硬拉全程保持背部中立。\n"
    (system_dir / "01-训练原理.md").write_text(updated_text, encoding="utf-8")

    without_update = source.sync_sources(db, tmp_path)
    assert without_update["updated"] == []
    assert without_update["skipped"] and "内容有变化" in without_update["skipped"][0]
    assert db.get(KnowledgeDocument, doc.id).content == DOC_A.strip()

    with_update = source.sync_sources(db, tmp_path, update=True)
    assert with_update["updated"] == ["fitness_principles/01-训练原理.md"]
    refreshed = db.get(KnowledgeDocument, doc.id)
    assert "硬拉全程保持背部中立" in refreshed.content
    assert refreshed.chunk_count >= 2


def test_sync_updates_metadata_but_keeps_status(db, tmp_path):
    folder = _write_kb(
        tmp_path, "fitness_principles",
        _meta("fitness_principles", "健身原理", "fitness", 10),
        {"01-训练原理.md": DOC_A},
    )
    source.sync_sources(db, tmp_path)
    base = db.query(KnowledgeBase).one()
    base.status = "disabled"
    db.commit()

    (folder / "kb.json").write_text(
        json.dumps(
            _meta("fitness_principles", "健身原理库", "fitness", 30, status="disabled"),
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    result = source.sync_sources(db, tmp_path)
    assert result["bases_updated"] == ["fitness_principles"]
    db.refresh(base)
    assert base.name == "健身原理库"
    assert base.sort_order == 30
    assert base.status == "disabled"


def test_sync_only_filters_and_reports_invalid_dirs(db, tmp_path):
    _write_kb(
        tmp_path, "fitness_principles",
        _meta("fitness_principles", "健身原理", "fitness", 10),
        {"01-训练原理.md": DOC_A},
    )
    _write_kb(
        tmp_path, "nutrition_basics",
        _meta("nutrition_basics", "营养基础", "nutrition", 20),
        {"01-营养.md": DOC_B},
    )
    (tmp_path / "misfiled").mkdir()
    (tmp_path / "misfiled" / "doc.md").write_text(DOC_A, encoding="utf-8")

    only = source.sync_sources(db, tmp_path, only="nutrition_basics")
    assert only["bases_created"] == ["nutrition_basics"]
    assert db.query(KnowledgeBase).count() == 1

    all_result = source.sync_sources(db, tmp_path)
    assert "fitness_principles" in all_result["bases_created"]
    assert any(name == "misfiled" for name, _ in all_result["failed"])


def test_load_kb_meta_validation(tmp_path):
    cases = [
        {"kb_key": "other", "name": "名称", "category": "fitness"},
        {"kb_key": "fitness_principles", "category": "fitness"},
        {"kb_key": "fitness_principles", "name": "名称", "category": "bad"},
        {"kb_key": "fitness_principles", "name": "名称", "category": "fitness", "sort_order": "x"},
        {"kb_key": "fitness_principles", "name": "名称", "category": "fitness", "status": "bad"},
    ]
    for data in cases:
        folder = tmp_path / "fitness_principles"
        folder.mkdir(exist_ok=True)
        (folder / "kb.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        with pytest.raises(AppError) as exc:
            source.load_kb_meta(folder)
        assert exc.value.status == 400

    folder = tmp_path / "missing_meta"
    folder.mkdir()
    with pytest.raises(AppError):
        source.load_kb_meta(folder)

    folder_bad = tmp_path / "bad_json"
    folder_bad.mkdir()
    (folder_bad / "kb.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(AppError):
        source.load_kb_meta(folder_bad)


def test_builtin_knowledge_sources_complete():
    """项目内 app/ai/knowledge 源库必须是合法、非空、可导入的。"""
    root = source.KNOWLEDGE_ROOT
    dirs = source.iter_kb_dirs(root)
    assert dirs, "app/ai/knowledge 下没有知识库目录"
    keys = []
    for directory in dirs:
        meta = source.load_kb_meta(directory)
        keys.append(meta["kb_key"])
        docs = source.importer.iter_markdown_files(directory)
        assert len(docs) >= 1, f"{meta['kb_key']} 没有 Markdown 文档"
        titles = set()
        for path in docs:
            text = path.read_text(encoding="utf-8-sig")
            assert text.strip(), f"{path} 为空"
            assert len(text.strip()) <= MAX_DOC_CHARS, f"{path} 超过单篇限制"
            title = source.importer.preferred_title(text, path.stem)
            assert title != path.stem or text.lstrip().startswith("#"), f"{path} 缺少 H1 标题"
            assert title not in titles, f"{meta['kb_key']} 文档标题重复：{title}"
            titles.add(title)
    assert {"fitness_principles", "sex_differences", "nutrition_basics"} <= set(keys)
    assert "exercise_library" not in set(keys)