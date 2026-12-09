"""技能知识库索引：扫描技能包的 `references/`，切块落库，按文件 hash 增量重建。

职责边界：
- 只索引 `references/` 下的文本；`SKILL.md` 是根指令，执行技能时已整篇返回，不重复切块。
- 文件 hash 不变直接跳过；变了才重建该文件的块，按 `text_hash` 复用未变块与已有向量。
- 索引写入只在脚本与后台任务里发生；检索工具只读，不写索引。
"""
from __future__ import annotations

import hashlib
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.orm import Session

from app.ai.skills import InvalidSkillPackage, SkillPackage, get_package, read_source
from app.core.exceptions import AppError
from database import SessionLocal
from .chunking import split_source
from .models import SkillChunk, SkillKnowledgeFile

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="skill-index")
_pending: set[str] = set()
_pending_lock = threading.Lock()


def file_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def source_texts(package: SkillPackage) -> dict[str, str]:
    """技能包要索引的源文件：source -> 全文。"""
    result: dict[str, str] = {}
    for source in package.references:
        try:
            result[source] = read_source(package.key, source)
        except InvalidSkillPackage as exc:
            logger.warning("技能知识源读取失败 %s/%s：%s", package.key, source, exc)
    return result


def _rebuild_source(db: Session, skill_key: str, source: str, source_hash: str, text: str) -> int:
    """重建单个文件的块；同 hash 的块沿用原行（id 与向量都不动）。"""
    pieces = split_source(text)
    old_rows = (
        db.query(SkillChunk)
        .filter(SkillChunk.skill_key == skill_key, SkillChunk.source == source)
        .order_by(SkillChunk.ordinal)
        .all()
    )
    for row in old_rows:
        row.ordinal = -(row.ordinal + 1)
    db.flush()

    by_hash: dict[str, SkillChunk] = {}
    for row in old_rows:
        by_hash.setdefault(row.text_hash, row)

    for piece in pieces:
        row = by_hash.pop(piece.text_hash, None)
        if row is None:
            db.add(SkillChunk(
                skill_key=skill_key, source=source, source_hash=source_hash,
                ordinal=piece.ordinal, heading_path=piece.heading_path[:400],
                start_offset=piece.start, end_offset=piece.end,
                text=piece.text, text_hash=piece.text_hash,
            ))
            continue
        row.source_hash = source_hash
        row.ordinal = piece.ordinal
        row.heading_path = piece.heading_path[:400]
        row.start_offset = piece.start
        row.end_offset = piece.end
        row.text = piece.text

    for row in by_hash.values():
        db.delete(row)
    db.flush()
    return len(pieces)


def index_skill(db: Session, skill_key: str, *, force: bool = False, embed: bool = True) -> dict:
    """重建一个技能的块索引；返回本次实际重建与跳过的文件。调用方负责最终 commit。"""
    package = get_package(skill_key)
    if package is None:
        raise AppError(404, f"技能包不存在：{skill_key}")

    texts = source_texts(package)
    rows = {
        row.source: row
        for row in db.query(SkillKnowledgeFile)
        .filter(SkillKnowledgeFile.skill_key == package.key)
        .all()
    }
    rebuilt: list[str] = []
    skipped: list[str] = []
    for source, text in texts.items():
        digest = file_hash(text)
        row = rows.pop(source, None)
        if row is not None and not force and row.file_hash == digest and row.chunk_count > 0:
            skipped.append(source)
            continue
        count = _rebuild_source(db, package.key, source, digest, text)
        if row is None:
            row = SkillKnowledgeFile(skill_key=package.key, source=source)
            db.add(row)
        row.file_hash = digest
        row.char_count = len(text)
        row.chunk_count = count
        rebuilt.append(source)

    for stale in rows.values():
        db.query(SkillChunk).filter(
            SkillChunk.skill_key == package.key, SkillChunk.source == stale.source
        ).delete(synchronize_session="fetch")
        db.delete(stale)
    db.flush()

    total_chunks = (
        db.query(SkillChunk)
        .filter(SkillChunk.skill_key == package.key)
        .count()
    )
    db.commit()

    embedded = 0
    if embed:
        from . import embedding
        embedded = embedding.embed_skill_now(package.key)

    return {
        "skill": package.key,
        "files": len(texts),
        "chunks": total_chunks,
        "rebuilt": rebuilt,
        "skipped": skipped,
        "embedded": embedded,
    }


def is_stale(db: Session, skill_key: str, texts: dict[str, str] | None = None) -> bool:
    """索引是否过期：文件集合变化、任一文件 hash 变化或还没有块，都算过期。"""
    package = get_package(skill_key)
    if package is None:
        raise AppError(404, f"技能包不存在：{skill_key}")
    texts = source_texts(package) if texts is None else texts
    rows = {
        row.source: row
        for row in db.query(SkillKnowledgeFile)
        .filter(SkillKnowledgeFile.skill_key == package.key)
        .all()
    }
    if set(rows) != set(texts):
        return True
    for source, text in texts.items():
        if rows[source].file_hash != file_hash(text) or rows[source].chunk_count <= 0:
            return True
    return False


def _worker(skill_key: str) -> None:
    try:
        with SessionLocal() as db:
            index_skill(db, skill_key)
    except Exception:  # 索引失败不影响当前回答，检索退回内存关键词
        logger.exception("技能知识库索引失败 skill=%s", skill_key)
    finally:
        with _pending_lock:
            _pending.discard(skill_key)


def schedule_index(skill_key: str) -> None:
    """检索发现索引过期时在后台重建；同一技能只排一次。"""
    with _pending_lock:
        if skill_key in _pending:
            return
        _pending.add(skill_key)
    _executor.submit(_worker, skill_key)


def prune_missing(db: Session, valid_keys: set[str]) -> int:
    """清理已从磁盘删除的技能包索引；返回删除的技能数。"""
    rows = db.query(SkillKnowledgeFile.skill_key).distinct().all()
    removed = 0
    for (skill_key,) in rows:
        if skill_key in valid_keys:
            continue
        db.query(SkillChunk).filter(SkillChunk.skill_key == skill_key).delete(synchronize_session="fetch")
        db.query(SkillKnowledgeFile).filter(SkillKnowledgeFile.skill_key == skill_key).delete(
            synchronize_session="fetch"
        )
        removed += 1
    if removed:
        db.commit()
    return removed
