# Install Happy CLI for phone remote control of Claude Code.
$ErrorActionPreference = 'Stop'
$existing = Get-Command happy -ErrorAction SilentlyContinue
if ($existing) {
    Write-Host 'Happy CLI is already installed, skipped'
    $global:SetupStepSkipped = $true
    return
}
npm install -g happy-coder --ignore-scripts=false
if (-not (Get-Command happy -ErrorAction SilentlyContinue)) { throw 'happy command not found after install' }
Write-Host 'Happy CLI installed'
