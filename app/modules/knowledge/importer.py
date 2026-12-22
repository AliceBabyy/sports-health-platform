"""Markdown 目录/文件导入：按「知识库 + 来源相对路径」幂等新增或更新文档。

供 ``scripts/import_knowledge.py`` 与 ``app/ai/knowledge`` 源库同步共用。
"""
from __future__ import annotations

import re
from pathlib import Path

from . import service
from .chunking import ALLOWED_SUFFIXES, MAX_DOC_CHARS, content_hash, normalise_markdown
from .models import KnowledgeBase, KnowledgeDocument

_H1_RE = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)


def preferred_title(text: str, fallback: str) -> str:
    match = _H1_RE.search(text)
    if match:
        title = match.group(1).strip().strip("#").strip()
        if title:
            return title[:120]
    return fallback[:120]


def iter_markdown_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path] if path.suffix.lower() in ALLOWED_SUFFIXES else []
    return sorted(
        item for item in path.rglob("*")
        if item.is_file() and item.suffix.lower() in ALLOWED_SUFFIXES
    )


def _read_text(file_path: Path) -> tuple[str | None, str | None]:
    try:
        return file_path.read_text(encoding="utf-8-sig"), None
    except UnicodeDecodeError:
        try:
            return file_path.read_text(encoding="gb18030"), None
        except UnicodeDecodeError:
            return None, "编码无法识别"


def import_path(db, kb: KnowledgeBase, path: Path, *, update: bool = False) -> dict:
    """导入文件或目录，返回 created / updated / skipped / failed 四类结果。"""
    result = {"created": [], "updated": [], "skipped": [], "failed": []}
    files = iter_markdown_files(path)
    if not files:
        raise SystemExit(f"没有找到 Markdown 文件：{path}")
    for file_path in files:
        rel_source = (
            file_path.name if path.is_file() else file_path.relative_to(path).as_posix()
        )[:160]
        text, error = _read_text(file_path)
        if error:
            result["failed"].append((rel_source, error))
            continue
        if len(text.strip()) > MAX_DOC_CHARS:
            result["failed"].append((rel_source, f"超过 {MAX_DOC_CHARS} 字符，请拆分"))
            continue
        try:
            existing = (
                db.query(KnowledgeDocument)
                .filter(
                    KnowledgeDocument.kb_id == kb.id,
                    KnowledgeDocument.source == rel_source,
                )
                .first()
            )
            if existing is not None:
                current = service.get_document(db, existing.id)
                if content_hash(normalise_markdown(text)) == current["content_hash"]:
                    result["skipped"].append(rel_source)
                    continue
                if not update:
                    result["skipped"].append(f"{rel_source}（内容有变化，加 --update 覆盖）")
                    continue
                new_title = preferred_title(text, file_path.stem)
                title = existing.title
                if new_title != existing.title:
                    duplicate = (
                        db.query(KnowledgeDocument.id)
                        .filter(
                            KnowledgeDocument.kb_id == kb.id,
                            KnowledgeDocument.title == new_title,
                            KnowledgeDocument.id != existing.id,
                        )
                        .first()
                    )
                    title = new_title if duplicate is None else f"{new_title}（{file_path.stem}）"[:120]
                service.update_document(
                    db, existing.id, title=title, source=rel_source, content=text
                )
                result["updated"].append(rel_source)
                continue
            title = preferred_title(text, file_path.stem)
            title_exists = (
                db.query(KnowledgeDocument.id)
                .filter(KnowledgeDocument.kb_id == kb.id, KnowledgeDocument.title == title)
                .first()
            )
            if title_exists is not None:
                title = f"{title}（{file_path.stem}）"[:120]
            service.create_document(
                db, kb.id, title=title, source=rel_source, content=text
            )
            result["created"].append(rel_source)
        except Exception as exc:  # 单篇失败不中断其余文件
            result["failed"].append((rel_source, str(exc)))
    return result