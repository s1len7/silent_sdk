param(
    [Parameter(Mandatory = $true)][ValidateSet('on', 'off')][string]$Mode,
    [string]$Url = 'https://www.youtube.com/watch?v=QkL6ldYlkuY&list=RDQkL6ldYlkuY&start_radio=1'
)

# YouTube 탭 싱글톤: 이미 열린 유튜브 탭이 있으면 그 탭으로 이동하고, 없을 때만 새로 연다.
# off는 유튜브 탭만 골라 닫는다. 다른 탭은 건드리지 않는다.
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes

function Find-YouTubeTab {
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $chromeCond = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ClassNameProperty, 'Chrome_WidgetWin_1')
    $windows = $root.FindAll([System.Windows.Automation.TreeScope]::Children, $chromeCond)
    foreach ($win in $windows) {
        $tabCond = New-Object System.Windows.Automation.PropertyCondition(
            [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
            [System.Windows.Automation.ControlType]::TabItem)
        $tabs = $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, $tabCond)
        foreach ($tab in $tabs) {
            if ($tab.Current.Name -match 'YouTube') {
                return @{ Window = $win; Tab = $tab }
            }
        }
    }
    return $null
}

$found = Find-YouTubeTab

if ($Mode -eq 'on') {
    if ($found) {
        $sel = $found.Tab.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern)
        $sel.Select()
        $found.Window.SetFocus()
    } else {
        Start-Process $Url
    }
} else {
    if ($found) {
        $sel = $found.Tab.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern)
        $sel.Select()
        $found.Window.SetFocus()
        Start-Sleep -Milliseconds 300
        Add-Type -AssemblyName System.Windows.Forms
        [System.Windows.Forms.SendKeys]::SendWait('^w')
    }
}
