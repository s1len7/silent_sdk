# Discord 브리지 실행: Get-SilentSecret.ps1로 프로필 토큰과 Relay 토큰을
# 불러온 뒤 bridge.py를 실행한다. 토큰 값은 출력하지 않는다.
param(
    [string]$BotProfile = 'all',
    [string]$ConfigPath = 'config.json',
    [string]$LogPath = '',
    [switch]$CheckConfig
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Write-BridgeLog {
    param([string]$Message)
    $stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss.fff'
    Write-Host "$stamp [silent_sdk][discord] $Message"
}

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$envFile = Join-Path $repoRoot '.env'
. (Join-Path $repoRoot 'tools\bw-session\Get-SilentSecret.ps1')

$resolvedConfig = if ([System.IO.Path]::IsPathRooted($ConfigPath)) {
    $ConfigPath
}
else {
    Join-Path $PSScriptRoot $ConfigPath
}
if (-not (Test-Path -LiteralPath $resolvedConfig)) {
    if ($PSBoundParameters.ContainsKey('ConfigPath')) {
        throw "Config file not found: $resolvedConfig"
    }
    $resolvedConfig = Join-Path $PSScriptRoot 'config.example.json'
    Write-BridgeLog "config.json not found, using config.example.json (allowlist is empty, nobody is answered)"
}
$cfg = Get-Content -LiteralPath $resolvedConfig -Raw -Encoding UTF8 | ConvertFrom-Json

function Import-ProfileToken {
    param([string]$Name, $ProfileCfg)
    $envName = if ($ProfileCfg.token_env) { [string]$ProfileCfg.token_env } else { "DISCORD_$($Name.ToUpper())_TOKEN" }
    $token = Get-SilentSecret -Name $envName -EnvPath $envFile
    if ($token) {
        Set-Item -Path "Env:$envName" -Value $token
        return $true
    }
    return $false
}

if ($CheckConfig) {
    Write-BridgeLog 'check config only: secrets are not loaded, token presence is env-only'
}
elseif ($BotProfile -eq 'all') {
    $loaded = @()
    foreach ($prop in $cfg.profiles.PSObject.Properties) {
        if (Import-ProfileToken -Name $prop.Name -ProfileCfg $prop.Value) {
            $loaded += $prop.Name
        }
        else {
            Write-BridgeLog "no token, skipped: $($prop.Name)"
        }
    }
    if ($loaded.Count -eq 0 -and -not $CheckConfig) {
        throw 'No profile token found (env, Bitwarden bw-session, or .env).'
    }
    Write-BridgeLog "profiles: $($loaded -join ', ')"
}
else {
    $profileCfg = $cfg.profiles.$BotProfile
    if (-not $profileCfg) {
        throw "Unknown profile: $BotProfile"
    }
    if (-not (Import-ProfileToken -Name $BotProfile -ProfileCfg $profileCfg) -and -not $CheckConfig) {
        throw "Token for profile '$BotProfile' not found (env, Bitwarden bw-session, or .env)."
    }
}

$relayEnvName = if ($cfg.relay_token_env) { [string]$cfg.relay_token_env } else { 'RELAY_TOKEN' }
$relayToken = if ($CheckConfig) { $null } else { Get-SilentSecret -Name $relayEnvName -EnvPath $envFile }
if (-not $relayToken) {
    $oarConfig = Join-Path $repoRoot 'tools\open-agent-relay\config.json'
    if (Test-Path -LiteralPath $oarConfig) {
        $oarRaw = Get-Content -LiteralPath $oarConfig -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($oarRaw.token) {
            $relayToken = [string]$oarRaw.token
        }
    }
}
if (-not $relayToken -and -not $CheckConfig) {
    throw "$relayEnvName not found (env, Bitwarden bw-session, .env, or open-agent-relay/config.json)."
}
if ($relayToken) {
    Set-Item -Path "Env:$relayEnvName" -Value $relayToken
}

Set-Location $PSScriptRoot
$python = $null
foreach ($cand in @(
    (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python315\python.exe'),
    (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python314\python.exe'),
    (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'),
    (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'),
    (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe')
)) {
    if (Test-Path -LiteralPath $cand) {
        $python = $cand
        break
    }
}
if (-not $python) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source -notlike '*WindowsApps*') {
        $python = $cmd.Source
    }
}
if (-not $python) {
    throw 'Python executable not found (checked Python315/314/312/313/311 and non-Store PATH).'
}
if ($CheckConfig) {
    & $python bridge.py --check-config --config $resolvedConfig
}
else {
    $bridgeArgs = @('bridge.py', '--profile', $BotProfile, '--config', $resolvedConfig)
    if ($LogPath) {
        $bridgeArgs += @('--log-file', $LogPath)
    }
    & $python @bridgeArgs
}
exit $LASTEXITCODE
