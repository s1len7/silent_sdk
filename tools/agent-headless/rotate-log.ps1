# Rotate a task's redirected log file before the command appends to it.
# Caps match the silent-log standard: 1 MB per file, 3 rotated copies, 14-day expiry.
param(
    [Parameter(Mandatory = $true)][string]$Path
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\silent-log\silent-log.ps1')
[void](Invoke-LogRotation -FullPath ([System.IO.Path]::GetFullPath($Path)))
