# -*- coding: utf-8 -*-
# 2026-12 随记置顶迁移（幂等，可重复执行）：
# notes 增加 pinned 布尔列（默认 false）。便签置顶在页面上单独放顶部一栏，笔记置顶排列表最前并加标识。
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import psycopg2  # noqa: E402

DSN = "postgresql://postgres:123456@127.0.0.1:5432/sports-health-platform"


def run() -> None:
    conn = psycopg2.connect(DSN)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(
            "ALTER TABLE notes ADD COLUMN IF NOT EXISTS pinned boolean NOT NULL DEFAULT false"
        )
        cur.execute(
            "COMMENT ON COLUMN notes.pinned IS %s",
            ("置顶：便签单独放顶部一栏，笔记排在列表最前并加标识",),
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS ix_notes_user_type_pinned ON notes (user_id, note_type, pinned)"
        )
    conn.close()
    print("OK: notes.pinned 已就绪（幂等，无重复副作用）")


if __name__ == "__main__":
    run()
