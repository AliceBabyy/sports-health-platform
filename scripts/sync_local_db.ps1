<#
.SYNOPSIS
    把服务器最新备份同步到本机 Docker 数据库（每 2 天自动跑）。

.DESCRIPTION
    流程：确保 Docker 与 sh-db 运行 → 拉服务器最新备份 → 先恢复到临时库
    → 校验通过后再替换正式库。恢复失败时旧库保持不动，不会出现"库被清空"。

    本机这份库是只读副本，用于本地查询/调试。所有写入请走公网站点，
    否则两边数据会分叉。

.EXAMPLE
    .\scripts\sync_local_db.ps1
#>
param(
    [string]$Server   = "root@8.210.253.224",
    [string]$LocalDir = "E:\备份\sports-health-platform",
    [int]$Keep        = 8,
    [string]$DbName   = "sports-health-platform"
)

# PowerShell 5.1 下 docker 往 stderr 写提示会被当成错误，设为 Stop 会中断脚本。
# 关键步骤靠 $LASTEXITCODE 与 throw 兜底。
$ErrorActionPreference = "Continue"
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }

$root    = Split-Path -Parent $PSScriptRoot
$logFile = Join-Path $LocalDir "sync.log"
if (-not (Test-Path $LocalDir)) { New-Item -ItemType Directory -Path $LocalDir -Force | Out-Null }

function Write-Log([string]$msg, [string]$level = "INFO") {
    $line = "[{0}] {1} {2}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $level, $msg
    Write-Host $line
    Add-Content -Path $logFile -Value $line -Encoding UTF8
}

# 统一用标准输入执行 SQL：规避 PowerShell 5.1 传参时吞掉标识符双引号的问题
function Invoke-Sql([string]$db, [string]$sql, [switch]$TuplesOnly) {
    $argv = @("compose", "exec", "-T", "db", "psql", "-U", "postgres", "-d", $db)
    if ($TuplesOnly) { $argv += "-t" }
    $sql | & docker @argv 2>$null
}

Set-Location $root
Write-Log "===== 开始同步 ====="

# ---------- 1. 确保 Docker 与数据库容器就绪 ----------
if (-not (Get-Process "Docker Desktop" -ErrorAction SilentlyContinue)) {
    Write-Log "Docker Desktop 未运行，正在启动"
    Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"
    $deadline = (Get-Date).AddSeconds(180)
    while ((Get-Date) -lt $deadline) {
        docker info 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { break }
        Start-Sleep -Seconds 5
    }
}

"select 1;" | & docker compose exec -T db psql -U postgres -d postgres 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    & docker compose up -d db 2>$null | Out-Null
    $healthy = $false
    for ($i = 0; $i -lt 40; $i++) {
        $st = (docker inspect --format "{{.State.Health.Status}}" sh-db 2>$null)
        if ("$st".Trim() -eq "healthy") { $healthy = $true; break }
        Start-Sleep -Seconds 3
    }
    if (-not $healthy) { throw "sh-db 未进入 healthy 状态，中止" }
}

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

# ---------- 3. 恢复到临时库 ----------
$tmpDb = "sh_restore_tmp"
Invoke-Sql "postgres" "DROP DATABASE IF EXISTS $tmpDb WITH (FORCE);" | Out-Null
Invoke-Sql "postgres" "CREATE DATABASE $tmpDb;" | Out-Null

docker cp $target sh-db:/tmp/restore.sql.gz 2>$null | Out-Null
docker compose exec -T db bash -c "gunzip -c /tmp/restore.sql.gz | psql -U postgres -d $tmpDb -v ON_ERROR_STOP=1 -q" 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Invoke-Sql "postgres" "DROP DATABASE IF EXISTS $tmpDb WITH (FORCE);" | Out-Null
    throw "恢复失败，已丢弃临时库，正式库未改动"
}

$tables = ("$(Invoke-Sql $tmpDb "select count(*) from information_schema.tables where table_schema='public';" -TuplesOnly)").Trim()
if ([int]$tables -lt 30) {
    Invoke-Sql "postgres" "DROP DATABASE IF EXISTS $tmpDb WITH (FORCE);" | Out-Null
    throw "临时库只有 $tables 张表，异常，已丢弃"
}
Write-Log "临时库校验通过，表数 $tables"

# ---------- 4. 替换正式库 ----------
Invoke-Sql "postgres" "DROP DATABASE IF EXISTS `"$DbName`" WITH (FORCE);" | Out-Null
Invoke-Sql "postgres" "ALTER DATABASE $tmpDb RENAME TO `"$DbName`";" | Out-Null
$exists = ("$(Invoke-Sql "postgres" "select count(*) from pg_database where datname='$DbName';" -TuplesOnly)").Trim()
if ($exists -ne "1") { throw "数据库替换失败，正式库当前不可用" }

docker compose exec -T db rm -f /tmp/restore.sql.gz 2>$null | Out-Null

# ---------- 5. 统计与清理 ----------
$stats = ("$(Invoke-Sql $DbName "select (select count(*) from users) || ' users, ' || (select count(*) from training_records) || ' training, ' || pg_size_pretty(pg_database_size(current_database()));" -TuplesOnly)").Trim()
Write-Log "替换完成：$stats"

Get-ChildItem $LocalDir -Filter "sh-db-*.sql.gz" | Sort-Object LastWriteTime -Descending |
    Select-Object -Skip $Keep | ForEach-Object { Remove-Item $_.FullName -Force; Write-Log "清理旧备份 $($_.Name)" }

Write-Log "===== 同步结束 ====="
