# 디스코드 봇 추가 자동화: 클립보드 토큰 저장 -> 프로필 등록 -> 이름 변경 -> 초대 링크
# 사용법: 포털에서 앱 생성, Public Bot 끄기, Message Content Intent 켜기,
#         Reset Token 후 Copy, 그다음 이 스크립트 실행
[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSAvoidUsingPositionalParameters', '', Justification = 'bw CLI positional args')]
param(
    [Parameter(Mandatory = $true)][string]$Name,
    [Parameter(Mandatory = $true)][string]$ApplicationId
)
$ErrorActionPreference = 'Continue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
. (Join-Path $root 'tools\silent-log\silent-log.ps1')
. (Join-Path $root 'devices\_shared\lib-python.ps1')
$tokenEnv = "DISCORD_$($Name.ToUpper())_TOKEN"

& (Join-Path $root 'tools\bw-session\set-secret-from-clipboard.ps1') -Name $tokenEnv
if ($LASTEXITCODE -ne 0) { throw 'token save failed' }

. (Join-Path $root 'tools\bw-session\bw-session.ps1')
Get-BwSession | Out-Null
$env:DISCORD_BOT_TOKEN_TMP = (& bw get password $tokenEnv 2>$null | Out-String).Trim()
try {
    $python = Resolve-PythonExe
    if (-not $python) { throw 'Python executable not found (checked .venv, installed Python, py -3, python3/python on PATH without WindowsApps).' }
    $pyExe = $python.Exe
    $pyArgs = @($python.Args)
    & $pyExe @pyArgs (Join-Path $PSScriptRoot 'add_bot.py') $Name $ApplicationId
} finally {
    Remove-Item Env:DISCORD_BOT_TOKEN_TMP -ErrorAction SilentlyContinue
}
Write-LogConsole 'discord' 'next: open the invite link, approve, then restart the discord-agent-bridge task'
