"""内置知识库工具授权迁移（幂等）：给已有显式工具白名单补充知识库只读工具。

规则：
- ``tool_grants`` 为 NULL（全部工具）的不动，运行时自动包含新工具；
- 显式白名单里有 ``search_skill_knowledge`` 才补 ``search_knowledge``，
  有 ``get_skill_chunks`` 才补 ``get_knowledge_chunks``，已存在不重复追加；
- 健身教练内置角色（``training_coach``）显式白名单额外补两个知识库只读工具；
- 不新增任何写权限，也不改动 ``knowledge_grants``（NULL=全部启用知识库）。

用法（部署后在生产服务器执行一次）：
    python scripts/migrate_agent_knowledge_tools.py
"""
import json
from typing import Iterable

from sqlalchemy import text

from database import engine

READ_SOURCE = "search_skill_knowledge"
READ_NEW = "search_knowledge"
READ_SOURCE_NEW = "get_skill_chunks"
READ_NEW_CHUNKS = "get_knowledge_chunks"
KNOWLEDGE_TOOLS = [READ_NEW, READ_NEW_CHUNKS]
COACH_KEY = "training_coach"


def _merge(grants: list[str], extra: Iterable[str]) -> tuple[list[str], list[str]]:
    merged = list(grants)
    added: list[str] = []
    for tool_name in extra:
        if tool_name not in merged:
            merged.append(tool_name)
            added.append(tool_name)
    return merged, added


def _merge_row(grants: list[str] | None, *, is_coach: bool = False) -> tuple[list[str] | None, list[str]]:
    if grants is None:
        return None, []
    merged, added = _merge(grants, KNOWLEDGE_TOOLS if is_coach else [])
    if READ_SOURCE in merged:
        merged, more = _merge(merged, [READ_NEW])
        added.extend(more)
    if READ_SOURCE_NEW in merged:
        merged, more = _merge(merged, [READ_NEW_CHUNKS])
        added.extend(more)
    # 去重并保持稳定输出
    deduped = list(dict.fromkeys(merged))
    return deduped, list(dict.fromkeys(added))


def run() -> None:
    updated = 0
    with engine.begin() as conn:
        rows = conn.execute(text(
            "SELECT id, scope, persona_key, tool_grants FROM agent_personas"
        )).fetchall()
        for row in rows:
            persona_id, scope, persona_key, grants = row
            is_coach = scope == "system" and persona_key == COACH_KEY
            merged, added = _merge_row(grants, is_coach=is_coach)
            if added:
                conn.execute(
                    text("UPDATE agent_personas SET tool_grants = CAST(:grants AS jsonb) WHERE id = :id"),
                    {"grants": json.dumps(merged, ensure_ascii=False), "id": persona_id},
                )
                updated += 1
                print(f"persona {persona_id}（{persona_key}）：+{', '.join(added)}")
        defaults = conn.execute(text(
            "SELECT id, tool_grants FROM agent_chat_defaults"
        )).fetchall()
        for row_id, grants in defaults:
            merged, added = _merge_row(grants)
            if added:
                conn.execute(
                    text("UPDATE agent_chat_defaults SET tool_grants = CAST(:grants AS jsonb) WHERE id = :id"),
                    {"grants": json.dumps(merged, ensure_ascii=False), "id": row_id},
                )
                updated += 1
                print(f"chat_defaults {row_id}：+{', '.join(added)}")
    print(f"完成：更新 {updated} 条显式白名单")


if __name__ == "__main__":
    run()