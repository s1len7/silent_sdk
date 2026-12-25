# Show the touch keyboard button on the taskbar (Windows 10, current user). Sign out or reboot to apply.

# silent-log: status lines go through Write-LogConsole; fall back to plain
# Write-Host output when the helper is not available (standalone copy).
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLog = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLog -and (Test-Path -LiteralPath $silentLog)) { . $silentLog }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
    Remove-Variable silentLog -ErrorAction SilentlyContinue
}

$ErrorActionPreference = 'Stop'

$key = 'HKCU:\Software\Microsoft\TabletTip\1.7'
if ((Get-ItemProperty $key -ErrorAction SilentlyContinue).TipbandDesiredVisibility -eq 1) {
    Write-LogConsole 'setup-touch-keyboard' 'Touch keyboard button is already enabled, skipped'
    $global:SetupStepSkipped = $true
    return
}

if (-not (Test-Path $key)) { New-Item $key -Force | Out-Null }
Set-ItemProperty $key TipbandDesiredVisibility 1 -Type DWord
Write-LogConsole 'setup-touch-keyboard' 'Touch keyboard button enabled on the taskbar (sign out or reboot to apply)'
