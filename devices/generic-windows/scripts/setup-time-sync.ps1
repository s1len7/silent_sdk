# Sync the system clock with internet time (NTP) through the Windows Time service.
# Reads the current state first; without administrator rights it only reports the state and skips
# (changing the service/registry and w32tm /resync require local Administrators).
# Shared by desktop, generic-windows, thinkpad-s2-2g and titan-s260 (Windows 10/11).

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
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$svcName = 'W32Time'
$base = 'HKLM:\SYSTEM\CurrentControlSet\Services\W32Time'
$paramsKey = "$base\Parameters"
$clientKey = "$base\TimeProviders\NtpClient"

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
Write-LogConsole 'setup-time-sync' "Environment: $($os.ProductName) build $($os.CurrentBuild), admin session: $isAdmin"

function Get-TimeSyncState {
    $svc = Get-Service $svcName -ErrorAction SilentlyContinue
    $params = Get-ItemProperty $paramsKey -ErrorAction SilentlyContinue
    $client = Get-ItemProperty $clientKey -ErrorAction SilentlyContinue
    # Event 35 is written each time the time service synchronizes with its source (ID is language-neutral)
    $syncEvent = Get-WinEvent -FilterHashtable @{ ProviderName = 'Microsoft-Windows-Time-Service'; Id = 35 } -MaxEvents 1 -ErrorAction SilentlyContinue
    $lastSync = if ($syncEvent) { $syncEvent.TimeCreated } else { $null }
    [pscustomobject]@{
        Service       = $svc
        Type          = $params.Type
        NtpServer     = $params.NtpServer
        Enabled       = $client.Enabled
        InputProvider = $client.InputProvider
        LastSync      = $lastSync
        Recent        = ($lastSync -and ((Get-Date) - $lastSync).TotalHours -lt 24)
    }
}

function Show-TimeSyncState($state) {
    $svcText = if ($state.Service) { "$($state.Service.Status) / $($state.Service.StartType)" } else { 'not installed' }
    $syncText = if ($state.LastSync) { $state.LastSync.ToString('yyyy-MM-dd HH:mm:ss') } else { 'none' }
    Write-Host 'Time sync state:'
    Write-Host "  Service:    $svcText"
    Write-Host "  Type:       $($state.Type)"
    Write-Host "  NtpServer:  $($state.NtpServer)"
    Write-Host "  NtpClient:  Enabled=$($state.Enabled) InputProvider=$($state.InputProvider)"
    Write-Host "  Last sync:  $syncText"
    Write-Host "  Now:        $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz')"
}

$state = Get-TimeSyncState
$configured = $state.Service -and $state.Service.Status -eq 'Running' -and $state.Service.StartType -eq 'Automatic' -and
    $state.Type -eq 'NTP' -and $state.NtpServer -and $state.Enabled -eq 1 -and $state.InputProvider -eq 1

if (-not $isAdmin) {
    Show-TimeSyncState $state
    if ($configured -and $state.Recent) {
        Write-LogConsole 'setup-time-sync' 'Time is already synchronized with internet time, skipped (administrator rights are not needed for this check)'
    } else {
        Write-Warning 'Time sync is not fully configured or not synced recently; administrator rights are required to change settings and resync'
    }
    $global:SetupStepSkipped = $true
    return
}

if ($configured -and $state.Recent) {
    Write-LogConsole 'setup-time-sync' "Time is already synchronized with $($state.NtpServer) (last sync: $($state.LastSync.ToString('yyyy-MM-dd HH:mm:ss'))), skipped"
    $global:SetupStepSkipped = $true
    return
}

if (-not $state.Service) {
    & w32tm /register | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "w32tm /register failed: exit code $LASTEXITCODE" }
    $state = Get-TimeSyncState
}

# Keep a custom NTP server; only fill the default when empty
$changed = $false
if ($state.Service.StartType -ne 'Automatic') {
    Set-Service $svcName -StartupType Automatic
    $changed = $true
}
if ($state.Type -ne 'NTP') {
    Set-ItemProperty $paramsKey Type 'NTP'
    $changed = $true
}
if (-not $state.NtpServer) {
    Set-ItemProperty $paramsKey NtpServer 'time.windows.com,0x9'
    $changed = $true
}
if ($state.Enabled -ne 1) {
    Set-ItemProperty $clientKey Enabled 1 -Type DWord
    $changed = $true
}
if ($state.InputProvider -ne 1) {
    Set-ItemProperty $clientKey InputProvider 1 -Type DWord
    $changed = $true
}

if ($changed) {
    Restart-Service $svcName -Force
    Write-LogConsole 'setup-time-sync' 'Windows Time settings updated'
} elseif ((Get-Service $svcName).Status -ne 'Running') {
    Start-Service $svcName
}

# Sync immediately; rediscover the source in case the network changed
$out = & w32tm /resync /rediscover 2>&1
$out | Out-Host
if ($LASTEXITCODE -ne 0) {
    throw "w32tm /resync failed: exit code $LASTEXITCODE"
}

Show-TimeSyncState (Get-TimeSyncState)
