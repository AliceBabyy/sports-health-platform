<#
.SYNOPSIS
    把服务器上最新的数据库备份拉到本机，并清理旧副本。

.DESCRIPTION
    服务器每天 03:30 自动备份到 /root/backups。
    本脚本把最新那份下载到本机目录，本地只保留最近 N 份。
    建议每周跑一次，保证机器整台丢失时仍有异地副本。

.EXAMPLE
    .\scripts\pull_backup.ps1
    .\scripts\pull_backup.ps1 -LocalDir "D:\备份\sports-health-platform" -Keep 8
#>
param(
    [string]$Server   = "root@8.210.253.224",
    [string]$LocalDir = "E:\备份\sports-health-platform",
    [int]$Keep        = 8
)

$ErrorActionPreference = "Stop"
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }

if (-not (Test-Path $LocalDir)) {
    New-Item -ItemType Directory -Path $LocalDir -Force | Out-Null
}

Write-Host "== 查询服务器最新备份 ==" -ForegroundColor Cyan
$latest = (ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new $Server "ls -t /root/backups/*.sql.gz 2>/dev/null | head -1") 2>$null
$latest = "$latest".Trim()
if ([string]::IsNullOrWhiteSpace($latest)) { throw "服务器 /root/backups 下没有备份文件" }

$name   = Split-Path $latest -Leaf
$target = Join-Path $LocalDir $name
Write-Host "   最新: $name"

if (Test-Path $target) {
    Write-Host "   本地已存在，跳过下载" -ForegroundColor Yellow
} else {
    Write-Host "== 下载中 ==" -ForegroundColor Cyan
    scp -o BatchMode=yes $Server`:$latest $target
    if ($LASTEXITCODE -ne 0) { throw "下载失败，检查网络" }
}

# 保留最近 N 份
$all = Get-ChildItem $LocalDir -Filter "sh-db-*.sql.gz" | Sort-Object LastWriteTime -Descending
if ($all.Count -gt $Keep) {
    $all | Select-Object -Skip $Keep | ForEach-Object {
        Remove-Item $_.FullName -Force
        Write-Host "   清理旧副本: $($_.Name)"
    }
}

$size = (Get-Item $target).Length / 1MB
$count = (Get-ChildItem $LocalDir -Filter "sh-db-*.sql.gz").Count
Write-Host ("`n完成：{0}（{1:N1} MB），本地现有 {2} 份，目录 {3}" -f $name, $size, $count, $LocalDir) -ForegroundColor Green
