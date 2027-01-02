# Install the Home Assistant best practices skill for Claude Code, OpenCode, Kilo, Devin CLI and OpenClaw.
# Run as admin after the agents are installed.
# Claude Code gets the home-assistant-skills plugin from the homeassistant-ai/skills
# marketplace. OpenCode, Kilo, Devin CLI and OpenClaw get the same skill through the skills CLI.
# The silent-specific rules live in the repository skill .agents/skills/home-assistant.
# Docs: https://github.com/homeassistant-ai/skills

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
$installLog = Join-Path $logDir 'home-assistant-skills-install.log'
# The skills and ClawHub CLIs send anonymous usage data unless these are set.
$env:DISABLE_TELEMETRY = '1'
$env:CLAWHUB_DISABLE_TELEMETRY = '1'

# Node.js and the npm global bin in this session too (a fresh install only updates PATH for new processes)
foreach ($dir in "$env:ProgramFiles\nodejs", "$env:LOCALAPPDATA\Programs\nodejs", "$env:APPDATA\npm") {
    if ((Test-Path $dir) -and (($env:Path -split ';') -notcontains $dir)) { $env:Path = "$dir;$env:Path" }
}


$claudeHome = "$HOME\.claude"
$openCodeHome = "$HOME\.config\opencode"
# Project scope: skills install into the repo-root .agents\skills (committed),
# which OpenCode, Kilo, Devin and OpenClaw all read as universal project skills.
$agentsSkills = Join-Path $repoRoot '.agents\skills'
$kiloHome = "$HOME\.config\kilo"
$openClawHome = "$HOME\.openclaw"
$openClawSkills = $agentsSkills

$homeAssistantSkills = @('home-assistant-best-practices')

$script:didWork = $false
$failures = @()

function Get-CommandPath {
    param([string]$Name)
    foreach ($candidate in @("$Name.cmd", "$Name.exe", $Name)) {
        $command = Get-Command $candidate -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    return $null
}

# Run a command and capture stdout and stderr separately (UTF-8 or UTF-16 with BOM)
function Invoke-Captured {
    param([string]$File, [string[]]$Arguments, [string]$WorkingDirectory)
    $stdout = [IO.Path]::GetTempFileName()
    $stderr = [IO.Path]::GetTempFileName()
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    if ($WorkingDirectory) { Push-Location $WorkingDirectory }
    try {
        & $File @Arguments 1> $stdout 2> $stderr
        $code = $LASTEXITCODE
        $outText = if (Test-Path $stdout) { Get-Content $stdout -Raw -ErrorAction SilentlyContinue } else { '' }
        $errText = if (Test-Path $stderr) { Get-Content $stderr -Raw -ErrorAction SilentlyContinue } else { '' }
        [pscustomobject]@{ Code = $code; Out = "$outText"; Err = "$errText" }
    } finally {
        if ($WorkingDirectory) { Pop-Location }
        $ErrorActionPreference = $previous
        Remove-Item $stdout, $stderr -Force -ErrorAction SilentlyContinue
    }
}

# Run an installer, show its output, and append it to the install log
function Invoke-Logged {
    param([string]$File, [string[]]$Arguments, [string]$WorkingDirectory)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    if ($WorkingDirectory) { Push-Location $WorkingDirectory }
    try {
        & $File @Arguments 2>&1 | ForEach-Object {
            Write-Host $_
            $_ | Out-File -FilePath $installLog -Append -Encoding utf8
        }
        return $LASTEXITCODE
    } finally {
        if ($WorkingDirectory) { Pop-Location }
        $ErrorActionPreference = $previous
    }
}

function Assert-ExitCode {
    param([int]$Code, [string]$What)
    if ($Code -ne 0) { throw "$What failed: exit code $Code (log: $installLog)" }
}

function Test-SkillSet {
    param([string]$Dir, [string[]]$Names)
    foreach ($name in $Names) {
        if (-not (Test-Path (Join-Path $Dir "$name\SKILL.md"))) { return $false }
    }
    return $true
}

function Get-ClaudePluginId {
    param([string]$Claude)
    $result = Invoke-Captured $Claude @('plugin', 'list', '--json') -WorkingDirectory $repoRoot
    if ($result.Code -ne 0) { throw "claude plugin list failed: $($result.Err.Trim())" }
    $text = $result.Out.Trim()
    if (-not $text) { return @() }
    try {
        $items = $text | ConvertFrom-Json
        @($items | Where-Object { $_.scope -eq 'project' } | ForEach-Object { "$($_.id)" })
    } catch {
        throw "Could not parse claude plugin list --json: $($_.Exception.Message)"
    }
}

function Install-ClaudePlugin {
    param([string]$Claude, [string]$Id, [string]$Marketplace)
    if (@(Get-ClaudePluginId $Claude) -contains $Id) {
        Write-LogConsole 'setup-home-assistant-skills' "Claude Code: plugin $Id is already installed"
        return
    }
    $code = Invoke-Logged $Claude @('plugin', 'marketplace', 'add', $Marketplace, '--scope', 'project') -WorkingDirectory $repoRoot
    Assert-ExitCode $code "claude plugin marketplace add $Marketplace"
    # -y is needed because setup runs without a TTY when a plugin declares an install command
    $code = Invoke-Logged $Claude @('plugin', 'install', $Id, '--scope', 'project', '-y') -WorkingDirectory $repoRoot
    Assert-ExitCode $code "claude plugin install $Id"
    if (-not (@(Get-ClaudePluginId $Claude) -contains $Id)) {
        throw "plugin $Id was not listed after install"
    }
    $script:didWork = $true
    Write-LogConsole 'setup-home-assistant-skills' "Claude Code: installed plugin $Id"
}

function Install-SkillSet {
    param([string]$Npx, [string]$Agent, [string]$Source, [string[]]$SkillArgs)
    $arguments = @('--yes', 'skills@latest', 'add', $Source, '-a', $Agent, '-y') + $SkillArgs
    $code = Invoke-Logged $Npx $arguments -WorkingDirectory $repoRoot
    Assert-ExitCode $code "npx skills add $Source for $Agent"
    $script:didWork = $true
}

# Install one skill set for one agent; skip when already present and record any failure
function Sync-SkillSet {
    param([string]$Label, [string]$Dir, [string]$Agent, [string]$Source, [string]$SetName, [string[]]$Names)
    if (Test-SkillSet $Dir $Names) {
        Write-LogConsole 'setup-home-assistant-skills' "$Label`: $SetName skills are already installed"
        return
    }
    if (-not $npx) {
        $script:failures += "$Label`: npx not found. Run setup-nodejs.ps1 first to install Node.js"
        return
    }
    try {
        $skillArgs = @()
        foreach ($skill in $Names) { $skillArgs += @('--skill', $skill) }
        Install-SkillSet $npx $Agent $Source $skillArgs
        if (-not (Test-SkillSet $Dir $Names)) {
            throw "$SetName skills were not all found in $Dir"
        }
        Write-LogConsole 'setup-home-assistant-skills' "$Label`: installed $SetName skills"
    } catch {
        $script:failures += "$Label`: $($_.Exception.Message)"
    }
}

$npx = Get-CommandPath 'npx'

# Claude Code: install the Home Assistant skills plugin at project scope
if ((Test-Path $claudeHome) -or (Get-AgentExePath 'claude')) {
    $claude = Get-AgentExePath 'claude'
    if (-not $claude) {
        Write-Warning "Claude Code config exists but the claude command was not found, skipped"
    } else {
        $claudePlugins = @(
            @{ Id = 'home-assistant-skills@home-assistant-skills'; Marketplace = 'homeassistant-ai/skills' }
        )
        foreach ($plugin in $claudePlugins) {
            try {
                Install-ClaudePlugin $claude $plugin.Id $plugin.Marketplace
            } catch {
                $failures += "Claude Code: $($_.Exception.Message)"
            }
        }
    }
} else {
    Write-LogConsole 'setup-home-assistant-skills' "Claude Code is not installed (no command or config folder), registration skipped"
}

# OpenCode: Home Assistant best practices skill through the skills CLI
if ((Test-Path $openCodeHome) -or (Get-AgentExePath 'opencode')) {
    Sync-SkillSet 'OpenCode' $agentsSkills 'opencode' 'homeassistant-ai/skills' 'Home Assistant' $homeAssistantSkills
} else {
    Write-LogConsole 'setup-home-assistant-skills' "OpenCode is not installed (no command or config folder), registration skipped"
}

# Kilo: Home Assistant best practices skill through the skills CLI
if ((Test-Path $kiloHome) -or (Get-AgentExePath 'kilo')) {
    Sync-SkillSet 'Kilo' $agentsSkills 'kilo' 'homeassistant-ai/skills' 'Home Assistant' $homeAssistantSkills
} else {
    Write-LogConsole 'setup-home-assistant-skills' "Kilo is not installed (no command or config folder), registration skipped"
}

# Devin CLI: no plugin. It reads the repo .agents\skills folder, so the skills go there;
$devinHome = "$env:APPDATA\devin"
# the skills CLI devin target writes ~\.config\devin\skills, which Devin on Windows does not read
if ((Test-Path $devinHome) -or (Get-AgentExePath 'devin')) {
    if (Get-AgentExePath 'devin') {
        Sync-SkillSet 'Devin CLI' $agentsSkills 'kilo' 'homeassistant-ai/skills' 'Home Assistant' $homeAssistantSkills
    } else {
        Write-Warning "Devin CLI config exists but the devin command was not found, skipped"
        $failures += 'Devin CLI: devin command not found. Run setup-devin-cli.ps1 first'
    }
} else {
    Write-LogConsole 'setup-home-assistant-skills' "Devin CLI is not installed (no command or config folder), registration skipped"
}

# OpenClaw: Home Assistant best practices skill through the skills CLI
if ((Test-Path $openClawHome) -or (Get-AgentExePath 'openclaw')) {
    Sync-SkillSet 'OpenClaw' $openClawSkills 'openclaw' 'homeassistant-ai/skills' 'Home Assistant' $homeAssistantSkills
} else {
    Write-LogConsole 'setup-home-assistant-skills' "OpenClaw is not installed (no command or config folder), registration skipped"
}

if ($failures) {
    throw ($failures -join '; ')
}
if (-not $script:didWork) {
    Write-LogConsole 'setup-home-assistant-skills' 'Home Assistant skills is already set up, skipped'
    $global:SetupStepSkipped = $true
    return
}
Write-LogConsole 'setup-home-assistant-skills' "Home Assistant skills setup done (log: $installLog)"
