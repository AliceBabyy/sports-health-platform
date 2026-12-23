"""官方健身动作库种子：把 `seed_data.INITIAL_EXERCISES` 幂等写入官方动作（owner_user_id IS NULL）。

用法：
    python scripts/seed_training_library.py --ensure

只补齐缺失的官方动作，不覆盖管理员已编辑过的内容与图片。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.modules.training_library import service  # noqa: E402
from database import SessionLocal  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="幂等写入官方健身动作库种子")
    parser.add_argument("--ensure", action="store_true", help="只补齐缺失的官方动作（默认行为）")
    parser.parse_args()

    with SessionLocal() as db:
        try:
            created = service.seed_official(db)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            message = getattr(exc, "message", None) or str(exc)
            print(f"写入官方动作库失败：{message}")
            return 1
    print(f"官方动作库同步完成：新增 {created} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())