# Setup agent-browser (Vercel Labs, npm): a browser automation CLI for AI agents.
# Run as admin, after the Node.js step (setup-nodejs.ps1). Installs the CLI, downloads
# Chrome for Testing (agent-browser install, first time only), and registers the
# agent-browser skill for the agents that read the repo .agents/skills (OpenCode, Kilo, OpenClaw,
# project scope, committed). Claude Code gets the same skill through its plugin marketplace
# (agent-browser@agent-browser from vercel-labs/agent-browser).
# Docs: https://github.com/vercel-labs/agent-browser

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
. (Join-Path $PSScriptRoot 'lib-agent-detect.ps1')
$env:DISABLE_TELEMETRY = '1'

# Node.js and the npm global bin in this session too (a fresh install only updates PATH for new processes)
foreach ($dir in "$env:ProgramFiles\nodejs", "$env:APPDATA\npm") {
    if (($env:Path -split ';') -notcontains $dir) { $env:Path = "$dir;$env:Path" }
}

# Prefer the .cmd shim: PowerShell may pick agent-browser.ps1 first, which the default
# execution policy can block in a new terminal
function Get-AgentBrowserPath {
    foreach ($name in 'agent-browser.cmd', 'agent-browser.exe', 'agent-browser') {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    return $null
}

function Invoke-Logged {
    param([string]$File, [string[]]$Arguments, [string]$LogName, [string]$WorkingDirectory)
    $log = Join-Path $logDir $LogName
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    if ($WorkingDirectory) { Push-Location $WorkingDirectory }
    try {
        & $File @Arguments 2>&1 | ForEach-Object {
            Write-Host $_
            $_ | Out-File -FilePath $log -Append -Encoding utf8
        }
        return $LASTEXITCODE
    } finally {
        if ($WorkingDirectory) { Pop-Location }
        $ErrorActionPreference = $previous
    }
}

$didWork = $false
$agentBrowserPath = Get-AgentBrowserPath

# 1. CLI (npm global)
if ($agentBrowserPath) {
    Write-LogConsole 'setup-agent-browser' "agent-browser is already installed: $agentBrowserPath"
} else {
    $npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
    if (-not $npm) {
        throw 'npm not found. Run setup-nodejs.ps1 first to install Node.js'
    }
    Write-LogConsole 'setup-agent-browser' 'Installing agent-browser (npm)'
    $code = Invoke-Logged $npm @('install', '-g', 'agent-browser@latest', '--loglevel', 'error', '--logs-dir', $logDir) 'agent-browser-install.log'
    if ($code -ne 0) { throw "npm install agent-browser failed: exit code $code" }
    $agentBrowserPath = Get-AgentBrowserPath
    if (-not $agentBrowserPath) { throw "agent-browser not found after install (npm global bin: $env:APPDATA\npm)" }
    $didWork = $true
}

$version = (((& $agentBrowserPath --version) -join '').Trim() -replace '^agent-browser\s+', '')
if ($LASTEXITCODE -ne 0) { throw "agent-browser --version failed: exit code $LASTEXITCODE" }
if (-not $version) { throw 'agent-browser --version returned no version. Reinstall agent-browser' }

# 2. Chrome for Testing download (no-op when already downloaded)
Write-LogConsole 'setup-agent-browser' 'Checking the agent-browser Chrome download'
$code = Invoke-Logged $agentBrowserPath @('install') 'agent-browser-chrome-install.log'
if ($code -ne 0) { throw "agent-browser install failed: exit code $code" }

# 3. agent-browser skill at project scope (repo .agents/skills, universal)
$npx = (Get-Command npx.cmd -ErrorAction SilentlyContinue).Source
$skillTargets = @(
    @{ Agent = 'opencode'; Exe = 'opencode'; SkillFile = (Join-Path $repoRoot '.agents\skills\agent-browser\SKILL.md') }
    @{ Agent = 'openclaw'; Exe = 'openclaw'; SkillFile = (Join-Path $repoRoot '.agents\skills\agent-browser\SKILL.md') }
)
foreach ($target in $skillTargets) {
    if (-not (Get-AgentExePath $target.Exe)) {
        [void](Write-AgentSkipWarning $target.Agent $target.Exe)
        continue
    }
    if (Test-Path $target.SkillFile) {
        Write-LogConsole 'setup-agent-browser' "agent-browser skill for $($target.Agent) is already installed"
        continue
    }
    if (-not $npx) {
        throw 'npx not found. Run setup-nodejs.ps1 first to install Node.js'
    }
    Write-LogConsole 'setup-agent-browser' "Installing the agent-browser skill for $($target.Agent)"
    $code = Invoke-Logged $npx @('--yes', 'skills@latest', 'add', 'vercel-labs/agent-browser', '-a', $target.Agent, '-y') "agent-browser-skill-$($target.Agent).log" -WorkingDirectory $repoRoot
    if ($code -ne 0) { throw "npx skills add vercel-labs/agent-browser for $($target.Agent) failed: exit code $code" }
    if (-not (Test-Path $target.SkillFile)) {
        throw "agent-browser skill for $($target.Agent) was not found at $($target.SkillFile) after install"
    }
    $didWork = $true
}

# 4. Claude Code plugin (marketplace in the agent-browser repo)
if ((Test-Path "$HOME\.claude") -or (Get-AgentExePath 'claude')) {
    $claude = Get-AgentExePath 'claude'
    if (-not $claude) {
        Write-Warning 'Claude Code config exists but the claude command was not found, skipped'
    } else {
        $pluginId = 'agent-browser@agent-browser'
        $installed = @()
        # Project-scope plugins are listed from the repo root (setup may run from %TEMP%)
        Push-Location $repoRoot
        try { $listJson = (& $claude plugin list --json) -join "`n" } finally { Pop-Location }
        if ($LASTEXITCODE -ne 0) { throw "claude plugin list failed: exit code $LASTEXITCODE" }
        if ($listJson.Trim()) {
            $installed = @(($listJson | ConvertFrom-Json) | Where-Object { $_.scope -eq 'project' } | ForEach-Object { "$($_.id)" })
        }
        if ($installed -contains $pluginId) {
            Write-LogConsole 'setup-agent-browser' "Claude Code: plugin $pluginId is already installed"
        } else {
            Write-LogConsole 'setup-agent-browser' "Installing the Claude Code plugin $pluginId"
            $code = Invoke-Logged $claude @('plugin', 'marketplace', 'add', 'vercel-labs/agent-browser', '--scope', 'project') 'agent-browser-claude-marketplace.log' -WorkingDirectory $repoRoot
            if ($code -ne 0) { throw "claude plugin marketplace add vercel-labs/agent-browser failed: exit code $code" }
            # -y is needed because setup runs without a TTY when a plugin declares an install command
            $code = Invoke-Logged $claude @('plugin', 'install', $pluginId, '--scope', 'project', '-y') 'agent-browser-claude-plugin.log' -WorkingDirectory $repoRoot
            if ($code -ne 0) { throw "claude plugin install $pluginId failed: exit code $code" }
            $didWork = $true
        }
    }
} else {
    Write-LogConsole 'setup-agent-browser' "Claude Code is not installed (no claude command or config folder), registration skipped"
}

if (-not $didWork) {
    Write-LogConsole 'setup-agent-browser' "agent-browser $version is already set up, skipped: $agentBrowserPath"
    $global:SetupStepSkipped = $true
    return
}

Write-LogConsole 'setup-agent-browser' "agent-browser $version setup done: $agentBrowserPath"
Write-Host 'Update: npm i -g agent-browser@latest, then agent-browser install'
