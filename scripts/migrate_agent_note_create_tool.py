"""V2.35 随记新建工具授权迁移。

作用范围：
- `agent_personas.tool_grants`：已有随记写权限（`update_note` 或 `patch_note`）的角色补 `create_note`；
- `agent_chat_defaults.tool_grants`：已有 `get_notes` 的通用对话补 `create_note`，让普通用户能从对话直接保存笔记 / 便签。

只处理显式白名单：`None` 仍表示全部工具，不动；已有 `create_note` 不重复追加。
幂等执行，可重复运行。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.modules.agent.chat_defaults import AgentChatDefault
from app.modules.agent.models import AgentPersona
from database import SessionLocal

NEW_TOOL = "create_note"
PERSONA_ANCHORS = {"update_note", "patch_note"}
CHAT_ANCHOR = "get_notes"


def _add_after(grants: list[str], anchors: set[str]) -> list[str]:
    if NEW_TOOL in grants or not (anchors & set(grants)):
        return grants
    added: list[str] = []
    for name in grants:
        added.append(name)
        if name in anchors:
            added.append(NEW_TOOL)
    return list(dict.fromkeys(added))


def main() -> None:
    db = SessionLocal()
    try:
        changed = 0
        for row in db.query(AgentPersona).all():
            if row.tool_grants is None:
                continue
            grants = list(row.tool_grants)
            updated = _add_after(grants, PERSONA_ANCHORS)
            if updated != grants:
                row.tool_grants = updated
                changed += 1

        for row in db.query(AgentChatDefault).all():
            if row.tool_grants is None:
                continue
            grants = list(row.tool_grants)
            updated = _add_after(grants, {CHAT_ANCHOR})
            if updated != grants:
                row.tool_grants = updated
                changed += 1

        db.commit()
        print(f"随记新建工具授权迁移完成：更新 {changed} 条记录")
    finally:
        db.close()


if __name__ == "__main__":
    main()
