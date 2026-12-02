# -*- coding: utf-8 -*-
# 2026-12 随记便签配色迁移（幂等，可重复执行）：
# notes 增加 color 列（便签底色，马卡龙浅色系；笔记始终存 paper），并补 CHECK 约束与中文注释。
# 取值：paper 纸白 / butter 奶油黄 / mint 薄荷绿 / sky 雾霾蓝 / blossom 樱粉 / lilac 香芋紫 / peach 蜜桃橙。
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import psycopg2  # noqa: E402

DSN = "postgresql://postgres:123456@127.0.0.1:5432/sports-health-platform"

COLOR_COMMENT = "便签底色：paper/butter/mint/sky/blossom/lilac/peach；笔记不使用"


def run() -> None:
    conn = psycopg2.connect(DSN)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(
            "ALTER TABLE notes ADD COLUMN IF NOT EXISTS color varchar(16) NOT NULL DEFAULT 'paper'"
        )
        cur.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'ck_notes_color'
                ) THEN
                    ALTER TABLE notes ADD CONSTRAINT ck_notes_color
                        CHECK (color IN ('paper', 'butter', 'mint', 'sky', 'blossom', 'lilac', 'peach'));
                END IF;
            END $$;
            """
        )
        cur.execute("COMMENT ON COLUMN notes.color IS %s", (COLOR_COMMENT,))
    conn.close()
    print("OK: notes.color 已就绪（幂等，无重复副作用）")


if __name__ == "__main__":
    run()
