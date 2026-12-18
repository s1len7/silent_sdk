# Show system tray icons. Run as admin.
# Bluetooth, Safely Remove Hardware, and NVIDIA Container icons ON.

$ErrorActionPreference = 'Stop'

$changed = $false

# Bluetooth notification area icon
$key = 'HKCU:\Control Panel\Bluetooth'
$current = (Get-ItemProperty $key -ErrorAction SilentlyContinue).'Notification Area Icon'
if ($current -ne 1) {
    New-Item $key -Force | Out-Null
    Set-ItemProperty $key 'Notification Area Icon' 1
    $changed = $true
}

# Promote matching tray icons (always show)
$patterns = @('NVDisplay.Container.exe', 'explorer.exe')
foreach ($iconKey in @(Get-ChildItem 'HKCU:\Control Panel\NotifyIconSettings' -ErrorAction SilentlyContinue)) {
    $props = Get-ItemProperty $iconKey.PSPath
    foreach ($pattern in $patterns) {
        if ($props.ExecutablePath -like "*$pattern" -and $props.IsPromoted -ne 1) {
            Set-ItemProperty $iconKey.PSPath 'IsPromoted' 1
            $changed = $true
        }
    }
}

if (-not $changed) {
    Write-Host 'Tray icons are already shown, skipped'
    $global:SetupStepSkipped = $true
    return
}
Write-Host 'Tray icons shown: Bluetooth, Safely Remove Hardware, NVIDIA Container'
