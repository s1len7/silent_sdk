# Home Assistant 세로 위젯 창 실행기.
# URL 우선순위: -Url 인자 > -ConfigPath JSON의 homeAssistant.url > HOME_ASSISTANT_URL 환경변수.
param(
    [string]$Url = '',
    [string]$ConfigPath = '',
    [string]$TitlePattern = 'Home Assistant',
    [int]$Width = 420,
    [int]$Height = 760
)

$ErrorActionPreference = 'Stop'

if (-not $Url -and $ConfigPath) {
    try {
        $cfg = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($cfg.homeAssistant -and $cfg.homeAssistant.url) {
            $Url = [string]$cfg.homeAssistant.url
        }
    } catch { $null = $_ }
}
if (-not $Url) {
    $Url = [string]$env:HOME_ASSISTANT_URL
}
if (-not $Url) {
    throw 'Home Assistant URL is required (-Url, config homeAssistant.url, or HOME_ASSISTANT_URL)'
}

$helper = Join-Path $PSScriptRoot '..\platform-windows\open-web-widget.ps1'
& $helper -Url $Url -TitlePattern $TitlePattern -Width $Width -Height $Height
