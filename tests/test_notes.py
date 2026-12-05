"""随记单测：CRUD、软删除、便签排序、笔记搜索优先级、AI 取数预算、关键词优先检索与身份隔离。"""
import asyncio
from datetime import datetime

import pytest

from app.core.exceptions import AppError
from app.modules.agent.tools.action_definitions import ACTION_TOOLS
from app.modules.agent.tools.definitions import get_notes
from app.modules.agent.tools.note_actions import (
    CreateNoteIn,
    create_note_tool,
    patch_note_tool,
    update_note_tool,
)
from app.modules.notes import service
from app.modules.notes.models import Note, NoteRevision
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


def test_search_skips_vector_when_keyword_hits_enough(db, monkeypatch):
    service.create_note(db, U1, _note("睡眠复盘", content="昨晚睡了 6 小时"))
    service.create_note(db, U1, _note("睡眠计划", content="今晚 11 点睡"))
    calls = []

    def _fake_semantic(*args, **kwargs):
        calls.append(args)
        return []

    monkeypatch.setattr(service.note_embedding, "semantic_ids", _fake_semantic)
    result = service.search_for_ai(db, U1, "睡眠", "all", limit=2)
    assert result["retrieval"] == {
        "mode": "keyword", "order": "keyword_first",
        "keyword_hits": 2, "vector_hits": 0, "fused": 2,
    }
    assert calls == []
    assert [item["matched_by"] for item in result["notes"]] == ["keyword", "keyword"]


def test_search_appends_vector_only_to_fill_the_gap(db, monkeypatch):
    hit = service.create_note(db, U1, _note("睡眠复盘", content="昨晚睡了 6 小时"))
    semantic = service.create_note(db, U1, _note("作息记录", content="每天 23:00 上床"))
    monkeypatch.setattr(
        service.note_embedding, "semantic_ids",
        lambda *args, **kwargs: [(semantic["id"], 0.91), (hit["id"], 0.88)],
    )
    result = service.search_for_ai(db, U1, "睡眠", "all", limit=3)
    assert result["retrieval"]["mode"] == "hybrid"
    assert result["retrieval"]["order"] == "keyword_first"
    assert result["retrieval"]["keyword_hits"] == 1
    assert result["retrieval"]["vector_hits"] == 1
    # 关键词命中在前，向量补位在后；同一 id 不会重复
    assert [item["id"] for item in result["notes"]] == [hit["id"], semantic["id"]]
    assert [item["matched_by"] for item in result["notes"]] == ["keyword", "vector"]


def test_search_uses_vector_when_keyword_has_no_hit(db, monkeypatch):
    semantic = service.create_note(db, U1, _note("自由泳换气", content="换气节奏是 3 划一次"))
    monkeypatch.setattr(
        service.note_embedding, "semantic_ids",
        lambda *args, **kwargs: [(semantic["id"], 0.83)],
    )
    result = service.search_for_ai(db, U1, "呼吸节奏", "all", limit=5)
    assert result["retrieval"]["mode"] == "hybrid"
    assert result["retrieval"]["keyword_hits"] == 0
    assert result["notes"][0]["id"] == semantic["id"]
    assert result["notes"][0]["matched_by"] == "vector"


def test_note_embedding_text_joins_and_truncates():
    from app.modules.notes import embedding as note_embedding

    text = note_embedding.build_text("标题", "摘要", "正文")
    assert text == "标题\n摘要\n正文"
    long_text = note_embedding.build_text("", None, "x" * (note_embedding.NOTE_TEXT_CHARS + 20))
    assert len(long_text) == note_embedding.NOTE_TEXT_CHARS


# ---------- 随记修改工具（受控写） ----------

def _run_create(tool_input: dict, user_id: int = U1, db=None, monkeypatch=None):
    import app.modules.agent.tools.note_actions as note_actions

    if monkeypatch is not None:
        monkeypatch.setattr(note_actions, "SessionLocal", lambda: _SessionCtx(db))
    return asyncio.run(create_note_tool.ainvoke(
        tool_input, config={"configurable": {"user_id": user_id}}
    ))


def test_create_note_registered_as_write_tool():
    from app.modules.agent.tools.catalog import tool_options

    assert "create_note" in [tool.name for tool in ACTION_TOOLS]
    kinds = {item["name"]: item["kind"] for item in tool_options()}
    assert kinds["create_note"] == "write"


def test_create_note_saves_note_with_explicit_title(db, monkeypatch):
    result = _run_create(
        {
            "note_type": "note",
            "title": "训练复盘",
            "summary": "本周总结",
            "content": "# 训练复盘\n\n深蹲 80kg。",
            "pinned": True,
        },
        db=db, monkeypatch=monkeypatch,
    )
    assert result["status"] == "created"
    assert result["note_id"] and result["note_type"] == "note"
    assert result["title"] == "训练复盘" and result["pinned"] is True
    row = db.get(Note, result["note_id"])
    db.refresh(row)
    assert row.user_id == U1
    assert row.summary == "本周总结" and "深蹲 80kg" in row.content


def test_create_note_derives_title_from_heading(db, monkeypatch):
    result = _run_create(
        {"content": "## 下肢训练\n\n- 深蹲\n- 硬拉"},
        db=db, monkeypatch=monkeypatch,
    )
    assert result["title"] == "下肢训练"
    assert result["char_count"] > 0


def test_create_sticky_accepts_blank_title_and_color(db, monkeypatch):
    result = _run_create(
        {"note_type": "sticky", "content": "记得拉伸", "color": "mint"},
        db=db, monkeypatch=monkeypatch,
    )
    assert result["note_type"] == "sticky" and result["title"] == ""
    assert result["color"] == "mint"
    row = db.get(Note, result["note_id"])
    db.refresh(row)
    assert row.user_id == U1 and row.summary is None


def test_create_note_schema_rejects_bad_fields():
    with pytest.raises(ValueError):
        CreateNoteIn(note_type="note", title="", content="")
    with pytest.raises(ValueError):
        CreateNoteIn(note_type="note", title="标题", color="mint")
    with pytest.raises(ValueError):
        CreateNoteIn(note_type="sticky", content="短句", summary="不该有摘要")
    with pytest.raises(ValueError):
        CreateNoteIn(note_type="sticky", content="短句", user_id=1)


def test_create_note_requires_user_identity(db, monkeypatch):
    import app.modules.agent.tools.note_actions as note_actions

    monkeypatch.setattr(note_actions, "SessionLocal", lambda: _SessionCtx(db))
    with pytest.raises(AppError):
        asyncio.run(create_note_tool.ainvoke(
            {"note_type": "sticky", "content": "无身份"}, config={"configurable": {}},
        ))


def _run_update(tool_input: dict, user_id: int = U1, db=None, monkeypatch=None):
    import app.modules.agent.tools.note_actions as note_actions

    if monkeypatch is not None:
        monkeypatch.setattr(note_actions, "SessionLocal", lambda: _SessionCtx(db))
    return asyncio.run(update_note_tool.ainvoke(
        tool_input, config={"configurable": {"user_id": user_id}}
    ))


def test_update_note_registered_as_action_tool():
    assert "update_note" in [tool.name for tool in ACTION_TOOLS]


def test_tool_catalog_marks_every_action_tool_as_write():
    from app.modules.agent.tools.catalog import tool_options

    kinds = {item["name"]: item["kind"] for item in tool_options()}
    for tool in ACTION_TOOLS:
        assert kinds[tool.name] == "write", tool.name
    assert kinds["update_note"] == "write"
    assert kinds["get_notes"] == "read"


def test_update_note_changes_only_given_fields(db, monkeypatch):
    target = service.create_note(db, U1, _note("原稿", summary="旧摘要", content="旧正文"))
    result = _run_update(
        {"note_id": target["id"], "title": "新标题", "pinned": True},
        db=db, monkeypatch=monkeypatch,
    )
    assert result["status"] == "updated"
    assert result["changed"] == ["pinned", "title"]
    assert "标题" in result["summary"] and "置顶" in result["summary"]
    row = db.get(Note, target["id"])
    db.refresh(row)
    assert row.title == "新标题"
    assert row.pinned is True
    assert row.summary == "旧摘要" and row.content == "旧正文"


def test_update_note_clears_summary_with_empty_string(db, monkeypatch):
    target = service.create_note(db, U1, _note("有摘要", summary="要清掉", content="正文"))
    result = _run_update(
        {"note_id": target["id"], "summary": ""}, db=db, monkeypatch=monkeypatch,
    )
    assert result["status"] == "updated" and result["changed"] == ["summary"]
    row = db.get(Note, target["id"])
    db.refresh(row)
    assert row.summary is None


def test_update_note_reports_no_change(db, monkeypatch):
    target = service.create_note(db, U1, _note("保持不变", content="正文"))
    result = _run_update(
        {"note_id": target["id"], "title": "保持不变"}, db=db, monkeypatch=monkeypatch,
    )
    assert result["status"] == "no_change"
    assert result["changed"] == []


def test_update_note_rejects_other_users_note(db, monkeypatch):
    other = service.create_note(db, U2, _note("别人的"))
    with pytest.raises(AppError):
        _run_update({"note_id": other["id"], "title": "改"}, db=db, monkeypatch=monkeypatch)


def test_update_note_rejects_note_color_but_allows_sticky_color(db, monkeypatch):
    note = service.create_note(db, U1, _note("笔记"))
    with pytest.raises(AppError):
        _run_update({"note_id": note["id"], "color": "mint"}, db=db, monkeypatch=monkeypatch)

    sticky = service.create_note(db, U1, _sticky("便签"))
    result = _run_update(
        {"note_id": sticky["id"], "color": "mint"}, db=db, monkeypatch=monkeypatch,
    )
    assert result["status"] == "updated" and result["color"] == "mint"


def test_update_note_requires_a_field_and_user_identity(db, monkeypatch):
    from app.modules.agent.tools.note_actions import UpdateNoteIn

    with pytest.raises(ValueError):
        UpdateNoteIn(note_id=1)

    target = service.create_note(db, U1, _note("原稿"))
    import app.modules.agent.tools.note_actions as note_actions

    monkeypatch.setattr(note_actions, "SessionLocal", lambda: _SessionCtx(db))
    with pytest.raises(AppError):
        asyncio.run(update_note_tool.ainvoke(
            {"note_id": target["id"], "title": "新"}, config={"configurable": {}},
        ))


def test_update_note_schema_has_no_content_field():
    """正文不能再整篇覆盖：模型只看到截断正文时，只允许走 patch_note。"""
    from app.modules.agent.tools.note_actions import UpdateNoteIn

    with pytest.raises(ValueError):
        UpdateNoteIn(note_id=1, content="整篇覆盖")


# ---------- 随记局部改正文（patch_note） ----------

LONG_CONTENT = (
    "## 上肢\n卧推 4 组\n\n"
    "## 下肢\n深蹲 5 组\n腿举 3 组\n\n"
    "## 排除\n不跑跳\n"
)


def _run_patch(tool_input: dict, user_id: int = U1, db=None, monkeypatch=None):
    import app.modules.agent.tools.note_actions as note_actions

    if monkeypatch is not None:
        monkeypatch.setattr(note_actions, "SessionLocal", lambda: _SessionCtx(db))
    return asyncio.run(patch_note_tool.ainvoke(
        tool_input, config={"configurable": {"user_id": user_id}}
    ))


def _patched(note_id: int, updated_at: str, operations: list, **kwargs):
    return _run_patch(
        {"note_id": note_id, "expected_updated_at": updated_at, "operations": operations},
        **kwargs,
    )


def test_patch_note_registered_and_catalogued_as_write():
    from app.modules.agent.tools.catalog import tool_options

    assert "patch_note" in [tool.name for tool in ACTION_TOOLS]
    kinds = {item["name"]: item["kind"] for item in tool_options()}
    assert kinds["patch_note"] == "write"
    assert kinds["update_note"] == "write"


def test_patch_note_append_keeps_tail_and_writes_snapshot(db, monkeypatch):
    target = service.create_note(db, U1, _note("训练计划", content=LONG_CONTENT))
    before = service.get_note(db, U1, target["id"])
    result = _patched(
        target["id"], before["updated_at"],
        [{"op": "append", "text": "以上为本周安排"}],
        db=db, monkeypatch=monkeypatch,
    )
    assert result["status"] == "updated" and result["applied"] == ["append"]
    row = db.get(Note, target["id"])
    db.refresh(row)
    assert row.content.startswith(LONG_CONTENT.rstrip("\n"))
    assert row.content.endswith("以上为本周安排")
    assert "## 下肢" in row.content and "## 排除" in row.content
    revision = db.query(NoteRevision).filter(NoteRevision.note_id == target["id"]).one()
    assert revision.before_content == LONG_CONTENT
    assert revision.changed_fields == "content"
    assert revision.source == "ai"


def test_patch_note_replace_section_keeps_heading_and_next_section(db, monkeypatch):
    target = service.create_note(db, U1, _note("训练计划", content=LONG_CONTENT))
    updated_at = service.get_note(db, U1, target["id"])["updated_at"]
    _patched(
        target["id"], updated_at,
        [{"op": "replace_section", "heading": "## 下肢", "body": "只做腿举 3 组"}],
        db=db, monkeypatch=monkeypatch,
    )
    content = db.get(Note, target["id"]).content
    assert "## 下肢\n只做腿举 3 组\n\n## 排除\n不跑跳" in content
    assert "深蹲" not in content
    assert "## 上肢\n卧推 4 组" in content


def test_patch_note_insert_after_section(db, monkeypatch):
    target = service.create_note(db, U1, _note("训练计划", content=LONG_CONTENT))
    updated_at = service.get_note(db, U1, target["id"])["updated_at"]
    _patched(
        target["id"], updated_at,
        [{"op": "insert_after_section", "heading": "上肢", "text": "## 热身\n肩袖拉伸"}],
        db=db, monkeypatch=monkeypatch,
    )
    content = db.get(Note, target["id"]).content
    assert "## 上肢\n卧推 4 组\n\n## 热身\n肩袖拉伸\n\n## 下肢" in content


def test_patch_note_ignores_headings_inside_code_fence(db, monkeypatch):
    content = "## 计划\n```bash\n# 这不是标题\necho hi\n```\n## 排除\n不跑跳"
    target = service.create_note(db, U1, _note("含代码", content=content))
    updated_at = service.get_note(db, U1, target["id"])["updated_at"]
    _patched(
        target["id"], updated_at,
        [{"op": "replace_section", "heading": "## 排除", "body": "只走路"}],
        db=db, monkeypatch=monkeypatch,
    )
    result = db.get(Note, target["id"]).content
    assert "```bash\n# 这不是标题\necho hi\n```" in result
    assert result.endswith("## 排除\n只走路\n")


def test_patch_note_replace_text_requires_unique_hit(db, monkeypatch):
    target = service.create_note(db, U1, _note("重复", content="深蹲 3 组\n深蹲 5 组"))
    updated_at = service.get_note(db, U1, target["id"])["updated_at"]
    with pytest.raises(AppError) as exc:
        _patched(
            target["id"], updated_at,
            [{"op": "replace_text", "old_text": "深蹲", "new_text": "硬拉"}],
            db=db, monkeypatch=monkeypatch,
        )
    assert exc.value.status == 409

    missed = service.create_note(db, U1, _note("没有", content="abc"))
    missed_at = service.get_note(db, U1, missed["id"])["updated_at"]
    with pytest.raises(AppError) as exc:
        _patched(
            missed["id"], missed_at,
            [{"op": "replace_text", "old_text": "zzz", "new_text": "y"}],
            db=db, monkeypatch=monkeypatch,
        )
    assert exc.value.status == 409

    single = service.create_note(db, U1, _note("唯一", content="abc def"))
    single_at = service.get_note(db, U1, single["id"])["updated_at"]
    _patched(
        single["id"], single_at,
        [{"op": "replace_text", "old_text": "abc", "new_text": "xyz"}],
        db=db, monkeypatch=monkeypatch,
    )
    assert db.get(Note, single["id"]).content == "xyz def"


def test_patch_note_rejects_stale_version_with_409(db, monkeypatch):
    target = service.create_note(db, U1, _note("计划", content=LONG_CONTENT))
    with pytest.raises(AppError) as exc:
        _patched(
            target["id"], "2000-01-01T00:00:00",
            [{"op": "append", "text": "尾注"}],
            db=db, monkeypatch=monkeypatch,
        )
    assert exc.value.status == 409
    assert db.get(Note, target["id"]).content == LONG_CONTENT
    assert db.query(NoteRevision).count() == 0


def test_patch_note_rejects_other_users_note(db, monkeypatch):
    other = service.create_note(db, U2, _note("别人的", content="正文"))
    with pytest.raises(AppError) as exc:
        _patched(
            other["id"], "2026-01-01T00:00:00",
            [{"op": "append", "text": "x"}],
            db=db, monkeypatch=monkeypatch,
        )
    assert exc.value.status == 404


def test_patch_note_reports_no_change_for_duplicate_append(db, monkeypatch):
    target = service.create_note(db, U1, _note("已含尾注", content="正文\n\n尾注"))
    updated_at = service.get_note(db, U1, target["id"])["updated_at"]
    result = _patched(
        target["id"], updated_at,
        [{"op": "append", "text": "尾注"}],
        db=db, monkeypatch=monkeypatch,
    )
    assert result["status"] == "no_change"
    assert result["skipped"] == ["append"]
    assert db.query(NoteRevision).count() == 0
    assert db.get(Note, target["id"]).content == "正文\n\n尾注"


