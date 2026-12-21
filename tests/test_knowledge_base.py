"""内置知识库：知识库/文档 CRUD、Markdown 切块、增量复用、关键词检索、块级续读与作用域过滤。"""
import pytest

from app.core.exceptions import AppError
from app.modules.knowledge import index, search, service
from app.modules.knowledge.chunking import decode_markdown_bytes, normalise_markdown, validate_markdown
from app.modules.knowledge.models import KnowledgeBase, KnowledgeChunk, KnowledgeDocument
from config import settings

A_MD = """# 训练原理

渐进超负荷是力量增长的核心原则，训练量要逐步增加。

## 卧推

卧推时肩胛后缩下沉，双脚踩实地面，杠铃落点在下胸。

### 常见错误

肘部过度外展会让肩关节压力增大。

## 深蹲

深蹲保持膝盖与脚尖方向一致，核心收紧。
"""

B_MD = """# 营养基础

每餐保证蛋白质摄入，训练后补充碳水和蛋白质。

## 蛋白质

力量训练人群每天每公斤体重 1.6~2.2 克蛋白质。
"""


@pytest.fixture(autouse=True)
def _no_background_embed(monkeypatch):
    """单测不出网、不起后台线程：向量化排队改成空操作，只验证关键词与切块链路。"""
    search.clear_cache()
    monkeypatch.setattr(index, "schedule_embed_document", lambda document_id: None)
    yield
    search.clear_cache()


def _kb(db, key="fitness_principles", name="健身原理", **overrides):
    payload = {
        "kb_key": key,
        "name": name,
        "description": "训练原理",
        "category": "fitness",
        "status": "active",
        "sort_order": 0,
    }
    payload.update(overrides)
    return service.create_kb(db, payload)


def _doc(db, kb_id, title="训练原理总览", content=A_MD, source="training.md"):
    return service.create_document(db, kb_id, title=title, source=source, content=content)


def test_kb_crud_stats_and_delete_cascade(db):
    created = _kb(db)
    assert created["kb_key"] == "fitness_principles"
    assert created["doc_count"] == 0
    assert created["vector_ready"] is False

    second = _kb(db, key="nutrition_basics", name="营养基础", category="nutrition", sort_order=2)
    listed = service.list_kbs(db)
    assert [item["kb_key"] for item in listed] == ["fitness_principles", "nutrition_basics"]

    updated = service.update_kb(db, created["id"], {"name": "健身原理库", "status": "disabled"})
    assert updated["name"] == "健身原理库"
    assert updated["status"] == "disabled"

    _doc(db, created["id"])
    stats = service.get_kb(db, created["id"])
    assert stats["doc_count"] == 1
    assert stats["chunk_count"] > 0
    assert stats["char_count"] > 0

    with pytest.raises(AppError) as exc:
        _kb(db)
    assert exc.value.status == 409
    with pytest.raises(AppError) as exc:
        _kb(db, key="Bad Key")
    assert exc.value.status == 400
    with pytest.raises(AppError) as exc:
        _kb(db, key="other_kb", category="unknown")
    assert exc.value.status == 400

    removed = service.delete_kb(db, created["id"])
    assert removed == {"ok": True, "deleted_documents": 1}
    assert db.query(KnowledgeBase).filter(KnowledgeBase.id == created["id"]).first() is None
    assert db.query(KnowledgeDocument).filter(KnowledgeDocument.kb_id == created["id"]).count() == 0
    assert db.query(KnowledgeChunk).filter(KnowledgeChunk.kb_id == created["id"]).count() == 0
    assert [item["kb_key"] for item in service.list_kbs(db)] == ["nutrition_basics"]
    with pytest.raises(AppError) as exc:
        service.get_kb(db, second["id"] + 99)
    assert exc.value.status == 404


def test_document_chunks_offsets_and_unique_title(db):
    kb = _kb(db)
    doc = _doc(db, kb["id"])
    detail = service.get_document(db, doc["id"])
    assert detail["content"] == normalise_markdown(A_MD)
    assert detail["chunk_count"] > 0
    assert detail["chunk_count"] == len(service.list_document_chunks(db, doc["id"])["chunks"])

    preview = service.list_document_chunks(db, doc["id"])
    ordinals = [item["ordinal"] for item in preview["chunks"]]
    assert ordinals == list(range(len(ordinals)))
    for item in preview["chunks"]:
        assert detail["content"][item["start_offset"]:item["end_offset"]] == item["text"]
        assert item["text_hash"]
        assert item["heading_path"].startswith("训练原理")

    bench = [item for item in preview["chunks"] if "肩胛" in item["text"]]
    assert bench and "卧推" in bench[0]["heading_path"]

    with pytest.raises(AppError) as exc:
        _doc(db, kb["id"])
    assert exc.value.status == 409
    with pytest.raises(AppError) as exc:
        service.create_document(db, kb["id"], title="空内容", content="   \n  ")
    assert exc.value.status == 400
    with pytest.raises(AppError) as exc:
        service.create_document(db, kb["id"], title="  ", content="# x")
    assert exc.value.status == 400


def test_update_document_reuses_unchanged_chunk_ids(db):
    kb = _kb(db)
    doc = _doc(db, kb["id"])
    before_items = service.list_document_chunks(db, doc["id"])["chunks"]
    before = {item["text_hash"]: item["chunk_id"] for item in before_items}
    old_count = len(before)
    intro_hash = next(
        item["text_hash"] for item in before_items if "渐进超负荷" in item["text"]
    )

    extended = A_MD + "\n## 硬拉\n\n硬拉全程保持背部中立，杠铃贴近小腿。\n"
    updated = service.update_document(db, doc["id"], content=extended)
    assert updated["reindexed"] is True
    assert updated["chunk_count"] > old_count
    after = {
        item["text_hash"]: item["chunk_id"]
        for item in service.list_document_chunks(db, doc["id"])["chunks"]
    }
    # 切块器会把不足 MIN_CHARS 的末尾块与后续新内容合并，因此只要求主体块沿用原 id
    assert after[intro_hash] == before[intro_hash]
    reused = [h for h in before if after.get(h) == before[h]]
    assert len(reused) >= old_count - 2

    renamed = service.update_document(db, doc["id"], title="训练原理（修订）")
    assert renamed["reindexed"] is False
    assert renamed["title"] == "训练原理（修订）"
    same = service.update_document(db, doc["id"], content=extended)
    assert same["reindexed"] is False

    deleted = service.delete_document(db, doc["id"])
    assert deleted == {"ok": True}
    assert db.query(KnowledgeChunk).filter(KnowledgeChunk.document_id == doc["id"]).count() == 0
    with pytest.raises(AppError) as exc:
        service.get_document(db, doc["id"])
    assert exc.value.status == 404


def test_keyword_search_prefers_heading_and_respects_scope(db):
    fitness = _kb(db)
    nutrition = _kb(db, key="nutrition_basics", name="营养基础", category="nutrition")
    _doc(db, fitness["id"], title="训练原理总览", content=A_MD)
    _doc(db, nutrition["id"], title="营养基础篇", content=B_MD)

    result = service.search_test(db, fitness["id"], "卧推 肩胛")
    assert result["mode"] == "keyword"
    assert result["kb_keys"] == ["fitness_principles"]
    assert result["count"] >= 1
    top = result["chunks"][0]
    assert top["matched_by"] == "keyword"
    assert top["score"] >= 3
    assert "卧推" in top["heading_path"]
    assert top["kb_key"] == "fitness_principles"
    assert top["document_title"] == "训练原理总览"
    assert result["retrieval"]["keyword_hits"] >= 1

    scoped = search.search(db, "蛋白质", kb_keys=["fitness_principles"])
    assert all(item["kb_key"] == "fitness_principles" for item in scoped["chunks"])
    assert all("蛋白质" not in item["text"] for item in scoped["chunks"] if item["matched_by"] == "keyword")

    nutrition_only = search.search(db, "蛋白质", kb_keys=["nutrition_basics"])
    assert nutrition_only["count"] >= 1
    assert all(item["kb_key"] == "nutrition_basics" for item in nutrition_only["chunks"])

    no_scope = search.search(db, "卧推", kb_keys=[])
    assert no_scope["mode"] == "empty"
    assert no_scope["count"] == 0
    assert "没有可用的知识库" in no_scope["note"]


def test_search_budget_truncation_and_document_filter(db, monkeypatch):
    fitness = _kb(db)
    doc = _doc(db, fitness["id"])
    monkeypatch.setattr(settings, "knowledge_rag_max_chars", 35)
    clipped = service.search_test(db, fitness["id"], "卧推 肩胛 深蹲")
    assert clipped["retrieval"]["truncated"] is True
    assert clipped["count"] >= 1
    assert sum(item["chars"] for item in clipped["chunks"]) <= 35
    assert clipped["chunks"][-1].get("truncated") is True

    monkeypatch.setattr(settings, "knowledge_rag_max_chars", 2500)
    filtered = search.search(db, "蛋白质", kb_key="fitness_principles", document_id=doc["id"], include_disabled=True)
    assert filtered["count"] == 0
    with pytest.raises(AppError) as exc:
        search.search(db, "蛋白质", kb_key="fitness_principles", document_id=99999)
    assert exc.value.status == 404


def test_search_validation_and_disabled_kb(db):
    kb = _kb(db, status="disabled")
    empty = search.search(db, "卧推")
    assert empty["mode"] == "empty"
    assert "没有启用的知识库" in empty["note"]

    with pytest.raises(AppError) as exc:
        search.search(db, "   ", kb_key="fitness_principles")
    assert exc.value.status == 400
    with pytest.raises(AppError) as exc:
        search.search(db, "卧推", kb_key="missing_kb")
    assert exc.value.status == 404
    with pytest.raises(AppError) as exc:
        search.search(db, "卧推", kb_key="fitness_principles")
    assert exc.value.status == 403

    disabled_test = search.search(db, "卧推", kb_key="fitness_principles", include_disabled=True)
    assert disabled_test["mode"] == "empty"
    assert "还没有可检索的知识块" in disabled_test["note"]
    assert kb["status"] == "disabled"


def test_read_chunks_by_ids_neighbors_and_heading(db):
    kb = _kb(db)
    doc = _doc(db, kb["id"])
    chunks = service.list_document_chunks(db, doc["id"])["chunks"]
    assert len(chunks) >= 3

    picked = [chunks[2]["chunk_id"], chunks[0]["chunk_id"]]
    read = search.read_chunks(db, picked, kb_key="fitness_principles")
    assert read["mode"] == "ids"
    assert [item["chunk_id"] for item in read["chunks"]] == picked
    assert read["chunks"][0]["document_title"] == "训练原理总览"

    with pytest.raises(AppError) as exc:
        search.read_chunks(db, [chunks[0]["chunk_id"], 999999], kb_key="fitness_principles")
    assert exc.value.status == 404

    neighbors = search.read_chunks(
        db, kb_key="fitness_principles", document_id=doc["id"], ordinal=chunks[1]["ordinal"]
    )
    assert neighbors["mode"] == "neighbors"
    assert [item["ordinal"] for item in neighbors["chunks"]] == [0, 1, 2]

    heading = search.read_chunks(
        db, kb_key="fitness_principles", document_id=doc["id"], heading="深蹲"
    )
    assert heading["mode"] == "heading"
    assert heading["count"] >= 1
    assert all("深蹲" in item["heading_path"] for item in heading["chunks"])

    listed = search.read_chunks(db, kb_key="fitness_principles", document_id=doc["id"])
    assert listed["mode"] == "document"
    assert listed["count"] == len(chunks)

    nutrition = _kb(db, key="nutrition_basics", name="营养基础", category="nutrition")
    _doc(db, nutrition["id"], title="营养基础篇", content=B_MD)
    with pytest.raises(AppError) as exc:
        search.read_chunks(db, [chunks[0]["chunk_id"]], kb_key="nutrition_basics")
    assert exc.value.status == 404


def test_markdown_normalisation_and_decode():
    assert normalise_markdown("\ufeff# 标题\r\n\r\n正文\r\n") == "# 标题\n\n正文"
    assert decode_markdown_bytes("\ufeff# 标题".encode("utf-8")) == "# 标题"
    assert decode_markdown_bytes("# 标题".encode("gb18030")) == "# 标题"
    with pytest.raises(AppError) as exc:
        validate_markdown("\n \n")
    assert exc.value.status == 400
    with pytest.raises(AppError) as exc:
        validate_markdown("x" * 200_001)
    assert exc.value.status == 400