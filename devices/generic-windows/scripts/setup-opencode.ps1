# Setup the OpenCode CLI with a free default model and a runtime fallback chain.
# OpenCode v2 CLI (official standalone zip, latest) -> ~/.opencode/bin/opencode.exe
# -> ~/.config/opencode/opencode.json (model, fallback plugin)
# -> ~/.config/opencode/opencode-fallback.json (fallback models) -> Gemini API key from devices/desktop/.env
# (GEMINI_API_KEY user environment variable; skipped when empty).
# The free opencode/* models need no login. No Node.js/npm needed.
# Docs: https://opencode.ai/docs/

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
# This module lives in devices/generic-windows/scripts; the shared .env stays in devices/desktop
$envFile = Join-Path $PSScriptRoot '..\..\desktop\.env'
$configDir = "$env:USERPROFILE\.config\opencode"
$configFile = "$configDir\opencode.json"
$fallbackFile = "$configDir\opencode-fallback.json"
$installDir = "$env:USERPROFILE\.opencode\bin"
$exe = "$installDir\opencode.exe"
$model = 'opencode/deepseek-v4.1-flash-free'
$plugin = 'opencode-runtime-fallback@0.3.1'
$fallbackModels = @('opencode/mimo-v2.6-flash-free', 'opencode/nemotron-3.5-super-vl-free')
# Shared rules live with the desktop scripts (the .env above comes from the same folder)
. (Join-Path $PSScriptRoot '..\..\desktop\scripts\lib-agent-rules.ps1')

# Read KEY=VALUE lines from .env (comments and blank lines ignored, optional quotes removed)
$values = @{}
if (Test-Path $envFile) {
    foreach ($line in Get-Content $envFile -Encoding UTF8) {
        if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$') {
            $values[$Matches[1]] = $Matches[2].Trim('"', "'")
        }
    }
}
$apiKey = $values['GEMINI_API_KEY']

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
function Test-Fallback {
    $fallback = Read-JsonFile $fallbackFile
    $fallback -and (@($fallback.fallback_models) -join ',') -eq ($fallbackModels -join ',')
}
function Test-Key {
    if (-not $apiKey) { return $true }
    [Environment]::GetEnvironmentVariable('GEMINI_API_KEY', 'User') -ceq $apiKey
}

if ((Test-Cli) -and (Test-PathEntry) -and (Test-Config) -and (Test-Fallback) -and (Test-Key)) {
    Write-Host 'OpenCode is already set up, skipped'
    if (-not (Invoke-AgentRules 'OpenCode')) { $global:SetupStepSkipped = $true }
    return
}

if (-not (Test-Cli)) {
    # Official standalone CLI zip (Windows has no official install script)
    $arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'x64' }
    $url = "https://opencode.ai/update/api/latest/cli/opencode/opencode-windows-$arch.zip"
    $zip = Join-Path $env:TEMP "opencode-windows-$arch.zip"
    Write-Host "[1/4] Downloading OpenCode v2 ($url)"
    & curl.exe --progress-bar -L -o $zip $url
    if ($LASTEXITCODE -ne 0) { throw "OpenCode download failed: exit code $LASTEXITCODE" }
    New-Item -ItemType Directory -Force $installDir | Out-Null
    Expand-Archive $zip $installDir -Force
    Remove-Item $zip -Force -ErrorAction SilentlyContinue
    if (-not (Test-Cli)) { throw "opencode v2 not found after install: $exe" }
    Write-Host "[2/4] Installed $(& $exe --version) to $exe"
}
if (-not (Test-PathEntry)) {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    [Environment]::SetEnvironmentVariable('Path', "$installDir;$userPath", 'User')
    Write-Host "Added $installDir to the User PATH (open a new terminal to use it)"
}

# 3. Default model and fallback plugin; other keys in an existing config are kept
if (-not (Test-Config)) {
    Write-Host "[3/4] Setting the default model to $model with the $plugin plugin ($configFile)"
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
    Write-Host "[4/4] Setting the fallback models to $($fallbackModels -join ', ') ($fallbackFile)"
    $fallback = Read-JsonFile $fallbackFile
    if (-not $fallback) { $fallback = [pscustomobject]@{} }
    $fallback | Add-Member -NotePropertyName fallback_models -NotePropertyValue $fallbackModels -Force
    Write-JsonFile $fallbackFile $fallback
}

# Gemini API key: v2 reads GEMINI_API_KEY from the environment (the v1
# auth.json entry alone does not enable the google provider in v2)
if (-not $apiKey) {
    Write-Host "GEMINI_API_KEY is empty in $envFile. Add the key and run this step again to use Gemini."
} elseif (-not (Test-Key)) {
    [Environment]::SetEnvironmentVariable('GEMINI_API_KEY', $apiKey, 'User')
    $env:GEMINI_API_KEY = $apiKey
    Write-Host 'Saved GEMINI_API_KEY to the User environment variables (open a new terminal to use it)'
}

Write-Host "OpenCode setup done: run 'opencode' in a new terminal (default model $model)"
[void](Invoke-AgentRules 'OpenCode')
