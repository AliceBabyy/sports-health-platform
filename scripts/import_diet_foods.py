"""导入饮食食物库（系统食物 + 别名/拼音 + GI + 常用份量），幂等可重复执行。

默认从公开数据源下载（Sanotsu/china-food-composition-data 增强版 CSV + GI JSON），
也可用 --path / --csv / --gi 指定本地文件或目录：

    python scripts/import_diet_foods.py --from-remote
    python scripts/import_diet_foods.py --path D:\\data\\diet
    python scripts/import_diet_foods.py --from-remote --ensure   # 已有系统食物则跳过
    python scripts/import_diet_foods.py --cdc --ensure-cdc        # 中国疾控中心补充类目
    python scripts/import_diet_foods.py --reference --ensure-reference  # 日本/美国/香港官方参考食物

数据只写入数据库，不进入仓库（源数据声明仅用于个人学习研究）。
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# 先注册 auth 模型：diet_foods_library.owner_user_id / diet_records.user_id 等 FK 指向 users.id，
# 脚本独立运行时若只导入 diet 模型，SQLAlchemy 会因找不到 users 表而在首次查询时映射失败。
from app.modules.auth import models as _auth_models  # noqa: E402,F401
from app.modules.diet import importer  # noqa: E402
from database import SessionLocal  # noqa: E402


def _read_url(url: str, retries: int = 4, timeout: int = 90) -> bytes:
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "sports-health-platform-diet-import"})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except Exception as exc:  # noqa: BLE001 - 网络错误重试后统一抛出
            last_error = exc
            if attempt < retries:
                time.sleep(2 * attempt)
    raise RuntimeError(f"下载失败：{url}（{last_error}）")


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def main() -> int:
    parser = argparse.ArgumentParser(description="导入饮食食物库（幂等）")
    parser.add_argument("--path", help="本地目录，内含 food_composition_full.csv 与 gi.json")
    parser.add_argument("--csv", help="本地 CSV 文件路径")
    parser.add_argument("--gi", help="本地 GI JSON 文件路径")
    parser.add_argument("--from-remote", action="store_true", help="从公开 GitHub 数据源下载")
    parser.add_argument("--no-gi", action="store_true", help="不导入 GI 数据")
    parser.add_argument("--ensure", action="store_true", help="系统食物库已有数据时直接跳过")
    parser.add_argument("--cdc", action="store_true", help="导入中国疾控中心食物营养成分查询平台补充类目")
    parser.add_argument("--ensure-cdc", action="store_true", help="疾控补充食物来源已有数据时直接跳过")
    parser.add_argument("--reference", action="store_true", help="导入日本 MEXT / USDA / 香港 CFS 精选参考食物（意面、拉面、奶茶等）")
    parser.add_argument("--ensure-reference", action="store_true", help="官方参考食物各来源均已有数据时直接跳过")
    args = parser.parse_args()

    if args.reference:
        from app.modules.diet import reference_source

        if args.ensure_reference:
            with SessionLocal() as check_db:
                if importer.ensure_sources_foods_exist(check_db, reference_source.REFERENCE_SOURCES):
                    print("官方参考食物库已有数据，跳过导入")
                    return 0
        rows = reference_source.get_reference_foods()
        with SessionLocal() as db:
            try:
                stats = importer.import_foods(db, rows, None)
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                print(f"导入失败：{exc}")
                return 1
        print(
            f"官方参考食物导入完成：共 {stats['total']} 条，新增 {stats['inserted']}，"
            f"更新 {stats['updated']}，跳过同名 {stats['skipped']}；"
            f"重建别名 {stats['aliases']} 组；份量 {stats['portions']} 条"
        )
        return 0

    if args.cdc:
        from app.modules.diet import cdc_source
        from app.modules.diet.constants import SOURCE_CDC

        if args.ensure_cdc:
            with SessionLocal() as check_db:
                if importer.ensure_source_foods_exist(check_db, SOURCE_CDC):
                    print("疾控补充食物库已有数据，跳过导入")
                    return 0
        try:
            print("抓取中国疾控中心食物营养成分查询平台补充数据 ...")
            rows = cdc_source.fetch_cdc_foods()
        except Exception as exc:  # noqa: BLE001
            print(f"读取疾控食物数据失败：{exc}")
            return 1
        with SessionLocal() as db:
            try:
                stats = importer.import_foods(db, rows, None)
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                print(f"导入失败：{exc}")
                return 1
        print(
            f"疾控补充食物导入完成：共 {stats['total']} 条，新增 {stats['inserted']}，"
            f"更新 {stats['updated']}，跳过同名 {stats['skipped']}；"
            f"重建别名 {stats['aliases']} 组；份量 {stats['portions']} 条"
        )
        return 0

    csv_path: Path | None = None
    gi_path: Path | None = None
    if args.path:
        base = Path(args.path)
        csv_path = base / "food_composition_full.csv"
        gi_path = base / "gi.json"
    if args.csv:
        csv_path = Path(args.csv)
    if args.gi:
        gi_path = Path(args.gi)

    use_remote = args.from_remote or (csv_path is None)
    if args.ensure:
        with SessionLocal() as check_db:
            if importer.ensure_system_foods_exist(check_db):
                print("系统食物库已有数据，跳过导入")
                return 0
    try:
        if use_remote:
            print("下载食物成分表 CSV ...")
            csv_text = _read_url(importer.CSV_URL).decode("utf-8-sig")
        else:
            csv_text = _read_text(csv_path)
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        gi_data = None
        if not args.no_gi:
            if gi_path is not None and gi_path.exists():
                gi_data = json.loads(_read_text(gi_path))
            else:
                print("下载 GI 数据 ...")
                gi_data = json.loads(_read_url(importer.GI_URL).decode("utf-8-sig"))
    except Exception as exc:  # noqa: BLE001
        print(f"读取数据源失败：{exc}")
        return 1

    with SessionLocal() as db:
        if args.ensure and importer.ensure_system_foods_exist(db):
            print("系统食物库已有数据，跳过导入")
            return 0
        try:
            # (ensure 已在上方下载前检查过；此处保留一次幂等确认，避免并发部署重复导入)
            stats = importer.import_foods(db, rows, gi_data)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            print(f"导入失败：{exc}")
            return 1

    print(
        f"食物库导入完成：共 {stats['total']} 条，新增 {stats['inserted']}，更新 {stats['updated']}，"
        f"跳过同名 {stats['skipped']}；GI 命中 {stats['gi_matched']}；"
        f"重建别名 {stats['aliases']} 组；份量 {stats['portions']} 条"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())