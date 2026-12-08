"""游泳主表增加 practice_plan（练习计划）字段，幂等迁移。

swim_records.practice_plan 为 text 可空：用户填写的分组、热身、技术与配速安排，
计划态/记录态均可填，支持多行；与 remark（整条备注）独立，不参与配速/时长统计。
"""
import sys
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from database import engine

DDL = """
ALTER TABLE swim_records
ADD COLUMN IF NOT EXISTS practice_plan text NULL
"""

COMMENT = (
    "COMMENT ON COLUMN swim_records.practice_plan IS "
    "'练习计划（计划/记录均可填，可换行长文本，≤2000 字）'"
)


if __name__ == "__main__":
    with engine.begin() as conn:
        conn.execute(text(DDL))
        conn.execute(text(COMMENT))
    print("swim_records.practice_plan 迁移完成")
