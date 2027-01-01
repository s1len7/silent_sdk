# 받아쓰기 버튼 이름 변화를 UIA 이벤트로 실시간 감지한다 (폴링 없음).
# 실행 시 반드시 -WindowStyle Hidden 으로 창·포커스 없이 돌린다.
param([string]$ProfileName = "pickle", [int]$Seconds = 120)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Windows.Forms
$root = [System.Windows.Automation.AutomationElement]::RootElement
$proc = Get-Process PickleWindows -ErrorAction Stop | Select-Object -First 1
$winCond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ProcessIdProperty, $proc.Id)
$win = $root.FindFirst([System.Windows.Automation.TreeScope]::Children, $winCond)
$btnCond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::AutomationIdProperty, "dictation")
$btn = $win.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $btnCond)
if (-not $btn) { Write-Output "voice button not found"; exit 1 }
$log = Join-Path $PSScriptRoot "..\..\..\..\tmp\watch-voice.log"
. (Join-Path $PSScriptRoot "..\..\..\silent-log\silent-log.ps1")
Write-LogfmtFile -Path $log -Level info -Msg "watching" -Fields @{ profile = $ProfileName; name = $btn.Current.Name }
$handler = [System.Windows.Automation.AutomationPropertyChangedEventHandler]{
    param($eventSender, $e)
    $null = $eventSender
    if ($e.Property -eq [System.Windows.Automation.AutomationElement]::NameProperty -and ($e.NewValue -match "받아쓰기" -or $e.OldValue -match "받아쓰기")) {
        Write-LogfmtFile -Path $log -Level info -Msg "name changed" -Fields @{ old = $e.OldValue; new = $e.NewValue }
    }
}
$structHandler = [System.Windows.Automation.StructureChangedEventHandler]{
    param($eventSender, $e)
    try { $n = $eventSender.Current.Name } catch { $n = "" }
    if ($n -match "받아쓰기") {
        Write-LogfmtFile -Path $log -Level info -Msg "structure changed" -Fields @{ name = $n; change = "$($e.StructureChangeType)" }
    }
}
[System.Windows.Automation.Automation]::AddStructureChangedEventHandler($win, [System.Windows.Automation.TreeScope]::Subtree, $structHandler)
[System.Windows.Automation.Automation]::AddAutomationPropertyChangedEventHandler($win, [System.Windows.Automation.TreeScope]::Subtree, $handler, [System.Windows.Automation.AutomationElement]::NameProperty)
$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = $Seconds * 1000
$timer.Add_Tick({ [System.Windows.Forms.Application]::ExitThread() })
$timer.Start()
[System.Windows.Forms.Application]::Run()
[System.Windows.Automation.Automation]::RemoveAllEventHandlers()
Write-LogfmtFile -Path $log -Level info -Msg "done"
