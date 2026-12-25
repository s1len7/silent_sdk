# Show system tray icons. Run as admin.
# Default: Bluetooth, Safely Remove Hardware, and NVIDIA Container icons ON.
# -All: promote every tray icon that Windows knows about.

param([switch]$All)

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'

$changed = $false

# Bluetooth notification area icon
$key = 'HKCU:\Control Panel\Bluetooth'
$current = (Get-ItemProperty $key -ErrorAction SilentlyContinue).'Notification Area Icon'
if ($current -ne 1) {
    New-Item $key -Force | Out-Null
    Set-ItemProperty -Path $key -Name 'Notification Area Icon' -Value 1
    $changed = $true
}

# Promote tray icons (always show)
$patterns = @('NVDisplay.Container.exe', 'explorer.exe')
foreach ($iconKey in @(Get-ChildItem 'HKCU:\Control Panel\NotifyIconSettings' -ErrorAction SilentlyContinue)) {
    $props = Get-ItemProperty $iconKey.PSPath
    if ($props.IsPromoted -eq 1) { continue }
    if ($All) {
        Set-ItemProperty -Path $iconKey.PSPath -Name 'IsPromoted' -Value 1
        $changed = $true
        continue
    }
    foreach ($pattern in $patterns) {
        if ($props.ExecutablePath -like "*$pattern") {
            Set-ItemProperty -Path $iconKey.PSPath -Name 'IsPromoted' -Value 1
            $changed = $true
        }
    }
}

if (-not $changed) {
    Write-LogConsole 'setup-tray-icons' 'Tray icons are already shown, skipped'
    $global:SetupStepSkipped = $true
    return
}
if ($All) {
    Write-LogConsole 'setup-tray-icons' 'Tray icons shown: all'
} else {
    Write-LogConsole 'setup-tray-icons' 'Tray icons shown: Bluetooth, Safely Remove Hardware, NVIDIA Container'
}
