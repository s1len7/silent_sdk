# Apply the fluent-korean Korean-writing instructions to every AI agent on
# this PC (tools\fluent-korean). First run turns it on for installed agents;
# later runs respect the on/off choices recorded by the toggle script, so
# re-running setup never re-enables an agent the user turned off.
# Toggle later with tools\fluent-korean\toggle-fluent-korean.ps1 on|off|status
# Docs: https://github.com/snflkd/fluent-korean

$ErrorActionPreference = 'Stop'

$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$toggle = Join-Path $repo 'tools\fluent-korean\toggle-fluent-korean.ps1'
$statePath = Join-Path $HOME '.silent-sdk\fluent-korean.state'

if (Test-Path -LiteralPath $statePath) {
    Write-Host "fluent-korean toggle state already recorded ($statePath), skipped. Use toggle-fluent-korean.ps1 to change it"
    $global:SetupStepSkipped = $true
    return
}

& $toggle on
