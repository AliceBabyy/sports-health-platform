"""把 Markdown 资料导入指定内置知识库（幂等，按来源文件名匹配文档）。

日常维护完整源库请优先使用 ``scripts/sync_knowledge.py``（同步 ``app/ai/knowledge/``）；
本脚本用于临时导入单个文件或单个知识库目录：

    python scripts/import_knowledge.py --kb fitness_principles --path app/ai/knowledge/fitness_principles
    python scripts/import_knowledge.py --kb sex_diff --path some-file.md --update

- 只接收 ``.md`` / ``.markdown``；
- 同一篇文档（同知识库 + 同来源名）内容 hash 未变则跳过；
- 内容变化默认跳过，加 ``--update`` 才覆盖重建（未变块沿用原 id 与向量）；
- 新文档与更新后的文档都会排队补向量（由入库服务自动处理）。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.modules.knowledge import importer  # noqa: E402
from app.modules.knowledge.models import KnowledgeBase  # noqa: E402
from database import SessionLocal  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="导入 Markdown 资料到内置知识库")
    parser.add_argument("--kb", required=True, help="知识库键（kb_key）")
    parser.add_argument("--path", required=True, help="Markdown 文件或目录")
    parser.add_argument("--update", action="store_true", help="内容有变化时覆盖已有文档")
    args = parser.parse_args()

    with SessionLocal() as db:
        kb = db.query(KnowledgeBase).filter(KnowledgeBase.kb_key == args.kb).first()
        if kb is None:
            raise SystemExit(f"知识库不存在：{args.kb}（请先在 /system/knowledge 创建或运行 sync_knowledge.py）")
        result = importer.import_path(db, kb, Path(args.path), update=args.update)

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