"""V2.33 随记块读授权迁移：给已授权 `get_notes` 的显式白名单补 `get_note_chunks`。

只处理显式白名单（JSON 数组）：
- `NULL` 表示全部工具，不动；
- 有 `get_notes` 才补 `get_note_chunks`，已存在不重复追加；
- 顺带兜底 `update_note` → `patch_note`（V2.32 已迁过一次，这里幂等）。
不新增任何写权限：没有 `update_note` 的白名单不会因此获得正文写能力。
"""
import json

import psycopg2

DSN = "postgresql://postgres:123456@127.0.0.1:5432/sports-health-platform"

READ_SOURCE = "get_notes"
READ_NEW = "get_note_chunks"
WRITE_SOURCE = "update_note"
WRITE_NEW = "patch_note"


def _merge(grants):
    if grants is None:
        return None, []
    added = []
    if READ_SOURCE in grants and READ_NEW not in grants:
        grants.append(READ_NEW)
        added.append(READ_NEW)
    if WRITE_SOURCE in grants and WRITE_NEW not in grants:
        grants.append(WRITE_NEW)
        added.append(WRITE_NEW)
    return grants, added


def run() -> None:
    conn = psycopg2.connect(DSN)
    conn.autocommit = False
    updated = 0
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, tool_grants FROM agent_personas")
            personas = cur.fetchall()
            for persona_id, grants in personas:
                new_grants, added = _merge(grants)
                if added:
                    cur.execute(
                        "UPDATE agent_personas SET tool_grants = %s::jsonb WHERE id = %s",
                        (json.dumps(new_grants, ensure_ascii=False), persona_id),
                    )
                    updated += 1
                    print(f"persona {persona_id}: +{', '.join(added)}")

            cur.execute("SELECT id, tool_grants FROM agent_chat_defaults")
            defaults = cur.fetchall()
            for row_id, grants in defaults:
                new_grants, added = _merge(grants)
                if added:
                    cur.execute(
                        "UPDATE agent_chat_defaults SET tool_grants = %s::jsonb WHERE id = %s",
                        (json.dumps(new_grants, ensure_ascii=False), row_id),
                    )
                    updated += 1
                    print(f"chat_defaults {row_id}: +{', '.join(added)}")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    print(f"完成：更新 {updated} 条显式白名单")


if __name__ == "__main__":
    run()
