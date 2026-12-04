"""健身动作明细增加 remark（动作级备注）字段，幂等迁移。

training_records_items.remark 为 varchar(255) 可空：每个动作可写一句备注，
不参与容量计算，也不影响既有训练级 remark（training_records.remark）。
"""
import sys
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from database import engine

DDL = """
ALTER TABLE training_records_items
ADD COLUMN IF NOT EXISTS remark varchar(255) NULL
"""

COMMENT = (
    "COMMENT ON COLUMN training_records_items.remark IS "
    "'动作级备注（每行动作一句备注，可空）'"
)


if __name__ == "__main__":
    with engine.begin() as conn:
        conn.execute(text(DDL))
        conn.execute(text(COMMENT))
    print("training_records_items.remark 迁移完成")
