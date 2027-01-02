# Apply the fluent-korean Korean-writing instructions to every AI agent on
# this PC (tools\fluent-korean). First run turns it on for installed agents;
# later runs respect the on/off choices recorded by the toggle script, so
# re-running setup never re-enables an agent the user turned off.
# Toggle later with tools\fluent-korean\toggle-fluent-korean.ps1 on|off|status
# Docs: https://github.com/snflkd/fluent-korean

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

$toggle = Join-Path $repoRoot 'tools\fluent-korean\toggle-fluent-korean.ps1'
$statePath = Join-Path $repoRoot 'tools\fluent-korean\fluent-korean.state'

if (Test-Path -LiteralPath $statePath) {
    Write-LogConsole 'setup-fluent-korean' "fluent-korean toggle state already recorded ($statePath), skipped. Use toggle-fluent-korean.ps1 to change it"
    $global:SetupStepSkipped = $true
    return
}

& $toggle on
