# -*- coding: utf-8 -*-
# 2026-12 随记向量回填（幂等，可重复执行）：
# 把没有向量、或向量是用别的模型算的历史便签 / 笔记重新向量化一份。
# 用法：
#   python scripts/backfill_notes_embedding.py            # 回填全部待补的
#   python scripts/backfill_notes_embedding.py --limit 50 # 只补最近 50 条
#   python scripts/backfill_notes_embedding.py --dry-run  # 只统计不写入
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.modules.notes import embedding as note_embedding  # noqa: E402
from database import SessionLocal  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="随记向量回填")
    parser.add_argument("--limit", type=int, default=0, help="最多回填多少条（0 = 全部）")
    parser.add_argument("--dry-run", action="store_true", help="只统计待回填数量，不调用模型")
    parser.add_argument("--sleep", type=float, default=0.0, help="每条之间等待秒数，避免触发限流")
    args = parser.parse_args()

    alias = note_embedding.active_alias()
    if not alias:
        print("未配置 embed.notes 路由（/system/ai → 功能路由），无法回填")
        raise SystemExit(1)

    with SessionLocal() as db:
        ids = note_embedding.ids_needing_embedding(db, alias, args.limit or None)

    print(f"模型 {alias}；待回填 {len(ids)} 条")
    if args.dry_run:
        print("dry-run：不写入")
        return

    ok = failed = 0
    started = time.time()
    for index, note_id in enumerate(ids, start=1):
        if note_embedding.embed_note_now(note_id):
            ok += 1
        else:
            failed += 1
        if index % 20 == 0 or index == len(ids):
            print(f"  进度 {index}/{len(ids)}  成功 {ok}  失败 {failed}")
        if args.sleep:
            time.sleep(args.sleep)

    with SessionLocal() as db:
        left = len(note_embedding.ids_needing_embedding(db, alias))
    print(f"完成：成功 {ok}，失败 {failed}，剩余待回填 {left}，耗时 {time.time() - started:.1f}s")


if __name__ == "__main__":
    main()
