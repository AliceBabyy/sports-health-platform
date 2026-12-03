# -*- coding: utf-8 -*-
# 2026-12 随记语义检索（幂等，可重复执行）：
# 1) 安装 pgvector 扩展；2) notes 增加 embedding（1024 维，qwen3.7-text-embedding 的维度）、
#    embedding_model（记录算向量用的模型别名，换模型后可判断哪些需要重算）、embedding_at；
# 3) 建 HNSW 余弦索引，只覆盖已有向量的行。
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
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
        cur.execute("ALTER TABLE notes ADD COLUMN IF NOT EXISTS embedding vector(1024)")
        cur.execute("ALTER TABLE notes ADD COLUMN IF NOT EXISTS embedding_model varchar(64)")
        cur.execute("ALTER TABLE notes ADD COLUMN IF NOT EXISTS embedding_at timestamp")
        cur.execute(
            "COMMENT ON COLUMN notes.embedding IS %s",
            ("标题/摘要/正文拼成的检索文本的向量（1024 维，余弦距离），AI 取数做语义召回用",),
        )
        cur.execute(
            "COMMENT ON COLUMN notes.embedding_model IS %s",
            ("生成该向量时的模型别名；与当前 embed.notes 路由不一致时由回填脚本重算",),
        )
        cur.execute(
            "COMMENT ON COLUMN notes.embedding_at IS %s",
            ("向量最后写入时间，NULL 表示还没算过",),
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS ix_notes_embedding ON notes "
            "USING hnsw (embedding vector_cosine_ops) WHERE embedding IS NOT NULL"
        )
    conn.close()
    print("OK: pgvector + notes.embedding 已就绪（幂等，无重复副作用）")


if __name__ == "__main__":
    run()
