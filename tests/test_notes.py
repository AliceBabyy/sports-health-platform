"""随记单测：CRUD、软删除、便签排序、笔记搜索优先级、AI 取数预算与身份隔离。"""
import asyncio
from datetime import datetime

import pytest

from app.core.exceptions import AppError
from app.modules.agent.tools.definitions import get_notes
from app.modules.notes import service
from app.modules.notes.models import Note
from app.modules.notes.schemas import NoteIn

U1, U2 = 1, 2


def _sticky(content: str, *, title: str = "", sort: int | None = None):
    payload = {"note_type": "sticky", "title": title, "content": content}
    if sort is not None:
        payload["sort"] = sort
    return NoteIn(**payload)


def _note(title: str, *, content: str = "", summary: str | None = None, sort: int | None = None):
    payload = {"note_type": "note", "title": title, "content": content, "summary": summary}
    if sort is not None:
        payload["sort"] = sort
    return NoteIn(**payload)


# ---------- 便签 ----------

def test_sticky_crud_and_auto_sort(db):
    first = service.create_note(db, U1, _sticky("第一条", title="A"))
    second = service.create_note(db, U1, _sticky("第二条"))
    assert first["sort"] == 1 and second["sort"] == 2
    assert second["title"] == ""

    listing = service.list_stickies(db, U1)
    assert listing["total"] == 2
    assert [r["id"] for r in listing["list"]] == [first["id"], second["id"]]

    updated = service.update_note(db, U1, first["id"], _sticky("改过", title="A2"))
    assert updated["content"] == "改过" and updated["title"] == "A2"
    assert updated["sort"] == 1  # 未传 sort 不改排序


def test_sticky_requires_some_content(db):
    with pytest.raises(AppError) as exc:
        service.create_note(db, U1, _sticky("  "))
    assert exc.value.status == 400


def test_sticky_color_default_and_update(db):
    plain = service.create_note(db, U1, _sticky("默认色"))
    assert plain["color"] == "paper"

    colored = service.create_note(db, U1, NoteIn(note_type="sticky", content="薄荷", color="mint"))
    assert colored["color"] == "mint"
    assert service.list_stickies(db, U1)["list"][1]["color"] == "mint"

    # 只改颜色，不动标题与正文
    changed = service.update_note(db, U1, colored["id"], NoteIn(note_type="sticky", color="peach"))
    assert changed["color"] == "peach"
    assert changed["content"] == "薄荷"

    # 笔记一律 paper，不参与配色
    note = service.create_note(db, U1, NoteIn(note_type="note", title="笔记", color="lilac"))
    assert note["color"] == "paper"


def test_sticky_color_rejects_unknown_value(db):
    with pytest.raises(ValueError):
        NoteIn(note_type="sticky", content="x", color="rainbow")


def test_pin_default_and_toggle(db):
    sticky = service.create_note(db, U1, _sticky("普通"))
    assert sticky["pinned"] is False

    pinned = service.update_note(db, U1, sticky["id"], NoteIn(note_type="sticky", pinned=True))
    assert pinned["pinned"] is True
    assert pinned["content"] == "普通"  # 只改置顶不清正文

    unpinned = service.update_note(db, U1, sticky["id"], NoteIn(note_type="sticky", pinned=False))
    assert unpinned["pinned"] is False


def test_pinned_stickies_sort_first(db):
    normal = service.create_note(db, U1, _sticky("普通"))
    pinned = service.create_note(db, U1, NoteIn(note_type="sticky", content="置顶", pinned=True))
    assert [r["id"] for r in service.list_stickies(db, U1)["list"]] == [pinned["id"], normal["id"]]


def test_pinned_notes_sort_first_and_survive_search(db):
    older = service.create_note(db, U1, _note("普通笔记", content="睡眠"))
    pinned = service.create_note(db, U1, NoteIn(note_type="note", title="置顶笔记", content="睡眠", pinned=True))
    # 置顶优先于 sort 与更新时间
    assert [r["id"] for r in service.list_notes(db, U1, 1, 10)["list"]] == [pinned["id"], older["id"]]
    assert service.list_notes(db, U1, 1, 10)["list"][0]["pinned"] is True

    searched = service.list_notes(db, U1, 1, 10, keyword="睡眠")
    assert [r["id"] for r in searched["list"]] == [pinned["id"], older["id"]]
    assert service.search_for_ai(db, U1, "睡眠", "all")["notes"][0]["id"] == pinned["id"]


def test_reorder_stickies(db):
    a = service.create_note(db, U1, _sticky("a"))
    b = service.create_note(db, U1, _sticky("b"))
    c = service.create_note(db, U1, _sticky("c"))
    result = service.reorder_stickies(db, U1, [c["id"], a["id"], b["id"]])
    assert result["updated"] == 3
    assert [r["id"] for r in service.list_stickies(db, U1)["list"]] == [c["id"], a["id"], b["id"]]


# ---------- 笔记 ----------

def test_note_requires_title(db):
    with pytest.raises(AppError) as exc:
        service.create_note(db, U1, _note("   "))
    assert exc.value.status == 400


def test_note_ordering_sort_first_then_updated(db):
    no_sort = service.create_note(db, U1, _note("按时间", content="正文"))
    weighted = service.create_note(db, U1, _note("按权重", sort=1))
    # 把「按时间」的更新时间调晚，仍应排在带 sort 的笔记之后
    db.query(Note).filter(Note.id == no_sort["id"]).update(
        {"updated_at": datetime(2030, 1, 1, 10, 0, 0)}
    )
    db.commit()

    listing = service.list_notes(db, U1, 1, 10)
    assert [r["id"] for r in listing["list"]] == [weighted["id"], no_sort["id"]]
    assert "content" not in listing["list"][0]


def test_note_search_priority_title_then_summary_then_content(db):
    on_content = service.create_note(db, U1, _note("无关标题 A", content="这里提到了睡眠"))
    on_summary = service.create_note(db, U1, _note("无关标题 B", summary="关于睡眠的安排", content="正文"))
    on_title = service.create_note(db, U1, _note("睡眠记录", content="正文"))

    listing = service.list_notes(db, U1, 1, 10, keyword="睡眠")
    assert [r["id"] for r in listing["list"]] == [on_title["id"], on_summary["id"], on_content["id"]]
    assert listing["total"] == 3


def test_soft_delete_hidden_everywhere(db):
    note = service.create_note(db, U1, _note("要删的笔记", content="睡眠"))
    sticky = service.create_note(db, U1, _sticky("要删的便签"))
    assert service.delete_note(db, U1, note["id"]) is True
    assert service.delete_note(db, U1, sticky["id"]) is True
    assert service.delete_note(db, U1, note["id"]) is False  # 已删，不再重复命中

    assert service.list_notes(db, U1)["total"] == 0
    assert service.list_stickies(db, U1)["total"] == 0
    assert service.search_for_ai(db, U1, "睡眠", "all")["count"] == 0
    with pytest.raises(AppError):
        service.get_note(db, U1, note["id"])


def test_user_isolation(db):
    note = service.create_note(db, U1, _note("用户一的笔记", content="睡眠"))
    assert service.list_notes(db, U2)["total"] == 0
    with pytest.raises(AppError):
        service.get_note(db, U2, note["id"])
    with pytest.raises(AppError):
        service.update_note(db, U2, note["id"], _note("改标题"))
    assert service.delete_note(db, U2, note["id"]) is False
    assert service.search_for_ai(db, U2, "睡眠", "all")["count"] == 0


# ---------- AI 取数 ----------

def test_ai_search_matches_and_reports_fields(db):
    service.create_note(db, U1, _note("睡眠记录", content="正文"))
    service.create_note(db, U1, _sticky("今天睡眠很好"))

    result = service.search_for_ai(db, U1, "睡眠", "all")
    assert result["count"] == 2
    assert result["matched"]["title"] == 1
    by_title = [n for n in result["notes"] if n["matched_in"] == ["title"]]
    assert len(by_title) == 1


def test_ai_search_budget_truncates_long_content(db):
    long_text = "睡眠" + "x" * (service.AI_ITEM_CHARS + 500)
    service.create_note(db, U1, _note("长文", content=long_text))

    result = service.search_for_ai(db, U1, "", "all")
    assert result["count"] == 1
    item = result["notes"][0]
    assert item["truncated"] is True
    assert len(item["content"]) == service.AI_ITEM_CHARS
    assert result["budget"]["used_chars"] == service.AI_ITEM_CHARS


def test_ai_search_total_budget_omits_extra_notes(db):
    # 每条 1500 字，8 条就会超过 12000 的总预算
    for i in range(9):
        service.create_note(db, U1, _note("长文 %d" % i, content="x" * service.AI_ITEM_CHARS))
    result = service.search_for_ai(db, U1, "", "all")
    assert result["total"] == 9
    assert result["budget"]["omitted"] >= 1
    assert result["budget"]["used_chars"] <= service.AI_MAX_CHARS


def test_get_notes_tool_injects_user_identity(db, monkeypatch):
    service.create_note(db, U1, _note("用户一", content="睡眠"))
    monkeypatch.setattr(
        "app.modules.agent.tools.definitions.SessionLocal",
        lambda: _SessionCtx(db),
    )
    result = asyncio.run(get_notes.ainvoke({"keyword": "睡眠"}, config={"configurable": {"user_id": U1}}))
    assert result["count"] == 1
    assert result["notes"][0]["title"] == "用户一"

    with pytest.raises(AppError):
        asyncio.run(get_notes.ainvoke({}, config={"configurable": {}}))


class _SessionCtx:
    """把测试 session 包成 with 上下文，避免工具内部关闭共享会话。"""

    def __init__(self, session):
        self.session = session

    def __enter__(self):
        return self.session

    def __exit__(self, exc_type, exc, tb):
        return False


# ---------- 混合检索（向量不可用时按关键词走） ----------

def test_search_reports_keyword_mode_without_embedding(db):
    note = service.create_note(db, U1, _note("睡眠复盘", content="昨晚睡了 6 小时"))
    service.create_note(db, U1, _note("无关", content="买菜"))

    result = service.search_for_ai(db, U1, "睡眠", "all")
    assert result["retrieval"]["mode"] == "keyword"
    assert result["total"] == 1
    assert result["notes"][0]["id"] == note["id"]
    assert result["notes"][0]["matched_by"] == "keyword"
    assert result["notes"][0]["matched_in"] == ["title"]


def test_rrf_fuse_prefers_two_way_hits():
    # 两路都命中（id=2）应排在只有单路命中的前面；同分时 id 小的在前
    keyword_ids = [1, 2, 3]
    vector_ids = [2, 4]
    ordered, scores = service.rrf_fuse(keyword_ids, vector_ids, k=60)
    assert ordered[0] == 2
    assert scores[2] > scores[1] > 0
    assert set(ordered) == {1, 2, 3, 4}


def test_rrf_fuse_keyword_only_keeps_order():
    ordered, _ = service.rrf_fuse([7, 8, 9], [], k=60)
    assert ordered == [7, 8, 9]


def test_note_embedding_text_joins_and_truncates():
    from app.modules.notes import embedding as note_embedding

    text = note_embedding.build_text("标题", "摘要", "正文")
    assert text == "标题\n摘要\n正文"
    long_text = note_embedding.build_text("", None, "x" * (note_embedding.NOTE_TEXT_CHARS + 20))
    assert len(long_text) == note_embedding.NOTE_TEXT_CHARS

