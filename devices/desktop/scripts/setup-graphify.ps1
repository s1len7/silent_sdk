# Setup graphify (PyPI graphifyy, uv tool): install the graphify command, then
# register its skill with every detected agent. Run as admin, after the agents
# are installed. Code extraction is local; no LLM or API key is needed for
# graphify update.
# Docs: https://github.com/Graphify-Labs/graphify
# Telemetry: none (no tracking or analytics). The local query log
# (~/.cache/graphify-queries.log) is turned off with the
# GRAPHIFY_QUERY_LOG_DISABLE user environment variable.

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
$pathVerifyLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-path-verify.ps1' }
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-graphify' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
. (Join-Path $PSScriptRoot 'lib-agent-detect.ps1')
. (Join-Path $PSScriptRoot 'lib-telemetry.ps1')
. (Join-Path $PSScriptRoot 'lib-addon.ps1')
$script:didWork = $false
if (Set-UserEnvValue 'GRAPHIFY_QUERY_LOG_DISABLE' '1') { $script:didWork = $true }

# uv tool installs commands into ~/.local/bin, and the standalone uv
# installer puts uv there too. WinGet\Links stays in the session PATH so a
# winget-installed uv from an older setup is still found. A fresh install
# only updates PATH for new processes
foreach ($dir in "$env:USERPROFILE\.local\bin", "$env:LOCALAPPDATA\Microsoft\WinGet\Links") {
    if ((Test-Path $dir) -and (($env:Path -split ';') -notcontains $dir)) { $env:Path = "$dir;$env:Path" }
}

# The user PATH must contain the uv tool bin, or a new terminal cannot
# find graphify even though this process can
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
$toolBin = "$env:USERPROFILE\.local\bin"
if (($userPath -split ';') -notcontains $toolBin) {
    [Environment]::SetEnvironmentVariable('Path', "$toolBin;$userPath", 'User')
    Test-FreshCommandPath 'graphify'
    $script:didWork = $true
    Write-LogConsole 'setup-graphify' "Added $toolBin to the user PATH (applies to new terminals; already running programs keep the old PATH until they restart)"
}

$graphifyPath = (Get-Command graphify.exe -ErrorAction SilentlyContinue).Source
if (-not $graphifyPath) {
    $script:didWork = $true
    New-Item -ItemType Directory -Force $logDir | Out-Null
    $uv = (Get-Command uv.exe -ErrorAction SilentlyContinue).Source
    if (-not $uv) {
        # uv is not installed by another step yet, so install it here with the
        # official standalone installer. It puts uv/uvx/uvw in ~/.local/bin and
        # adds that folder to the user PATH (new terminals only; already
        # running programs keep the old PATH until they restart).
        # Docs: https://docs.astral.sh/uv/getting-started/installation/
        Write-LogConsole 'setup-graphify' 'Installing uv (official standalone installer, ~/.local/bin)'
        $uvLog = Join-Path $logDir 'uv-install.log'
        $installer = Join-Path $env:TEMP 'uv-install.ps1'
        & curl.exe -fL --progress-bar -o $installer 'https://astral.sh/uv/install.ps1'
        if ($LASTEXITCODE -ne 0) { throw "Downloading the uv installer failed: exit code $LASTEXITCODE" }
        # Child process: the installer may call exit, which would end this step early
        $previous = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $installer 2>&1 | Tee-Object -FilePath $uvLog
        } finally {
            $ErrorActionPreference = $previous
        }
        if ($LASTEXITCODE -ne 0) { throw "uv standalone installer failed: exit code $LASTEXITCODE (log: $uvLog)" }
        $toolBin = "$env:USERPROFILE\.local\bin"
        if (($env:Path -split ';') -notcontains $toolBin) { $env:Path = "$toolBin;$env:Path" }
        $uv = (Get-Command uv.exe -ErrorAction SilentlyContinue).Source
        if (-not $uv) { throw "uv not found after install: $toolBin\uv.exe" }
        # The installer adds ~/.local/bin to the user PATH itself; repair it when missing
        $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
        if (($userPath -split ';') -notcontains $toolBin) {
            [Environment]::SetEnvironmentVariable('Path', "$toolBin;$userPath", 'User')
            Test-FreshCommandPath 'graphify'
            Write-LogConsole 'setup-graphify' "Added $toolBin to the user PATH (applies to new terminals)"
        }
    }
    Write-LogConsole 'setup-graphify' 'Installing graphify (uv tool, PyPI graphifyy)'
    $installLog = Join-Path $logDir 'graphify-install.log'
    $code = Invoke-Logged $uv @('tool', 'install', '--force', 'graphifyy') $installLog
    if ($code -ne 0) { throw "uv tool install graphifyy failed: exit code $code (log: $installLog)" }
    $graphifyPath = (Get-Command graphify.exe -ErrorAction SilentlyContinue).Source
    if (-not $graphifyPath) { throw "graphify not found after install (uv tool bin: $env:USERPROFILE\.local\bin)" }
}

$version = ((& $graphifyPath --version) -join '').Trim()
if ($LASTEXITCODE -ne 0) { throw "graphify --version failed: exit code $LASTEXITCODE" }
if (-not $version) { throw 'graphify --version returned no version. Reinstall graphifyy' }

# Register the skill with every detected agent. Rerunning is safe: graphify
# install overwrites its own skill files and backs up settings it edits.
# Detection is by executable (lib-agent-detect.ps1), not config folder: a
# folder left by a failed install must not fake registration, and an agent
# installed before its first run has no folder yet. The 'agents' platform is
# the shared ~/.agents/skills folder itself, so it stays folder-based.
# Skill paths follow graphify/install.py (_platform_skill_destination, user scope):
# a platform whose skill file is already there is not registered again.
$claudeSkillRoot = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { "$env:USERPROFILE\.claude" }
$platforms = @(
    @{ Name = 'claude';              Exe = 'claude';   Dir = "$env:USERPROFILE\.claude";   Skill = "$claudeSkillRoot\skills\graphify\SKILL.md" }
    @{ Name = 'codex';               Exe = 'codex';    Dir = "$env:USERPROFILE\.codex";    Skill = "$env:USERPROFILE\.codex\skills\graphify\SKILL.md" }
    @{ Name = 'opencode';            Exe = 'opencode'; Dir = "$env:USERPROFILE\.config\opencode"; Skill = "$env:USERPROFILE\.config\opencode\skills\graphify\SKILL.md" }
    @{ Name = 'kilo';                Exe = 'kilo';     Dir = "$env:USERPROFILE\.config\kilo"; Skill = "$env:USERPROFILE\.config\kilo\skills\graphify\SKILL.md" }
    @{ Name = 'gemini';              Exe = 'gemini';   Dir = "$env:USERPROFILE\.gemini";   Skill = "$env:USERPROFILE\.gemini\skills\graphify\SKILL.md" }
    @{ Name = 'antigravity-windows'; Exe = 'agy';      Dir = "$env:USERPROFILE\.gemini\antigravity-cli"; Skill = "$env:USERPROFILE\.gemini\config\skills\graphify\SKILL.md" }
    @{ Name = 'cursor';              Exe = 'cursor';   Dir = "$env:USERPROFILE\.cursor";   Skill = '.cursor\rules\graphify.mdc' }
    @{ Name = 'copilot';             Exe = 'copilot';  Dir = "$env:USERPROFILE\.copilot";  Skill = "$env:USERPROFILE\.copilot\skills\graphify\SKILL.md" }
    @{ Name = 'agents';              Exe = $null;      Dir = "$env:USERPROFILE\.agents";   Skill = "$env:USERPROFILE\.agents\skills\graphify\SKILL.md" }
)
$setupLog = Join-Path $logDir 'graphify-setup.log'
$registered = @()
foreach ($platform in $platforms) {
    $installed = if ($platform.Exe) { [bool](Get-AgentExePath $platform.Exe) } else { Test-Path $platform.Dir }
    if (-not $installed) {
        if ($platform.Exe -and (Test-Path $platform.Dir)) {
            Write-Warning "graphify: $($platform.Name) config exists ($($platform.Dir)) but the $($platform.Exe) command was not found, registration skipped"
        } else {
            Write-LogConsole 'setup-graphify' "graphify: $($platform.Name) is not installed, registration skipped"
        }
        continue
    }
    if (Test-Path -LiteralPath $platform.Skill) {
        Write-LogConsole 'setup-graphify' "graphify: $($platform.Name) skill is already registered"
        $registered += $platform.Name
        continue
    }
    Write-LogConsole 'setup-graphify' "Registering the graphify skill: $($platform.Name)"
    New-Item -ItemType Directory -Force $logDir | Out-Null
    $code = Invoke-Logged $graphifyPath @('install', '--platform', $platform.Name) $setupLog
    if ($code -ne 0) { throw "graphify install --platform $($platform.Name) failed: exit code $code (log: $setupLog)" }
    $script:didWork = $true
    $registered += $platform.Name
}
if (-not $registered) { throw 'No agent executable found. Run the agent steps first' }

if (-not $script:didWork) {
    Write-LogConsole 'setup-graphify' "graphify $version is already installed and registered, skipped"
    $global:SetupStepSkipped = $true
    return
}

Write-LogConsole 'setup-graphify' "$version setup done: $graphifyPath (skill: $($registered -join ', '))"
Write-Host "Update: uv tool upgrade graphifyy, then rerun this step to refresh the skill"
Write-Host "Use: graphify update <project folder>, then open graphify-out\graph.html"
