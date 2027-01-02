# Install Proton VPN from the official installer. Install only: account
# signup, sign-in, and connecting stay user steps, and no credential is
# stored here.
# The VPN driver and service need admin rights: a non-admin account ends
# as SKIP, an admin account running unelevated (UAC) relaunches this script
# elevated once. Already installed skips only when the app entry and the
# ProtonVPN Service are both present; a missing service is repaired by
# running the installer again.
# Autostart is always removed: Proton VPN must not launch and connect on
# sign-in by itself (it blocked LAN access after a reboot on 2026-12-24).
# The HKCU Run entry is removed on every run, including the already
# installed path and right after a fresh install. Connecting stays a
# manual user step.
param([switch]$ElevatedRetry)

$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($repoRoot) { Join-Path $repoRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
$heartbeatLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-heartbeat.ps1' }
if (Test-Path -LiteralPath $heartbeatLib) { . $heartbeatLib }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Skip-Step($reason) {
    Write-LogConsole 'setup-proton-vpn' "Proton VPN setup skipped: $reason"
    $global:SetupStepSkipped = $true
}

function Get-Installed($namePattern) {
    $roots = @(
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'
    )
    foreach ($root in $roots) {
        $found = Get-ChildItem $root -ErrorAction SilentlyContinue |
            ForEach-Object { Get-ItemProperty $_.PsPath -ErrorAction SilentlyContinue } |
            Where-Object { $_.DisplayName -match $namePattern } |
            Select-Object -First 1
        if ($found) { return $found }
    }
    return $null
}

function Remove-ProtonAutostart {
    [CmdletBinding(SupportsShouldProcess)]
    [OutputType([bool])]
    param()
    $runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    $entry = Get-ItemProperty -Path $runKey -Name 'Proton VPN' -ErrorAction SilentlyContinue
    if (-not $entry) {
        Write-LogConsole 'setup-proton-vpn' 'Proton VPN autostart: no HKCU Run entry'
        return $false
    }
    if (-not $PSCmdlet.ShouldProcess('HKCU Run entry Proton VPN', 'Remove')) {
        return $false
    }
    Remove-ItemProperty -Path $runKey -Name 'Proton VPN'
    $left = Get-ItemProperty -Path $runKey -Name 'Proton VPN' -ErrorAction SilentlyContinue
    if ($left) { throw 'Proton VPN HKCU Run entry still present after removal' }
    Write-LogConsole 'setup-proton-vpn' 'Proton VPN autostart: removed HKCU Run entry'
    return $true
}

$app = Get-Installed '^Proton VPN'
$service = Get-Service -Name 'ProtonVPN Service' -ErrorAction SilentlyContinue
Write-LogConsole 'setup-proton-vpn' "Proton VPN state: app '$($app.DisplayName) $($app.DisplayVersion)', service '$($service.Status)'"
$autostartRemoved = Remove-ProtonAutostart

if ($app -and $service) {
    if ($autostartRemoved) {
        Write-LogConsole 'setup-proton-vpn' "Proton VPN $($app.DisplayVersion) is already installed; autostart removed"
    } else {
        Skip-Step "Proton VPN $($app.DisplayVersion) is already installed"
    }
    return
}

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
$isElevated = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isElevated) {
    $canElevate = [bool]($identity.Groups | Where-Object { $_.Value -eq 'S-1-5-32-544' })
    if (-not $canElevate -or $ElevatedRetry) {
        Skip-Step "no admin rights for $($identity.Name); the VPN driver needs an administrator install"
        return
    }
    Write-LogConsole 'setup-proton-vpn' 'Proton VPN setup needs admin rights, relaunching elevated (UAC prompt)'
    try {
        $proc = Start-Process powershell -Verb RunAs -Wait -PassThru -ArgumentList @(
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-ElevatedRetry')
    } catch {
        Skip-Step "elevation was declined or failed: $($_.Exception.Message)"
        return
    }
    if ($proc.ExitCode -ne 0) { throw "Elevated Proton VPN setup failed: exit code $($proc.ExitCode)" }
    Write-LogConsole 'setup-proton-vpn' 'Proton VPN setup done in the elevated window'
    return
}

# Official distribution is the versioned installer on the vendor download
# server; the download page does not expose the file link in plain HTML, so
# read the current stable version from the official release notes page and
# build the file name from it instead of pinning a version that goes stale.
$arch = switch ($env:PROCESSOR_ARCHITECTURE) {
    'AMD64' { 'x64' }
    'ARM64' { 'arm64' }
    default { throw "Unsupported architecture: $env:PROCESSOR_ARCHITECTURE" }
}
Write-LogConsole 'setup-proton-vpn' 'Reading the official release notes for the current Proton VPN version'
$page = Invoke-WebRequest -UseBasicParsing -Uri 'https://protonvpn.com/support/release-notes-windows' -TimeoutSec 60
$match = [regex]::Match($page.Content,
    'Latest stable release.{0,2000}?Version\s*([0-9]+\.[0-9]+\.[0-9]+)', 'Singleline')
if (-not $match.Success) { throw 'No stable version found on the Proton VPN release notes page' }
$version = $match.Groups[1].Value
$exeUrl = "https://vpn.protondownload.com/download/ProtonVPN_v${version}_$arch.exe"
$exe = Join-Path $env:TEMP (Split-Path $exeUrl -Leaf)
Write-LogConsole 'setup-proton-vpn' "Downloading $(Split-Path $exe -Leaf)"
& curl.exe -fL --progress-bar -o $exe $exeUrl
if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }

$sig = Get-AuthenticodeSignature $exe
if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'Proton AG') {
    throw "Installer signature check failed: $($sig.Status) $($sig.SignerCertificate.Subject)"
}
Write-LogConsole 'setup-proton-vpn' "Installer signature valid: $($sig.SignerCertificate.Subject)"

Write-LogConsole 'setup-proton-vpn' 'Installing Proton VPN (silent; driver and service included, usually under 1 minute)'
$p = Wait-ProcessWithHeartbeat -FilePath $exe -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/SP-') -Label 'installing Proton VPN'
if ($p.ExitCode -ne 0) { throw "Proton VPN install failed: exit code $($p.ExitCode)" }
Remove-Item $exe -Force -ErrorAction SilentlyContinue

$app = Get-Installed '^Proton VPN'
$service = Get-Service -Name 'ProtonVPN Service' -ErrorAction SilentlyContinue
if (-not $app) { throw 'Proton VPN not found in installed programs after install' }
if (-not $service) { throw 'ProtonVPN Service not found after install; connecting will not work' }
[void](Remove-ProtonAutostart)
Write-LogConsole 'setup-proton-vpn' "Proton VPN installed: $($app.DisplayName) $($app.DisplayVersion)"
Write-Host 'Next step (user): start Proton VPN, sign in, and connect'
