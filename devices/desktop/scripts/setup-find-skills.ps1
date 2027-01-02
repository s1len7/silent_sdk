# Setup the find-skills skill (vercel-labs/skills) for AI agents via npx skills.
# Installs the skill at project scope into the repo .agents/skills (committed) so agents can search skills.sh for installable skills.
# Run as admin, after the Node.js step (setup-nodejs.ps1).
# Same process as devices/imac-27-2019/scripts/setup_find_skills.sh.
# Docs: https://github.com/vercel-labs/skills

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

$skillDir = Join-Path $repoRoot '.agents\skills\find-skills'
$skillFile = Join-Path $skillDir 'SKILL.md'

if (Test-Path $skillFile) {
    Write-LogConsole 'setup-find-skills' "find-skills skill is already installed, skipped: $skillFile"
    $global:SetupStepSkipped = $true
    return
}

$npx = (Get-Command npx.cmd -ErrorAction SilentlyContinue).Source
if (-not $npx) {
    throw 'npx not found. Run setup-nodejs.ps1 first to install Node.js'
}

Write-LogConsole 'setup-find-skills' 'Installing the find-skills skill (npx skills add vercel-labs/skills --skill find-skills (project scope))'
$installLog = Join-Path $logDir 'find-skills-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    Push-Location $repoRoot
    & $npx --yes skills add vercel-labs/skills --skill find-skills -a '*' -y 2>&1 | Tee-Object -FilePath $installLog
} finally {
    Pop-Location
    $ErrorActionPreference = $previous
}
if ($LASTEXITCODE -ne 0) { throw "npx skills add vercel-labs/skills failed: exit code $LASTEXITCODE (log: $installLog)" }

if (-not (Test-Path $skillFile)) {
    throw "find-skills skill is not installed after running npx skills (expected: $skillFile)"
}

Write-LogConsole 'setup-find-skills' "find-skills skill installed: $skillFile"
Write-Host "Ask an agent to find a skill for a task. Restart the agent if it was already running"
