# -*- coding: utf-8 -*-
# 2026-12 AI 模型能力扩展（幂等）：ai_models 增加 supports_embedding，
# 用于在 /system/ai 里把「向量化」模型和对话模型区分开；embed.notes 功能路由只能选带该能力的模型。
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import psycopg2  # noqa: E402

from config import settings  # noqa: E402


def dsn() -> str:
    return settings.database_url.replace("postgresql+psycopg2://", "postgresql://")


def run() -> None:
    conn = psycopg2.connect(dsn())
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(
            "ALTER TABLE ai_models ADD COLUMN IF NOT EXISTS supports_embedding boolean NOT NULL DEFAULT false"
        )
        cur.execute(
            "COMMENT ON COLUMN ai_models.supports_embedding IS %s",
            ("向量化能力：调用来源的 /embeddings，供随记语义检索使用",),
        )
    conn.close()
    print("OK: ai_models.supports_embedding 已就绪（幂等，无重复副作用）")


if __name__ == "__main__":
    run()
