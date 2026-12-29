# 에이전트용 Discord 전송: 프로필 토큰을 불러 send.py를 실행한다.
# 예: powershell -File send.ps1 -Profile junie -Channel <id> -Mention kilo "내용"
param(
    [Parameter(Mandatory)][Alias('Profile')][string]$BotProfile,
    [Parameter(Mandatory)][string]$Channel,
    [string[]]$Mention = @(),
    [Parameter(Mandatory, Position = 0)][string]$Text
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
. (Join-Path $repoRoot 'tools\bw-session\Get-SilentSecret.ps1')
$cfg = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'config.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$profileCfg = $cfg.profiles.$BotProfile
if (-not $profileCfg) { throw "Unknown profile: $BotProfile" }
$envName = if ($profileCfg.token_env) { [string]$profileCfg.token_env } else { "DISCORD_$($BotProfile.ToUpper())_TOKEN" }
if (-not (Get-Item -Path "Env:$envName" -ErrorAction SilentlyContinue)) {
    $token = Get-SilentSecret -Name $envName -EnvPath (Join-Path $repoRoot '.env')
    if (-not $token) { throw "Token for profile '$BotProfile' not found." }
    Set-Item -Path "Env:$envName" -Value $token
}
$python = (Get-Command py -ErrorAction SilentlyContinue).Source
$sendArgs = @((Join-Path $PSScriptRoot 'send.py'), '--profile', $BotProfile, '--channel', $Channel)
foreach ($m in $Mention) { $sendArgs += @('--mention', $m) }
$sendArgs += $Text
if ($python) { & $python -3 @sendArgs } else { & python @sendArgs }
exit $LASTEXITCODE
