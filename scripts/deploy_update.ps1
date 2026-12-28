<#
.SYNOPSIS
    本地一键更新：打包当前代码 → 上传服务器 → 重建应用容器。

.DESCRIPTION
    在项目根执行。只传代码（约 2MB），不传 .venv / backups / logs。
    .env.docker 不会被覆盖，服务器上的配置保持不变。
    数据库在命名卷里，重建容器不会影响数据。

.EXAMPLE
    pwsh -File scripts\deploy_update.ps1
    pwsh -File scripts\deploy_update.ps1 -Server root@1.2.3.4 -RemoteDir /opt/sh
#>
param(
    [string]$Server = "root@8.210.253.224",
    [string]$RemoteDir = "/opt/sh",
    [string]$SiteUrl = "https://8.210.253.224.sslip.io"
)

$ErrorActionPreference = "Stop"
# Windows PowerShell 5.1 默认可能不启用 TLS 1.2，会导致后面 HTTPS 验证失败
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
$root = Split-Path -Parent $PSScriptRoot
$pkg = Join-Path $env:TEMP "sh-update.tar.gz"

Write-Host "== 1/5 打包代码 ==" -ForegroundColor Cyan
Remove-Item $pkg -Force -ErrorAction SilentlyContinue
Push-Location $root
try {
    tar -czf $pkg `
        --exclude=.venv --exclude=.git --exclude=backups --exclude=logs --exclude=uploads --exclude=media `
        --exclude=__pycache__ --exclude=.pytest_cache --exclude=.idea `
        --exclude=./.env --exclude=.env.docker `
        --exclude="*.log*" --exclude="*.tar.gz" .
    if ($LASTEXITCODE -ne 0) { throw "打包失败" }
}
finally { Pop-Location }
$size = (Get-Item $pkg).Length / 1MB
Write-Host ("   包大小 {0:N2} MB" -f $size)

Write-Host "== 2/5 上传到 $Server ==" -ForegroundColor Cyan
scp -o StrictHostKeyChecking=accept-new $pkg "${Server}:/tmp/sh-update.tar.gz"
if ($LASTEXITCODE -ne 0) { throw "上传失败（检查网络/密码）" }

Write-Host "== 3/5 服务器解压 ==" -ForegroundColor Cyan
$remote = "cd $RemoteDir && tar -xzf /tmp/sh-update.tar.gz && rm -f /tmp/sh-update.tar.gz"
ssh -o StrictHostKeyChecking=accept-new $Server $remote
if ($LASTEXITCODE -ne 0) { throw "解压失败" }

Write-Host "== 4/5 应用数据库迁移并重建 ==" -ForegroundColor Cyan
$remote = "cd $RemoteDir && docker compose up -d db && bash scripts/apply_migrations.sh && docker compose up -d --build app && docker compose exec -T app .venv/bin/python scripts/sync_knowledge.py --update && docker compose exec -T app .venv/bin/python scripts/seed_training_library.py --ensure && docker compose exec -T app .venv/bin/python scripts/seed_diet_supplements.py --ensure && (docker compose exec -T app .venv/bin/python scripts/import_diet_foods.py --from-remote --ensure || echo 'diet food import skipped') && (docker compose exec -T app .venv/bin/python scripts/import_diet_foods.py --cdc --ensure-cdc || echo 'diet cdc import skipped') && (docker compose exec -T app .venv/bin/python scripts/import_diet_foods.py --reference --ensure-reference || echo 'diet reference import skipped') && docker compose ps"
ssh -o StrictHostKeyChecking=accept-new $Server $remote
if ($LASTEXITCODE -ne 0) { throw "远程重建失败，登录服务器看 docker compose logs app" }

Write-Host "`n== 验证 ==" -ForegroundColor Cyan
Start-Sleep -Seconds 8
try {
    $r = Invoke-WebRequest -Uri "$SiteUrl/login" -TimeoutSec 20 -UseBasicParsing
    Write-Host ("   {0}/login -> {1}（更新成功）" -f $SiteUrl, $r.StatusCode) -ForegroundColor Green
}
catch {
    Write-Host "   页面暂时无响应，稍等 20 秒再刷新；仍不行看：docker compose logs app --tail 50" -ForegroundColor Yellow
}

# 按线上真实结构刷新 schema.sql（B 方案：结构快照永远等于线上）
Write-Host "`n== 刷新 schema.sql ==" -ForegroundColor Cyan
try {
    & (Join-Path $root "scripts\dump_schema.ps1") -Server $Server
    $changed = git -C $root status --porcelain scripts/schema.sql
    if ($changed) {
        Write-Host "   schema.sql 有变化，记得 git commit" -ForegroundColor Yellow
    } else {
        Write-Host "   schema.sql 与线上一致，无变化" -ForegroundColor Green
    }
}
catch {
    Write-Host ("   schema.sql 刷新失败（不影响部署）：" + $_.Exception.Message) -ForegroundColor Yellow
}

Remove-Item $pkg -Force -ErrorAction SilentlyContinue
