# Setup the OpenCode CLI with a free default model and a runtime fallback chain.
# OpenCode v2 CLI (official standalone zip, latest) -> ~/.opencode/bin/opencode.exe
# -> ~/.config/opencode/opencode.json (model, fallback plugin)
# -> ~/.config/opencode/opencode-fallback.json (fallback models) -> optional Gemini API key from Vaultwarden
# -> logon autostart task for the background service (phone pairing needs it
#    running after boot; an SSH-started service dies with the SSH session)
# (GEMINI_API_KEY user environment variable; skipped when unavailable).
# The free opencode/* models need no login. No Node.js/npm needed.
# Docs: https://opencode.ai/docs/

$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

# silent-log: status lines go through Write-LogConsole; fall back to plain
# Write-Host output when the helper is not available (standalone copy).
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLog = if ($repoRoot) { Join-Path $repoRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLog -and (Test-Path -LiteralPath $silentLog)) { . $silentLog }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
    Remove-Variable silentLog -ErrorAction SilentlyContinue
}

$ErrorActionPreference = 'Stop'
. (Join-Path $repoRoot 'tools\shared\lib-autostart.ps1')
$pathVerifyLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-path-verify.ps1' }
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-opencode' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$configDir = "$env:USERPROFILE\.config\opencode"
$configFile = "$configDir\opencode.json"
$cliConfigFile = "$configDir\cli.json"
$fallbackFile = "$configDir\opencode-fallback.json"
$installDir = "$env:USERPROFILE\.opencode\bin"
$exe = "$installDir\opencode.exe"
$fallbackModels = @('opencode/mimo-v2.6-flash-free', 'opencode/nemotron-3.5-super-vl-free')
$model = 'opencode/deepseek-v4.1-flash-free'
# Discover free opencode/* models dynamically when the v2 CLI is already installed.
if (Test-Path -LiteralPath $exe) {
    try {
        $liveFree = @(& $exe models 2>$null | Where-Object { $_ -match '^opencode/.*free' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        if ($liveFree.Count -gt 0) {
            if ($liveFree -notcontains $model) { $model = $liveFree[0] }
            $fallbackModels = @($liveFree | Where-Object { $_ -ne $model } | Select-Object -First 3)
            if ($fallbackModels.Count -eq 0) { $fallbackModels = @($model) }
        }
    } catch {
        Write-LogConsole 'setup-opencode' "Skipped live OpenCode model lookup: $($_.Exception.Message)"
    }
}
$plugin = 'opencode-runtime-fallback@0.3.1'
# Load the shared Vaultwarden reader, telemetry helper, and agent rules.
. (Join-Path $repoRoot 'tools\bw-session\bw-session.ps1')
. (Join-Path $repoRoot 'devices\desktop\scripts\lib-agent-rules.ps1')
. (Join-Path $repoRoot 'devices\desktop\scripts\lib-telemetry.ps1')

$bwSession = $env:BW_SESSION
if (-not $bwSession) { $bwSession = Read-BwSession }
$apiKey = $null
if ($bwSession -and (Test-BwSession $bwSession)) {
    $apiKey = Get-BwValue 'GEMINI_API_KEY' $bwSession
    if (-not $apiKey) { Write-Warning 'Vaultwarden item GEMINI_API_KEY is missing or empty; Gemini integration skipped.' }
} else {
    Write-Warning 'Bitwarden CLI is unavailable or the vault is locked; Gemini integration skipped.'
}

# v2 install folder first in this session, so a leftover v1 npm shim cannot win
if (($env:Path -split ';') -notcontains $installDir) { $env:Path = "$installDir;$env:Path" }

# Parsed JSON file, or $null when missing; throws on invalid JSON so a user config is never overwritten
function Read-JsonFile($path) {
    if (-not (Test-Path $path)) { return $null }
    $text = [IO.File]::ReadAllText($path)
    if (-not $text.Trim()) { return $null }
    try { $text | ConvertFrom-Json } catch { throw "Invalid JSON in $path, fix or remove it: $($_.Exception.Message)" }
}

# UTF-8 without BOM (PowerShell 5.1 Set-Content/Out-File would add a BOM or use ANSI)
function Write-JsonFile($path, $object) {
    New-Item -ItemType Directory -Force (Split-Path $path) | Out-Null
    [IO.File]::WriteAllText($path, ($object | ConvertTo-Json -Depth 20), (New-Object Text.UTF8Encoding($false)))
}

# OpenCode v2 loads plugins from "plugins"; any version of the fallback plugin counts
function Test-PluginEntry($config) {
    $entries = @(@($config.plugins) | Where-Object { "$_" -match '^opencode-runtime-fallback(@|$)' })
    $entries.Count -eq 1 -and $entries[0] -eq $plugin
}

# Installed v2 binary (a v1 binary does not count: v2 replaces it)
function Test-Cli {
    if (-not (Test-Path $exe)) { return $false }
    try { (& $exe --version) -match 'v2\.' } catch { $false }
}
function Test-PathEntry {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    ($userPath -split ';') -contains $installDir
}
function Test-Config {
    $config = Read-JsonFile $configFile
    $config -and $config.model -eq $model -and (Test-PluginEntry $config) -and -not $config.plugin
}
function Invoke-CliThemeSystem {
    # OpenCode v2 stores terminal theme settings in ~/.config/opencode/cli.json (not opencode.json).
    return Set-JsonConfigValue $cliConfigFile @{ 'theme.mode' = 'system' }
}
function Test-Fallback {
    $fallback = Read-JsonFile $fallbackFile
    $fallback -and (@($fallback.fallback_models) -join ',') -eq ($fallbackModels -join ',')
}
function Test-Key {
    if (-not $apiKey) { return $true }
    [Environment]::GetEnvironmentVariable('GEMINI_API_KEY', 'User') -ceq $apiKey
}

# Logon autostart for the background service, headless like other modules.
# Returns $true when it registered the task or started the service,
# $false when both were already in place, $null before the CLI exists.
$autostartTaskName = 'OpenCode Service'
function Test-AutostartTask {
    $task = Get-ScheduledTask -TaskName $autostartTaskName -ErrorAction SilentlyContinue
    if (-not $task) { return $false }
    $action = $task.Actions | Select-Object -First 1
    $trigger = $task.Triggers | Select-Object -First 1
    return $action.Execute -match 'conhost' -and $action.Arguments -like "*$exe*service start*" -and
        $trigger.CimClass.CimClassName -eq 'MSFT_TaskLogonTrigger' -and
        $task.Settings.RestartCount -eq 3 -and "$($task.Settings.RestartInterval)" -eq 'PT1M'
}
function Test-ServiceRunning {
    try { return ((& $exe service status 2>$null) -join ' ') -match '127\.0\.0\.1' } catch { return $false }
}
function Invoke-Autostart {
    if (-not (Test-Cli)) { return $null }
    $changed = $false
    if (-not (Test-AutostartTask)) {
        Register-AutostartTask -TaskName $autostartTaskName -Execute 'conhost.exe' `
            -Argument "--headless `"$exe`" service start" -TriggerUser $env:USERNAME `
            -RestartCount 3 -RestartIntervalMinutes 1
        Write-LogConsole 'setup-opencode' "Registered logon autostart task '$autostartTaskName'"
        $changed = $true
    }
    if (-not (Test-ServiceRunning)) {
        Start-ScheduledTask -TaskName $autostartTaskName
        $deadline = (Get-Date).AddSeconds(30)
        while (-not (Test-ServiceRunning) -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 2 }
        if (-not (Test-ServiceRunning)) { throw 'OpenCode service did not start within 30 seconds' }
        Write-LogConsole 'setup-opencode' 'OpenCode background service started'
        $changed = $true
    }
    return $changed
}

$themeChanged = Invoke-CliThemeSystem
$autostartChanged = Invoke-Autostart
if ((Test-Cli) -and (Test-PathEntry) -and (Test-Config) -and (Test-Fallback) -and (Test-Key)) {
    Write-LogConsole 'setup-opencode' 'OpenCode is already set up, skipped'
    if (-not $themeChanged -and -not $autostartChanged -and -not (Invoke-AgentRules 'OpenCode')) { $global:SetupStepSkipped = $true }
    Test-FreshCommandPath 'opencode'
    return
}

if (-not (Test-Cli)) {
    # Official standalone CLI zip (Windows has no official install script)
    $arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'x64' }
    $url = "https://opencode.ai/update/api/latest/cli/opencode/opencode-windows-$arch.zip"
    $zip = Join-Path $env:TEMP "opencode-windows-$arch.zip"
    Write-LogConsole 'setup-opencode' "[1/4] Downloading OpenCode v2 ($url)"
    & curl.exe --progress-bar -L -o $zip $url
    if ($LASTEXITCODE -ne 0) { throw "OpenCode download failed: exit code $LASTEXITCODE" }
    New-Item -ItemType Directory -Force $installDir | Out-Null
    Expand-Archive $zip $installDir -Force
    Remove-Item $zip -Force -ErrorAction SilentlyContinue
    if (-not (Test-Cli)) { throw "opencode v2 not found after install: $exe" }
    Write-LogConsole 'setup-opencode' "[2/4] Installed $(& $exe --version) to $exe"
}
if (-not (Test-PathEntry)) {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    [Environment]::SetEnvironmentVariable('Path', "$installDir;$userPath", 'User')
    Test-FreshCommandPath 'opencode'
    Write-LogConsole 'setup-opencode' "Added $installDir to the User PATH (open a new terminal to use it)"
}

# 3. Default model and fallback plugin; other keys in an existing config are kept
if (-not (Test-Config)) {
    Write-LogConsole 'setup-opencode' "[3/4] Setting the default model to $model with the $plugin plugin ($configFile)"
    $config = Read-JsonFile $configFile
    if (-not $config) { $config = [pscustomobject]@{ '$schema' = 'https://opencode.ai/config.json' } }
    $config | Add-Member -NotePropertyName model -NotePropertyValue $model -Force
    if (-not (Test-PluginEntry $config)) {
        # Carry over v1 "plugin" entries, then drop the v1 key
        $plugins = @(@($config.plugins) + @($config.plugin) | Where-Object { $_ -and "$_" -notmatch '^opencode-runtime-fallback(@|$)' }) + $plugin
        $config | Add-Member -NotePropertyName plugins -NotePropertyValue $plugins -Force
        $config.PSObject.Properties.Remove('plugin')
    }
    Write-JsonFile $configFile $config
}

# 4. Global fallback chain read by the plugin; other keys in an existing file are kept
if (-not (Test-Fallback)) {
    Write-LogConsole 'setup-opencode' "[4/4] Setting the fallback models to $($fallbackModels -join ', ') ($fallbackFile)"
    $fallback = Read-JsonFile $fallbackFile
    if (-not $fallback) { $fallback = [pscustomobject]@{} }
    $fallback | Add-Member -NotePropertyName fallback_models -NotePropertyValue $fallbackModels -Force
    Write-JsonFile $fallbackFile $fallback
}

# Gemini API key: v2 reads GEMINI_API_KEY from the environment (the v1
# auth.json entry alone does not enable the google provider in v2)
if (-not $apiKey) {
    Write-LogConsole 'setup-opencode' 'Gemini API key is unavailable from Vaultwarden; free OpenCode models remain available.'
} elseif (-not (Test-Key)) {
    [Environment]::SetEnvironmentVariable('GEMINI_API_KEY', $apiKey, 'User')
    $env:GEMINI_API_KEY = $apiKey
    Write-LogConsole 'setup-opencode' 'Saved GEMINI_API_KEY to the User environment variables (open a new terminal to use it)'
}

[void](Invoke-Autostart)
Write-LogConsole 'setup-opencode' "OpenCode setup done: run 'opencode' in a new terminal (default model $model)"
[void](Invoke-AgentRules 'OpenCode')
