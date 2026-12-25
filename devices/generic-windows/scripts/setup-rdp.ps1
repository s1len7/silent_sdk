# Enable Remote Desktop (RDP, TCP/UDP 3389) with Network Level Authentication and open the firewall.
# Shared by desktop, generic-windows and thinkpad-s2-2g. Windows Home editions cannot host
# RDP, and enabling it needs admin rights, so check both before touching the registry:
# Home or a non-admin account ends as SKIP, an admin account running unelevated (UAC)
# relaunches this script elevated once.
param([switch]$ElevatedRetry)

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

function Skip-Step($reason) {
    Write-LogConsole 'setup-rdp' "Remote Desktop setup skipped: $reason"
    $global:SetupStepSkipped = $true
}

$edition = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').EditionID
if ($edition -like 'Core*') {
    Skip-Step "Remote Desktop host is not supported on Windows Home ($edition)"
    return
}

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $canElevate = $false
    try {
        $admins = Get-LocalGroupMember -SID 'S-1-5-32-544' -ErrorAction Stop
        $canElevate = [bool]($admins | Where-Object { $_.Name -eq $identity.Name })
    } catch {
        Write-LogConsole 'setup-rdp' "Could not list Administrators group: $($_.Exception.Message)"
    }
    if (-not $canElevate -or $ElevatedRetry) {
        Skip-Step "no admin rights for $($identity.Name)"
        return
    }
    Write-LogConsole 'setup-rdp' 'Remote Desktop setup needs admin rights, relaunching elevated (UAC prompt)'
    try {
        $proc = Start-Process powershell -Verb RunAs -Wait -PassThru -ArgumentList @(
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-ElevatedRetry')
    } catch {
        Skip-Step "elevation was declined or failed: $($_.Exception.Message)"
        return
    }
    if ($proc.ExitCode -ne 0) { throw "Elevated Remote Desktop setup failed: exit code $($proc.ExitCode)" }
    Write-LogConsole 'setup-rdp' 'Remote Desktop setup done in the elevated window'
    return
}

$ts = 'HKLM:\System\CurrentControlSet\Control\Terminal Server'
$group = '@FirewallAPI.dll,-28752'
$done = (Get-ItemProperty $ts).fDenyTSConnections -eq 0 -and
    (Get-ItemProperty "$ts\WinStations\RDP-Tcp").UserAuthentication -eq 1 -and
    -not (Get-NetFirewallRule -Group $group | Where-Object Enabled -ne 'True')
if ($done) {
    Skip-Step 'Remote Desktop is already enabled'
    return
}

Set-ItemProperty $ts fDenyTSConnections 0 -Type DWord
Set-ItemProperty "$ts\WinStations\RDP-Tcp" UserAuthentication 1 -Type DWord

# Built-in "Remote Desktop" rule group; the resource ID works on any display language
Enable-NetFirewallRule -Group $group
Start-Service TermService -ErrorAction SilentlyContinue
Write-LogConsole 'setup-rdp' 'Remote Desktop enabled (port 3389)'
