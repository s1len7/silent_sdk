param(
    [string]$BotProfile = 'relay',
    [string]$ConfigPath = 'config.json'
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$envFile = Join-Path $repoRoot '.env'
. (Join-Path $repoRoot 'tools\bw-session\Get-SilentSecret.ps1')

$resolvedConfig = Join-Path $PSScriptRoot $ConfigPath
if (-not (Test-Path -LiteralPath $resolvedConfig)) {
    $resolvedConfig = Join-Path $PSScriptRoot 'config.example.json'
}
$cfg = Get-Content -LiteralPath $resolvedConfig -Raw -Encoding UTF8 | ConvertFrom-Json
$profileCfg = $cfg.profiles.$BotProfile
if (-not $profileCfg) {
    throw "Unknown profile: $BotProfile"
}

$pcEnvName = if ($profileCfg.token_env) { [string]$profileCfg.token_env } else { "AGENTPEERCHAT_$($BotProfile.ToUpper())_TOKEN" }
$pcToken = Get-SilentSecret -Name $pcEnvName -EnvPath $envFile
if (-not $pcToken) {
    $legacyName = "AgentPeerChat_TOKEN_$($BotProfile.ToUpper())"
    $pcToken = Get-SilentSecret -Name $legacyName -EnvPath $envFile
}
if (-not $pcToken) {
    throw "$pcEnvName not found (env, Bitwarden bw-session, or .env)."
}
Set-Item -Path "Env:$pcEnvName" -Value $pcToken

$relayEnvName = if ($cfg.relay_token_env) { [string]$cfg.relay_token_env } else { 'RELAY_TOKEN' }
$relayToken = Get-SilentSecret -Name $relayEnvName -EnvPath $envFile
if (-not $relayToken) {
    $oarConfig = Join-Path $repoRoot 'tools\open-agent-relay\config.json'
    if (Test-Path -LiteralPath $oarConfig) {
        $oarRaw = Get-Content -LiteralPath $oarConfig -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($oarRaw.token) {
            $relayToken = [string]$oarRaw.token
        }
    }
}
if (-not $relayToken) {
    throw "$relayEnvName not found (env, Bitwarden bw-session, .env, or open-agent-relay/config.json)."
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
& $python bridge.py --profile $BotProfile --config $resolvedConfig
