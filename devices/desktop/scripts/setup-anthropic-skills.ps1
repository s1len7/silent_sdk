# Install the Anthropic document and example skills for Claude Code, OpenCode, Kilo, Devin CLI and OpenClaw.
# Run as admin after the agents are installed.
# Claude Code gets the document-skills and example-skills plugins from the Anthropic
# marketplace. OpenCode, Kilo, Devin CLI and OpenClaw get the same skills through the skills CLI.
# Docs: https://github.com/anthropics/skills

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-agent-detect.ps1')
$installLog = Join-Path $logDir 'anthropic-skills-install.log'
# The skills and ClawHub CLIs send anonymous usage data unless these are set.
$env:DISABLE_TELEMETRY = '1'
$env:CLAWHUB_DISABLE_TELEMETRY = '1'

# Node.js and the npm global bin in this session too (a fresh install only updates PATH for new processes)
foreach ($dir in "$env:ProgramFiles\nodejs", "$env:LOCALAPPDATA\Programs\nodejs", "$env:APPDATA\npm") {
    if ((Test-Path $dir) -and (($env:Path -split ';') -notcontains $dir)) { $env:Path = "$dir;$env:Path" }
}


$claudeHome = "$HOME\.claude"
$openCodeHome = "$HOME\.config\opencode"
# The skills CLI installs global skills to ~\.agents\skills. OpenCode and Kilo both read it.
$agentsSkills = "$HOME\.agents\skills"
$kiloHome = "$HOME\.config\kilo"
$openClawHome = "$HOME\.openclaw"
$openClawSkills = "$openClawHome\skills"

# The two skill sets in anthropics/skills: document-skills and example-skills
$anthropicSkills = @(
    'xlsx', 'docx', 'pptx', 'pdf',
    'algorithmic-art', 'brand-guidelines', 'canvas-design', 'doc-coauthoring',
    'frontend-design', 'internal-comms', 'mcp-builder', 'skill-creator',
    'slack-gif-creator', 'theme-factory', 'web-artifacts-builder', 'webapp-testing'
)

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
    param([string]$File, [string[]]$Arguments)
    $stdout = [IO.Path]::GetTempFileName()
    $stderr = [IO.Path]::GetTempFileName()
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $File @Arguments 1> $stdout 2> $stderr
        $code = $LASTEXITCODE
        $outText = if (Test-Path $stdout) { Get-Content $stdout -Raw -ErrorAction SilentlyContinue } else { '' }
        $errText = if (Test-Path $stderr) { Get-Content $stderr -Raw -ErrorAction SilentlyContinue } else { '' }
        [pscustomobject]@{ Code = $code; Out = "$outText"; Err = "$errText" }
    } finally {
        $ErrorActionPreference = $previous
        Remove-Item $stdout, $stderr -Force -ErrorAction SilentlyContinue
    }
}

# Run an installer, show its output, and append it to the install log
function Invoke-Logged {
    param([string]$File, [string[]]$Arguments)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $File @Arguments 2>&1 | ForEach-Object {
            Write-Host $_
            $_ | Out-File -FilePath $installLog -Append -Encoding utf8
        }
        return $LASTEXITCODE
    } finally {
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
    $result = Invoke-Captured $Claude @('plugin', 'list', '--json')
    if ($result.Code -ne 0) { throw "claude plugin list failed: $($result.Err.Trim())" }
    $text = $result.Out.Trim()
    if (-not $text) { return @() }
    try {
        $items = $text | ConvertFrom-Json
        @($items | ForEach-Object { "$($_.id)" })
    } catch {
        throw "Could not parse claude plugin list --json: $($_.Exception.Message)"
    }
}

function Install-ClaudePlugin {
    param([string]$Claude, [string]$Id, [string]$Marketplace)
    if (@(Get-ClaudePluginId $Claude) -contains $Id) {
        Write-Host "Claude Code: plugin $Id is already installed"
        return
    }
    $code = Invoke-Logged $Claude @('plugin', 'marketplace', 'add', $Marketplace)
    Assert-ExitCode $code "claude plugin marketplace add $Marketplace"
    # -y is needed because setup runs without a TTY when a plugin declares an install command
    $code = Invoke-Logged $Claude @('plugin', 'install', $Id, '-y')
    Assert-ExitCode $code "claude plugin install $Id"
    if (-not (@(Get-ClaudePluginId $Claude) -contains $Id)) {
        throw "plugin $Id was not listed after install"
    }
    $script:didWork = $true
    Write-Host "Claude Code: installed plugin $Id"
}

function Install-SkillSet {
    param([string]$Npx, [string]$Agent, [string]$Source, [string[]]$SkillArgs)
    $arguments = @('--yes', 'skills@latest', 'add', $Source, '-g', '-a', $Agent, '-y') + $SkillArgs
    $code = Invoke-Logged $Npx $arguments
    Assert-ExitCode $code "npx skills add $Source for $Agent"
    $script:didWork = $true
}

# Install one skill set for one agent; skip when already present and record any failure
function Ensure-SkillSet {
    param([string]$Label, [string]$Dir, [string]$Agent, [string]$Source, [string]$SetName, [string[]]$Names)
    if (Test-SkillSet $Dir $Names) {
        Write-Host "$Label`: $SetName skills are already installed"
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
        Write-Host "$Label`: installed $SetName skills"
    } catch {
        $script:failures += "$Label`: $($_.Exception.Message)"
    }
}

$npx = Get-CommandPath 'npx'

# Claude Code: install the document and example skill plugins at user scope
if ((Test-Path $claudeHome) -or (Get-AgentExePath 'claude')) {
    $claude = Get-AgentExePath 'claude'
    if (-not $claude) {
        Write-Warning "Claude Code config exists but the claude command was not found, skipped"
    } else {
        $claudePlugins = @(
            @{ Id = 'document-skills@anthropic-agent-skills'; Marketplace = 'anthropics/skills' }
            @{ Id = 'example-skills@anthropic-agent-skills'; Marketplace = 'anthropics/skills' }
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
    Write-Host "Claude Code is not installed (no command or config folder), registration skipped"
}

# OpenCode: Anthropic document and example skills through the skills CLI
if ((Test-Path $openCodeHome) -or (Get-AgentExePath 'opencode')) {
    Ensure-SkillSet 'OpenCode' $agentsSkills 'opencode' 'anthropics/skills' 'Anthropic' $anthropicSkills
} else {
    Write-Host "OpenCode is not installed (no command or config folder), registration skipped"
}

# Kilo: Anthropic document and example skills through the skills CLI
if ((Test-Path $kiloHome) -or (Get-AgentExePath 'kilo')) {
    Ensure-SkillSet 'Kilo' $agentsSkills 'kilo' 'anthropics/skills' 'Anthropic' $anthropicSkills
} else {
    Write-Host "Kilo is not installed (no command or config folder), registration skipped"
}

# Devin CLI: no plugin. It reads the shared ~\.agents\skills folder, so the skills go there;
$devinHome = "$env:APPDATA\devin"
# the skills CLI devin target writes ~\.config\devin\skills, which Devin on Windows does not read
if ((Test-Path $devinHome) -or (Get-AgentExePath 'devin')) {
    if (Get-AgentExePath 'devin') {
        Ensure-SkillSet 'Devin CLI' $agentsSkills 'kilo' 'anthropics/skills' 'Anthropic' $anthropicSkills
    } else {
        Write-Warning "Devin CLI config exists but the devin command was not found, skipped"
        $failures += 'Devin CLI: devin command not found. Run setup-devin-cli.ps1 first'
    }
} else {
    Write-Host "Devin CLI is not installed (no command or config folder), registration skipped"
}

# OpenClaw: Anthropic document and example skills through the skills CLI
if ((Test-Path $openClawHome) -or (Get-AgentExePath 'openclaw')) {
    Ensure-SkillSet 'OpenClaw' $openClawSkills 'openclaw' 'anthropics/skills' 'Anthropic' $anthropicSkills
} else {
    Write-Host "OpenClaw is not installed (no command or config folder), registration skipped"
}

if ($failures) {
    throw ($failures -join '; ')
}
if (-not $script:didWork) {
    Write-Host 'Anthropic skills is already set up, skipped'
    $global:SetupStepSkipped = $true
    return
}
Write-Host "Anthropic skills setup done (log: $installLog)"
