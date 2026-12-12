#!/bin/bash
# 在服务器上执行 scripts/migrations 下尚未应用的 SQL。
# 由 deploy_update.ps1 自动调用，也可单独执行：bash /opt/sh/scripts/apply_migrations.sh
# 约定：每个 .sql 必须是幂等 DDL（IF NOT EXISTS / OR REPLACE），执行成功才记入 .applied_migrations。

set -euo pipefail

cd /opt/sh
APPLIED=.applied_migrations
touch "$APPLIED"

found=0
for f in $(ls scripts/migrations/*.sql 2>/dev/null | sort); do
    name=$(basename "$f")
    if grep -qxF "$name" "$APPLIED"; then
        continue
    fi
    found=1
    echo "   -> 应用 $name"
    docker compose exec -T db psql \
        -U postgres -d sports-health-platform \
        -v ON_ERROR_STOP=1 -q -f - < "$f"
    echo "$name" >> "$APPLIED"
done

if [ "$found" = "0" ]; then
    echo "   -> 没有待应用的迁移"
fi
