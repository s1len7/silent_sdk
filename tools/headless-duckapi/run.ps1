# headless-duckapi API 서버 실행 (duck.ai 무료 모델, OpenAI 호환)
$ErrorActionPreference = 'Stop'
$env:PORT = '14675'
$env:HOST = '127.0.0.1'
$log = Join-Path $PSScriptRoot 'headless-duckapi.log'
if ((Test-Path $log) -and (Get-Item $log).Length -gt 1MB) { Move-Item $log "$log.1" -Force }
node (Join-Path $PSScriptRoot 'server\api.js') *>> $log
