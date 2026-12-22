"""同步 ``app/ai/knowledge/<kb_key>/`` 源库到内置知识库（幂等）。

每个知识库一个子目录：目录名即 ``kb_key``，内含 ``kb.json`` 元数据与任意 Markdown 文档。

用法：
    python scripts/sync_knowledge.py --update
    python scripts/sync_knowledge.py --only fitness_principles --update
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.modules.knowledge import source  # noqa: E402
from database import SessionLocal  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="同步 app/ai/knowledge 源库到内置知识库")
    parser.add_argument("--root", default=str(source.KNOWLEDGE_ROOT), help="知识库源库根目录")
    parser.add_argument("--only", help="只同步指定 kb_key")
    parser.add_argument("--update", action="store_true", help="文档内容有变化时覆盖已有文档")
    args = parser.parse_args()

    with SessionLocal() as db:
        try:
            result = source.sync_sources(
                db,
                Path(args.root),
                update=args.update,
                only=args.only,
            )
        except Exception as exc:
            message = getattr(exc, "message", None) or str(exc)
            print(f"同步失败：{message}")
            return 1

    print(
        f"知识库：新建 {len(result['bases_created'])}，更新元数据 {len(result['bases_updated'])}；"
        f"文档：新增 {len(result['created'])}，更新 {len(result['updated'])}，"
        f"跳过 {len(result['skipped'])}，失败 {len(result['failed'])}"
    )
    for name in result["bases_created"]:
        print(f"  [新库] {name}")
    for name in result["bases_updated"]:
        print(f"  [更新库] {name}")
    for name in result["created"]:
        print(f"  + {name}")
    for name in result["updated"]:
        print(f"  ~ {name}")
    for name in result["skipped"]:
        print(f"  = {name}")
    for name, reason in result["failed"]:
        print(f"  ! {name}：{reason}")
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())