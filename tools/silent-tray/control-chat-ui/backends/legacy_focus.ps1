<#
피클 Windows 앱 UI 자동화 워커.
사용자 세션(세션 1)에서 예약 작업으로 실행되며, 요청 JSON을 읽어 결과 JSON을 쓴다.
직접 실행: powershell -File pickle_ui.ps1 -RequestFile <요청.json>
요청: {"action":"status"|"read"|"send","text":"...","count":10,"result_file":"...","request_id":"..."} (request_id는 결과에 그대로 돌려준다)
#>
param([Parameter(Mandatory = $true)][string]$RequestFile)

$ErrorActionPreference = "Continue"
$req = Get-Content $RequestFile -Raw -Encoding UTF8 | ConvertFrom-Json
$result = @{ ok = $false; action = $req.action; request_id = $req.request_id }

function Save-Result {
    $result | ConvertTo-Json -Depth 5 | Out-File $req.result_file -Encoding utf8
}

Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class PickleWin32 {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, uint dx, uint dy, uint dwData, UIntPtr dwExtraInfo);
}
"@

function Get-PickleWindow {
    $proc = Get-Process PickleWindows -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $proc) {
        Start-Process "shell:AppsFolder\Pickle.Desktop_kjx22g8qze1fg!Main"
        for ($i = 0; $i -lt 20; $i++) {
            Start-Sleep -Milliseconds 500
            $proc = Get-Process PickleWindows -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($proc -and $proc.MainWindowHandle -ne 0) { break }
        }
    }
    if (-not $proc) { return $null }
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $cond = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ProcessIdProperty, $proc.Id)
    $win = $root.FindFirst([System.Windows.Automation.TreeScope]::Children, $cond)
    return @{ proc = $proc; win = $win }
}

function Get-ElementList($win) {
    return $win.FindAll([System.Windows.Automation.TreeScope]::Descendants,
        [System.Windows.Automation.Condition]::TrueCondition)
}

function Test-QuotaLimited($elements) {
    foreach ($el in $elements) {
        # 채팅 메시지 본문에 문구가 인용돼도 한도로 오인하지 않게 메시지 행은 제외한다.
        if ($el.Current.ClassName -eq "chat_row") { continue }
        if ($el.Current.Name -match "사용량 한도에 도달") { return $true }
    }
    return $false
}

function Invoke-ElementClick($el) {
    $r = $el.Current.BoundingRectangle
    [PickleWin32]::SetCursorPos([int]($r.X + $r.Width / 2), [int]($r.Y + $r.Height / 2)) | Out-Null
    [PickleWin32]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
    [PickleWin32]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
}

try {
    $ctx = Get-PickleWindow
    if (-not $ctx -or -not $ctx.win) {
        $result.error = "pickle window not found"
        Save-Result; exit 0
    }
    $proc = $ctx.proc; $win = $ctx.win
    $elements = Get-ElementList $win
    $quota = Test-QuotaLimited $elements
    $result.running = $true
    $result.quota_limited = $quota

    if ($req.action -eq "status") {
        $result.ok = $true
        $result.can_send = (-not $quota)
    }
    elseif ($req.action -eq "read") {
        $count = if ($req.count) { [int]$req.count } else { 10 }
        $rows = @($elements | Where-Object {
            $_.Current.ClassName -eq "chat_row" -and $_.Current.Name
        } | ForEach-Object { $_.Current.Name })
        $result.messages = @($rows | Select-Object -Last $count)
        $result.ok = $true
    }
    elseif ($req.action -eq "send") {
        if ($quota) {
            $result.error = "quota_limited"
            Save-Result; exit 0
        }
        [PickleWin32]::ShowWindow($proc.MainWindowHandle, 9) | Out-Null
        [PickleWin32]::SetForegroundWindow($proc.MainWindowHandle) | Out-Null
        Start-Sleep -Milliseconds 800
        $edit = $elements | Where-Object {
            $_.Current.ControlType.ProgrammaticName -eq "ControlType.Edit"
        } | Select-Object -First 1
        if (-not $edit) {
            $result.error = "input not found"
            Save-Result; exit 0
        }
        Invoke-ElementClick $edit
        Start-Sleep -Milliseconds 500
        $valuePattern = $null
        if ($edit.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$valuePattern)) {
            $draft = $valuePattern.Current.Value
            if ($draft -and $draft.Trim()) {
                $result.error = "input_not_empty"
                Save-Result; exit 0
            }
        }
        Set-Clipboard -Value $req.text
        [System.Windows.Forms.SendKeys]::SendWait("^v")
        Start-Sleep -Milliseconds 800
        $elements = Get-ElementList $win
        $sendBtn = $elements | Where-Object { $_.Current.AutomationId -eq "trailing" } |
            Select-Object -First 1
        if (-not $sendBtn -or -not $sendBtn.Current.IsEnabled) {
            [System.Windows.Forms.SendKeys]::SendWait("^a{DELETE}")
            $result.error = "send button disabled"
            Save-Result; exit 0
        }
        Invoke-ElementClick $sendBtn
        Start-Sleep -Seconds 5
        $elements = Get-ElementList $win
        $prefix = $req.text.Substring(0, [Math]::Min(30, $req.text.Length))
        $found = $false
        foreach ($el in $elements) {
            if ($el.Current.ClassName -eq "chat_row" -and $el.Current.Name.Contains($prefix)) {
                $found = $true
            }
        }
        $result.sent = $found
        $result.ok = $found
        if (-not $found) { $result.error = "message not verified in chat" }
    }
    else {
        $result.error = "unknown action"
    }
}
catch {
    $result.error = $_.Exception.Message
}
Save-Result
