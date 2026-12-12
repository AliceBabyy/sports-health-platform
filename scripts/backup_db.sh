#!/bin/bash
# 每日数据库备份：pg_dump 压缩存到 /root/backups，保留 7 天
# 手动执行：/bin/bash /opt/sh/scripts/backup_db.sh
# 恢复：gunzip -c 备份文件 | docker compose exec -T db psql -U postgres -d sports-health-platform

set -euo pipefail

# cron 运行时环境极简，显式声明 PATH，否则可能找不到 docker
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

DEPLOY_DIR=/opt/sh
BACKUP_DIR=/root/backups
DB_NAME=sports-health-platform
KEEP_DAYS=7
MIN_SIZE=1048576   # 小于 1MB 视为异常

mkdir -p "$BACKUP_DIR"
STAMP=$(date +%Y%m%d-%H%M%S)
TARGET="$BACKUP_DIR/sh-db-$STAMP.sql.gz"

cd "$DEPLOY_DIR"
# pg_dump 走 MVCC 快照，不锁表，备份期间站点照常使用
docker compose exec -T db pg_dump \
    -U postgres -d "$DB_NAME" \
    --no-owner --no-privileges --clean --if-exists \
  | gzip -6 > "$TARGET"

# 校验：能完整解压、体积合理
gzip -t "$TARGET"
SIZE=$(stat -c %s "$TARGET")
if [ "$SIZE" -lt "$MIN_SIZE" ]; then
    echo "[$(date '+%F %T')] FAIL 备份体积异常 ${SIZE}B" >&2
    rm -f "$TARGET"
    exit 1
fi

# 清理过期
find "$BACKUP_DIR" -name 'sh-db-*.sql.gz' -mtime +"$KEEP_DAYS" -delete

echo "[$(date '+%F %T')] OK $(basename "$TARGET") $(numfmt --to=iec "$SIZE")"
