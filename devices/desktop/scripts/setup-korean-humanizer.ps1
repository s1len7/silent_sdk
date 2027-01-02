# Setup the korean-humanizer skill (NomaDamas/k-skill) for AI agents via npx skills.
# Installs the skill at project scope into the repo .agents/skills (committed) so Claude Code and OpenCode can use /korean-humanizer.
# Run as admin, after the Node.js step (setup-nodejs.ps1).
# Same process as devices/imac-27-2019/scripts/setup_korean_humanizer.sh.
# Docs: https://github.com/NomaDamas/k-skill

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
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null

# The npx skills installer sends anonymous usage data by default; turn it off
$env:DISABLE_TELEMETRY = '1'
$env:DO_NOT_TRACK = '1'

$skillDir = Join-Path $repoRoot '.agents\skills\korean-humanizer'
$skillFile = Join-Path $skillDir 'SKILL.md'

if (Test-Path $skillFile) {
    Write-LogConsole 'setup-korean-humanizer' "korean-humanizer skill is already installed, skipped: $skillFile"
    $global:SetupStepSkipped = $true
    return
}

$npx = (Get-Command npx.cmd -ErrorAction SilentlyContinue).Source
if (-not $npx) {
    throw 'npx not found. Run setup-nodejs.ps1 first to install Node.js'
}

Write-LogConsole 'setup-korean-humanizer' 'Installing the korean-humanizer skill (npx skills add NomaDamas/k-skill --skill korean-humanizer (project scope))'
$installLog = Join-Path $logDir 'korean-humanizer-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    Push-Location $repoRoot
    & $npx --yes skills add NomaDamas/k-skill --skill korean-humanizer -a '*' -y 2>&1 | Tee-Object -FilePath $installLog
} finally {
    Pop-Location
    $ErrorActionPreference = $previous
}
if ($LASTEXITCODE -ne 0) { throw "npx skills add NomaDamas/k-skill --skill korean-humanizer failed: exit code $LASTEXITCODE (log: $installLog)" }

if (-not (Test-Path $skillFile)) {
    throw "korean-humanizer skill is not installed after running npx skills (expected: $skillFile)"
}

Write-LogConsole 'setup-korean-humanizer' "korean-humanizer skill installed: $skillFile"
Write-Host "Use /korean-humanizer in Claude Code or OpenCode. Restart the agent if it was already running"
