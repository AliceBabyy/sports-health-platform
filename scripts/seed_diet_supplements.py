"""常用营养素 / 补剂预置目录种子：把 `supplements.SUPPLEMENT_CATALOG` 幂等写入 `diet_supplements_library`。

用法：
    python scripts/seed_diet_supplements.py --ensure

只补齐缺失的预置补剂，不覆盖已有条目；可重复执行。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 先注册 auth 模型：diet_supplement_records.user_id FK 指向 users.id，
# 脚本独立运行时若只导入 diet 模型，SQLAlchemy 会因找不到 users 表而在首次查询时映射失败。
from app.modules.auth import models as _auth_models  # noqa: E402,F401
from app.modules.diet import models as _diet_models  # noqa: E402,F401
from app.modules.diet.supplements import seed_supplement_catalog  # noqa: E402
from database import SessionLocal  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="幂等写入常用营养素/补剂预置目录")
    parser.add_argument("--ensure", action="store_true", help="只补齐缺失的预置补剂（默认行为）")
    parser.parse_args()

    with SessionLocal() as db:
        try:
            created = seed_supplement_catalog(db)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            message = getattr(exc, "message", None) or str(exc)
            print(f"写入常用补剂目录失败：{message}")
            return 1
    print(f"常用补剂目录同步完成：新增 {created} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())