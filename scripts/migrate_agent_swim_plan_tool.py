"""V2.44 新增游泳计划修改工具 `update_swim_plans` 的授权迁移。

作用范围：
- `agent_personas.tool_grants`（角色白名单）
- `agent_chat_defaults.tool_grants`（通用对话白名单）

只给原本已具备运动写能力的白名单补工具：包含 `import_sport_records` 或
`update_training_records` 的显式授权追加 `update_swim_plans`；NULL 表示全部工具，
不处理；其余只读角色不自动提权。幂等执行，可重复运行。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.modules.agent.chat_defaults import AgentChatDefault
from app.modules.agent.models import AgentPersona
from database import SessionLocal

NEW_TOOL = "update_swim_plans"
SPORT_WRITE_TOOLS = {"import_sport_records", "update_training_records"}


def _append(grants: list[str] | None) -> list[str] | None:
    if grants is None or NEW_TOOL in grants:
        return grants
    if not (SPORT_WRITE_TOOLS & set(grants)):
        return grants
    return [*grants, NEW_TOOL]


def main() -> None:
    db = SessionLocal()
    try:
        changed = 0
        for row in db.query(AgentPersona).all():
            grants = _append(row.tool_grants)
            if grants != row.tool_grants:
                row.tool_grants = grants
                changed += 1

        for row in db.query(AgentChatDefault).all():
            grants = _append(row.tool_grants)
            if grants != row.tool_grants:
                row.tool_grants = grants
                changed += 1

        db.commit()
        print(f"游泳计划修改工具授权迁移完成：更新 {changed} 条记录")
    finally:
        db.close()


if __name__ == "__main__":
    main()
