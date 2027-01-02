# Setup popular agent skills via npx skills at project scope (repo .agents/skills, committed).
# - web-design-guidelines, vercel-react-best-practices (vercel-labs/agent-skills, MIT per repo README)
# - supabase-postgres-best-practices (supabase/agent-skills, MIT)
# Skill bodies are committed as-is from upstream; do not edit them locally.
# Run as admin, after the Node.js step (setup-nodejs.ps1).
# Docs: https://github.com/vercel-labs/agent-skills, https://github.com/supabase/agent-skills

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

$skills = @(
    @{ Source = 'vercel-labs/agent-skills'; Name = 'web-design-guidelines' }
    @{ Source = 'vercel-labs/agent-skills'; Name = 'vercel-react-best-practices' }
    @{ Source = 'supabase/agent-skills'; Name = 'supabase-postgres-best-practices' }
)
$missing = @($skills | Where-Object { -not (Test-Path (Join-Path $repoRoot ".agents\skills\$($_.Name)\SKILL.md")) })
if (-not $missing) {
    Write-LogConsole 'setup-popular-skills' 'Popular skills are already installed, skipped'
    $global:SetupStepSkipped = $true
    return
}

$npx = (Get-Command npx.cmd -ErrorAction SilentlyContinue).Source
if (-not $npx) {
    throw 'npx not found. Run setup-nodejs.ps1 first to install Node.js'
}

$installLog = Join-Path $logDir 'popular-skills-install.log'
foreach ($skill in $missing) {
    Write-LogConsole 'setup-popular-skills' "Installing $($skill.Name) (npx skills add $($skill.Source) --skill $($skill.Name), project scope)"
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        Push-Location $repoRoot
        & $npx --yes skills add $skill.Source --skill $skill.Name -a '*' -y 2>&1 | Tee-Object -FilePath $installLog -Append
    } finally {
        Pop-Location
        $ErrorActionPreference = $previous
    }
    if ($LASTEXITCODE -ne 0) { throw "npx skills add $($skill.Source) --skill $($skill.Name) failed: exit code $LASTEXITCODE (log: $installLog)" }
    $skillFile = Join-Path $repoRoot ".agents\skills\$($skill.Name)\SKILL.md"
    if (-not (Test-Path $skillFile)) {
        throw "$($skill.Name) skill is not installed after running npx skills (expected: $skillFile)"
    }
    Write-LogConsole 'setup-popular-skills' "$($skill.Name) skill installed: $skillFile"
}
Write-Host 'Restart the agents if they were already running'
