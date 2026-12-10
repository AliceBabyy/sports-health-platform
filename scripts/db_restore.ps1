<#
.SYNOPSIS
    把 db_dump.ps1 导出的 SQL 文件灌入容器内 PostgreSQL。

.DESCRIPTION
    默认取 backups/ 下最新的 .sql。先确认 sh-db 容器在跑，
    目标库已有表时要求显式 -Force（dump 带 --clean，会先删表再建，等于覆盖）。
    通过 docker cp 进容器再执行，避免 PowerShell 管道对 100MB 级 SQL 的编码与缓冲问题。

.EXAMPLE
    pwsh -File scripts/db_restore.ps1
    pwsh -File scripts/db_restore.ps1 -File backups\sh-db-20261210-153000.sql -Force
#>
param(
    [string]$File,
    [string]$Database = "sports-health-platform",
    [string]$User = "postgres",
    [string]$Container = "sh-db",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

if (-not $File) {
    $latest = Get-ChildItem (Join-Path $root "backups") -Filter "sh-db-*.sql" -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $latest) { throw "backups/ 下没有 .sql，请先运行 scripts/db_dump.ps1" }
    $File = $latest.FullName
}
if (-not (Test-Path -LiteralPath $File)) { throw "找不到文件：$File" }
$File = (Resolve-Path -LiteralPath $File).Path

# ---- 容器状态 ----
$state = (docker inspect -f "{{.State.Status}}" $Container 2>$null)
if ($state -ne "running") { throw "容器 $Container 未运行，请先 docker compose up -d" }

# ---- 目标库是否已有表 ----
$existing = (docker exec $Container psql -U $User -d $Database -tAc `
    "select count(*) from information_schema.tables where table_schema='public';").Trim()
Write-Host "目标库现有 public 表：$existing"
if ([int]$existing -gt 0 -and -not $Force) {
    throw "目标库已有表，恢复会覆盖现有数据。确认无误请加 -Force。"
}

# ---- 拷进容器再执行 ----
$remote = "/tmp/restore-$(Get-Date -Format 'HHmmss').sql"
Write-Host "复制 $File → $Container`:$remote"
docker cp "$File" "${Container}:$remote" | Out-Null

Write-Host "开始恢复（输出较多，只见报错）..."
docker exec $Container psql -U $User -d $Database -v ON_ERROR_STOP=1 -q -f $remote
$code = $LASTEXITCODE

docker exec $Container rm -f $remote | Out-Null
if ($code -ne 0) { throw "psql 恢复失败（退出码 $code），库可能处于部分恢复状态，请检查后重试。" }

# ---- 恢复后校验 ----
Write-Host "`n恢复完成，校验："
docker exec $Container psql -U $User -d $Database -c `
    "select count(*) as tables from information_schema.tables where table_schema in ('public','langgraph');" `
    -c "select pg_size_pretty(pg_database_size('$Database')) as db_size;" `
    -c "select extname from pg_extension;" `
    -c "select count(*) as users from users;" `
    -c "select count(*) as notes from notes;"
