#!/bin/bash
# 每日数据备份：pg_dump 压缩存到 /root/backups，随后把 /file 上传目录（uploads）与公共媒体目录（media，官方动作图片）打包成 tar，保留 7 天
# 手动执行：/bin/bash /opt/sh/scripts/backup_db.sh
# 恢复数据库：gunzip -c 备份文件 | docker compose exec -T db psql -U postgres -d sports-health-platform
# 恢复图片：tar -xf sh-uploads-*.tar -C /opt/sh；tar -xf sh-media-*.tar -C /opt/sh
# 结果通过飞书通知：webhook 存在 /opt/sh/.feishu_backup_webhook（服务器本地配置，不入库），没有则静默跳过

set -euo pipefail

# cron 运行时环境极简，显式声明 PATH，否则可能找不到 docker
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

DEPLOY_DIR=/opt/sh
BACKUP_DIR=/root/backups
UPLOAD_DIR="$DEPLOY_DIR/uploads"
MEDIA_DIR="$DEPLOY_DIR/media"
DB_NAME=sports-health-platform
KEEP_DAYS=7
MIN_SIZE=1048576   # 小于 1MB 视为异常
WEBHOOK_FILE=/opt/sh/.feishu_backup_webhook

notify() {
    local text="$1"
    [ -s "$WEBHOOK_FILE" ] || return 0
    local url
    url=$(tr -d '\r\n' < "$WEBHOOK_FILE")
    [ -n "$url" ] || return 0
    jq -n --arg c "$text" '{msg_type:"text",content:{text:$c}}' \
        | curl -s -m 10 -X POST "$url" -H "Content-Type: application/json" -d @- >/dev/null 2>&1 || true
}

STAMP=$(date +%Y%m%d-%H%M%S)
TARGET="$BACKUP_DIR/sh-db-$STAMP.sql.gz"
UPLOAD_TARGET="$BACKUP_DIR/sh-uploads-$STAMP.tar"
MEDIA_TARGET="$BACKUP_DIR/sh-media-$STAMP.tar"
SIZE=0
UPLOAD_SIZE=0
MEDIA_SIZE=0

# 成功或失败都推一条飞书，退出码保持原样
finish() {
    local code=$?
    if [ "$code" -eq 0 ]; then
        local extra=""
        if [ "$UPLOAD_SIZE" -gt 0 ]; then
            extra="｜uploads $(basename "$UPLOAD_TARGET") $(numfmt --to=iec "$UPLOAD_SIZE")"
        fi
        if [ "$MEDIA_SIZE" -gt 0 ]; then
            extra="${extra}｜media $(basename "$MEDIA_TARGET") $(numfmt --to=iec "$MEDIA_SIZE")"
        fi
        notify "✅ 数据备份成功｜$(basename "$TARGET") $(numfmt --to=iec "$SIZE")${extra}｜服务器保留 ${KEEP_DAYS} 天"
    else
        notify "❌ 数据备份失败（退出码 ${code}）｜查看服务器 /root/backups/backup.log"
    fi
    exit "$code"
}
trap finish EXIT

mkdir -p "$BACKUP_DIR"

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

# 图片文件（/file 上传目录）：先库后文件，保证库里引用的文件一定已经在归档包里；
# jpg/webp 本身已压缩，直接 tar 不再 gzip；目录不存在或为空则跳过
if [ -d "$UPLOAD_DIR" ] && [ -n "$(find "$UPLOAD_DIR" -type f -print -quit 2>/dev/null)" ]; then
    tar -cf "$UPLOAD_TARGET" -C "$DEPLOY_DIR" uploads
    tar -tf "$UPLOAD_TARGET" >/dev/null
    UPLOAD_SIZE=$(stat -c %s "$UPLOAD_TARGET")
fi

# 公共媒体目录（官方动作库图片）：同样先库后文件
if [ -d "$MEDIA_DIR" ] && [ -n "$(find "$MEDIA_DIR" -type f -print -quit 2>/dev/null)" ]; then
    tar -cf "$MEDIA_TARGET" -C "$DEPLOY_DIR" media
    tar -tf "$MEDIA_TARGET" >/dev/null
    MEDIA_SIZE=$(stat -c %s "$MEDIA_TARGET")
fi

# 清理过期
find "$BACKUP_DIR" -name 'sh-db-*.sql.gz' -mtime +"$KEEP_DAYS" -delete
find "$BACKUP_DIR" -name 'sh-uploads-*.tar' -mtime +"$KEEP_DAYS" -delete
find "$BACKUP_DIR" -name 'sh-media-*.tar' -mtime +"$KEEP_DAYS" -delete

echo "[$(date '+%F %T')] OK $(basename "$TARGET") $(numfmt --to=iec "$SIZE") uploads=$(numfmt --to=iec "$UPLOAD_SIZE") media=$(numfmt --to=iec "$MEDIA_SIZE")"