<#
.SYNOPSIS
    从服务器导出当前表结构，覆盖 scripts/schema.sql（结构快照 = 线上真实结构）。

.DESCRIPTION
    B 方案：不用手工维护 schema.sql，每次结构变更后跑一次，或由 deploy_update.ps1 自动调用。

    清洗了三处会导致无意义 diff 的内容：
      1. \\restrict / \\unrestrict 后的随机串（每次导出都不同）
      2. CREATE SCHEMA public（重建时 public 已由 CREATE DATABASE 自动建好）
      3. 只导出 public schema，排除 langgraph 框架表（由应用启动时自动建）

.EXAMPLE
    .\scripts\dump_schema.ps1
#>
param(
    [string]$Server = "root@8.210.253.224",
    [string]$Output = ""
)

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($Output)) { $Output = Join-Path $root "scripts\schema.sql" }

$tmp       = Join-Path $env:TEMP "sh-schema-raw.sql"
$candidate = Join-Path $env:TEMP "sh-schema-clean.sql"
$remoteCmd = 'cd /opt/sh && docker compose exec -T db pg_dump -U postgres -d sports-health-platform --schema-only --schema=public --no-owner --no-privileges'

Write-Host "== 导出服务器 public schema ==" -ForegroundColor Cyan
$cmdLine = 'ssh -o BatchMode=yes ' + $Server + ' "' + $remoteCmd + '" > "' + $tmp + '"'
cmd /c $cmdLine
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $tmp)) { throw "导出失败，检查 SSH 与容器状态" }

$lines = [System.IO.File]::ReadAllLines($tmp, [System.Text.Encoding]::UTF8)
$body  = New-Object System.Collections.Generic.List[string]
foreach ($l in $lines) {
    if ($l -match '^\\restrict') { continue }
    if ($l -match '^\\unrestrict') { continue }
    if ($l -match '^CREATE SCHEMA public;') { continue }
    $body.Add($l)
}

$tables = @($body | Where-Object { $_ -match '^CREATE TABLE' }).Count
if ($tables -lt 30) { throw "导出结果只有 $tables 张表，判定异常，未覆盖原文件" }

$header = @(
    '-- ============================================================',
    '-- [AUTO-GENERATED] 本文件由 scripts/dump_schema.ps1 从服务器导出，请勿手工编辑。',
    '-- 结构变更请写 scripts/migrations/*.sql，部署后重新运行本脚本刷新。',
    '-- 用途：从零建库时执行 psql -f scripts/schema.sql。',
    '-- ============================================================',
    '',
    '-- pgvector 扩展：pg_dump --schema=public 不会导出扩展，这里显式补上，',
    '-- 否则 notes/note_chunks 等含 vector 列的表会报 type "public.vector" does not exist。',
    'CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;',
    ''
)

[System.IO.File]::WriteAllText($candidate, (($header + $body) -join "`n") + "`n", (New-Object System.Text.UTF8Encoding $false))
Copy-Item $candidate $Output -Force

$kb = [math]::Round((Get-Item $Output).Length / 1KB, 1)
Write-Host ("完成：{0} 张表，{1} KB -> {2}" -f $tables, $kb, $Output) -ForegroundColor Green
