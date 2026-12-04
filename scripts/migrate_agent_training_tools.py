"""V2.31 健身写工具改名迁移：把旧 `save_workout_plan` 授权替换为四个新工具。

作用范围：
- `agent_personas.tool_grants`（角色白名单）
- `agent_chat_defaults.tool_grants`（通用对话白名单）

只替换旧工具名，保留其余授权不变；NULL 仍表示全部工具，不处理。
幂等执行，可重复运行。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.modules.agent.chat_defaults import AgentChatDefault
from app.modules.agent.models import AgentPersona
from database import SessionLocal

OLD_TOOL = "save_workout_plan"
NEW_TOOLS = [
    "create_training_plans",
    "update_training_plans",
    "delete_training_plans",
    "update_training_records",
]


def _replace(grants: list[str] | None) -> list[str] | None:
    if grants is None or OLD_TOOL not in grants:
        return grants
    replaced: list[str] = []
    for name in grants:
        if name == OLD_TOOL:
            replaced.extend(NEW_TOOLS)
        else:
            replaced.append(name)
    return list(dict.fromkeys(replaced))


def main() -> None:
    db = SessionLocal()
    try:
        changed = 0
        for row in db.query(AgentPersona).all():
            grants = _replace(row.tool_grants)
            if grants != row.tool_grants:
                row.tool_grants = grants
                changed += 1

        for row in db.query(AgentChatDefault).all():
            grants = _replace(row.tool_grants)
            if grants != row.tool_grants:
                row.tool_grants = grants
                changed += 1

        db.commit()
        print(f"健身写工具授权迁移完成：更新 {changed} 条记录")
    finally:
        db.close()


if __name__ == "__main__":
    main()
