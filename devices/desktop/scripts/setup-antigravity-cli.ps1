# Setup the Antigravity CLI (agy, official installer from antigravity.google). Run as admin.
# The installer downloads the latest binary for this architecture, verifies its SHA-512, places it in
# %LOCALAPPDATA%\agy\bin and adds that folder to the user PATH. No sign-in is done here.
# Docs: https://antigravity.google/docs/getting-started/
# Telemetry: Enable Telemetry is on by default for personal accounts;
# enableTelemetry = false in ~/.gemini/antigravity-cli/settings.json turns it off
# locally. The account-level choice can still apply, so also check /config.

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
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-antigravity-cli' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-agent-rules.ps1')
. (Join-Path $PSScriptRoot 'lib-telemetry.ps1')

# The installer's default target folder, in this session too (a fresh install only updates PATH for new processes)
$binDir = "$env:LOCALAPPDATA\agy\bin"
if (($env:Path -split ';') -notcontains $binDir) { $env:Path = "$binDir;$env:Path" }

# Create the CLI config folder now; the shared rules are applied by lib-agent-rules.ps1 below
New-Item -ItemType Directory -Force (Join-Path $HOME '.gemini\antigravity-cli') | Out-Null

$telemetryChanged = Set-JsonConfigValue (Join-Path $HOME '.gemini\antigravity-cli\settings.json') @{ 'enableTelemetry' = $false; 'colorScheme' = 'terminal' }

# Pre-answer the first-run wizard so it does not ask about data collection
$onboardingDir = Join-Path $HOME '.gemini\antigravity-cli\cache'
New-Item -ItemType Directory -Force $onboardingDir | Out-Null
$onboarding = Join-Path $onboardingDir 'onboarding.json'
if (-not (Test-Path $onboarding)) {
    '{"onboardingComplete": true}' | Set-Content $onboarding -Encoding UTF8
}

$agyPath = (Get-Command agy.exe -ErrorAction SilentlyContinue).Source
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
$userPathHasBin = (($userPath -split ';') -contains $binDir)

# Already installed and the user PATH has the folder
if ($agyPath -and $userPathHasBin) {
    Write-LogConsole 'setup-antigravity-cli' "Antigravity CLI is already installed, skipped: $agyPath"
    $rulesChanged = Invoke-AgentRules 'Antigravity CLI'
    if (-not $telemetryChanged -and -not $rulesChanged) { $global:SetupStepSkipped = $true }
    Test-FreshCommandPath 'agy'
    return
}

# Binary exists but the user PATH is missing the folder: fix only that part
if ($agyPath -and -not $userPathHasBin) {
    if ($userPath -and -not $userPath.EndsWith(';')) { $userPath = "$userPath;" }
    [Environment]::SetEnvironmentVariable('Path', "$userPath$binDir", 'User')
    Test-FreshCommandPath 'agy'
    Write-LogConsole 'setup-antigravity-cli' "Added $binDir to the user PATH"
    $version = ((& $agyPath --version) -join '').Trim()
    if ($LASTEXITCODE -ne 0) { throw "agy --version failed: exit code $LASTEXITCODE" }
    if (-not $version) { throw 'agy --version returned no version. Reinstall the Antigravity CLI' }
    Write-LogConsole 'setup-antigravity-cli' "Antigravity CLI $version setup done: $agyPath"
    Write-Host 'Update: the CLI updates itself in the background (or rerun this step after deleting the binary)'
    Write-Host "Run 'agy' in a new terminal"
    [void](Invoke-AgentRules 'Antigravity CLI')
    return
}

Write-LogConsole 'setup-antigravity-cli' 'Downloading the Antigravity CLI installer'
$installer = "$env:TEMP\antigravity-cli-install.ps1"
Invoke-WebRequest 'https://antigravity.google/cli/install.ps1' -OutFile $installer -UseBasicParsing -TimeoutSec 60

# Run in a child process: the installer calls exit on failure, which would end this setup step early
Write-LogConsole 'setup-antigravity-cli' 'Installing the Antigravity CLI (official installer, latest)'
$installLog = Join-Path $logDir 'antigravity-cli-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $installer 2>&1 | Tee-Object -FilePath $installLog
} finally {
    $ErrorActionPreference = $previous
}
if ($LASTEXITCODE -ne 0) { throw "Antigravity CLI installer failed: exit code $LASTEXITCODE (log: $installLog)" }

$agyPath = (Get-Command agy.exe -ErrorAction SilentlyContinue).Source
if (-not $agyPath) { throw "agy.exe not found after install: $binDir" }

# The installer adds the folder to the user PATH itself; add it here when that step was skipped or failed
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if (($userPath -split ';') -notcontains $binDir) {
    if ($userPath -and -not $userPath.EndsWith(';')) { $userPath = "$userPath;" }
    [Environment]::SetEnvironmentVariable('Path', "$userPath$binDir", 'User')
    Test-FreshCommandPath 'agy'
    Write-LogConsole 'setup-antigravity-cli' "Added $binDir to the user PATH"
}
$version = ((& $agyPath --version) -join '').Trim()
if ($LASTEXITCODE -ne 0) { throw "agy --version failed: exit code $LASTEXITCODE" }
if (-not $version) { throw 'agy --version returned no version. Reinstall the Antigravity CLI' }

Write-LogConsole 'setup-antigravity-cli' "Antigravity CLI $version setup done: $agyPath"
Write-Host 'Update: the CLI updates itself in the background (or rerun this step after deleting the binary)'
Write-Host "Run 'agy' in a new terminal"
[void](Invoke-AgentRules 'Antigravity CLI')
