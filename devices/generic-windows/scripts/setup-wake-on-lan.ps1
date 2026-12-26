# Enable Wake-on-LAN on every physical network adapter, wired and wireless:
# magic-packet and pattern wake in the driver, shutdown (S5) wake and modern
# standby magic-packet wake where the driver exposes them, device wake
# arming where Windows allows it, and fast startup off (it blocks wake from
# shutdown). Wireless wake only works from sleep, never from shutdown,
# because the radio is off and disassociated in S5.
# Without administrator rights the state is only reported and skipped.
# Telemetry: no program is installed; only Windows driver and power
# settings change, so there is no telemetry to turn off.
# Ads: no program is installed, so there are no ads to turn off.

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

# Driver settings that turn wake on, by registry keyword. A keyword the
# driver does not expose is not a failure; it is reported and left alone.
$wakeSettings = @(
    '*WakeOnMagicPacket',
    '*WakeOnPattern',
    'S5WakeOnLan',
    '*ModernStandbyWoLMagicPacket',
    'ShutdownWakeUp'
)

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$isAdmin = (New-Object Security.Principal.WindowsPrincipal($identity)).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)

# Physical adapters only: virtual tunnels and WAN miniports cannot wake
$adapters = @(Get-NetAdapter -Physical -ErrorAction SilentlyContinue)
if (-not $adapters) {
    Write-LogConsole 'setup-wake-on-lan' 'No physical network adapter found, skipped'
    $global:SetupStepSkipped = $true
    return
}

$changed = $false
$checked = 0
foreach ($adapter in $adapters) {
    foreach ($keyword in $wakeSettings) {
        $prop = Get-NetAdapterAdvancedProperty -Name $adapter.Name `
            -RegistryKeyword $keyword -ErrorAction SilentlyContinue
        if (-not $prop) { continue }
        $checked++
        if ("$($prop.RegistryValue)" -eq '1') {
            Write-LogConsole 'setup-wake-on-lan' "$($adapter.InterfaceDescription): $keyword already on"
            continue
        }
        if (-not $isAdmin) {
            Write-LogConsole 'setup-wake-on-lan' "$($adapter.InterfaceDescription): $keyword is off, needs administrator rights, skipped"
            continue
        }
        Set-NetAdapterAdvancedProperty -Name $adapter.Name `
            -RegistryKeyword $keyword -RegistryValue 1 -NoRestart
        Write-LogConsole 'setup-wake-on-lan' "$($adapter.InterfaceDescription): $keyword turned on"
        $changed = $true
    }
    # Arm the device for wake where Windows exposes it (modern standby
    # systems often do not list network adapters here at all)
    $programmable = @(powercfg /devicequery wake_programmable)
    if ($programmable -contains $adapter.InterfaceDescription) {
        $armed = @(powercfg /devicequery wake_armed)
        if ($armed -contains $adapter.InterfaceDescription) {
            Write-LogConsole 'setup-wake-on-lan' "$($adapter.InterfaceDescription): already armed for wake"
        } elseif ($isAdmin) {
            powercfg /deviceenablewake $adapter.InterfaceDescription | Out-Null
            Write-LogConsole 'setup-wake-on-lan' "$($adapter.InterfaceDescription): armed for wake"
            $changed = $true
        }
    }
}

# Fast startup turns shutdown into a partial hibernation that blocks wake
$powerKey = 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power'
$hiberboot = (Get-ItemProperty $powerKey -Name HiberbootEnabled `
    -ErrorAction SilentlyContinue).HiberbootEnabled
if ($hiberboot -eq 0) {
    Write-LogConsole 'setup-wake-on-lan' 'Fast startup already off'
} elseif ($isAdmin) {
    Set-ItemProperty $powerKey -Name HiberbootEnabled -Value 0 -Type DWord
    Write-LogConsole 'setup-wake-on-lan' 'Fast startup turned off'
    $changed = $true
} else {
    Write-LogConsole 'setup-wake-on-lan' 'Fast startup is on, needs administrator rights, skipped'
}

if ($checked -eq 0) {
    throw 'No wake settings found on any physical adapter; Wake-on-LAN cannot be enabled here'
}
if (-not $changed) {
    Write-LogConsole 'setup-wake-on-lan' 'Wake-on-LAN already enabled, skipped'
    $global:SetupStepSkipped = $true
}
