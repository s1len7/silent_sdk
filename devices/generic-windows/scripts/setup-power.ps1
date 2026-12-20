# Prevent sleep and hibernation so a headless Windows device stays reachable
# over SSH/RDP (a used PC slept during headless use on 2026-12-20 and could
# not be woken remotely). Only two settings are changed: standby timeout
# off and hibernation off. Disk turn-off is intentionally left alone.
# On battery devices (laptops) only the AC standby timeout is turned off;
# the DC timeout keeps its value so battery use is unchanged.
# Without administrator rights the state is only reported and skipped.
# Shared by desktop, generic-windows, thinkpad-s2-2g and titan-s260.

$ErrorActionPreference = 'Stop'

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$hasBattery = [bool](Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue)
Write-Host "Environment: $($os.ProductName) build $($os.CurrentBuild), admin session: $isAdmin, battery: $hasBattery"

function Get-StandbyTimeout {
    # powercfg prints the current AC/DC index in hex seconds; 0 means never
    $out = & powercfg /query SCHEME_CURRENT SUB_SLEEP STANDBYIDLE
    if ($LASTEXITCODE -ne 0) { throw "powercfg /query failed: exit code $LASTEXITCODE" }
    # Labels are localized, so take the hex values by position:
    # minimum, maximum, increment, current AC, current DC
    $values = @($out | ForEach-Object { if ($_ -match '0x([0-9a-fA-F]+)\s*$') { [Convert]::ToInt32($Matches[1], 16) } })
    $ac = $null; $dc = $null
    if ($values.Count -ge 2) { $ac = $values[-2]; $dc = $values[-1] }
    if ($null -eq $ac -or $null -eq $dc) { throw 'Could not read standby timeout from powercfg output' }
    [pscustomobject]@{ Ac = $ac; Dc = $dc }
}

function Test-HibernationEnabled {
    $key = 'HKLM:\SYSTEM\CurrentControlSet\Control\Power'
    $value = (Get-ItemProperty $key -ErrorAction SilentlyContinue).HibernateEnabled
    return ($value -eq 1)
}

$standby = Get-StandbyTimeout
$hibernation = Test-HibernationEnabled
Write-Host "Power state: standby timeout AC=$($standby.Ac)s DC=$($standby.Dc)s (0 = never), hibernation enabled: $hibernation"

$standbyDone = ($standby.Ac -eq 0) -and ($hasBattery -or $standby.Dc -eq 0)
if ($standbyDone -and -not $hibernation) {
    Write-Host 'Sleep and hibernation are already off, skipped'
    $global:SetupStepSkipped = $true
    return
}

if (-not $isAdmin) {
    Write-Warning 'Sleep or hibernation is still on; administrator rights are required to turn them off'
    $global:SetupStepSkipped = $true
    return
}

if ($standby.Ac -ne 0) {
    & powercfg /change standby-timeout-ac 0
    if ($LASTEXITCODE -ne 0) { throw "powercfg standby-timeout-ac failed: exit code $LASTEXITCODE" }
    Write-Host 'Standby timeout (AC) turned off'
}
if (-not $hasBattery -and $standby.Dc -ne 0) {
    & powercfg /change standby-timeout-dc 0
    if ($LASTEXITCODE -ne 0) { throw "powercfg standby-timeout-dc failed: exit code $LASTEXITCODE" }
    Write-Host 'Standby timeout (DC) turned off'
}
if ($hibernation) {
    & powercfg /hibernate off
    if ($LASTEXITCODE -ne 0) { throw "powercfg /hibernate off failed: exit code $LASTEXITCODE" }
    Write-Host 'Hibernation turned off'
}

$standby = Get-StandbyTimeout
$hibernation = Test-HibernationEnabled
Write-Host "Power state after setup: standby timeout AC=$($standby.Ac)s DC=$($standby.Dc)s, hibernation enabled: $hibernation"
if ($standby.Ac -ne 0 -or (-not $hasBattery -and $standby.Dc -ne 0) -or $hibernation) {
    throw 'Sleep prevention did not reach the target state'
}
Write-Host 'Sleep prevention setup done'
