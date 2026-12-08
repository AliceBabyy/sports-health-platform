"""健身训练主表增加 warm_up（热身动作）字段，幂等迁移。

training_records.warm_up 为 varchar(255) 可空：用户填写的热身动作，
计划态/记录态均可填；与 remark（整条备注）独立，不参与容量/时长统计。
"""
import sys
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from database import engine

DDL = """
ALTER TABLE training_records
ADD COLUMN IF NOT EXISTS warm_up varchar(255) NULL
"""

COMMENT = (
    "COMMENT ON COLUMN training_records.warm_up IS "
    "'热身动作（计划/记录均可填，可空）'"
)


if __name__ == "__main__":
    with engine.begin() as conn:
        conn.execute(text(DDL))
        conn.execute(text(COMMENT))
    print("training_records.warm_up 迁移完成")
