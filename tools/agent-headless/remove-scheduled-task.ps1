# 예약 작업을 백업 없이 지우는 사고를 막는다.
# 각 작업의 XML을 먼저 내보내고, 백업 파일이 실제로 있고 비어 있지 않을 때만 삭제한다.
# 하나라도 백업에 실패하면 그 작업은 지우지 않고 전체를 중단한다.
param(
    [Parameter(Mandatory = $true)][string[]]$TaskName,
    [string]$BackupDir = '',
    [switch]$BackupOnly
)
$ErrorActionPreference = 'Stop'
if (-not $BackupDir) { $BackupDir = Join-Path $PSScriptRoot '..\..\tmp\task-backup' }
New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backups = @{}
foreach ($name in $TaskName) {
    $task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    if (-not $task) { throw "task not found, abort: $name" }
    $safe = $name -replace '[^A-Za-z0-9_.-]', '_'
    $file = Join-Path $BackupDir "$safe-$stamp.xml"
    Export-ScheduledTask -TaskName $name | Out-File -FilePath $file -Encoding utf8
    if (-not (Test-Path -LiteralPath $file) -or (Get-Item -LiteralPath $file).Length -eq 0) {
        throw "backup failed or empty, abort before delete: $name"
    }
    $backups[$name] = $file
    Write-Output "backup ok: $name -> $file"
}
if ($BackupOnly) { Write-Output 'backup-only: nothing deleted'; return }
foreach ($name in $TaskName) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
        throw "delete failed: $name"
    }
    Write-Output "deleted: $name (backup: $($backups[$name]))"
}
