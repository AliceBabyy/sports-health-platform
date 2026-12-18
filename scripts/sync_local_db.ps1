<#
.SYNOPSIS
    把服务器最新备份同步到本机 PostgreSQL（Navicat 直连 5432）。

.DESCRIPTION
    流程：确保本机 PostgreSQL 服务运行 → 拉服务器最新备份 → 解压
    → 先恢复到临时库并把关校验 → 通过后才替换正式库。
    恢复失败时旧库保持不动，不会出现"库被清空"。

    本机这份库是只读副本，用于本地查询/调试。
    所有写入请走公网站点，否则两边数据会分叉。

.EXAMPLE
    .\scripts\sync_local_db.ps1
    .\scripts\sync_local_db.ps1 -Keep 4
#>
param(
    [string]$Server     = "root@8.210.253.224",
    [string]$LocalDir   = "E:\备份\sports-health-platform",
    [int]   $Keep       = 8,
    [string]$DbName     = "sports-health-platform",
    [string]$PgBin      = "C:\Program Files\PostgreSQL\16\bin",
    [string]$PgHost     = "127.0.0.1",
    [int]   $PgPort     = 5432,
    [string]$PgUser     = "postgres",
    [string]$PgPassword = "123456"
)

# PowerShell 5.1 下原生命令写 stderr 会被当成错误，关键步骤靠 $LASTEXITCODE 兜底
$ErrorActionPreference = "Continue"
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }

$psql = Join-Path $PgBin "psql.exe"
$env:PGPASSWORD = $PgPassword
$env:PGCLIENTENCODING = "UTF8"

$logFile = Join-Path $LocalDir "sync.log"
if (-not (Test-Path $LocalDir)) { New-Item -ItemType Directory -Path $LocalDir -Force | Out-Null }

function Write-Log([string]$msg, [string]$level = "INFO") {
    $line = "[{0}] {1} {2}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $level, $msg
    Write-Host $line
    Add-Content -Path $logFile -Value $line -Encoding utf8
}

# 飞书通知：webhook 从服务器 /opt/sh/.feishu_sync_webhook 读取（服务器本地配置，不入库）；没有则静默跳过
function Send-Feishu([string]$text) {
    try {
        $url = ("$(ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 $Server 'cat /opt/sh/.feishu_sync_webhook 2>/dev/null')").Trim()
        if ([string]::IsNullOrWhiteSpace($url)) { return }
        $body = @{ msg_type = "text"; content = @{ text = $text } } | ConvertTo-Json -Depth 4 -Compress
        $bytes = [Text.Encoding]::UTF8.GetBytes($body)
        Invoke-RestMethod -Uri $url -Method Post -ContentType "application/json; charset=utf-8" -Body $bytes -TimeoutSec 10 | Out-Null
    } catch {
        Write-Log "飞书通知发送失败：$($_.Exception.Message)" "WARN"
    }
}

function Invoke-Sql([string]$db, [string]$sql) {
    # 通过标准输入传 SQL：PowerShell 5.1 调原生 exe 会把参数里的双引号吃掉，
    # 导致 DROP DATABASE "sports-health-platform" 变成不带引号的非法标识符。
    $out = $sql | & $psql -U $PgUser -h $PgHost -p $PgPort -d $db -v ON_ERROR_STOP=1 -q 2>&1
    if ($LASTEXITCODE -ne 0) { throw "SQL 执行失败：$sql`n$out" }
}

function Query-Scalar([string]$db, [string]$sql) {
    $out = & $psql -U $PgUser -h $PgHost -p $PgPort -d $db -t -A -c $sql 2>$null
    return ("$out").Trim()
}

# 任何一步抛错都写进 sync.log、推飞书并让计划任务以失败退出，避免失败时日志停在半截
trap {
    Write-Log "同步失败：$($_.Exception.Message)" "ERROR"
    Send-Feishu "❌ 本地库同步失败｜$($_.Exception.Message)"
    exit 1
}

Write-Log "===== 开始同步 ====="

# ---------- 1. 确保本机 PostgreSQL 就绪 ----------
$svc = Get-Service "postgresql-x64-16" -ErrorAction SilentlyContinue
if (-not $svc) { throw "未找到服务 postgresql-x64-16" }
if ($svc.Status -ne "Running") {
    Write-Log "PostgreSQL 服务未运行，尝试启动"
    try { Start-Service "postgresql-x64-16" }
    catch { throw "启动服务失败，请用管理员 PowerShell 执行：Start-Service postgresql-x64-16" }
    Start-Sleep -Seconds 3
}
if (-not (Test-Path $psql)) { throw "找不到 psql：$psql" }
if ((Query-Scalar "postgres" "select 1") -ne "1") { throw "无法连接本机 PostgreSQL $PgHost`:$PgPort" }
Write-Log "PostgreSQL 就绪（$PgHost`:$PgPort）"

# ---------- 2. 拉最新备份 ----------
$latest = ("$(ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new $Server 'ls -t /root/backups/*.sql.gz 2>/dev/null | head -1')").Trim()
if ([string]::IsNullOrWhiteSpace($latest)) { throw "服务器上没有备份文件" }
$name   = Split-Path $latest -Leaf
$target = Join-Path $LocalDir $name

if (Test-Path $target) {
    Write-Log "本地已有 $name，跳过下载"
} else {
    Write-Log "下载 $name"
    scp -o BatchMode=yes $Server`:$latest $target
    if ($LASTEXITCODE -ne 0) { throw "下载失败" }
}
$mb = [math]::Round((Get-Item $target).Length / 1MB, 1)
Write-Log "备份文件 $name（$mb MB）"

# ---------- 3. 解压到临时文件 ----------
$tmpSql = Join-Path $env:TEMP "sh_restore.sql"
if (Test-Path $tmpSql) { Remove-Item $tmpSql -Force }
Write-Log "解压中"
try {
    $in  = [IO.File]::OpenRead($target)
    $gz  = New-Object IO.Compression.GZipStream($in, [IO.Compression.CompressionMode]::Decompress)
    $out = [IO.File]::Create($tmpSql)
    try { $gz.CopyTo($out) } finally { $out.Dispose(); $gz.Dispose(); $in.Dispose() }
} catch {
    if (Test-Path $tmpSql) { Remove-Item $tmpSql -Force }
    throw "解压失败：$($_.Exception.Message)"
}
$sqlMb = [math]::Round((Get-Item $tmpSql).Length / 1MB, 1)
Write-Log "解压完成（$sqlMb MB）"

# ---------- 4. 恢复到临时库 ----------
$tmpDb = "sh_restore_tmp"
Invoke-Sql "postgres" "DROP DATABASE IF EXISTS $tmpDb WITH (FORCE);"
Invoke-Sql "postgres" "CREATE DATABASE $tmpDb;"

Write-Log "恢复到临时库 $tmpDb"
& $psql -U $PgUser -h $PgHost -p $PgPort -d $tmpDb -v ON_ERROR_STOP=1 -q -f $tmpSql 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    Invoke-Sql "postgres" "DROP DATABASE IF EXISTS $tmpDb WITH (FORCE);"
    Remove-Item $tmpSql -Force -ErrorAction SilentlyContinue
    throw "恢复失败，已丢弃临时库，正式库未改动"
}
Remove-Item $tmpSql -Force -ErrorAction SilentlyContinue

# ---------- 5. 校验 ----------
$tables = Query-Scalar $tmpDb "select count(*) from information_schema.tables where table_schema='public';"
if ([int]$tables -lt 30) {
    Invoke-Sql "postgres" "DROP DATABASE IF EXISTS $tmpDb WITH (FORCE);"
    throw "临时库只有 $tables 张表，异常，已丢弃"
}
$vec = Query-Scalar $tmpDb "select count(*) from pg_extension where extname='vector';"
Write-Log "临时库校验通过：$tables 张表，vector 扩展 $vec"

# ---------- 6. 替换正式库 ----------
Invoke-Sql "postgres" "DROP DATABASE IF EXISTS `"$DbName`" WITH (FORCE);"
Invoke-Sql "postgres" "ALTER DATABASE $tmpDb RENAME TO `"$DbName`";"
if ((Query-Scalar "postgres" "select count(*) from pg_database where datname='$DbName';") -ne "1") {
    throw "数据库替换失败，正式库当前不可用"
}

# ---------- 7. 统计与清理 ----------
$stats = Query-Scalar $DbName "select (select count(*) from users)::text || ' users, ' || (select count(*) from training_records)::text || ' training, ' || pg_size_pretty(pg_database_size(current_database()));"
Write-Log "替换完成：$stats"

Get-ChildItem $LocalDir -Filter "sh-db-*.sql.gz" | Sort-Object LastWriteTime -Descending |
    Select-Object -Skip $Keep | ForEach-Object { Remove-Item $_.FullName -Force; Write-Log "清理旧备份 $($_.Name)" }

Write-Log "===== 同步结束 ====="
Send-Feishu "✅ 本地库同步成功｜$name｜$stats"
