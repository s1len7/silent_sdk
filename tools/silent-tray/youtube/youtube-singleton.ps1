# 유튜브 싱글톤 자동재생·일시정지·종료 공용 모듈 (PhoneBox·silent-tray 공용).
# play: 이미 열린 유튜브 탭이 있으면 미디어 세션(SMTC)으로 재생한다.
#       탭으로 이동하지 않아 포커스를 뺏지 않는다. 탭이 없을 때만 설정
#       URL을 새로 연다 (탭이 겹치지 않는 싱글톤). 자동재생은 URL의
#       재생목록·라디오 파라미터가 담당한다.
# pause: Windows 미디어 세션(SMTC)으로 일시정지한다. 포커스를 뺏지 않는다.
#        세션이 없으면 유튜브 탭으로 이동해 'k' 키로 일시정지한다.
# on: play와 같다 (PhoneBox 레거시 모드명). off: 유튜브 탭만 골라 닫는다.
param(
    [Parameter(Mandatory = $true)][ValidateSet('play', 'pause', 'on', 'off', 'find', 'widget')][string]$Mode,
    [string]$Url = '',
    [string]$ConfigPath = ''
)

$ErrorActionPreference = 'Stop'

# URL은 -ConfigPath 설정 파일의 youtube.url에서 읽고, 없으면 기본값을 쓴다.
if (-not $Url) {
    $Url = 'https://www.youtube.com/watch?v=QkL6ldYlkuY&list=RDQkL6ldYlkuY&start_radio=1'
    try {
        if (-not $ConfigPath) { throw 'no config path' }
        $cfg = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($cfg.youtube -and $cfg.youtube.url) { $Url = [string]$cfg.youtube.url }
    } catch { $null = $_ }
}

function Find-YouTubeTab {
    Add-Type -AssemblyName UIAutomationClient
    Add-Type -AssemblyName UIAutomationTypes
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $chromeCond = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ClassNameProperty, 'Chrome_WidgetWin_1')
    $tabCond = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::TabItem)
    foreach ($win in $root.FindAll([System.Windows.Automation.TreeScope]::Children, $chromeCond)) {
        foreach ($tab in $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, $tabCond)) {
            if ($tab.Current.Name -match 'YouTube') {
                return @{ Window = $win; Tab = $tab; IsWidget = $false }
            }
        }
        # --app= 위젯 창은 TabItem이 없으므로 창 제목으로 함께 판정한다.
        if ($win.Current.Name -match 'YouTube') {
            return @{ Window = $win; Tab = $null; IsWidget = $true }
        }
    }
    return $null
}

function Select-YouTubeTab($found) {
    if ($found.Tab) {
        $sel = $found.Tab.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern)
        $sel.Select()
    }
    try { $found.Window.SetFocus() } catch { $null = $_ }
}

# WinRT 비동기 결과를 PowerShell에서 기다리는 도우미
function Wait-WinRt($operation, [type]$resultType) {
    Add-Type -AssemblyName System.Runtime.WindowsRuntime
    $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() |
        Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
            $_.GetParameters()[0].ParameterType.Name -like 'IAsyncOperation*' } |
        Select-Object -First 1
    $task = $asTask.MakeGenericMethod($resultType).Invoke($null, @($operation))
    $task.Wait()
    return $task.Result
}

function Get-MediaSession {
    [void][Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
    $manager = Wait-WinRt ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) `
        ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
    return $manager.GetCurrentSession()
}

if ($Mode -eq 'find') {
    $found = Find-YouTubeTab
    if ($found) { Select-YouTubeTab $found }
    return
}
if ($Mode -eq 'widget') {
    $existing = Find-YouTubeTab
    if ($existing) {
        Select-YouTubeTab $existing
        Write-Output 'youtube: focused existing window/tab (singleton)'
        return
    }
    # 전용 위젯 창: 주소창·탭 없는 작은 Chrome 앱 창으로 연다.
    $chrome = @(
        "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
        "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
        "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
    ) | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($chrome) {
        Start-Process $chrome -ArgumentList "--app=$Url", '--window-size=480,320'
    }
    return
}
if ($Mode -eq 'play' -or $Mode -eq 'on') {
    $found = Find-YouTubeTab
    if ($found) {
        $played = $false
        try {
            $session = Get-MediaSession
            if ($session) {
                if ($session.GetPlaybackInfo().PlaybackStatus -eq 'Playing') {
                    $played = $true
                } else {
                    $played = Wait-WinRt ($session.TryPlayAsync()) ([bool])
                }
            }
        } catch { $null = $_ }
        if ($played) {
            Write-Output 'youtube: playing via media session (singleton)'
        } else {
            Write-Output 'youtube: existing tab, no media session to play'
        }
    } else {
        Start-Process $Url
        Write-Output 'youtube: opened new tab (autoplay url)'
    }
} elseif ($Mode -eq 'off') {
    $found = Find-YouTubeTab
    if ($found) {
        Select-YouTubeTab $found
        Start-Sleep -Milliseconds 300
        Add-Type -AssemblyName System.Windows.Forms
        [System.Windows.Forms.SendKeys]::SendWait('^w')
        Write-Output 'youtube: tab closed'
    } else {
        Write-Output 'youtube: no tab to close'
    }
} else {
    $paused = $false
    try {
        $session = Get-MediaSession
        if ($session) {
            $paused = Wait-WinRt ($session.TryPauseAsync()) ([bool])
        }
    } catch { $null = $_ }
    if ($paused) {
        Write-Output 'youtube: paused via media session'
    } else {
        $found = Find-YouTubeTab
        if ($found) {
            Select-YouTubeTab $found
            Start-Sleep -Milliseconds 300
            Add-Type -AssemblyName System.Windows.Forms
            [System.Windows.Forms.SendKeys]::SendWait('k')
            Write-Output 'youtube: paused via k key'
        } else {
            Write-Output 'youtube: no tab or media session to pause'
        }
    }
}
