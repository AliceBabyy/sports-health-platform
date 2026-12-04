"""随记块级能力：切块、重建、块级读取、块级写入与块级工具。"""
import asyncio

import pytest
from pydantic import ValidationError

from app.core.exceptions import AppError
from app.modules.agent.tools.definitions import get_note_chunks, get_notes
from app.modules.agent.tools.note_actions import patch_note_tool
from app.modules.notes import service
from app.modules.notes.chunking import split_chunks, text_hash
from app.modules.notes.chunks import page_chunks, read_chunks, reindex_note
from app.modules.notes.models import Note, NoteChunk
from app.modules.notes.patch import PatchNoteIn
from app.modules.notes.schemas import NoteIn

U1, U2 = 1, 2


def _note(title: str, content: str = "", summary: str | None = None):
    return NoteIn(note_type="note", title=title, content=content, summary=summary)


def _content() -> str:
    return (
        "## 上肢\n卧推 4 组\n\n"
        "## 下肢\n深蹲 5 组\n腿举 3 组\n\n"
        "## 排除\n不跑跳\n"
    )


def _session_ctx(db):
    class _Ctx:
        def __enter__(self):
            return db

        def __exit__(self, *args):
            return False

    return _Ctx()


# ---------- 切块 ----------

def test_split_chunks_covers_content_and_is_deterministic():
    content = _content()
    pieces = split_chunks(content)
    assert pieces
    assert all(content[p.start:p.end] == p.text for p in pieces)
    assert [p.ordinal for p in pieces] == list(range(len(pieces)))
    assert [p.text_hash for p in pieces] == [text_hash(p.text) for p in pieces]
    again = split_chunks(content)
    assert [(p.start, p.end, p.text_hash) for p in pieces] == [
        (p.start, p.end, p.text_hash) for p in again
    ]
    assert any("下肢" in p.heading_path for p in pieces)


def test_split_chunks_ignores_fence_heading_and_keeps_table_whole():
    content = (
        "## 计划\n```bash\n# 不是标题\necho hi\n```\n\n"
        "## 表格\n| a | b |\n| - | - |\n| 1 | 2 |\n"
    )
    pieces = split_chunks(content)
    assert len({p.heading_path for p in pieces}) >= 2
    assert all("不是标题" not in p.heading_path for p in pieces)
    table_chunk = [p for p in pieces if "| a | b |" in p.text][0]
    assert "| 1 | 2 |" in table_chunk.text


def test_split_chunks_cuts_long_paragraph_by_sentence():
    content = "## 长段\n" + ("这是一句。" * 300)
    pieces = split_chunks(content)
    assert len(pieces) > 1
    assert all(len(p.text) <= 800 for p in pieces)
    assert "".join(p.text for p in pieces) == content


def test_split_chunks_splits_long_table_by_rows():
    rows = ["| 动作 | 组数 | 次数 | 备注 |", "| - | - | - | - |"]
    rows += [f"| 深蹲{i} | 4 | 12 | 注意膝盖方向与呼吸节奏 |" for i in range(80)]
    content = "## 计划\n" + "\n".join(rows) + "\n"
    pieces = split_chunks(content)
    table_pieces = [p for p in pieces if p.text.lstrip().startswith("|")]
    assert len(table_pieces) > 1
    for piece in table_pieces:
        lines = [line for line in piece.text.splitlines() if line.strip()]
        assert all(line.lstrip().startswith("|") for line in lines)
        assert all(line.count("|") == 5 for line in lines)
    assert table_pieces[0].text.lstrip().startswith("| 动作")
    assert "".join(p.text for p in table_pieces) == "\n".join(rows) + "\n"


def test_split_chunks_splits_long_code_by_lines():
    lines = ["```python"] + [f"value_{i} = compute({i}, '完整代码行')" for i in range(200)] + ["```"]
    content = "## 代码\n" + "\n".join(lines) + "\n"
    pieces = split_chunks(content)
    code_pieces = [p for p in pieces if "```" in p.text]
    assert len(code_pieces) > 1
    for piece in code_pieces:
        for line in piece.text.splitlines():
            if line.strip() and not line.startswith("## "):
                assert line in lines


# ---------- 重建 ----------

def test_create_note_builds_chunks_and_patch_rebuilds(db):
    target = service.create_note(db, U1, _note("训练", _content()))
    chunks = db.query(NoteChunk).filter(NoteChunk.note_id == target["id"]).all()
    assert chunks and "".join(c.text for c in chunks) == _content()

    updated = service.update_note(db, U1, target["id"], _note("训练", _content() + "\n补一句"))
    assert updated["id"] == target["id"]
    db.expire_all()
    chunks = db.query(NoteChunk).filter(NoteChunk.note_id == target["id"]).all()
    assert "".join(c.text for c in chunks) == _content() + "\n补一句"


def test_soft_delete_removes_chunks(db):
    target = service.create_note(db, U1, _note("训练", _content()))
    service.delete_note(db, U1, target["id"])
    assert db.query(NoteChunk).filter(NoteChunk.note_id == target["id"]).count() == 0


def _chunk_snapshot(db, note_id):
    rows = db.query(NoteChunk).filter(NoteChunk.note_id == note_id).order_by(
        NoteChunk.ordinal
    ).all()
    return {row.ordinal: (row.id, row.text_hash, row.heading_path) for row in rows}


def test_reindex_keeps_unchanged_chunk_ids(db):
    target = service.create_note(db, U1, _note("训练", _content()))
    before = _chunk_snapshot(db, target["id"])
    service.update_note(
        db, U1, target["id"], _note("训练", _content().replace("卧推 4 组", "卧推 5 组"))
    )
    db.expire_all()
    after = _chunk_snapshot(db, target["id"])
    assert set(before) == set(after)
    # 只有上肢块变了；下肢、排除两块 id 与 hash 原样保留。
    assert after[1][0] == before[1][0] and after[1][1] == before[1][1]
    assert after[2][0] == before[2][0] and after[2][1] == before[2][1]
    assert after[0][0] != before[0][0]


def test_reindex_preserves_ids_when_inserting_section_before(db):
    target = service.create_note(db, U1, _note("训练", _content()))
    before = _chunk_snapshot(db, target["id"])
    service.update_note(
        db, U1, target["id"], _note("训练", "## 热身\n开合跳 3 组\n\n" + _content())
    )
    db.expire_all()
    after = _chunk_snapshot(db, target["id"])
    assert len(after) == len(before) + 1
    # 原三块整体后移一位，id 不能变，否则旧的 chunk_id 凭据全部失效。
    for old_ordinal, (old_id, old_hash, _heading) in before.items():
        assert after[old_ordinal + 1][0] == old_id
        assert after[old_ordinal + 1][1] == old_hash


def test_page_chunks_lists_whole_note(db):
    target = service.create_note(db, U1, _note("训练", _content()))
    data = page_chunks(db, U1, target["id"])
    assert data["count"] == data["total"] == 3
    assert data["truncated"] is False
    assert [item["ordinal"] for item in data["chunks"]] == [0, 1, 2]
    with pytest.raises(AppError):
        page_chunks(db, U2, target["id"])


# ---------- 块级读取 ----------

def test_read_chunks_by_ids_and_keyword(db):
    target = service.create_note(db, U1, _note("训练", _content()))
    chunks = db.query(NoteChunk).filter(NoteChunk.note_id == target["id"]).order_by(
        NoteChunk.ordinal
    ).all()
    chosen = chunks[0]

    by_id = read_chunks(db, U1, target["id"], "", [chosen.id], 10)
    assert by_id["count"] == 1 and by_id["chunks"][0]["text"] == chosen.text
    assert by_id["updated_at"]

    by_keyword = read_chunks(db, U1, target["id"], "深蹲", None, 10)
    assert by_keyword["count"] >= 1
    assert any("深蹲" in item["text"] for item in by_keyword["chunks"])
    assert by_keyword["retrieval"]["keyword_hits"] >= 1

    listing = read_chunks(db, U1, target["id"], "", None, 2)
    assert listing["count"] == 2 and listing["mode"] == "list"


def test_read_chunks_rejects_other_user_and_foreign_chunk(db):
    target = service.create_note(db, U1, _note("训练", _content()))
    other = service.create_note(db, U1, _note("别的", "别的内容"))
    other_chunk = db.query(NoteChunk).filter(NoteChunk.note_id == other["id"]).first()
    with pytest.raises(AppError) as exc:
        read_chunks(db, U1, target["id"], "", [other_chunk.id], 10)
    assert exc.value.status == 404

    with pytest.raises(AppError) as exc:
        read_chunks(db, U2, target["id"], "", None, 10)
    assert exc.value.status == 404


def test_get_notes_returns_outline_and_trace(db, monkeypatch):
    target = service.create_note(db, U1, _note("训练", _content()))

    import app.modules.notes.service as notes_service

    result = notes_service.search_for_ai(db, U1, "训练", "all", 10)
    assert result["notes"][0]["id"] == target["id"]
    assert result["notes"][0]["outline"]
    assert result["notes"][0]["outline"][0]["chunk_id"]
    assert result["trace"][0]["stage"] == "keyword"


# ---------- 块级写入 ----------

def test_patch_note_replace_chunk_keeps_other_chunks(db, monkeypatch):
    target = service.create_note(db, U1, _note("训练", _content()))
    chunks = db.query(NoteChunk).filter(NoteChunk.note_id == target["id"]).order_by(
        NoteChunk.ordinal
    ).all()
    lower = [c for c in chunks if "深蹲" in c.text][0]
    updated_at = service.get_note(db, U1, target["id"])["updated_at"]

    import app.modules.agent.tools.note_actions as note_actions
    monkeypatch.setattr(note_actions, "SessionLocal", lambda: _session_ctx(db))
    result = asyncio.run(patch_note_tool.ainvoke({
        "note_id": target["id"],
        "expected_updated_at": updated_at,
        "operations": [{
            "op": "replace_chunk",
            "chunk_id": lower.id,
            "expected_text_hash": lower.text_hash,
            "body": "## 下肢\n只做腿举 3 组",
        }],
    }, config={"configurable": {"user_id": U1}}))

    assert result["status"] == "updated" and result["reindexed_chunks"]
    db.expire_all()
    content = db.get(Note, target["id"]).content
    assert "## 上肢\n卧推 4 组" in content
    assert "只做腿举 3 组" in content and "深蹲 5 组" not in content
    assert "只做腿举 3 组\n\n## 排除" in content
    assert "## 排除\n不跑跳" in content


def test_patch_note_append_to_chunk(db, monkeypatch):
    target = service.create_note(db, U1, _note("训练", _content()))
    chunk = db.query(NoteChunk).filter(NoteChunk.note_id == target["id"]).order_by(
        NoteChunk.ordinal
    ).first()
    updated_at = service.get_note(db, U1, target["id"])["updated_at"]

    import app.modules.agent.tools.note_actions as note_actions
    monkeypatch.setattr(note_actions, "SessionLocal", lambda: _session_ctx(db))
    result = asyncio.run(patch_note_tool.ainvoke({
        "note_id": target["id"],
        "expected_updated_at": updated_at,
        "operations": [{
            "op": "append_to_chunk",
            "chunk_id": chunk.id,
            "expected_text_hash": chunk.text_hash[:8],
            "text": "（补一句）",
        }],
    }, config={"configurable": {"user_id": U1}}))
    assert result["status"] == "updated"
    assert [step["stage"] for step in result["trace"]] == [
        "lock", "verify", "apply", "snapshot", "commit", "reindex", "embed",
    ]
    db.expire_all()
    assert "（补一句）" in db.get(Note, target["id"]).content


def test_patch_note_append_to_chunk_keeps_blank_line_before_next_heading(db, monkeypatch):
    """块尾本身带空行时，追加内容要插在空行之前，不能把下一节标题粘在句末。"""
    target = service.create_note(db, U1, _note("训练", _content()))
    chunk = db.query(NoteChunk).filter(
        NoteChunk.note_id == target["id"], NoteChunk.heading_path.contains("下肢")
    ).one()
    updated_at = service.get_note(db, U1, target["id"])["updated_at"]

    import app.modules.agent.tools.note_actions as note_actions
    monkeypatch.setattr(note_actions, "SessionLocal", lambda: _session_ctx(db))
    result = asyncio.run(patch_note_tool.ainvoke({
        "note_id": target["id"],
        "expected_updated_at": updated_at,
        "operations": [{
            "op": "append_to_chunk",
            "chunk_id": chunk.id,
            "expected_text_hash": chunk.text_hash[:8],
            "text": "（补一句）",
        }],
    }, config={"configurable": {"user_id": U1}}))
    assert result["status"] == "updated"
    db.expire_all()
    content = db.get(Note, target["id"]).content
    assert "腿举 3 组\n\n（补一句）\n\n## 排除" in content
    assert "（补一句）## 排除" not in content


def test_patch_note_rejects_stale_chunk_hash(db, monkeypatch):
    target = service.create_note(db, U1, _note("训练", _content()))
    chunk = db.query(NoteChunk).filter(NoteChunk.note_id == target["id"]).first()
    updated_at = service.get_note(db, U1, target["id"])["updated_at"]

    import app.modules.agent.tools.note_actions as note_actions
    monkeypatch.setattr(note_actions, "SessionLocal", lambda: _session_ctx(db))
    with pytest.raises(AppError) as exc:
        asyncio.run(patch_note_tool.ainvoke({
            "note_id": target["id"],
            "expected_updated_at": updated_at,
            "operations": [{
                "op": "replace_chunk",
                "chunk_id": chunk.id,
                "expected_text_hash": "0" * 64,
                "body": "x",
            }],
        }, config={"configurable": {"user_id": U1}}))
    assert exc.value.status == 409


def test_patch_note_forbids_mixing_chunk_and_text_ops():
    with pytest.raises(ValidationError):
        PatchNoteIn(
            note_id=1,
            expected_updated_at="2026-01-01T00:00:00",
            operations=[
                {"op": "append", "text": "x"},
                {"op": "replace_chunk", "chunk_id": 1, "expected_text_hash": "abcdefgh", "body": "y"},
            ],
        )


def test_get_note_chunks_tool_wraps_read(db, monkeypatch):
    target = service.create_note(db, U1, _note("训练", _content()))
    chunk = db.query(NoteChunk).filter(NoteChunk.note_id == target["id"]).first()

    import app.modules.agent.tools.definitions as definitions
    monkeypatch.setattr(definitions, "SessionLocal", lambda: _session_ctx(db))
    result = asyncio.run(get_note_chunks.ainvoke(
        {"note_id": target["id"], "chunk_ids": [chunk.id]},
        config={"configurable": {"user_id": U1}},
    ))
    assert result["count"] == 1
    assert result["chunks"][0]["chunk_id"] == chunk.id
    assert result["trace"][-1]["stage"] == "result"


def test_get_notes_tool_includes_outline(db, monkeypatch):
    service.create_note(db, U1, _note("训练", _content()))
    import app.modules.agent.tools.definitions as definitions
    monkeypatch.setattr(definitions, "SessionLocal", lambda: _session_ctx(db))
    result = asyncio.run(get_notes.ainvoke(
        {"keyword": "训练"}, config={"configurable": {"user_id": U1}}
    ))
    assert result["notes"][0]["outline"]
