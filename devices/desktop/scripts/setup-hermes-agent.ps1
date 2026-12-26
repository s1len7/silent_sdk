# Setup Hermes Agent (official installer, hermesagent.com).
# Installs to %LOCALAPPDATA%\hermes and puts the hermes command on the user PATH.
# -NonInteractive skips the setup wizard; -NoGatewayService skips the login
# background service. No model or account is configured here; run
# 'hermes setup' on first use to connect a model.
# Docs: https://hermesagent.com
# Telemetry: shared metrics are opt-in (first run asks "Share with Nous");
# telemetry.shared_metrics.enabled/send = false plus offer_version = 2 is
# set here so the prompt never appears and nothing is collected or sent.
# Without offer_version, Hermes treats an off answer as pre-fix and asks once more.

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
$pathVerifyLib = Join-Path $PSScriptRoot '..\..\_shared\lib-path-verify.ps1'
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-hermes-agent' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-agent-rules.ps1')

# The installer's target folder, in this session too (a fresh install only updates PATH for new processes)
$hermesBin = Join-Path $env:LOCALAPPDATA 'hermes\bin'
if (($env:Path -split ';') -notcontains $hermesBin) { $env:Path = "$hermesBin;$env:Path" }

function Get-HermesPath {
    $command = Get-Command hermes -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    foreach ($name in 'hermes.exe', 'hermes.cmd', 'hermes.bat') {
        $candidate = Join-Path $hermesBin $name
        if (Test-Path $candidate) { return $candidate }
    }
    return $null
}

function Add-HermesBinToUserPath {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (($userPath -split ';') -notcontains $hermesBin) {
        if ($userPath -and -not $userPath.EndsWith(';')) { $userPath = "$userPath;" }
        [Environment]::SetEnvironmentVariable('Path', "$userPath$hermesBin", 'User')
        Test-FreshCommandPath 'hermes'
        Write-LogConsole 'setup-hermes-agent' "Added $hermesBin to the user PATH"
    }
}

# Installed with admin rights, the binaries can end up owned by Administrators with
# no access for the regular user, who then gets "Access is denied" in a normal terminal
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
# and offer_version 2 (the settled-answer marker Hermes checks),
# so the slow hermes command only runs when a repair is needed
function Test-HermesTelemetryOff {
    $configPath = Join-Path $env:LOCALAPPDATA 'hermes\config.yaml'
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

function Set-HermesTelemetryOff([string]$hermesPath) {
    if (Test-HermesTelemetryOff) { return $false }
    foreach ($key in 'telemetry.shared_metrics.enabled', 'telemetry.shared_metrics.send') {
        & $hermesPath config set $key false | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "hermes config set $key false failed: exit code $LASTEXITCODE" }
    }
    # --force: offer_version is not in the recognized-key list, but the consent
    # check reads it from the raw config; without it the prompt reappears once
    & $hermesPath config set telemetry.shared_metrics.offer_version 2 --force | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "hermes config set telemetry.shared_metrics.offer_version 2 failed: exit code $LASTEXITCODE" }
    Write-LogConsole 'setup-hermes-agent' 'Telemetry off: Hermes shared metrics disabled (telemetry.shared_metrics.enabled/send = false, offer_version = 2)'
    return $true
}

# Default model must be a Nous Portal free model; the paid default
# (anthropic/claude-opus-4.6) fails with no credits on a free account
function Test-HermesFreeModel {
    $configPath = Join-Path $env:LOCALAPPDATA 'hermes\config.yaml'
    if (-not (Test-Path $configPath)) { return $false }
    foreach ($line in [IO.File]::ReadAllLines($configPath)) {
        if ($line -match '^\s+default:\s*".*:free"\s*$') { return $true }
    }
    return $false
}

function Sync-HermesFreeModel([string]$hermesPath) {
    if (Test-HermesFreeModel) { return $false }
    foreach ($candidate in 'stepfun/step-3.7-flash:free', 'tencent/hy4-flash:free', 'upstage/solar-mini4:free') {
        & $hermesPath config set model.default $candidate | Out-Null
        if ($LASTEXITCODE -eq 0) { break }
    }
    if ($LASTEXITCODE -ne 0) { throw "hermes config set model.default failed: exit code $LASTEXITCODE" }
    Write-LogConsole 'setup-hermes-agent' "Free model set: model.default = $candidate"
    return $true
}
function Test-HermesVersion([string]$hermesPath) {
    $version = ((& $hermesPath --version) -join ' ').Trim()
    if ($LASTEXITCODE -ne 0) { throw "hermes --version failed: exit code $LASTEXITCODE" }
    if (-not $version) { throw 'hermes --version returned no version. Reinstall Hermes Agent' }
    return $version
}

# Read-only Discord connector check. The connect flow itself is browser-based, so this
# only reports the state and prints the command to run when the connector is missing.
function Write-DiscordConnectorStatus {
    if (-not $hermesPath) {
        Write-LogConsole 'setup-hermes-agent' 'Discord connector check skipped: hermes not found'
        return
    }
    $line = (& $hermesPath connectors list 2>&1) | Where-Object { $_ -match '^discordbot\s+(\S+)' } | Select-Object -First 1
    if (-not $line) {
        Write-LogConsole 'setup-hermes-agent' 'Discord connector check: discordbot not found in `hermes connectors list`'
        Write-Host 'Connect the Discord connector in your browser, then run: hermes connectors connect discordbot'
        return
    }
    if ($line -match '^discordbot\s+connected\s*$') {
        Write-LogConsole 'setup-hermes-agent' 'Discord connector check: connected'
        return
    }
    Write-LogConsole 'setup-hermes-agent' 'Discord connector check: discordbot is not connected'
    Write-Host 'Connect the Discord connector in your browser, then run: hermes connectors connect discordbot'
}

$hermesPath = Get-HermesPath
$telemetryChanged = if ($hermesPath) { Set-HermesTelemetryOff $hermesPath } else { $false }
$modelChanged = if ($hermesPath) { Sync-HermesFreeModel $hermesPath } else { $false }
$userPathHasBin = (([Environment]::GetEnvironmentVariable('Path', 'User') -split ';') -contains $hermesBin)
$accessChanged = if ($hermesPath) { Grant-HermesUserAccess } else { $false }

# Already installed, the user PATH has the folder and the user can run it
if ($hermesPath -and $userPathHasBin -and -not $accessChanged) {
    Write-LogConsole 'setup-hermes-agent' "Hermes Agent is already installed, skipped: $hermesPath"
    $rulesChanged = Invoke-AgentRules 'Hermes Agent'
    if (-not $telemetryChanged -and -not $modelChanged -and -not $rulesChanged) { $global:SetupStepSkipped = $true }
        Test-FreshCommandPath 'hermes'
        Write-DiscordConnectorStatus
        return
    }

# Binary exists but the user PATH or the access grant was missing: fix only that part
if ($hermesPath -and (-not $userPathHasBin -or $accessChanged)) {
    Add-HermesBinToUserPath
    $version = Test-HermesVersion $hermesPath
    Write-LogConsole 'setup-hermes-agent' "Hermes Agent setup done: $version ($hermesPath)"
    Write-Host "Run 'hermes' in a new terminal"
        [void](Invoke-AgentRules 'Hermes Agent')
        Write-DiscordConnectorStatus
        return
    }

Write-LogConsole 'setup-hermes-agent' 'Installing Hermes Agent (official installer, non-interactive)'
$installer = Join-Path $env:TEMP 'hermes-install.ps1'
Invoke-WebRequest 'https://hermesagent.com/install.ps1' -OutFile $installer -UseBasicParsing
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

# The installer adds the folder to the user PATH itself; add it here when that step was skipped or failed
Add-HermesBinToUserPath
[void](Grant-HermesUserAccess)
[void](Set-HermesTelemetryOff $hermesPath)
$version = Test-HermesVersion $hermesPath

Write-LogConsole 'setup-hermes-agent' "Hermes Agent setup done: $version ($hermesPath)"
Write-Host "Run 'hermes setup' once to connect a model, then 'hermes' in a new terminal in a project folder"
Write-Host 'Update: hermes update'
[void](Invoke-AgentRules 'Hermes Agent')
Write-DiscordConnectorStatus
