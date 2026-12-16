# Setup the OpenCode CLI with a free default model and a runtime fallback chain.
# OpenCode CLI (npm, latest) -> ~/.config/opencode/opencode.json (model, fallback plugin)
# -> ~/.config/opencode/opencode-fallback.json (fallback models) -> Gemini API key from devices/desktop/.env
# (GEMINI_API_KEY; skipped when empty). The free opencode/* models need no login.
# Node.js is NOT installed here: run the setup-nodejs.ps1 step first (every
# Windows device entry point does). This step only checks that npm is usable.
# Docs: https://opencode.ai/docs/

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
# This module lives in devices/generic-windows/scripts; the shared .env stays in devices/desktop
$envFile = Join-Path $PSScriptRoot '..\..\desktop\.env'
$configDir = "$env:USERPROFILE\.config\opencode"
$configFile = "$configDir\opencode.json"
$fallbackFile = "$configDir\opencode-fallback.json"
# Credentials saved by "opencode auth login"
$authFile = "$env:USERPROFILE\.local\share\opencode\auth.json"
$model = 'opencode/deepseek-v4.1-flash-free'
$plugin = 'opencode-runtime-fallback@0.3.0'
$fallbackModels = @('opencode/glm-5.3-flash-free', 'opencode/beam-free')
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

# Node.js (machine-wide or per-user install) and npm global bin in this session
# too (a fresh install only updates PATH for new processes)
foreach ($dir in "$env:ProgramFiles\nodejs", "$env:LOCALAPPDATA\Programs\nodejs", "$env:APPDATA\npm") {
    if (($env:Path -split ';') -notcontains $dir) { $env:Path = "$dir;$env:Path" }
}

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

# OpenCode v1 loads plugins from "plugin"; any version of the fallback plugin counts
function Test-PluginEntry($config) {
    foreach ($entry in @($config.plugin)) { if ("$entry" -match '^opencode-runtime-fallback(@|$)') { return $true } }
    $false
}

function Test-Cli { [bool](Get-Command opencode -ErrorAction SilentlyContinue) }
function Test-Config {
    $config = Read-JsonFile $configFile
    $config -and $config.model -eq $model -and (Test-PluginEntry $config)
}
function Test-Fallback {
    $fallback = Read-JsonFile $fallbackFile
    $fallback -and (@($fallback.fallback_models) -join ',') -eq ($fallbackModels -join ',')
}
function Test-Key {
    if (-not $apiKey) { return $true }
    $auth = Read-JsonFile $authFile
    $auth -and $auth.google.key -ceq $apiKey
}

if ((Test-Cli) -and (Test-Config) -and (Test-Fallback) -and (Test-Key)) {
    # OpenCode is updated with: npm i -g --allow-scripts=opencode-ai opencode-ai@latest
    Write-Host 'OpenCode is already set up, skipped'
    if (-not (Invoke-AgentRules 'OpenCode')) { $global:SetupStepSkipped = $true }
    return
}

if (-not (Test-Cli)) {
    # 1. Node.js must already be installed by the setup-nodejs.ps1 step
    $npmCmd = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if (-not $npmCmd) { throw 'npm not found. Run setup-nodejs.ps1 first to install Node.js' }
    $nodeMajor = 0
    try { $nodeMajor = [int](((& node --version) -join '').Trim().TrimStart('v') -split '\.')[0] }
    catch { Write-Verbose "node exists but does not run: $($_.Exception.Message)" }
    if ($nodeMajor -lt 22) { throw "Node.js 22 or newer is required, found major version $nodeMajor. Run setup-nodejs.ps1 first" }
    Write-Host "[1/4] Node.js $(& node --version) found"

    # 2. OpenCode CLI (latest); its install script fetches the platform binary, so it must be allowed
    Write-Host '[2/4] Installing the OpenCode CLI (npm, latest)'
    & npm install -g --allow-scripts=opencode-ai opencode-ai@latest --loglevel error --logs-dir $logDir
    if ($LASTEXITCODE -ne 0) { throw "npm install opencode-ai failed: exit code $LASTEXITCODE" }
    if (-not (Test-Cli)) { throw "opencode not found after install (npm global bin: $env:APPDATA\npm)" }
    & opencode --version
}

# 3. Default model and fallback plugin; other keys in an existing config are kept
if (-not (Test-Config)) {
    Write-Host "[3/4] Setting the default model to $model with the $plugin plugin ($configFile)"
    $config = Read-JsonFile $configFile
    if (-not $config) { $config = [pscustomobject]@{ '$schema' = 'https://opencode.ai/config.json' } }
    $config | Add-Member -NotePropertyName model -NotePropertyValue $model -Force
    if (-not (Test-PluginEntry $config)) {
        $plugins = @(@($config.plugin) | Where-Object { $_ }) + $plugin
        $config | Add-Member -NotePropertyName plugin -NotePropertyValue $plugins -Force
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

# Gemini API key, saved the way "opencode auth login" does; written directly because piping it
#    from PowerShell 5.1 prepends a BOM to the key. Other saved credentials are kept.
if (-not $apiKey) {
    Write-Host "GEMINI_API_KEY is empty in $envFile. Add the key and run this step again to use Gemini."
} elseif (-not (Test-Key)) {
    Write-Host "Saving the Gemini API key ($authFile)"
    $auth = Read-JsonFile $authFile
    if (-not $auth) { $auth = [pscustomobject]@{} }
    $auth | Add-Member -NotePropertyName google -NotePropertyValue ([pscustomobject]@{ type = 'api'; key = $apiKey }) -Force
    Write-JsonFile $authFile $auth
}

Write-Host "OpenCode setup done: run 'opencode' in a new terminal (default model $model)"
[void](Invoke-AgentRules 'OpenCode')
