# 유튜브 광고 스킵 감시 (silent-tray 서브기능).
# 비방해 원칙: UIAutomation InvokePattern 클릭은 Chromium 창을 전면으로
# 끌어올려 키보드 포커스를 뺏으므로 배경 창에는 쓰지 않는다. 클릭 후
# 포커스를 되돌리는 것도 포커스를 두 번 바꾸는 것이라 하지 않는다.
# - 이어서 시청 프롬프트: 예 버튼을 누르지 않고 미디어 세션(SMTC) 재생으로
#   이어서 재생한다. 포커스가 바뀌지 않는다.
# - 비활성 탭 광고 일시정지: 유튜브 창이 없어도 미디어 세션을 본다.
#   본영상 제목과 다르고 길이가 짧은 경우, 또는 광고 소재 형식 제목인
#   경우에만 광고로 판정해 재개한다. 본영상을 일부러 멈춘 경우는
#   제목이 본영상과 같아 재개하지 않는다.
# - 광고 건너뛰기: 미디어 세션에 대체 수단이 없어, 유튜브 창이 이미
#   전면일 때만 InvokePattern으로 누른다. 배경이면 누르지 않는다.
# -Once: 한 번만 검사하고 종료한다 (검증용). 설정은 tray-config.json의
# youtube.adSkip { enabled, pollSeconds }에서 읽는다. 이어서 시청 프롬프트
# 자동 재생은 youtube.resumePrompt.enabled 로 켜고 끈다 (기본 켜짐).
# 재시도 간격은 youtube.resumePrompt.retrySeconds (기본 10초).
# 광고 판정은 youtube.resumePrompt.adMaxDurationSeconds (기본 180초)와
# youtube.resumePrompt.adTitlePatterns (광고 소재 형식 제목 정규식 배열).
param(
    [string]$ConfigPath = '',
    [switch]$Once
)

$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $scriptDir))
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')
if (-not $ConfigPath) { $ConfigPath = Join-Path $scriptDir '..\silent-tray\tray-config.json' }
$logPath = Join-Path $scriptDir 'youtube-ad-skip.log'

function Write-WatcherLog([string]$Msg, [string]$Level = 'info') {
    Write-LogConsole 'silent-tray' $(if ($Level -eq 'info') { $Msg } else { "$($Level.ToUpperInvariant()) $Msg" })
    try { Write-LogfmtFile $logPath $Level $Msg @{} } catch { $null = $_ }
}

# Config cache keyed by mtime+length: the loop used to re-read and
# re-parse tray-config.json twice per poll (once in the scan, once
# for the sleep interval).
$script:cfgCache = $null
$script:cfgCacheKey = ''
function Get-AdSkipConfig {
    try {
        $file = Get-Item -LiteralPath $ConfigPath -ErrorAction Stop
        $key = "$($file.LastWriteTimeUtc.Ticks)-$($file.Length)"
        if ($script:cfgCacheKey -eq $key -and $null -ne $script:cfgCache) {
            return $script:cfgCache
        }
    } catch { $null = $_ }
    $cfg = @{
        pollSeconds = 1; resumePrompt = $true; resumeRetrySeconds = 10
        adMaxDurationSeconds = 180
        # Ad creative titles carry production specs (duration and
        # resolution) that a main video title does not.
        adTitlePatterns = @('\b\d+s\b.*\b\d{3,4}x\d{3,4}\b')
    }
    try {
        $json = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($json.youtube -and $json.youtube.adSkip -and $json.youtube.adSkip.pollSeconds) {
            $cfg.pollSeconds = [Math]::Max(1, [int]$json.youtube.adSkip.pollSeconds)
        }
        if ($json.youtube -and $json.youtube.resumePrompt -and $null -ne $json.youtube.resumePrompt.enabled) {
            $cfg.resumePrompt = [bool]$json.youtube.resumePrompt.enabled
        }
        if ($json.youtube -and $json.youtube.resumePrompt -and $json.youtube.resumePrompt.retrySeconds) {
            $cfg.resumeRetrySeconds = [Math]::Max(1, [int]$json.youtube.resumePrompt.retrySeconds)
        }
        if ($json.youtube -and $json.youtube.resumePrompt -and $json.youtube.resumePrompt.adMaxDurationSeconds) {
            $cfg.adMaxDurationSeconds = [Math]::Max(1, [int]$json.youtube.resumePrompt.adMaxDurationSeconds)
        }
        if ($json.youtube -and $json.youtube.resumePrompt -and $json.youtube.resumePrompt.adTitlePatterns) {
            $cfg.adTitlePatterns = @($json.youtube.resumePrompt.adTitlePatterns | ForEach-Object { [string]$_ })
        }
    } catch { $null = $_ }
    $script:cfgCache = $cfg
    try {
        $file = Get-Item -LiteralPath $ConfigPath -ErrorAction Stop
        $script:cfgCacheKey = "$($file.LastWriteTimeUtc.Ticks)-$($file.Length)"
    } catch { $script:cfgCacheKey = '' }
    return $cfg
}

# 싱글톤: 파일 잠금 (트레이와 같은 방식, 세션 범위 뮤텍스 금지)
if (-not $Once) {
    try {
        $script:lock = [System.IO.File]::Open(
            (Join-Path $scriptDir 'youtube-ad-skip.lock'),
            [System.IO.FileMode]::OpenOrCreate,
            [System.IO.FileAccess]::ReadWrite,
            [System.IO.FileShare]::None)
    } catch [System.IO.IOException] {
        Write-LogConsole 'silent-tray' 'youtube ad-skip watcher already running, exiting'
        return
    }
}

Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$skipNames = @('건너뛰기', '광고 건너뛰기', 'Skip ad', 'Skip Ads', 'Skip')
# 이어서 시청 프롬프트 문구. 이 문구가 있을 때만 미디어 세션 재생을 시도한다.
$resumeTextPattern = '이어서 시청하시겠어요|Video paused\. Continue watching|Continue watching\?'

# 전면 창 확인 전용. 포커스를 바꾸는 API는 쓰지 않는다.
if (-not ('ForegroundCheck' -as [type])) {
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public static class ForegroundCheck {
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  private delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
  [DllImport("user32.dll")] private static extern bool EnumWindows(EnumProc proc, IntPtr lParam);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)]
  private static extern int GetWindowText(IntPtr hWnd, StringBuilder text, int count);
  [DllImport("user32.dll")] private static extern bool IsWindowVisible(IntPtr hWnd);
  // Native title search: UIA enumeration of every top-level window
  // each poll cost more than the rest of the watcher combined.
  public static IntPtr FindYouTubeWindow() {
    IntPtr found = IntPtr.Zero;
    EnumWindows(delegate(IntPtr hWnd, IntPtr lParam) {
      if (!IsWindowVisible(hWnd)) return true;
      StringBuilder sb = new StringBuilder(512);
      GetWindowText(hWnd, sb, sb.Capacity);
      string title = sb.ToString();
      if (title.EndsWith("YouTube - Chrome")) { found = hWnd; return false; }
      return true;
    }, IntPtr.Zero);
    return found;
  }
}
"@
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

# Chrome 미디어 세션 하나를 제목·상태·길이와 함께 가져온다.
function Get-ChromeMediaSession {
    [void][Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
    $manager = Wait-WinRt ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) `
        ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
    foreach ($s in $manager.GetSessions()) {
        if ($s.SourceAppUserModelId -notmatch 'Chrome') { continue }
        $props = Wait-WinRt ($s.TryGetMediaPropertiesAsync()) `
            ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
        $timeline = $s.GetTimelineProperties()
        return [pscustomobject]@{
            Session = $s
            Status = "$($s.GetPlaybackInfo().PlaybackStatus)"
            Title = [string]$props.Title
            Artist = [string]$props.Artist
            DurationSeconds = [double]$timeline.EndTime.TotalSeconds
        }
    }
    return $null
}

# Chrome 미디어 세션으로 재생한다. 예 버튼 클릭과 달리 포커스가 바뀌지 않는다.
function Invoke-ResumePlay {
    param($media)
    if (-not $media) { $media = Get-ChromeMediaSession }
    if (-not $media) { return 'no-chrome-session' }
    if ($media.Status -eq 'Playing') { return 'already-playing' }
    $played = Wait-WinRt ($media.Session.TryPlayAsync()) ([bool])
    Start-Sleep -Milliseconds 500
    $after = $media.Session.GetPlaybackInfo().PlaybackStatus
    return "play-result=$played status=$($media.Status)->$after"
}

# 광고 제목 판정. 본영상 제목을 알면 그와 다르고 길이가 짧을 때만,
# 모르면 광고 소재 형식 제목일 때만 광고로 본다. 본영상과 같은
# 제목(일부러 멈춘 경우)은 어느 쪽으로도 광고가 되지 않는다.
function Test-AdTitle {
    param($media, $cfg, [string]$mainTitle)
    if (-not $media -or -not $media.Title) { return $false }
    if ($media.DurationSeconds -le 0 -or
        $media.DurationSeconds -gt $cfg.adMaxDurationSeconds) { return $false }
    if ($mainTitle -and $media.Title -eq $mainTitle) { return $false }
    if ($mainTitle) { return $true }
    foreach ($pattern in @($cfg.adTitlePatterns)) {
        if ($pattern -and $media.Title -match $pattern) { return $true }
    }
    return $false
}

$script:mainTitle = ''
$script:lastAdCheck = [DateTime]::MinValue
# 비활성 탭이라 유튜브 창이 없어도 광고 일시정지는 여기서 잡는다.
# 미디어 세션 조회는 재시도 간격으로만 한다.
function Invoke-AdPausedResume {
    param($cfg)
    if (-not $cfg.resumePrompt) { return 0 }
    if (((Get-Date) - $script:lastAdCheck).TotalSeconds -lt $cfg.resumeRetrySeconds) {
        return 0
    }
    $script:lastAdCheck = Get-Date
    $media = Get-ChromeMediaSession
    if (-not $media) { return 0 }
    if ($media.Status -eq 'Playing' -and
        $media.DurationSeconds -gt $cfg.adMaxDurationSeconds -and $media.Title) {
        $script:mainTitle = $media.Title
        return 0
    }
    if ($media.Status -ne 'Paused') { return 0 }
    if (-not (Test-AdTitle -media $media -cfg $cfg -mainTitle $script:mainTitle)) { return 0 }
    $result = Invoke-ResumePlay $media
    Write-WatcherLog "youtube ad paused: media-session $result title=$($media.Title) artist=$($media.Artist) duration=$([int]$media.DurationSeconds)s main=$($script:mainTitle)"
    return 1
}

$script:lastResumeAttempt = [DateTime]::MinValue
$script:lastSkipBackgroundLog = [DateTime]::MinValue
$script:lastResumeTextScan = [DateTime]::MinValue
# UIA conditions are built once and reused; rebuilding them per poll
# plus FindAll over every descendant text/button each second was the
# watcher's steady CPU cost.
$script:textCond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
    [System.Windows.Automation.ControlType]::Text)
$skipNameConds = @($skipNames | ForEach-Object {
    New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::NameProperty, $_)
})
$script:skipCond = New-Object System.Windows.Automation.AndCondition(
    (New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::Button)),
    (New-Object System.Windows.Automation.OrCondition($skipNameConds)))

$script:ytWindow = $null
function Get-YouTubeWindow {
    # Cache the window element: enumerating every top-level window each
    # poll plus a full descendant walk for the skip button was the
    # watcher's steady CPU. Re-find only when the cached element is
    # gone or no longer a YouTube Chrome window.
    if ($script:ytWindow) {
        try {
            if ($script:ytWindow.Current.Name -match 'YouTube - Chrome$') {
                return $script:ytWindow
            }
        } catch { $null = $_ }
        $script:ytWindow = $null
    }
    $handle = [ForegroundCheck]::FindYouTubeWindow()
    if ($handle -eq [IntPtr]::Zero) { return $null }
    try {
        $script:ytWindow = [System.Windows.Automation.AutomationElement]::FromHandle($handle)
        return $script:ytWindow
    } catch { return $null }
}

function Invoke-AdSkipOnce {
    param($cfg)
    if (-not $cfg) { $cfg = Get-AdSkipConfig }
    $actions = 0
    try { $actions += Invoke-AdPausedResume $cfg }
    catch { Write-WatcherLog "youtube ad paused check failed error=$($_.Exception.Message)" 'warn' }
    $ytWin = Get-YouTubeWindow
    $script:ytPresent = [bool]$ytWin
    if (-not $ytWin) { return $actions }
    foreach ($win in @($ytWin)) {
        # VS Code 등 Electron 창도 같은 클래스라 유튜브 Chrome 창만 본다
        if ($win.Current.Name -notmatch 'YouTube - Chrome$') { continue }
        $isForeground = ([IntPtr]$win.Current.NativeWindowHandle -eq [ForegroundCheck]::GetForegroundWindow())
        # The resume prompt only needs checking at the retry interval;
        # scanning every descendant text element each poll was the
        # expensive half of the watcher.
        if ($cfg.resumePrompt -and
            ((Get-Date) - $script:lastResumeTextScan).TotalSeconds -ge $cfg.resumeRetrySeconds) {
            $script:lastResumeTextScan = Get-Date
            $hasResumePrompt = $false
            foreach ($txt in $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, $script:textCond)) {
                if ($txt.Current.Name -match $resumeTextPattern) { $hasResumePrompt = $true; break }
            }
            if ($hasResumePrompt -and
                ((Get-Date) - $script:lastResumeAttempt).TotalSeconds -ge $cfg.resumeRetrySeconds) {
                $script:lastResumeAttempt = Get-Date
                try {
                    $result = Invoke-ResumePlay
                    Write-WatcherLog "youtube resume prompt: media-session $result foreground=$isForeground"
                    $actions++
                } catch {
                    Write-WatcherLog "youtube resume prompt media-session failed error=$($_.Exception.Message)" 'warn'
                }
            }
        }
        # Background windows are never clicked (focus), so scanning
        # them for the skip button every poll is pure waste. Only scan
        # when the YouTube window is already foreground. FindFirst with
        # exact button names stops at the first match instead of
        # materializing every button in the window.
        $btn = $null
        if ($isForeground) {
            $btn = $win.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $script:skipCond)
        }
        if ($btn -and $btn.Current.IsEnabled) {
            if (-not $isForeground) {
                # 배경 창 Invoke는 포커스를 뺏으므로 누르지 않는다.
                if (((Get-Date) - $script:lastSkipBackgroundLog).TotalSeconds -ge 60) {
                    $script:lastSkipBackgroundLog = Get-Date
                    Write-WatcherLog "youtube ad skip button present but window not foreground, not clicking button=$($btn.Current.Name)"
                }
                continue
            }
            try {
                $invoke = $btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
                $invoke.Invoke()
                $actions++
                Write-WatcherLog "youtube ad skipped button=$($btn.Current.Name)"
            } catch { $null = $_ }
        }
    }
    return $actions
}

if ($Once) {
    $n = Invoke-AdSkipOnce
    Write-Output "youtube ad-skip once: actions=$n"
    return
}

Write-WatcherLog 'youtube ad-skip watcher started'
while ($true) {
    $cfg = Get-AdSkipConfig
    try { [void](Invoke-AdSkipOnce $cfg) } catch { Write-WatcherLog "ad-skip error=$($_.Exception.Message)" 'warn' }
    # No YouTube window: poll slowly. Window enumeration each second
    # was measurable CPU for nothing.
    $sleepSeconds = if ($script:ytPresent) { $cfg.pollSeconds } else { [Math]::Max($cfg.pollSeconds, 5) }
    Start-Sleep -Seconds $sleepSeconds
}
