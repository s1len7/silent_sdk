# Setup Hermes Agent (official installer, hermesagent.com). Windows common
# script: devices call it directly; it is not a profile step.
# Installs to %LOCALAPPDATA%\hermes and puts the hermes command on the user PATH.
# -NonInteractive skips the setup wizard; -NoGatewayService skips the login
# background service. No login or model is configured here, and this script
# never runs the hermes binary: the free trial (Free, start now) is once per
# OS user for life and only starts when a person answers 'hermes setup' in a
# terminal, so running hermes here could burn that one chance.
# -SkipTrialGuide hides the trial guidance (desktop calls it this way; its
# Hermes is already connected). -CheckOnly reports state without changes.
# Docs: https://hermesagent.com
# Telemetry: shared metrics are opt-in (first run asks "Share with Nous");
# telemetry.shared_metrics.enabled/send = false plus offer_version = 2 is
# written straight into config.yaml (no hermes run) so the prompt never
# appears and nothing is collected or sent. Without offer_version, Hermes
# treats an off answer as pre-fix and asks once more.
[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [switch]$SkipTrialGuide
)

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
$pathVerifyLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-path-verify.ps1' }
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-hermes-agent' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
if (-not $CheckOnly) { New-Item -ItemType Directory -Force $logDir | Out-Null }
# Agent rules/skills sync, same pattern as setup-kilo-cli.ps1: the shared
# library lives with the desktop scripts but every device sources it.
. (Join-Path $repoRoot 'devices\desktop\scripts\lib-agent-rules.ps1')

# The installer's target folder, in this session too (a fresh install only updates PATH for new processes)
$hermesHome = if ($env:HERMES_HOME) { $env:HERMES_HOME } else { Join-Path $env:LOCALAPPDATA 'hermes' }
$hermesBin = Join-Path $hermesHome 'bin'
if (($env:Path -split ';') -notcontains $hermesBin) { $env:Path = "$hermesBin;$env:Path" }
$configPath = Join-Path $hermesHome 'config.yaml'

function Get-HermesPath {
    $command = Get-Command hermes -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    foreach ($name in 'hermes.exe', 'hermes.cmd', 'hermes.bat') {
        $candidate = Join-Path $hermesBin $name
        if (Test-Path $candidate) { return $candidate }
    }
    return $null
}

function Test-HermesBinOnUserPath {
    return (([Environment]::GetEnvironmentVariable('Path', 'User') -split ';') -contains $hermesBin)
}

function Add-HermesBinToUserPath {
    if (-not (Test-HermesBinOnUserPath)) {
        $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
        if ($userPath -and -not $userPath.EndsWith(';')) { $userPath = "$userPath;" }
        [Environment]::SetEnvironmentVariable('Path', "$userPath$hermesBin", 'User')
        Test-FreshCommandPath 'hermes'
        Write-LogConsole 'setup-hermes-agent' "Added $hermesBin to the user PATH"
        return $true
    }
    return $false
}

# Installed with admin rights, the binaries can end up owned by Administrators with
# no access for the regular user, who then gets "Access is denied" in a normal terminal
function Test-HermesUserAccess {
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().User.Translate([Security.Principal.NTAccount]).Value
    foreach ($file in Get-ChildItem $hermesBin -Filter '*.exe' -ErrorAction SilentlyContinue) {
        $acl = Get-Acl $file.FullName
        $hasAccess = $acl.Access | Where-Object { $_.IdentityReference.ToString() -eq $user }
        if (-not $hasAccess) { return $false }
    }
    return $true
}

function Grant-HermesUserAccess {
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().User.Translate([Security.Principal.NTAccount]).Value
    $changed = $false
    foreach ($file in Get-ChildItem $hermesBin -Filter '*.exe' -ErrorAction SilentlyContinue) {
        $acl = Get-Acl $file.FullName
        $hasAccess = $acl.Access | Where-Object { $_.IdentityReference.ToString() -eq $user }
        if (-not $hasAccess) {
            & icacls $file.FullName /grant "$env:USERNAME`:F" /Q | Out-Null
            if ($LASTEXITCODE -ne 0) { throw "Failed to grant $env:USERNAME access to $($file.FullName). Rerun this step as admin" }
            Write-LogConsole 'setup-hermes-agent' "Granted $env:USERNAME access to $($file.FullName)"
            $changed = $true
        }
    }
    return $changed
}

# True when config.yaml already has shared_metrics enabled/send both false
# and offer_version 2 (the settled-answer marker Hermes checks)
function Test-HermesTelemetryOff {
    if (-not (Test-Path $configPath)) { return $false }
    $inTelemetry = $false
    $inShared = $false
    $enabledOff = $false
    $sendOff = $false
    $offerSettled = $false
    foreach ($line in [IO.File]::ReadAllLines($configPath)) {
        if ($line -match '^telemetry:\s*$') { $inTelemetry = $true; $inShared = $false; continue }
        if ($line -match '^\S') { $inTelemetry = $false; $inShared = $false; continue }
        if ($inTelemetry -and $line -match '^  shared_metrics:\s*$') { $inShared = $true; continue }
        if ($inShared -and $line -match '^    enabled:\s*false\s*$') { $enabledOff = $true }
        if ($inShared -and $line -match '^    send:\s*false\s*$') { $sendOff = $true }
        if ($inShared -and $line -match '^    offer_version:\s*2\s*$') { $offerSettled = $true }
    }
    return ($enabledOff -and $sendOff -and $offerSettled)
}

# Write the three telemetry keys straight into config.yaml, keeping every
# other line as-is. The hermes binary is never run for this (see header).
function Set-HermesTelemetryOff {
    [CmdletBinding(SupportsShouldProcess)]
    param()
    if (Test-HermesTelemetryOff) { return $false }
    if (-not $PSCmdlet.ShouldProcess($configPath, 'Write Hermes telemetry off settings')) { return $false }
    $wanted = [ordered]@{ 'enabled' = 'false'; 'send' = 'false'; 'offer_version' = '2' }
    $lines = if (Test-Path $configPath) { @([IO.File]::ReadAllLines($configPath)) } else { @() }
    $out = New-Object System.Collections.Generic.List[string]
    $inTelemetry = $false
    $inShared = $false
    $seenTelemetry = $false
    $seenShared = $false
    $seenKeys = @{}
    foreach ($line in $lines) {
        if ($line -match '^telemetry:\s*$') {
            $inTelemetry = $true; $inShared = $false; $seenTelemetry = $true
            $out.Add($line); continue
        }
        if ($line -match '^\S') {
            # Leaving the telemetry block: add whatever is still missing first
            if ($inTelemetry -and -not $seenShared) {
                $out.Add('  shared_metrics:')
                foreach ($key in $wanted.Keys) { $out.Add("    ${key}: $($wanted[$key])") }
                $seenShared = $true
            } elseif ($inShared) {
                foreach ($key in $wanted.Keys) {
                    if (-not $seenKeys[$key]) { $out.Add("    ${key}: $($wanted[$key])") }
                }
            }
            $inTelemetry = $false; $inShared = $false
            $out.Add($line); continue
        }
        if ($inTelemetry -and $line -match '^  shared_metrics:\s*$') {
            $inShared = $true; $seenShared = $true
            $out.Add($line); continue
        }
        if ($inShared -and $line -match '^  \S') {
            # A sibling key under telemetry: flush missing keys before it
            foreach ($key in $wanted.Keys) {
                if (-not $seenKeys[$key]) { $out.Add("    ${key}: $($wanted[$key])") }
            }
            $inShared = $false
            $out.Add($line); continue
        }
        if ($inShared -and $line -match '^    (enabled|send|offer_version):') {
            $key = $Matches[1]
            $seenKeys[$key] = $true
            $out.Add("    ${key}: $($wanted[$key])")
            continue
        }
        $out.Add($line)
    }
    if (-not $seenTelemetry) {
        if ($out.Count -gt 0 -and $out[$out.Count - 1] -ne '') { $out.Add('') }
        $out.Add('telemetry:')
        $out.Add('  shared_metrics:')
        foreach ($key in $wanted.Keys) { $out.Add("    ${key}: $($wanted[$key])") }
    } elseif ($inTelemetry -and -not $seenShared) {
        $out.Add('  shared_metrics:')
        foreach ($key in $wanted.Keys) { $out.Add("    ${key}: $($wanted[$key])") }
    } elseif ($inShared) {
        foreach ($key in $wanted.Keys) {
            if (-not $seenKeys[$key]) { $out.Add("    ${key}: $($wanted[$key])") }
        }
    }
    New-Item -ItemType Directory -Force $hermesHome | Out-Null
    $utf8NoBom = New-Object Text.UTF8Encoding($false)
    [IO.File]::WriteAllText($configPath, (($out -join "`r`n") + "`r`n"), $utf8NoBom)
    Write-LogConsole 'setup-hermes-agent' 'Telemetry off: Hermes shared metrics disabled in config.yaml (telemetry.shared_metrics.enabled/send = false, offer_version = 2)'
    return $true
}

function Write-HermesTrialGuide {
    param([switch]$SkipTrialGuide)
    if ($SkipTrialGuide) { return }
    Write-Host 'Hermes free trial: open a new terminal and run ''hermes setup'' yourself, then choose Free and start now.'
    Write-Host 'The trial is once per OS user for life, so answer the setup questions in person; this script deliberately never runs hermes.'
}

$hermesPath = Get-HermesPath
$userPathHasBin = Test-HermesBinOnUserPath
$accessOk = if ($hermesPath) { Test-HermesUserAccess } else { $false }
$telemetryOff = Test-HermesTelemetryOff

# Caller-visible results (the desktop wrapper reads these to keep its own
# SKIP verdict): whether anything changed, and where hermes ended up
$global:HermesAgentSetupChanged = $false
$global:HermesAgentPath = $hermesPath
$global:HermesAgentFreshInstall = $false
$global:HermesAgentPathOrAccessRepaired = $false

if ($CheckOnly) {
    Write-LogConsole 'setup-hermes-agent' "CheckOnly: installed=$([bool]$hermesPath) path=$hermesPath userPath=$userPathHasBin access=$accessOk telemetryOff=$telemetryOff"
    if ($hermesPath -and $userPathHasBin -and $accessOk -and $telemetryOff) { $global:SetupStepSkipped = $true }
    return
}

if ($hermesPath) {
    # Already installed: repair only the missing parts, never reinstall
    $changed = $false
    if (Add-HermesBinToUserPath) { $changed = $true; $global:HermesAgentPathOrAccessRepaired = $true }
    if (Grant-HermesUserAccess) { $changed = $true; $global:HermesAgentPathOrAccessRepaired = $true }
    if (Set-HermesTelemetryOff) { $changed = $true }
    $rulesChanged = Invoke-AgentRules 'Hermes Agent'
    if ($rulesChanged) { $changed = $true }
    $global:HermesAgentSetupChanged = $changed
    if (-not $changed) {
        Write-LogConsole 'setup-hermes-agent' "Hermes Agent is already installed, skipped: $hermesPath"
        $global:SetupStepSkipped = $true
    } else {
        Write-LogConsole 'setup-hermes-agent' "Hermes Agent setup done (repaired): $hermesPath"
    }
    Test-FreshCommandPath 'hermes'
    Write-HermesTrialGuide -SkipTrialGuide:$SkipTrialGuide
    return
}

Write-LogConsole 'setup-hermes-agent' 'Installing Hermes Agent (official installer, non-interactive)'
$installer = Join-Path $env:TEMP 'hermes-install.ps1'
Invoke-WebRequest 'https://hermesagent.com/install.ps1' -OutFile $installer -UseBasicParsing -TimeoutSec 60
$installLog = Join-Path $logDir 'hermes-agent-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $installer -NonInteractive -NoGatewayService 2>&1 |
        Tee-Object -FilePath $installLog
    $installExit = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $previous
}
if ($installExit -ne 0) { throw "Hermes Agent installer failed: exit code $installExit (log: $installLog)" }

$hermesPath = Get-HermesPath
if (-not $hermesPath) { throw "hermes not found after install (expected in $hermesBin)" }
$global:HermesAgentPath = $hermesPath
$global:HermesAgentFreshInstall = $true
$global:HermesAgentSetupChanged = $true

# The installer adds the folder to the user PATH itself; add it here when that step was skipped or failed
[void](Add-HermesBinToUserPath)
[void](Grant-HermesUserAccess)
[void](Set-HermesTelemetryOff)

Write-LogConsole 'setup-hermes-agent' "Hermes Agent setup done: $hermesPath"
Write-Host 'Update: hermes update'
[void](Invoke-AgentRules 'Hermes Agent')
Write-HermesTrialGuide -SkipTrialGuide:$SkipTrialGuide
