<#
.SYNOPSIS
    导出本机 PostgreSQL 数据库到 backups/ 下的时间戳 SQL 文件。

.DESCRIPTION
    读取项目根 .env 的 DATABASE_URL 解析连接参数（也可用参数覆盖），
    调用本机 pg_dump 以纯 SQL 格式导出，包含 public 与 langgraph 全部 schema。
    导出带 --clean --if-exists，便于反复恢复到同名库。

.EXAMPLE
    pwsh -File scripts/db_dump.ps1
    pwsh -File scripts/db_dump.ps1 -Database "sports-health-platform" -OutDir "D:\bk"
#>
param(
    [string]$DbHost,
    [int]$Port = 0,
    [string]$User,
    [string]$Database,
    [string]$Password,
    [string]$OutDir
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $OutDir) { $OutDir = Join-Path $root "backups" }

# ---- 从 .env 解析 DATABASE_URL（参数优先）----
$url = $null
$envFile = Join-Path $root ".env"
if (Test-Path $envFile) {
    $m = Select-String -Path $envFile -Pattern '^\s*DATABASE_URL\s*=\s*(.+)$' | Select-Object -First 1
    if ($m) { $url = $m.Matches[0].Groups[1].Value.Trim() }
}
if ($url -and $url -match '^postgresql(?:\+\w+)?://(?<u>[^:@/]+):(?<p>[^@]*)@(?<h>[^:/]+):(?<port>\d+)/(?<db>.+)$') {
    if (-not $Password) { $Password = $Matches.p }
    if (-not $User) { $User = $Matches.u }
    if (-not $DbHost) { $DbHost = $Matches.h }
    if ($Port -eq 0) { $Port = [int]$Matches.port }
    if (-not $Database) { $Database = $Matches.db }
}
if (-not $DbHost) { $DbHost = "127.0.0.1" }
if ($Port -eq 0) { $Port = 5432 }
if (-not $User) { $User = "postgres" }
if (-not $Database) { $Database = "sports-health-platform" }

# ---- 定位 pg_dump（优先 PATH，其次常见安装目录的最高版本）----
$pgDump = (Get-Command pg_dump -ErrorAction SilentlyContinue)?.Source
if (-not $pgDump) {
    $candidate = Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\pg_dump.exe" -ErrorAction SilentlyContinue |
        Sort-Object { [int]($_.FullName -replace '.*PostgreSQL\\(\d+)\\.*', '$1') } -Descending |
        Select-Object -First 1
    if ($candidate) { $pgDump = $candidate.FullName }
}
if (-not $pgDump) { throw "未找到 pg_dump，请安装 PostgreSQL 客户端或在 PATH 中提供。" }

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$outFile = Join-Path $OutDir ("sh-db-{0}.sql" -f $stamp)

Write-Host "导出 $Database @ $DbHost`:$Port → $outFile"
$env:PGPASSWORD = $Password
try {
    & $pgDump -h $DbHost -p $Port -U $User -d $Database `
        --no-owner --no-privileges --clean --if-exists `
        --format=plain --encoding=UTF8 -f $outFile
    if ($LASTEXITCODE -ne 0) { throw "pg_dump 失败（退出码 $LASTEXITCODE）" }
}
finally {
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
}

$size = (Get-Item $outFile).Length / 1MB
Write-Host ("完成：{0:N2} MB" -f $size)
Write-Host $outFile
