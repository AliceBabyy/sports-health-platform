# -*- coding: utf-8 -*-
"""历史随记切块 + 块向量回填（幂等）。

用法：
    python scripts/backfill_note_chunks.py [--limit 20] [--dry-run] [--sleep 0.5]

- 先按当前正文重建每条笔记的块（`reindex_note` 会复用同 hash 的旧向量）；
- 再补齐缺失或换模型后的块向量；向量不可用时只切块，检索自动退回关键词。
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import models_registry  # noqa: F401,E402  注册全部表
from app.modules.notes import chunk_embedding  # noqa: E402
from app.modules.notes.chunks import reindex_note  # noqa: E402
from app.modules.notes.models import Note  # noqa: E402
from database import SessionLocal  # noqa: E402


def run(limit: int | None, dry_run: bool, sleep: float) -> None:
    db = SessionLocal()
    try:
        query = db.query(Note).filter(Note.deleted_at.is_(None)).order_by(Note.updated_at.desc())
        if limit:
            query = query.limit(limit)
        notes = query.all()
        print(f"待处理随记 {len(notes)} 条；dry_run={dry_run}")
        if dry_run:
            from app.modules.notes.chunking import split_chunks

            for row in notes:
                pieces = split_chunks(row.content or "")
                print(f"  note={row.id} chars={len(row.content or '')} chunks={len(pieces)}")
            return

        total_chunks = 0
        for row in notes:
            count = reindex_note(db, row.id)
            db.commit()
            total_chunks += count
            embedded = chunk_embedding.embed_note_chunks_now(row.id) if chunk_embedding.is_enabled() else False
            print(f"  note={row.id} chunks={count} vectors={'ok' if embedded else 'skip'}")
            if sleep:
                time.sleep(sleep)
        print(f"完成：{len(notes)} 条随记，{total_chunks} 块")
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--sleep", type=float, default=0.0)
    args = parser.parse_args()
    run(args.limit, args.dry_run, args.sleep)
