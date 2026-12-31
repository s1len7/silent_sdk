# 유튜브 싱글톤 자동재생·일시정지·종료 공용 모듈 (PhoneBox·silent-tray 공용).
# play: 이미 열린 유튜브 탭이 있으면 미디어 세션(SMTC)으로 재생한다.
#       탭으로 이동하지 않아 포커스를 뺏지 않는다. 탭이 없을 때만 설정
#       URL을 새로 연다 (탭이 겹치지 않는 싱글톤). 자동재생은 URL의
#       재생목록·라디오 파라미터가 담당한다.
# pause: Windows 미디어 세션(SMTC)으로 일시정지한다. 포커스를 뺏지 않는다.
#        세션이 없으면 유튜브 탭으로 이동해 'k' 키로 일시정지한다.
# on: play와 같다 (PhoneBox 레거시 모드명). off: 유튜브 탭만 골라 닫는다.
param(
    [Parameter(Mandatory = $true)][ValidateSet('play', 'pause', 'on', 'off', 'find', 'widget', 'toggle', 'next', 'prev', 'stop', 'volume-up', 'volume-down', 'mute')][string]$Mode,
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


function Send-MediaKey([int]$Vk) {
    Add-Type -Namespace SilentTray -Name MediaKey -MemberDefinition '[DllImport("user32.dll")] public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, System.UIntPtr dwExtraInfo);'
    [SilentTray.MediaKey]::keybd_event([byte]$Vk, 0, 0, [System.UIntPtr]::Zero)
    [SilentTray.MediaKey]::keybd_event([byte]$Vk, 0, 2, [System.UIntPtr]::Zero)
}
$mediaKeys = @{ 'next' = 0xB0; 'prev' = 0xB1; 'stop' = 0xB2; 'volume-up' = 0xAF; 'volume-down' = 0xAE; 'mute' = 0xAD }
if ($mediaKeys.ContainsKey($Mode)) { Send-MediaKey $mediaKeys[$Mode]; Write-Output "youtube: $Mode media key sent"; return }
if ($Mode -eq 'toggle') {
    $found = Find-YouTubeTab
    if (-not $found) { $Mode = 'play' }
    else {
        $playing = $false
        try { $session = Get-MediaSession; if ($session) { $playing = ($session.GetPlaybackInfo().PlaybackStatus -eq 'Playing') } } catch { $null = $_ }
        $Mode = if ($playing) { 'pause' } else { 'play' }
    }
}

if ($Mode -eq 'find') {
    $found = Find-YouTubeTab
    if ($found) { Select-YouTubeTab $found }
    return
}
if ($Mode -eq 'widget') {
    $helper = Join-Path $PSScriptRoot '..\platform-windows\open-web-widget.ps1'
    & $helper -Url $Url -TitlePattern 'YouTube' -MatchTab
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
