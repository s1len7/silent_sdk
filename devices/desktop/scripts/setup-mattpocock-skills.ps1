# Install Matt Pocock's engineering and productivity skills (mattpocock/skills, MIT) for
# the desktop agents. Run as admin after the agents are installed.
# Claude Code, Codex and Copilot CLI get the official mattpocock-skills plugin; Gemini CLI
# installs the engineering and productivity skill folders; OpenCode, Kilo, Devin CLI and
# OpenClaw get the 27 published skills through the skills CLI into the shared folder.
# Docs: https://github.com/mattpocock/skills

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
. (Join-Path $PSScriptRoot 'lib-addon.ps1')
$installLog = Join-Path $logDir 'mattpocock-skills-install.log'
# Telemetry: the skills themselves collect none. The skills CLI sends anonymous usage data
# by default, so DISABLE_TELEMETRY and DO_NOT_TRACK turn it off below.
$env:DISABLE_TELEMETRY = '1'
$env:DO_NOT_TRACK = '1'
$env:CLAWHUB_DISABLE_TELEMETRY = '1'

# Node.js and the npm global bin in this session too (a fresh install only updates PATH for new processes)
foreach ($dir in "$env:ProgramFiles\nodejs", "$env:LOCALAPPDATA\Programs\nodejs", "$env:APPDATA\npm") {
    if ((Test-Path $dir) -and (($env:Path -split ';') -notcontains $dir)) { $env:Path = "$dir;$env:Path" }
}

$claudeHome = "$HOME\.claude"
$codexHome = "$HOME\.codex"
$copilotHome = "$HOME\.copilot"
$geminiHome = "$HOME\.gemini"
$openCodeHome = "$HOME\.config\opencode"
$kiloHome = "$HOME\.config\kilo"
$openClawHome = "$HOME\.openclaw"
# Project scope: skills install into the repo-root .agents\skills (committed),
# which OpenCode, Kilo, Devin and OpenClaw all read as universal project skills.
$agentsSkills = Join-Path $repoRoot '.agents\skills'
$openClawSkills = $agentsSkills

# The 27 skills in the official mattpocock-skills plugin (engineering 20 + productivity 7)
$mattPocockSkills = @(
    'ask-matt', 'diagnosing-bugs', 'grill-with-docs', 'triage', 'improve-codebase-architecture',
    'setup-matt-pocock-skills', 'tdd', 'to-spec', 'to-tickets', 'wayfinder', 'implement',
    'implement-spec', 'prototype', 'research', 'domain-modeling', 'codebase-design',
    'code-review', 'pr', 'retro', 'wizard', 'grill-me', 'grilling', 'handoff', 'teach',
    'to-questionnaire', 'wait-what', 'writing-for-agents'
)

$script:didWork = $false
$failures = @()

function Test-SkillSet {
    param([string]$Dir, [string[]]$Names)
    foreach ($name in $Names) {
        if (-not (Test-Path (Join-Path $Dir "$name\SKILL.md"))) { return $false }
    }
    return $true
}

function Get-ClaudePluginId {
    param([string]$Claude)
    $result = Invoke-Captured -File $Claude -Arguments @('plugin', 'list', '--json') -WorkingDirectory $repoRoot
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
    if (@(Get-ClaudePluginId -Claude $Claude) -contains $Id) {
        Write-LogConsole 'setup-mattpocock-skills' "Claude Code: plugin $Id is already installed"
        return
    }
    $code = Invoke-Logged -File $Claude -Arguments @('plugin', 'marketplace', 'add', $Marketplace, '--scope', 'project') -WorkingDirectory $repoRoot
    Assert-ExitCode -Code $code -What "claude plugin marketplace add $Marketplace"
    # -y is needed because setup runs without a TTY when a plugin declares an install command
    $code = Invoke-Logged -File $Claude -Arguments @('plugin', 'install', $Id, '--scope', 'project', '-y') -WorkingDirectory $repoRoot
    Assert-ExitCode -Code $code -What "claude plugin install $Id"
    if (-not (@(Get-ClaudePluginId -Claude $Claude) -contains $Id)) {
        throw "plugin $Id was not listed after install"
    }
    $script:didWork = $true
    Write-LogConsole 'setup-mattpocock-skills' "Claude Code: installed plugin $Id"
}

# Text output of "<tool> plugin list", or $null when the tool has no working list command
function Get-PluginList {
    param([string]$File)
    $result = Invoke-Captured -File $File -Arguments @('plugin', 'list')
    if ($result.Code -ne 0) { return $null }
    return ($result.Out + $result.Err)
}

function Install-ToolPlugin {
    param([string]$Label, [string]$File, [string]$Marketplace, [string]$Id, [string]$Verb)
    $list = Get-PluginList -File $File
    if ($list -and ($list -match 'mattpocock-skills')) {
        Write-LogConsole 'setup-mattpocock-skills' "${Label}: plugin $Id is already installed"
        return
    }
    $code = Invoke-Logged -File $File -Arguments @('plugin', 'marketplace', 'add', $Marketplace)
    if ($code -ne 0) {
        # Already-registered marketplace is fine; the install step below decides
        Write-LogConsole 'setup-mattpocock-skills' "${Label}: marketplace add returned $code (already registered?), continuing"
    }
    $code = Invoke-Logged -File $File -Arguments @('plugin', $Verb, $Id)
    Assert-ExitCode -Code $code -What "$Label plugin $Verb $Id"
    $after = Get-PluginList -File $File
    if ($after -and ($after -notmatch 'mattpocock-skills')) {
        throw "$Id was not listed after install"
    }
    $script:didWork = $true
    Write-LogConsole 'setup-mattpocock-skills' "${Label}: installed plugin $Id"
}

# Copilot CLI reads its marketplaces from ~\.copilot\settings.json; adds the entry once
function Add-CopilotMarketplaceSetting {
    param([string]$Path)
    $settings = Read-JsonFile -Path $Path
    if (-not $settings) { $settings = [pscustomobject]@{} }
    $marketplaces = $settings.extraKnownMarketplaces
    if ($marketplaces -and $marketplaces.mattpocock) { return $false }
    if (-not $marketplaces) {
        $marketplaces = [pscustomobject]@{}
        $settings | Add-Member -NotePropertyName extraKnownMarketplaces -NotePropertyValue $marketplaces -Force
    }
    $entry = [pscustomobject]@{
        source = [pscustomobject]@{ source = 'github'; repo = 'mattpocock/skills' }
        autoUpdate = $true
    }
    $marketplaces | Add-Member -NotePropertyName mattpocock -NotePropertyValue $entry -Force
    New-Item -ItemType Directory -Force (Split-Path -Path $Path) | Out-Null
    [IO.File]::WriteAllText($Path, ($settings | ConvertTo-Json -Depth 20), (New-Object Text.UTF8Encoding($false)))
    Write-LogConsole 'setup-mattpocock-skills' "Copilot CLI: added the mattpocock marketplace to $Path"
    return $true
}

function Install-SkillSet {
    param([string]$Npx, [string]$Agent, [string]$Source, [string[]]$SkillArgs)
    $arguments = @('--yes', 'skills@latest', 'add', $Source, '-a', $Agent, '-y') + $SkillArgs
    $code = Invoke-Logged -File $Npx -Arguments $arguments -WorkingDirectory $repoRoot
    Assert-ExitCode -Code $code -What "npx skills add $Source for $Agent"
    $script:didWork = $true
}

# Install one skill set for one agent; skip when already present and record any failure
function Install-SkillsForAgent {
    param([string]$Label, [string]$Dir, [string]$Agent, [string]$Source, [string[]]$Names)
    if (Test-SkillSet -Dir $Dir -Names $Names) {
        Write-LogConsole 'setup-mattpocock-skills' "${Label}: mattpocock skills are already installed"
        return
    }
    if (-not $npx) {
        $script:failures += "${Label}: npx not found. Run setup-nodejs.ps1 first to install Node.js"
        return
    }
    try {
        $skillArgs = @()
        foreach ($skill in $Names) { $skillArgs += @('--skill', $skill) }
        Install-SkillSet -Npx $npx -Agent $Agent -Source $Source -SkillArgs $skillArgs
        if (-not (Test-SkillSet -Dir $Dir -Names $Names)) {
            throw "mattpocock skills were not all found in $Dir"
        }
        Write-LogConsole 'setup-mattpocock-skills' "${Label}: installed mattpocock skills"
    } catch {
        $script:failures += "${Label}: $($_.Exception.Message)"
    }
}

$npx = Get-CommandPath -Name 'npx'

# Claude Code: official plugin from the Anthropic marketplace
if ((Test-Path $claudeHome) -or (Get-AgentExePath -Name 'claude')) {
    $claude = Get-AgentExePath -Name 'claude'
    if (-not $claude) {
        Write-Warning 'Claude Code config exists but the claude command was not found, skipped'
    } else {
        try {
            Install-ClaudePlugin -Claude $claude -Id 'mattpocock-skills@claude-plugins-official' -Marketplace 'anthropics/claude-plugins-official'
        } catch {
            $failures += "Claude Code: $($_.Exception.Message)"
        }
    }
} else {
    Write-LogConsole 'setup-mattpocock-skills' 'Claude Code is not installed (no command or config folder), registration skipped'
}

# Codex: its own plugin marketplace. Exception: codex plugin add has no
# project-scope option (checked --help), so this stays user scope.
if ((Test-Path $codexHome) -or (Get-AgentExePath -Name 'codex')) {
    $codex = Get-AgentExePath -Name 'codex'
    if (-not $codex) {
        Write-Warning 'Codex config exists but the codex command was not found, skipped'
    } else {
        try {
            Install-ToolPlugin -Label 'Codex' -File $codex -Marketplace 'mattpocock/skills' -Id 'mattpocock-skills@mattpocock' -Verb 'add'
        } catch {
            $failures += "Codex: $($_.Exception.Message)"
        }
    }
} else {
    Write-LogConsole 'setup-mattpocock-skills' 'Codex is not installed (no command or config folder), registration skipped'
}

# Copilot CLI: marketplace entry in settings.json plus the plugin.
# Exception: copilot plugin install has no project-scope option, stays user scope.
if ((Test-Path $copilotHome) -or (Get-AgentExePath -Name 'copilot')) {
    try {
        if (Add-CopilotMarketplaceSetting -Path (Join-Path $copilotHome 'settings.json')) { $script:didWork = $true }
        $copilot = Get-AgentExePath -Name 'copilot'
        if (-not $copilot) {
            Write-Warning 'Copilot CLI config exists but the copilot command was not found, skipped'
            $failures += 'Copilot CLI: copilot command not found. Run setup-copilot-cli.ps1 first'
        } else {
            Install-ToolPlugin -Label 'Copilot CLI' -File $copilot -Marketplace 'mattpocock/skills' -Id 'mattpocock-skills@mattpocock' -Verb 'install'
        }
    } catch {
        $failures += "Copilot CLI: $($_.Exception.Message)"
    }
} else {
    Write-LogConsole 'setup-mattpocock-skills' 'Copilot CLI is not installed (no command or config folder), registration skipped'
}

# Gemini CLI: the skills CLI is not used; install the two skill folders directly (re-run to update)
if ((Test-Path $geminiHome) -or (Get-AgentExePath -Name 'gemini')) {
    $gemini = Get-AgentExePath -Name 'gemini'
    if (-not $gemini) {
        Write-Warning 'Gemini CLI config exists but the gemini command was not found, skipped'
    } else {
        try {
            foreach ($folder in @('skills/engineering', 'skills/productivity')) {
                $code = Invoke-Logged -File $gemini -Arguments @('skills', 'install', 'https://github.com/mattpocock/skills.git', '--path', $folder, '--scope', 'workspace', '--consent') -WorkingDirectory $repoRoot
                Assert-ExitCode -Code $code -What "gemini skills install ($folder)"
            }
            $script:didWork = $true
            Write-LogConsole 'setup-mattpocock-skills' 'Gemini CLI: installed the engineering and productivity skill folders'
        } catch {
            $failures += "Gemini CLI: $($_.Exception.Message)"
        }
    }
} else {
    Write-LogConsole 'setup-mattpocock-skills' 'Gemini CLI is not installed (no command or config folder), registration skipped'
}

# OpenCode: the skills CLI writes the repo .agents\skills, which OpenCode reads natively
if ((Test-Path $openCodeHome) -or (Get-AgentExePath -Name 'opencode')) {
    Install-SkillsForAgent -Label 'OpenCode' -Dir $agentsSkills -Agent 'opencode' -Source 'mattpocock/skills' -Names $mattPocockSkills
} else {
    Write-LogConsole 'setup-mattpocock-skills' 'OpenCode is not installed (no command or config folder), registration skipped'
}

# Kilo: the skills CLI writes the repo .agents\skills, which Kilo reads natively
if ((Test-Path $kiloHome) -or (Get-AgentExePath -Name 'kilo')) {
    Install-SkillsForAgent -Label 'Kilo' -Dir $agentsSkills -Agent 'kilo' -Source 'mattpocock/skills' -Names $mattPocockSkills
} else {
    Write-LogConsole 'setup-mattpocock-skills' 'Kilo is not installed (no command or config folder), registration skipped'
}

# Devin CLI: no plugin. It reads the repo .agents\skills folder, so the skills go there;
$devinHome = "$env:APPDATA\devin"
# the skills CLI devin target writes ~\.config\devin\skills, which Devin on Windows does not read
if ((Test-Path $devinHome) -or (Get-AgentExePath -Name 'devin')) {
    if (Get-AgentExePath -Name 'devin') {
        Install-SkillsForAgent -Label 'Devin CLI' -Dir $agentsSkills -Agent 'kilo' -Source 'mattpocock/skills' -Names $mattPocockSkills
    } else {
        Write-Warning 'Devin CLI config exists but the devin command was not found, skipped'
        $failures += 'Devin CLI: devin command not found. Run setup-devin-cli.ps1 first'
    }
} else {
    Write-LogConsole 'setup-mattpocock-skills' 'Devin CLI is not installed (no command or config folder), registration skipped'
}

# OpenClaw: the skills CLI writes the repo .agents\skills (universal)
if ((Test-Path $openClawHome) -or (Get-AgentExePath -Name 'openclaw')) {
    Install-SkillsForAgent -Label 'OpenClaw' -Dir $openClawSkills -Agent 'openclaw' -Source 'mattpocock/skills' -Names $mattPocockSkills
} else {
    Write-LogConsole 'setup-mattpocock-skills' 'OpenClaw is not installed (no command or config folder), registration skipped'
}

if ($failures) {
    throw ($failures -join '; ')
}
if (-not $script:didWork) {
    Write-LogConsole 'setup-mattpocock-skills' 'mattpocock skills are already set up, skipped'
    $global:SetupStepSkipped = $true
    return
}
Write-LogConsole 'setup-mattpocock-skills' "mattpocock skills setup done (log: $installLog)"
Write-Host 'Restart the agents if they were already running'
