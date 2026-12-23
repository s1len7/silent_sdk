# Install Happy CLI for phone remote control of Claude Code.
# Full setup: install and autostart only, pairing is skipped.
# Pair later with: setup-happy-cli.ps1 -PairOnly
param([switch]$PairOnly)
$ErrorActionPreference = 'Stop'

function Test-HappyPaired {
    $cred = Join-Path $HOME '.happy\access.key'
    return (Test-Path $cred)
}

if ($PairOnly) {
    if (Test-HappyPaired) {
        Write-Host 'Happy CLI is already paired'
        return
    }
    $repo = Resolve-Path (Join-Path $PSScriptRoot '..\..\..')
    $envFile = Join-Path $repo '.env'
    if (Test-Path $envFile) {
        foreach ($line in Get-Content $envFile) {
            if ($line -match '^FREELLMAPI_BASE_URL=(.+)$') { $env:ANTHROPIC_BASE_URL = $Matches[1].Trim() }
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
    Write-Host 'Happy CLI installed'
} else {
    Write-Host 'Happy CLI is already installed'
}

# Autostart daemon at logon with FreeLLMAPI environment
$taskName = 'Happy CLI Daemon'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$launcher = Join-Path $repo 'tools\happy\run-happy-daemon.ps1'
if (-not (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue)) {
    $action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$launcher`""
    $trigger = New-ScheduledTaskTrigger -AtLogOn
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Force | Out-Null
    Write-Host 'Happy CLI autostart registered'
}

if (Test-HappyPaired) {
    Write-Host 'Happy CLI pairing: already paired'
} else {
    Write-Host 'Happy CLI pairing: skipped in full setup. Run setup-happy-cli.ps1 -PairOnly to pair'
    $global:SetupStepSkipped = $true
}
