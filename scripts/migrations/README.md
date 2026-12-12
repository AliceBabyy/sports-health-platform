# 数据库迁移目录

存放**结构变更**的 SQL 文件，由 `scripts/apply_migrations.sh` 在部署时自动执行。

## 约定

1. 文件名以日期开头，按字典序执行：
   ```
   20261212_add_xxx_table.sql
   20261215_add_yyy_column.sql
   ```
2. 每个文件必须**幂等**，可重复执行不报错：
   - 建表 `CREATE TABLE IF NOT EXISTS`
   - 加列 `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`
   - 建索引 `CREATE INDEX IF NOT EXISTS`
3. 执行成功才记入服务器 `/opt/sh/.applied_migrations`，之后不会再跑。
4. 失败即中断部署（`ON_ERROR_STOP=1`），应用不会带着未迁移的库启动。

## 注意

- **只放结构变更**，不要放数据种子（种子用 `scripts/seed_*.py`）。
- 表结构变更后同步更新 `docs/数据库建表设计.md`；`scripts/schema.sql` 由 `scripts/dump_schema.ps1` 在部署时自动导出，不要手工编辑。
- 同步到本机的任务方向是「服务器 → 本地」，本地手动建的表会在下次同步时被覆盖。
  结构变更必须先在服务器生效。
