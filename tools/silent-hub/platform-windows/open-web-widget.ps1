# 공용 싱글톤 웹 위젯 창 실행기 (Chrome --app= 모드).
# 같은 제목 패턴의 위젯 창(또는 -MatchTab 지정 시 일반 탭)이 이미 열려 있으면 포커스만 옮기고,
# 없으면 주소창·탭 없는 세로 폰 화면 비율(기본 420x760)의 Chrome 앱 창을 새로 연다.
# 웹 위젯(YouTube·Home Assistant) 창을 여는 모든 경로가 거치는 단일 실행기다.
param(
    [Parameter(Mandatory = $true)][string]$Url,
    [Parameter(Mandatory = $true)][string]$TitlePattern,
    [int]$Width = 420,
    [int]$Height = 760,
    [switch]$MatchTab
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'web-widget.ps1')

$existing = Find-WebWidgetWindow -TitlePattern $TitlePattern -IncludeTab:$MatchTab
if ($existing) {
    Select-WebWidgetWindow -Found $existing
    Write-Output "widget: focused existing window ($TitlePattern)"
    return
}

$chrome = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $chrome) {
    throw 'Chrome executable not found'
}

Start-Process -FilePath $chrome -ArgumentList "--app=$Url", "--window-size=$Width,$Height"
Write-Output "widget: opened app window ($TitlePattern, ${Width}x${Height})"
