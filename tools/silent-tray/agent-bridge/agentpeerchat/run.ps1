param(
    [string]$BotProfile = 'all',
    [string]$ConfigPath = 'config.json'
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
$envFile = Join-Path $repoRoot '.env'
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')
. (Join-Path $repoRoot 'tools\bw-session\Get-SilentSecret.ps1')

$resolvedConfig = Join-Path $PSScriptRoot $ConfigPath
if (-not (Test-Path -LiteralPath $resolvedConfig)) {
    $resolvedConfig = Join-Path $PSScriptRoot 'config.example.json'
}
$cfg = Get-Content -LiteralPath $resolvedConfig -Raw -Encoding UTF8 | ConvertFrom-Json

function Import-ProfileToken {
    param([string]$Name, $ProfileCfg)
    $envName = if ($ProfileCfg.token_env) { [string]$ProfileCfg.token_env } else { "AGENTPEERCHAT_$($Name.ToUpper())_TOKEN" }
    $token = Get-SilentSecret -Name $envName -EnvPath $envFile
    if (-not $token) {
        $legacyName = "AgentPeerChat_TOKEN_$($Name.ToUpper())"
        $token = Get-SilentSecret -Name $legacyName -EnvPath $envFile
    }
    if ($token) {
        Set-Item -Path "Env:$envName" -Value $token
        return $true
    }
    return $false
}

if ($BotProfile -eq 'all') {
    $loaded = @()
    foreach ($prop in $cfg.profiles.PSObject.Properties) {
        if (Import-ProfileToken -Name $prop.Name -ProfileCfg $prop.Value) {
            $loaded += $prop.Name
        }
        else {
            Write-LogConsole 'agentpeerchat' "no token, skipped: $($prop.Name)"
        }
    }
    if ($loaded.Count -eq 0) {
        throw 'No profile token found (env, Bitwarden bw-session, or .env).'
    }
    Write-LogConsole 'agentpeerchat' "profiles: $($loaded -join ', ')"
}
else {
    $profileCfg = $cfg.profiles.$BotProfile
    if (-not $profileCfg) {
        throw "Unknown profile: $BotProfile"
    }
    if (-not (Import-ProfileToken -Name $BotProfile -ProfileCfg $profileCfg)) {
        throw "Token for profile '$BotProfile' not found (env, Bitwarden bw-session, or .env)."
    }
}

$relayEnvName = if ($cfg.relay_token_env) { [string]$cfg.relay_token_env } else { 'RELAY_TOKEN' }
$relayToken = Get-SilentSecret -Name $relayEnvName -EnvPath $envFile
if (-not $relayToken) {
    $oarConfig = Join-Path $repoRoot 'tools\silent-tray\agent-bridge\config.json'
    if (Test-Path -LiteralPath $oarConfig) {
        $oarRaw = Get-Content -LiteralPath $oarConfig -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($oarRaw.token) {
            $relayToken = [string]$oarRaw.token
        }
    }
}
if (-not $relayToken) {
    throw "$relayEnvName not found (env, Bitwarden bw-session, .env, or agent-bridge/config.json)."
}
Set-Item -Path "Env:$relayEnvName" -Value $relayToken

Set-Location $PSScriptRoot
$python = $null
foreach ($cand in @(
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
    throw 'Python executable not found (checked Python312/313/311 and non-Store PATH).'
}
Write-LogConsole 'agentpeerchat' "starting bridge.py profile=$BotProfile"
& $python bridge.py --profile $BotProfile --config $resolvedConfig
