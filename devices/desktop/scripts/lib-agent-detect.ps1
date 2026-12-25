# Agent detection for add-on modules: an agent counts as installed when its
# executable exists, not when a config folder exists. Config folders are
# created before install in some steps and after first run in others, so
# folder presence both misses installed agents and fakes uninstalled ones.
# Known install paths are checked too, because a fresh install only updates
# PATH for new processes (claude.exe lives in ~/.local/bin, off PATH).
# The canonical add-on target table is in devices/desktop/AGENTS.md.

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$script:AgentKnownPaths = @{
    'claude'   = @("$HOME\.local\bin\claude.exe")
    'opencode' = @("$env:APPDATA\npm\opencode.cmd")
    'kilo'     = @("$env:APPDATA\npm\kilo.cmd")
    'openclaw' = @("$env:APPDATA\npm\openclaw.cmd")
    'codex'    = @("$env:APPDATA\npm\codex.cmd")
    'gemini'   = @("$env:APPDATA\npm\gemini.cmd")
    'cline'    = @("$env:APPDATA\npm\cline.cmd")
    'copilot'  = @("$env:APPDATA\npm\copilot.cmd")
    'freebuff' = @("$env:APPDATA\npm\freebuff.cmd")
    'agy'      = @("$env:LOCALAPPDATA\agy\bin\agy.exe")
    'kiro-cli' = @("$env:LOCALAPPDATA\Kiro-Cli\kiro-cli.exe")
    'hermes'   = @("$env:LOCALAPPDATA\hermes\bin\hermes.exe")
    'junie'    = @("$HOME\.local\bin\junie.bat")
    'cursor'   = @("$env:LOCALAPPDATA\Programs\cursor\Cursor.exe", "$env:ProgramFiles\cursor\Cursor.exe")
    'devin'    = @("$env:LOCALAPPDATA\devin\cli\bin\devin.exe")
}

$script:AgentConfigHomes = @{
    'claude'   = "$HOME\.claude"
    'opencode' = "$HOME\.config\opencode"
    'kilo'     = "$HOME\.config\kilo"
    'openclaw' = "$HOME\.openclaw"
    'codex'    = "$HOME\.codex"
    'gemini'   = "$HOME\.gemini"
    'cline'    = "$HOME\.cline"
    'copilot'  = "$HOME\.copilot"
    'agy'      = "$HOME\.gemini\antigravity-cli"
    'kiro-cli' = "$HOME\.kiro"
    'cursor'   = "$HOME\.cursor"
    'devin'    = "$env:APPDATA\devin"
}

function Get-AgentExePath {
    param([string]$Name)
    foreach ($candidate in @("$Name.cmd", "$Name.exe", $Name)) {
        $command = Get-Command $candidate -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    foreach ($path in @($script:AgentKnownPaths[$Name])) {
        if ($path -and (Test-Path -LiteralPath $path)) { return $path }
    }
    return $null
}

# Warn when a config folder exists but no executable does: registration was
# skipped for an agent that looks installed, and the summary must show it.
function Write-AgentSkipWarning {
    param([string]$Label, [string]$Name)
    $homeDir = $script:AgentConfigHomes[$Name]
    if ($homeDir -and (Test-Path -LiteralPath $homeDir)) {
        Write-Warning "$Label config exists ($homeDir) but the $Name command was not found, registration skipped"
        return $true
    }
    Write-LogConsole 'lib-agent-detect' "$Label is not installed (no $Name command), registration skipped"
    return $false
}
