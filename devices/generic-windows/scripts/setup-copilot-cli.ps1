# Setup the GitHub Copilot CLI (official winget package GitHub.Copilot).
# Windows common script. Copilot CLI needs PowerShell 7 on Windows, so this
# installs Microsoft.PowerShell first when pwsh is missing. No login is done
# here: run "copilot" once in an interactive terminal and use /login.
# SSH sessions cannot read the Windows credential store, so headless runs
# over SSH fail auth even after login (same limit as Kilo).
# Docs: https://docs.github.com/en/copilot/concepts/agents/copilot-cli/about-copilot-cli
# Telemetry: COPILOT_TELEMETRY_DISABLED=true user environment variable turns
# first-party client telemetry off. Model training opt-out is an account
# setting that cannot be automated: https://github.com/settings/copilot/features
# Ads: none.

$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($repoRoot) { Join-Path $repoRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $repoRoot 'devices\desktop\scripts\lib-agent-rules.ps1')
. (Join-Path $repoRoot 'devices\desktop\scripts\lib-telemetry.ps1')

function Get-CopilotVersion {
    $command = Get-Command copilot -ErrorAction SilentlyContinue
    if (-not $command) { return $null }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { $out = (& copilot --version 2>&1 | Out-String) } finally { $ErrorActionPreference = $previous }
    if ($out -match 'GitHub Copilot CLI ([0-9]+(\.[0-9]+)+)') { return $Matches[1] }
    return $null
}

New-Item -ItemType Directory -Force (Join-Path $HOME '.copilot') | Out-Null
$telemetryChanged = Set-UserEnvValue 'COPILOT_TELEMETRY_DISABLED' 'true'

$version = Get-CopilotVersion
if ($version -and (Get-Command pwsh -ErrorAction SilentlyContinue)) {
    Write-LogConsole 'setup-copilot-cli' "GitHub Copilot CLI $version is already installed, skipped"
    $rulesChanged = Invoke-AgentRules 'Copilot CLI'
    if (-not $telemetryChanged -and -not $rulesChanged) { $global:SetupStepSkipped = $true }
    return
}

$winget = (Get-Command winget -ErrorAction SilentlyContinue).Source
if (-not $winget) { throw 'winget not found. Install App Installer from the Microsoft Store first' }

foreach ($package in @(
    @{ Id = 'Microsoft.PowerShell'; Name = 'PowerShell 7' },
    @{ Id = 'GitHub.Copilot'; Name = 'GitHub Copilot CLI' }
)) {
    Write-LogConsole 'setup-copilot-cli' "Installing $($package.Name) (winget $($package.Id))"
    $installLog = Join-Path $logDir ("winget-" + $package.Id + ".log")
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $winget install --id $package.Id -e --silent --accept-package-agreements `
            --accept-source-agreements --disable-interactivity 2>&1 |
            Tee-Object -FilePath $installLog
    } finally { $ErrorActionPreference = $previous }
    # winget returns non-zero when the package is already installed
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
        [Environment]::GetEnvironmentVariable('Path', 'User')
}

if (-not (Get-Command pwsh -ErrorAction SilentlyContinue)) { throw 'pwsh not found after install' }
$version = Get-CopilotVersion
if (-not $version) { throw 'copilot --version did not report a version after install' }

Write-LogConsole 'setup-copilot-cli' "GitHub Copilot CLI $version setup done"
Write-Host "Update: winget upgrade --id GitHub.Copilot -e"
Write-Host "First run: open a new terminal, run 'copilot', then /login. Turn model training off at https://github.com/settings/copilot/features"
[void](Invoke-AgentRules 'Copilot CLI')
