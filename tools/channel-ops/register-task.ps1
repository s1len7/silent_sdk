<#
.SYNOPSIS
  Register the Discord channel-ops scheduled task (daily, headless, idempotent).
.DESCRIPTION
  Runs channel_ops.py through conhost.exe --headless so no console window or focus is used.
  Default is a dry-run (backups and plan only). -Apply allows renames, creates and posts.
  Re-running with the same task name overwrites the registration.
.PARAMETER GuildId
  Numeric Discord guild (server) ID. Required.
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File .\register-task.ps1 -GuildId 123456789012345678
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File .\register-task.ps1 -GuildId 123456789012345678 -Apply
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$GuildId,
    [switch]$Apply,
    [string]$TaskName,
    [string]$ScriptPath = (Join-Path $PSScriptRoot 'channel_ops.py'),
    [string]$PythonPath = '',
    [string]$Time = '04:00',
    [string]$ArchiveDir = (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'tmp/channel-archive'),
    [string]$LogFile = (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'tmp/channel-ops/channel-ops.log')
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\..\devices\_shared\lib-autostart.ps1')
. (Join-Path $PSScriptRoot '..\..\devices\_shared\lib-python.ps1')
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

if (-not (Test-Path -LiteralPath $ScriptPath)) {
    throw "channel_ops.py not found: $ScriptPath"
}
if ($GuildId -notmatch '^\d+$') {
    throw "GuildId must be a numeric Discord snowflake: $GuildId"
}
if (-not $TaskName) {
    throw "TaskName is required (for example: -TaskName SilentChannelOps)"
}
foreach ($dir in @((Split-Path -Parent $ArchiveDir), (Split-Path -Parent $LogFile))) {
    if (-not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
}

$mode = if ($Apply) { '--apply' } else { '--dry-run' }
$arguments = '--guild-id {0} --archive-dir "{1}" --log-file "{2}" {3}' -f $GuildId, $ArchiveDir, $LogFile, $mode

# Default: resolve a real interpreter (bare python.exe may be the Microsoft Store stub).
if (-not $PythonPath) {
    $python = Resolve-PythonExe
    if (-not $python) {
        throw 'Python executable not found (checked .venv, installed Python, py -3, python3/python on PATH without WindowsApps).'
    }
    $PythonPath = '"' + $python.Exe + '"'
    foreach ($prefixArg in @($python.Args)) { $PythonPath += ' ' + $prefixArg }
}

# conhost --headless keeps the console window and focus out of sight.
Register-AutostartTask -TaskName $TaskName -Execute 'conhost.exe' `
    -Argument ('--headless {0} "{1}" {2}' -f $PythonPath, $ScriptPath, $arguments) `
    -WorkingDirectory (Split-Path -Parent $ScriptPath) -Trigger Daily -DailyAt $Time `
    -LogonType S4U -RunLevel Limited -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -StartWhenAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Write-Host ('registered: {0} at {1} mode={2}' -f $TaskName, $Time, $mode)
Write-Host ('script: {0}' -f $ScriptPath)
Write-Host ('archive: {0}' -f $ArchiveDir)
Write-Host ('log: {0}' -f $LogFile)
Write-Host 'dry-run writes local backups only; add -Apply to allow renames/creates/posts'