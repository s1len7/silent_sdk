# Install Happy CLI for phone remote control of Claude Code.
# Full setup: install and autostart only, pairing is skipped.
# Pair later with: setup-happy-cli.ps1 -PairOnly
param([switch]$PairOnly)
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
. (Join-Path $PSScriptRoot '..\..\..\tools\shared\lib-autostart.ps1')

function Test-HappyPaired {
    $cred = Join-Path $HOME '.happy\access.key'
    return (Test-Path $cred)
}

if ($PairOnly) {
    if (Test-HappyPaired) {
        Write-LogConsole 'setup-happy-cli' 'Happy CLI is already paired'
        return
    }
    $repo = Resolve-Path (Join-Path $PSScriptRoot '..\..\..')
    $envFile = Join-Path $repo '.env'
    if (Test-Path $envFile) {
        foreach ($line in Get-Content $envFile) {
            if ($line -match '^FREELLMAPI_BASE_URL=(.+)$') { $env:ANTHROPIC_BASE_URL = $Matches[1].Trim() }
        }
        . (Join-Path $repo 'devices\_shared\lib-sdk-prefix.ps1')
        if ($env:ANTHROPIC_BASE_URL -and $env:ANTHROPIC_BASE_URL.Contains('<synology>')) {
            $env:ANTHROPIC_BASE_URL = $env:ANTHROPIC_BASE_URL.Replace('<synology>', (Get-SdkPrefix $repo.Path))
        }
    }
    $getSecret = Join-Path $repo 'tools\bw-session\Get-SilentSecret.ps1'
    if (Test-Path $getSecret) {
        . $getSecret
        $env:ANTHROPIC_AUTH_TOKEN = Get-SilentSecret -Name 'FREELLMAPI_AUTH_TOKEN'
    }
    happy claude
    return
}

$existing = Get-Command happy -ErrorAction SilentlyContinue
if (-not $existing) {
    npm install -g happy-coder --ignore-scripts=false
    if (-not (Get-Command happy -ErrorAction SilentlyContinue)) { throw 'happy command not found after install' }
    Write-LogConsole 'setup-happy-cli' 'Happy CLI installed'
} else {
    Write-LogConsole 'setup-happy-cli' 'Happy CLI is already installed'
}

# Pre-mark onboarding completed in ~/.happy/settings.json when present or newly created.
$happySettings = Join-Path $HOME '.happy\settings.json'
. (Join-Path $PSScriptRoot 'lib-telemetry.ps1')
$onboardingChanged = Set-JsonConfigValue $happySettings @{ 'onboardingCompleted' = $true }

# Autostart daemon at logon with FreeLLMAPI environment
$taskName = 'Happy CLI Daemon'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$launcher = Join-Path $repo 'tools\happy\run-happy-daemon.ps1'
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
$taskAction = if ($task) { $task.Actions | Select-Object -First 1 }
$taskOk = $task -and $taskAction.Execute -match 'conhost' -and $taskAction.Arguments -like "*$launcher*" -and
    $task.Settings.RestartCount -eq 3 -and "$($task.Settings.RestartInterval)" -eq 'PT1M'
if (-not $taskOk) {
    Register-AutostartTask -TaskName $taskName -Execute 'conhost.exe' `
        -Argument "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`"" `
        -RestartCount 3 -RestartIntervalMinutes 1
    Write-LogConsole 'setup-happy-cli' 'Happy CLI autostart registered'
}

if (Test-HappyPaired) {
    Write-LogConsole 'setup-happy-cli' 'Happy CLI pairing: already paired'
    if ($existing -and $taskOk -and -not $onboardingChanged) { $global:SetupStepSkipped = $true }
} else {
    Write-LogConsole 'setup-happy-cli' 'Happy CLI pairing: skipped in full setup. Run setup-happy-cli.ps1 -PairOnly to pair'
}
