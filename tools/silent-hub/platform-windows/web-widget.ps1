# 공용 싱글톤 웹 위젯 창 도우미 (Chrome --app= 창·탭 탐색과 포커스 이동).
# open-web-widget.ps1(실행기)와 youtube/youtube-singleton.ps1(유튜브 제어)이
# dot-source로 함께 쓰는 단일 구현이다. Chrome_WidgetWin_1 창과 탭을 제목으로
# 찾는 코드를 두 스크립트에 각각 두면 판정이 어긋나므로 여기에만 둔다.
function Find-WebWidgetWindow {
    param(
        [Parameter(Mandatory = $true)][string]$TitlePattern,
        [switch]$IncludeTab
    )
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
        # --app= 위젯 창은 TabItem이 없으므로 창 제목으로 함께 판정한다.
        if ($win.Current.Name -match $TitlePattern) {
            return @{ Window = $win; Tab = $null }
        }
    }
    return $null
}

function Select-WebWidgetWindow {
    param(
        [Parameter(Mandatory = $true)]$Found
    )
    if ($Found.Tab) {
        $sel = $Found.Tab.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern)
        $sel.Select()
    }
    try { $Found.Window.SetFocus() } catch { $null = $_ } # headless-ok: user-invoked widget focus
}
