# Show system tray icons. Run as admin.
# Default: Bluetooth, Safely Remove Hardware, and NVIDIA Container icons ON.
# -All: promote every tray icon that Windows knows about.

param([switch]$All)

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
    Write-Host 'Tray icons are already shown, skipped'
    $global:SetupStepSkipped = $true
    return
}
if ($All) {
    Write-Host 'Tray icons shown: all'
} else {
    Write-Host 'Tray icons shown: Bluetooth, Safely Remove Hardware, NVIDIA Container'
}
