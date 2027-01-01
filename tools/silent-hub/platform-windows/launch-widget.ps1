# 허용 목록 기반 웹 위젯 실행기 (remote-mcp open-widget 전용 안전 진입점).
# 허용된 -Target 이름만 받아 공용 open-web-widget.ps1 또는 youtube-singleton.ps1을 호출한다.
param(
    [Parameter(Mandatory = $true)][ValidateSet('home-assistant', 'youtube')][string]$Target,
    [string]$Url = '',
    [int]$Width = 390,
    [int]$Height = 844
)

$ErrorActionPreference = 'Stop'
$trayConfig = Join-Path $PSScriptRoot '..\tray-config.json'

switch ($Target) {
    'home-assistant' {
        $script = Join-Path $PSScriptRoot '..\home-assistant\open-ha-widget.ps1'
        $params = @{ ConfigPath = $trayConfig; Width = $Width; Height = $Height }
        if ($Url) { $params.Url = $Url }
        & $script @params
    }
    'youtube' {
        $script = Join-Path $PSScriptRoot '..\youtube\youtube-singleton.ps1'
        $params = @{ Mode = 'widget'; ConfigPath = $trayConfig }
        if ($Url) { $params.Url = $Url }
        & $script @params
    }
}
