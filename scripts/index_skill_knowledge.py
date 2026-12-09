"""技能知识库索引：扫描 `app/ai/skills/<包>/references/`，切块并补向量。

- 默认重建全部独立技能包；`--skill` 只处理一个，`--force` 忽略文件 hash 强制重建；
- `--no-embed` 只切块不量化（无 embedding 路由时也会自动跳过）；
- 文件 hash 未变的技能直接跳过，重复执行安全。

用法：
    python scripts/index_skill_knowledge.py
    python scripts/index_skill_knowledge.py --skill tanchengyi_fitness --force
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.skills import get_package, list_packages, standalone_packages
from app.modules.skills_knowledge import index
from database import SessionLocal


def main() -> int:
    parser = argparse.ArgumentParser(description="重建技能知识库索引")
    parser.add_argument("--skill", help="只处理指定技能键")
    parser.add_argument("--force", action="store_true", help="忽略文件 hash 强制重建")
    parser.add_argument("--no-embed", action="store_true", help="只切块，不计算向量")
    args = parser.parse_args()

    with SessionLocal() as db:
        if args.skill:
            package = get_package(args.skill)
            if package is None:
                print(f"技能包不存在：{args.skill}")
                return 1
            keys = [package.key]
        else:
            keys = list(standalone_packages())

        for key in keys:
            package = get_package(key)
            if package is None:
                print(f"跳过：技能包不存在 {key}")
                continue
            if not package.references:
                print(f"跳过：{key} 没有参考文档")
                continue
            result = index.index_skill(db, key, force=args.force, embed=not args.no_embed)
            print(
                f"{key}：{result['files']} 个文件、{result['chunks']} 块，"
                f"重建 {len(result['rebuilt'])} / 跳过 {len(result['skipped'])}，"
                f"向量 {result['embedded']} 块"
            )

        removed = index.prune_missing(db, set(list_packages()))
        if removed:
            print(f"清理已删除技能包索引：{removed} 个")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
