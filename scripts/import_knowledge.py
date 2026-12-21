"""把 Markdown 资料导入指定内置知识库（幂等，按来源文件名匹配文档）。

先用管理员账号在 /system/knowledge 创建知识库，再执行：

    python scripts/import_knowledge.py --kb fitness_principles --path app/ai/knowledge/fitness_principles
    python scripts/import_knowledge.py --kb sex_diff --path some-file.md --update

- 只接收 ``.md`` / ``.markdown``；
- 同一篇文档（同知识库 + 同来源名）内容 hash 未变则跳过；
- 内容变化默认跳过，加 ``--update`` 才覆盖重建（未变块沿用原 id 与向量）；
- 新文档与更新后的文档都会排队补向量（由入库服务自动处理）。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.modules.knowledge import service  # noqa: E402
from app.modules.knowledge.chunking import (  # noqa: E402
    ALLOWED_SUFFIXES,
    MAX_DOC_CHARS,
    content_hash,
    normalise_markdown,
)
from app.modules.knowledge.models import KnowledgeBase, KnowledgeDocument  # noqa: E402
from database import SessionLocal  # noqa: E402

_H1_RE = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)


def _preferred_title(text: str, fallback: str) -> str:
    match = _H1_RE.search(text)
    if match:
        title = match.group(1).strip().strip("#").strip()
        if title:
            return title[:120]
    return fallback[:120]


def _iter_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path] if path.suffix.lower() in ALLOWED_SUFFIXES else []
    return sorted(
        item for item in path.rglob("*")
        if item.is_file() and item.suffix.lower() in ALLOWED_SUFFIXES
    )


def import_path(db, kb: KnowledgeBase, path: Path, *, update: bool = False) -> dict:
    result = {"created": [], "updated": [], "skipped": [], "failed": []}
    files = _iter_files(path)
    if not files:
        raise SystemExit(f"没有找到 Markdown 文件：{path}")
    for file_path in files:
        rel_source = (
            file_path.name if path.is_file() else file_path.relative_to(path).as_posix()
        )[:160]
        try:
            text = file_path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = file_path.read_text(encoding="gb18030")
            except UnicodeDecodeError:
                result["failed"].append((rel_source, "编码无法识别"))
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
                service.update_document(
                    db, existing.id, title=existing.title, source=rel_source, content=text
                )
                result["updated"].append(rel_source)
                continue
            title = _preferred_title(text, file_path.stem)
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


def main() -> None:
    parser = argparse.ArgumentParser(description="导入 Markdown 资料到内置知识库")
    parser.add_argument("--kb", required=True, help="知识库键（kb_key）")
    parser.add_argument("--path", required=True, help="Markdown 文件或目录")
    parser.add_argument("--update", action="store_true", help="内容有变化时覆盖已有文档")
    args = parser.parse_args()

    with SessionLocal() as db:
        kb = db.query(KnowledgeBase).filter(KnowledgeBase.kb_key == args.kb).first()
        if kb is None:
            raise SystemExit(f"知识库不存在：{args.kb}（请先在 /system/knowledge 创建）")
        result = import_path(db, kb, Path(args.path), update=args.update)

    print(f"知识库 {args.kb}：新增 {len(result['created'])}，更新 {len(result['updated'])}，"
          f"跳过 {len(result['skipped'])}，失败 {len(result['failed'])}")
    for name in result["created"]:
        print(f"  + {name}")
    for name in result["updated"]:
        print(f"  ~ {name}")
    for name in result["skipped"]:
        print(f"  = {name}")
    for name, reason in result["failed"]:
        print(f"  ! {name}：{reason}")
    if result["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()