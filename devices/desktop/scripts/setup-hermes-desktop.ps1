# Setup Hermes Desktop (official Hermes Agent desktop app for Windows).
# Installs the signed MSIX bundle NousResearch.HermesBundled 2026.8587.2368.0
# (Hermes Agent 1.1.1) from the versioned bundle linked by the official stable
# appinstaller. The app shares %LOCALAPPDATA%\hermes with the CLI and includes
# the hermes command. The app's embedded updater keeps it current.
# Requires Windows 11 22H2 (build 22621) or later, x64 or ARM64.
# Docs: https://hermesagent.com/desktop
# Telemetry: the installer exposes no local telemetry opt-out; app privacy
# settings are user-controlled. This module only installs the signed package
# and does not enable or disable app telemetry.

# Version pin: TargetVersion/BundleUrl/ExpectedSha256 are pinned for hash
# verification. To update, take the new bundle URL from the official stable
# appinstaller, download it, update all three values together, then re-run
# install, re-run SKIP, remove, and reinstall checks before committing.
# Telemetry checked 2026-12-27: %LOCALAPPDATA%\hermes\telemetry exists but
# no documented disable switch was found in installer or app config.
param(
    # Check-only: check OS, package and disk state, but download/install nothing.
    [switch]$CheckOnly
)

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
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$PackageName = 'NousResearch.HermesBundled'
$TargetVersion = '2026.8587.2368.0'
$BundleUrl = 'https://hermes-assets.nousresearch.com/releases/tag/rc.1-v1.1.1/HermesBundled-2026.8587.2368.0-win.msixbundle'
$ExpectedSha256 = 'D2FA330D4F41731E6EAB9391157FED062182CB489C8ECE06819B214CED574EAE'
$MinBuild = [version]'10.0.22621'
$RequiredFreeGb = 8

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }

function Get-HermesDesktopPackage {
    Get-AppxPackage -Name $PackageName -ErrorAction SilentlyContinue |
        Select-Object -First 1
}

function Get-HermesDesktopLayout([string]$InstallLocation) {
    [pscustomobject]@{
        InstallLocation = $InstallLocation
        AppExe = Join-Path $InstallLocation 'app\Hermes Agent.exe'
        CliExe = Join-Path $InstallLocation 'app\resources\agent-payload\bin\hermes.exe'
    }
}

function Test-HermesDesktopCli([string]$CliExe) {
    if (-not (Test-Path -LiteralPath $CliExe)) { return $null }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $output = & $CliExe --version 2>&1 | Out-String
        $code = $LASTEXITCODE
    } catch {
        $output = $_ | Out-String
        $code = 1
    } finally {
        $ErrorActionPreference = $previous
    }
    if ($code -ne 0) { return $null }
    $output = $output.Trim()
    if (-not $output) { return $null }
    return $output
}

function Get-FreeSpaceGb([string]$Path) {
    $item = Get-Item -LiteralPath $Path -ErrorAction SilentlyContinue
    if (-not $item) { return $null }
    return [math]::Round($item.PSDrive.Free / 1GB, 1)
}

$os = Get-CimInstance Win32_OperatingSystem -ErrorAction Stop
$osVersion = [version]::Parse($os.Version)
if ($osVersion -lt $MinBuild) {
    Write-LogConsole 'setup-hermes-desktop' "SKIP: Windows $($os.Version) (build $($os.BuildNumber)) is below the required 10.0.22621 (Windows 11 22H2); use install.ps1 or WSL2"
    $global:SetupStepSkipped = $true
    return
}
$procArch = $env:PROCESSOR_ARCHITECTURE
if ($procArch -notin @('AMD64', 'ARM64')) {
    Write-LogConsole 'setup-hermes-desktop' "SKIP: unsupported processor architecture $procArch; expected AMD64 or ARM64"
    $global:SetupStepSkipped = $true
    return
}

# The Microsoft Store build has a different package identity; do not install
# the MSIX bundle beside it.
$otherPackage = Get-AppxPackage | Where-Object {
    $_.Name -ne $PackageName -and $_.Publisher -like '*Nous Research*'
} | Select-Object -First 1
if ($otherPackage) {
    Write-LogConsole 'setup-hermes-desktop' "SKIP: another Nous Research package is installed: $($otherPackage.Name) $($otherPackage.Version); use that install or remove it before adding the MSIX"
    $global:SetupStepSkipped = $true
    return
}

$package = Get-HermesDesktopPackage
$layout = $null
$filesOk = $false
$cliVersion = $null
if ($package) {
    $layout = Get-HermesDesktopLayout $package.InstallLocation
    $filesOk = (Test-Path -LiteralPath $layout.AppExe) -and (Test-Path -LiteralPath $layout.CliExe)
    if ($filesOk) { $cliVersion = Test-HermesDesktopCli $layout.CliExe }
}

$tempFree = Get-FreeSpaceGb $env:TEMP
$systemFree = Get-FreeSpaceGb $env:WINDIR
$diskProblem = $null
foreach ($item in @(@('TEMP', $env:TEMP, $tempFree), @('system', $env:WINDIR, $systemFree))) {
    if ($null -eq $item[2] -or $item[2] -lt $RequiredFreeGb) {
        $diskProblem = "Not enough free space on $($item[0]) ($($item[1])) ($($item[2]) GB free); at least $RequiredFreeGb GB is needed for the 3.3 GB bundle and the 1.8 GB installation"
        break
    }
}

if ($package -and $package.Version -ge [version]$TargetVersion -and $filesOk -and $cliVersion) {
    if ($CheckOnly -and $diskProblem) {
        Write-LogConsole 'setup-hermes-desktop' "SKIP: $diskProblem"
        $global:SetupStepSkipped = $true
        return
    }
    Write-LogConsole 'setup-hermes-desktop' "Hermes Desktop is already installed, skipped: $($package.PackageFullName) version $($package.Version)"
    $global:SetupStepSkipped = $true
    return
}
if ($package -and $package.Version -gt [version]$TargetVersion) {
    if ($CheckOnly -and (-not $filesOk -or -not $cliVersion)) {
        Write-LogConsole 'setup-hermes-desktop' "SKIP: Hermes Desktop $($package.Version) is newer than the pinned version but its files or CLI check failed; repair needed"
        $global:SetupStepSkipped = $true
        return
    }
    throw "Hermes Desktop $($package.Version) is installed but its files or CLI check failed. Repair it in Settings > Apps > Hermes Agent, then run the setup again."
}
if ($CheckOnly -and $package -and (-not $filesOk -or -not $cliVersion)) {
    Write-LogConsole 'setup-hermes-desktop' "SKIP: Hermes Desktop is installed but its files or CLI check failed (version $($package.Version)); repair needed"
    $global:SetupStepSkipped = $true
    return
}
if ($diskProblem) {
    Write-LogConsole 'setup-hermes-desktop' "SKIP: $diskProblem"
    $global:SetupStepSkipped = $true
    if ($CheckOnly) { return }
    throw $diskProblem
}
if ($CheckOnly) {
    Write-LogConsole 'setup-hermes-desktop' 'CheckOnly: ready; would download and install Hermes Desktop; no changes made'
    return
}

New-Item -ItemType Directory -Force $logDir | Out-Null

$bundle = Join-Path $env:TEMP 'HermesBundled-2026.8587.2368.0-win.msixbundle'
Write-LogConsole 'setup-hermes-desktop' "Downloading $BundleUrl"
& curl.exe -L --fail --progress-bar -o $bundle $BundleUrl
if ($LASTEXITCODE -ne 0) {
    Remove-Item -LiteralPath $bundle -Force -ErrorAction SilentlyContinue
    throw "Downloading Hermes Desktop failed: exit code $LASTEXITCODE"
}

$hash = (Get-FileHash -LiteralPath $bundle -Algorithm SHA256).Hash.ToUpperInvariant()
if ($hash -ne $ExpectedSha256) {
    Remove-Item -LiteralPath $bundle -Force -ErrorAction SilentlyContinue
    throw "Hermes Desktop SHA-256 mismatch: expected $ExpectedSha256, got $hash"
}
$sizeGb = [math]::Round((Get-Item -LiteralPath $bundle).Length / 1GB, 2)
Write-LogConsole 'setup-hermes-desktop' "Bundle verified: size=${sizeGb}GB sha256=$hash"

$installLog = Join-Path $logDir 'hermes-desktop-install.log'
Write-LogConsole 'setup-hermes-desktop' 'Installing Hermes Desktop (Add-AppxPackage); this can take several minutes'
try {
    Add-AppxPackage -Path $bundle -ErrorAction Stop *>&1 |
        Tee-Object -FilePath $installLog |
        Out-Null
} catch {
    $_ | Out-String | Add-Content -LiteralPath $installLog -Encoding UTF8
    throw "Hermes Desktop installation failed: $($_.Exception.Message) (log: $installLog)"
} finally {
    Remove-Item -LiteralPath $bundle -Force -ErrorAction SilentlyContinue
}

$package = Get-HermesDesktopPackage
if (-not $package) {
    throw "Hermes Desktop package not found after install (log: $installLog)"
}
if ($package.Version -lt [version]$TargetVersion) {
    throw "Hermes Desktop version $($package.Version) is older than the pinned $TargetVersion after install (log: $installLog)"
}
$layout = Get-HermesDesktopLayout $package.InstallLocation
if (-not (Test-Path -LiteralPath $layout.AppExe)) {
    throw "Hermes Desktop app executable is missing: $($layout.AppExe)"
}
if (-not (Test-Path -LiteralPath $layout.CliExe)) {
    throw "Hermes Desktop bundled CLI is missing: $($layout.CliExe)"
}
$cliVersion = Test-HermesDesktopCli $layout.CliExe
if (-not $cliVersion) {
    throw "Hermes Desktop CLI check failed (log: $installLog)"
}

Write-LogConsole 'setup-hermes-desktop' "Hermes Desktop setup done: $($package.PackageFullName) version $($package.Version)"
Write-LogConsole 'setup-hermes-desktop' 'Open Hermes Agent from the Start menu. The app includes the hermes command and shares %LOCALAPPDATA%\hermes with the CLI.'