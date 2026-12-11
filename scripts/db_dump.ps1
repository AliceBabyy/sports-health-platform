<#
.SYNOPSIS
    导出数据库到 backups/ 下的时间戳 SQL 文件。

.DESCRIPTION
    默认导出容器库（宿主机 127.0.0.1:15432，即 docker compose 里的 db 服务）；
    迁移前导出旧的本机库请显式指定 -Port 5432（需先启动本机 PostgreSQL 服务）。
    调用本机 pg_dump 以纯 SQL 格式导出，包含 public 与 langgraph 全部 schema。
    导出带 --clean --if-exists，便于反复恢复到同名库。

.EXAMPLE
    pwsh -File scripts\db_dump.ps1                 # 备份容器库
    pwsh -File scripts\db_dump.ps1 -Port 5432      # 导出本机旧库（迁移用）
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
    # 只取账号与库名；主机与端口不从 .env 取——.env 指向本机 5432，
    # 而日常备份的对象是容器库（宿主机 15432）。迁移时用 -Port 5432 显式回指本机。
    if (-not $Password) { $Password = $Matches.p }
    if (-not $User) { $User = $Matches.u }
    if (-not $Database) { $Database = $Matches.db }
}
if (-not $DbHost) { $DbHost = "127.0.0.1" }
if ($Port -eq 0) { $Port = 15432 }
if (-not $User) { $User = "postgres" }
if (-not $Database) { $Database = "sports-health-platform" }

# ---- 端口连通性预检：避免连不上时误以为导出成功 ----
$probe = New-Object System.Net.Sockets.TcpClient
try {
    $probe.Connect($DbHost, $Port)
} catch {
    $hint = if ($Port -eq 15432) {
        "容器库未启动，请先 docker compose up -d。"
    } elseif ($Port -eq 5432) {
        "本机 PostgreSQL 服务未启动，请先启动 postgresql-x64-16 服务。"
    } else {
        "请确认该端口上有 PostgreSQL 在监听。"
    }
    throw "连不上 ${DbHost}:${Port}。$hint"
} finally {
    $probe.Close()
}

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
