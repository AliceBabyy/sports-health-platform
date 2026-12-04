"""V2.32 随记局部写工具授权迁移：给已授权 `update_note` 的角色/通用对话补上 `patch_note`。

作用范围：
- `agent_personas.tool_grants`（角色白名单）
- `agent_chat_defaults.tool_grants`（通用对话白名单）

只处理显式白名单：`None` 仍表示全部工具，不动；已有 `patch_note` 不重复追加。
幂等执行，可重复运行。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.modules.agent.chat_defaults import AgentChatDefault
from app.modules.agent.models import AgentPersona
from database import SessionLocal

ANCHOR = "update_note"
NEW_TOOL = "patch_note"


def _add(grants: list[str] | None) -> list[str] | None:
    if grants is None or ANCHOR not in grants or NEW_TOOL in grants:
        return grants
    added: list[str] = []
    for name in grants:
        added.append(name)
        if name == ANCHOR:
            added.append(NEW_TOOL)
    return list(dict.fromkeys(added))


def main() -> None:
    db = SessionLocal()
    try:
        changed = 0
        for row in db.query(AgentPersona).all():
            grants = _add(list(row.tool_grants) if row.tool_grants is not None else None)
            if grants != row.tool_grants:
                row.tool_grants = grants
                changed += 1

        for row in db.query(AgentChatDefault).all():
            grants = _add(list(row.tool_grants) if row.tool_grants is not None else None)
            if grants != row.tool_grants:
                row.tool_grants = grants
                changed += 1

        db.commit()
        print(f"随记局部写工具授权迁移完成：更新 {changed} 条记录")
    finally:
        db.close()


if __name__ == "__main__":
    main()
