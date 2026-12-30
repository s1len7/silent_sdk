# 공용 싱글톤 웹 위젯 창 실행기 (Chrome --app= 모드).
# 같은 제목 패턴의 위젯 창(또는 -MatchTab 지정 시 일반 탭)이 이미 열려 있으면 포커스만 옮기고,
# 없으면 주소창·탭 없는 세로 폰 화면 비율(기본 420x760)의 Chrome 앱 창을 새로 연다.
param(
    [Parameter(Mandatory = $true)][string]$Url,
    [Parameter(Mandatory = $true)][string]$TitlePattern,
    [int]$Width = 420,
    [int]$Height = 760,
    [switch]$MatchTab
)

$ErrorActionPreference = 'Stop'

function Find-WidgetWindow([switch]$IncludeTab) {
    Add-Type -AssemblyName UIAutomationClient
    Add-Type -AssemblyName UIAutomationTypes
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $chromeCond = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ClassNameProperty, 'Chrome_WidgetWin_1')
    $tabCond = $null
    if ($IncludeTab) {
        $tabCond = New-Object System.Windows.Automation.PropertyCondition(
            [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
            [System.Windows.Automation.ControlType]::TabItem)
    }
    foreach ($win in $root.FindAll([System.Windows.Automation.TreeScope]::Children, $chromeCond)) {
        if ($IncludeTab) {
            foreach ($tab in $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, $tabCond)) {
                if ($tab.Current.Name -match $TitlePattern) {
                    return @{ Window = $win; Tab = $tab }
                }
            }
        }
        if ($win.Current.Name -match $TitlePattern) {
            return @{ Window = $win; Tab = $null }
        }
    }
    return $null
}

$existing = Find-WidgetWindow -IncludeTab:$MatchTab
if ($existing) {
    if ($existing.Tab) {
        $sel = $existing.Tab.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern)
        $sel.Select()
    }
    try { $existing.Window.SetFocus() } catch { $null = $_ } # headless-ok: user-invoked widget focus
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
