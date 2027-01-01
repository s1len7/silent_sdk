# 유튜브 광고 스킵 감시 (silent-hub 서브기능).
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
# - 유튜브 창 판정: 일반 Chrome 탭 창("... - Google Chrome", "... - Chrome")과
#   --app= 위젯 창("YouTube", "<영상 제목> - YouTube")을 모두 찾는다. 예전에는
#   제목이 "YouTube - Chrome"으로 끝나는 창만 찾아 두 창 모두를 놓쳤다.
# - 건너뛰기 버튼 판정: 한국어·영어 이름을 정규식으로 비교한다(대소문자와
#   "Skip in 3" 같은 카운트다운을 허용하고 "Skip navigation"은 제외). 매 폴링은
#   알려진 이름의 UIA 조건으로 빠르게 찾고, 없을 때만 retrySeconds 간격으로
#   버튼 전체를 정규식 재검사해 새 이름도 잡고 비슷한 이름을 debug 로그로 남긴다.
# -Once: 한 번만 검사하고 종료한다 (검증용).
# -Diagnose: 버튼을 누르지 않고 보이는 창 제목·유튜브 창 판정·버튼 이름·
#   미디어 세션만 출력한다 (Windows 디버깅용).
# 설정은 tray-config.json의 youtube.adSkip { enabled, pollSeconds }에서 읽는다.
# 이어서 시청 프롬프트 자동 재생은 youtube.resumePrompt.enabled 로 켜고 끈다
# (기본 켜짐). 재시도 간격은 youtube.resumePrompt.retrySeconds (기본 10초).
# 광고 판정은 youtube.resumePrompt.adMaxDurationSeconds (기본 180초)와
# youtube.resumePrompt.adTitlePatterns (광고 소재 형식 제목 정규식 배열).
param(
    [string]$ConfigPath = '',
    [switch]$Once,
    [switch]$Diagnose
)

$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $scriptDir))
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')
if (-not $ConfigPath) { $ConfigPath = Join-Path $scriptDir '..\tray-config.json' }
$logPath = Join-Path $scriptDir 'youtube-ad-skip.log'

# 유튜브 창 제목 판정. 일반 Chrome 탭 창은 "... - Google Chrome" (또는
# "... - Chrome")으로 끝나고, --app= 위젯 창은 브라우저 이름 없이 "YouTube"
# 또는 "<영상 제목> - YouTube"로 끝난다. YouTube Studio·YouTube Music·검색
# 결과처럼 유튜브 시청 창이 아닌 제목은 잡지 않는다.
$youTubeTitlePattern = '^(?:.* - )?YouTube(?: - (?:Google Chrome|Chrome|Chromium|Microsoft(?:®)? Edge|Brave|Whale))?$'
# 건너뛰기 버튼 이름 판정 (한국어·영어, 대소문자 무시).
$skipNamePattern = '^\s*(?:skip(?:\s+(?:ad|ads|advertisement))?|skip\s+in\s+.+|광고\s*건너뛰기|동영상\s*건너뛰기|건너뛰기|광고\s*스킵|스킵)\s*[»>›▶·.]*\s*$'

function Test-YouTubeWindowTitle([string]$WindowTitle) {
    if (-not $WindowTitle) { return $false }
    return ($WindowTitle -match $youTubeTitlePattern)
}

function Test-SkipButtonName([string]$ButtonName) {
    if (-not $ButtonName) { return $false }
    return ($ButtonName -match $skipNamePattern)
}

function Write-WatcherLog([string]$Msg, [string]$Level = 'info') {
    Write-LogConsole 'silent-hub' $(if ($Level -eq 'info') { $Msg } else { "$($Level.ToUpperInvariant()) $Msg" })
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
if (-not $Once -and -not $Diagnose) {
    try {
        $script:lock = [System.IO.File]::Open(
            (Join-Path $scriptDir 'youtube-ad-skip.lock'),
            [System.IO.FileMode]::OpenOrCreate,
            [System.IO.FileAccess]::ReadWrite,
            [System.IO.FileShare]::None)
    } catch [System.IO.IOException] {
        Write-LogConsole 'silent-hub' 'youtube ad-skip watcher already running, exiting'
        return
    }
}

Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
# UIA 조건에 쓰는 알려진 건너뛰기 버튼 이름(빠른 길). 여기에 없는 이름은
# retrySeconds 간격의 정규식 재검사($skipNamePattern)가 잡는다.
$skipNames = @(
    'Skip', 'Skip ad', 'Skip Ad', 'Skip ads', 'Skip Ads', 'Skip advertisement',
    '건너뛰기', '광고 건너뛰기', '동영상 건너뛰기', '광고 스킵', '스킵'
)
# 이어서 시청 프롬프트 문구. 이 문구가 있을 때만 미디어 세션 재생을 시도한다.
$resumeTextPattern = '이어서 시청하시겠어요|Video paused\. Continue watching|Continue watching\?'

# 전면 창 확인 전용. 포커스를 바꾸는 API는 쓰지 않는다.
if (-not ('ForegroundCheck' -as [type])) {
    Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
public static class ForegroundCheck {
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  private delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
  [DllImport("user32.dll")] private static extern bool EnumWindows(EnumProc proc, IntPtr lParam);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)]
  private static extern int GetWindowText(IntPtr hWnd, StringBuilder text, int count);
  [DllImport("user32.dll")] private static extern bool IsWindowVisible(IntPtr hWnd);
  private static string cachedPattern = null;
  private static Regex cachedRegex = null;
  private static Regex TitleRegex(string pattern) {
    if (cachedRegex == null || cachedPattern != pattern) {
      cachedRegex = new Regex(pattern, RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
      cachedPattern = pattern;
    }
    return cachedRegex;
  }
  public static bool IsYouTubeTitle(string title, string pattern) {
    return !string.IsNullOrEmpty(title) && TitleRegex(pattern).IsMatch(title);
  }
  private static string WindowTitle(IntPtr hWnd) {
    StringBuilder sb = new StringBuilder(512);
    GetWindowText(hWnd, sb, sb.Capacity);
    return sb.ToString();
  }
  public static string GetWindowTitleText(IntPtr hWnd) {
    return WindowTitle(hWnd);
  }
  // Native title search: UIA enumeration of every top-level window
  // each poll cost more than the rest of the watcher combined.
  public static IntPtr FindYouTubeWindow(string pattern) {
    IntPtr found = IntPtr.Zero;
    EnumWindows(delegate(IntPtr hWnd, IntPtr lParam) {
      if (!IsWindowVisible(hWnd)) return true;
      if (IsYouTubeTitle(WindowTitle(hWnd), pattern)) { found = hWnd; return false; }
      return true;
    }, IntPtr.Zero);
    return found;
  }
  // 진단용: 보이는 상위 창 제목 목록. youTubeOnly면 제목에 YouTube가 든 창만 고른다.
  public static string[] ListVisibleTitles(bool youTubeOnly) {
    List<string> titles = new List<string>();
    EnumWindows(delegate(IntPtr hWnd, IntPtr lParam) {
      if (!IsWindowVisible(hWnd)) return true;
      string title = WindowTitle(hWnd);
      if (title.Length == 0) return true;
      if (youTubeOnly && title.IndexOf("YouTube", StringComparison.OrdinalIgnoreCase) < 0) return true;
      titles.Add(title);
      return true;
    }, IntPtr.Zero);
    return titles.ToArray();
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
$script:lastResumeTextScan = [DateTime]::MinValue
$script:lastDeepSkipScan = [DateTime]::MinValue
$script:lastSkipDisabledLog = [DateTime]::MinValue
$script:lastUnmatchedLog = [DateTime]::MinValue
$script:lastWindowLog = ''
$script:ytPresent = $false
# UIA conditions are built once and reused; rebuilding them per poll
# plus FindAll over every descendant text/button each second was the
# watcher's steady CPU cost.
$script:textCond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
    [System.Windows.Automation.ControlType]::Text)
$script:buttonCond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
    [System.Windows.Automation.ControlType]::Button)
$skipNameConds = @($skipNames | ForEach-Object {
    New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::NameProperty, $_)
})
$script:skipCond = New-Object System.Windows.Automation.AndCondition(
    $script:buttonCond,
    (New-Object System.Windows.Automation.OrCondition($skipNameConds)))

# 유튜브 창으로 판정한 결과가 바뀔 때만 남긴다(폴링마다 같은 줄을 쓰지 않는다).
function Write-YouTubeWindowLog {
    param([string]$Handle, [string]$WindowTitle, [bool]$IsForeground)
    $key = "$Handle|$WindowTitle|$IsForeground"
    if ($script:lastWindowLog -eq $key) { return }
    $script:lastWindowLog = $key
    Write-WatcherLog "youtube window matched hwnd=$Handle foreground=$IsForeground title=[$WindowTitle]"
}

# 유튜브 창을 못 찾았을 때, 제목에 YouTube가 들어가는데 판정에 걸리지 않은
# 창을 60초에 한 번 warn으로 남긴다. 제목 형식이 바뀌었을 때 바로 보인다.
function Write-UnmatchedYouTubeWindowLog {
    if (((Get-Date) - $script:lastUnmatchedLog).TotalSeconds -lt 60) { return }
    $script:lastUnmatchedLog = Get-Date
    $likeTitles = @()
    try { $likeTitles = @([ForegroundCheck]::ListVisibleTitles($true)) } catch { $null = $_ }
    if ($likeTitles.Count -gt 0) {
        Write-WatcherLog "youtube-like window title not matched count=$($likeTitles.Count) titles=[$($likeTitles -join ' | ')]" 'warn'
    } else {
        Write-WatcherLog 'youtube window not found' 'debug'
    }
}

$script:ytWindow = $null
function Get-YouTubeWindow {
    # Cache the window element: enumerating every top-level window each
    # poll plus a full descendant walk for the skip button was the
    # watcher's steady CPU. Re-find only when the cached element is
    # gone or no longer a YouTube window title. 전면 창이 다른 유튜브
    # 창이면 캐시 대신 그 창을 쓴다(유튜브 창이 둘일 때 전면 창을 놓치지 않는다).
    $fgHandle = [ForegroundCheck]::GetForegroundWindow()
    $fgIsYouTube = $false
    if ($fgHandle -ne [IntPtr]::Zero) {
        $fgIsYouTube = Test-YouTubeWindowTitle ([ForegroundCheck]::GetWindowTitleText($fgHandle))
    }
    if ($script:ytWindow) {
        try {
            if (Test-YouTubeWindowTitle ([string]$script:ytWindow.Current.Name)) {
                if (-not $fgIsYouTube -or [IntPtr]$script:ytWindow.Current.NativeWindowHandle -eq $fgHandle) {
                    return $script:ytWindow
                }
            }
        } catch { $null = $_ }
        $script:ytWindow = $null
    }
    $handle = if ($fgIsYouTube) { $fgHandle } else { [ForegroundCheck]::FindYouTubeWindow($youTubeTitlePattern) }
    if ($handle -eq [IntPtr]::Zero) { return $null }
    try {
        $script:ytWindow = [System.Windows.Automation.AutomationElement]::FromHandle($handle)
        return $script:ytWindow
    } catch {
        Write-WatcherLog "youtube window open failed hwnd=$handle error=$($_.Exception.Message)" 'warn'
        $script:ytWindow = $null
        return $null
    }
}

function Invoke-AdSkipOnce {
    param($cfg)
    if (-not $cfg) { $cfg = Get-AdSkipConfig }
    $actions = 0
    try { $actions += Invoke-AdPausedResume $cfg }
    catch { Write-WatcherLog "youtube ad paused check failed error=$($_.Exception.Message)" 'warn' }
    $ytWin = Get-YouTubeWindow
    $script:ytPresent = [bool]$ytWin
    if (-not $ytWin) {
        $script:lastWindowLog = ''
        Write-UnmatchedYouTubeWindowLog
        return $actions
    }
    foreach ($win in @($ytWin)) {
        $winTitle = [string]$win.Current.Name
        # VS Code 등 Electron 창도 같은 클래스라 유튜브 Chrome 창만 본다
        if (-not (Test-YouTubeWindowTitle $winTitle)) {
            Write-WatcherLog "youtube window title no longer matched title=[$winTitle]" 'debug'
            continue
        }
        $handle = [IntPtr]$win.Current.NativeWindowHandle
        $isForeground = ($handle -eq [ForegroundCheck]::GetForegroundWindow())
        Write-YouTubeWindowLog -Handle "$handle" -WindowTitle $winTitle -IsForeground $isForeground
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
        # known button names stops at the first match instead of
        # materializing every button in the window.
        $btn = $null
        if ($isForeground) {
            $btn = $win.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $script:skipCond)
            # 알려진 이름으로 못 찾으면 retrySeconds 간격으로 버튼 전체를
            # 정규식 재검사한다(새 이름 대응, 비슷한 이름 debug 로그).
            if (-not $btn -and
                ((Get-Date) - $script:lastDeepSkipScan).TotalSeconds -ge $cfg.resumeRetrySeconds) {
                $script:lastDeepSkipScan = Get-Date
                $nearMiss = @()
                foreach ($cand in $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, $script:buttonCond)) {
                    try { $candName = [string]$cand.Current.Name } catch { continue } # UIA 트리 재구성 중 사라진 요소는 건너뛴다
                    if (Test-SkipButtonName $candName) { $btn = $cand; break }
                    if ($candName -and $candName -match '(?i)skip|건너뛰|스킵' -and $nearMiss.Count -lt 5) {
                        $nearMiss += $candName
                    }
                }
                if (-not $btn -and $nearMiss.Count -gt 0) {
                    Write-WatcherLog "youtube skip-like button names not matched names=[$($nearMiss -join ' | ')]" 'debug'
                }
            }
        }
        if ($btn) {
            if (-not $btn.Current.IsEnabled) {
                # 카운트다운 중 비활성 버튼은 누를 수 없다. 다음 폴링에서 다시 본다.
                if (((Get-Date) - $script:lastSkipDisabledLog).TotalSeconds -ge 30) {
                    $script:lastSkipDisabledLog = Get-Date
                    Write-WatcherLog "youtube skip button not enabled yet button=$($btn.Current.Name)" 'debug'
                }
                continue
            }
            try {
                $invoke = $btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
                $invoke.Invoke()
                $actions++
                Write-WatcherLog "youtube ad skipped button=$($btn.Current.Name) title=[$winTitle]"
            } catch {
                Write-WatcherLog "youtube ad skip invoke failed button=$($btn.Current.Name) error=$($_.Exception.Message)" 'warn'
            }
        }
    }
    return $actions
}

# 읽기 전용 진단: 버튼을 누르지 않고 보이는 창 제목·유튜브 창 판정·버튼
# 이름·미디어 세션만 출력한다 (Windows 디버깅용).
function Invoke-AdSkipDiagnose {
    $cfg = Get-AdSkipConfig
    Write-Output "youtube ad-skip diagnose: titlePattern=$youTubeTitlePattern skipPattern=$skipNamePattern"
    Write-Output "config: pollSeconds=$($cfg.pollSeconds) resumePrompt=$($cfg.resumePrompt) retrySeconds=$($cfg.resumeRetrySeconds) adMaxDurationSeconds=$($cfg.adMaxDurationSeconds)"
    $allTitles = @([ForegroundCheck]::ListVisibleTitles($false))
    Write-Output "visible windows ($($allTitles.Count)):"
    foreach ($title in $allTitles) {
        $mark = if (Test-YouTubeWindowTitle $title) { 'MATCH' } else { 'no' }
        Write-Output "  [$mark] $title"
    }
    $ytWin = Get-YouTubeWindow
    if (-not $ytWin) {
        Write-Output 'youtube window: not found'
        return
    }
    $winTitle = [string]$ytWin.Current.Name
    $winHandle = [IntPtr]$ytWin.Current.NativeWindowHandle
    $winForeground = ($winHandle -eq [ForegroundCheck]::GetForegroundWindow())
    Write-Output "youtube window: hwnd=$winHandle foreground=$winForeground title=[$winTitle]"
    $names = @()
    foreach ($b in $ytWin.FindAll([System.Windows.Automation.TreeScope]::Descendants, $script:buttonCond)) {
        try { $n = [string]$b.Current.Name } catch { continue } # UIA 트리 재구성 중 사라진 요소는 건너뛴다
        if (-not $n) { continue }
        $tag = if (Test-SkipButtonName $n) { ' [SKIP]' } elseif ($n -match '(?i)skip|건너뛰|스킵') { ' [skip-like]' } else { '' }
        $names += "$n$tag"
    }
    Write-Output "buttons ($($names.Count)):"
    foreach ($line in @($names | Select-Object -First 80)) { Write-Output "  $line" }
    try {
        $media = Get-ChromeMediaSession
        if ($media) {
            Write-Output "media session: status=$($media.Status) duration=$([int]$media.DurationSeconds)s title=[$($media.Title)] artist=[$($media.Artist)]"
        } else {
            Write-Output 'media session: no chrome session'
        }
    } catch {
        Write-Output "media session: error=$($_.Exception.Message)"
    }
}

if ($Diagnose) {
    Invoke-AdSkipDiagnose
    return
}

if ($Once) {
    $n = Invoke-AdSkipOnce
    Write-Output "youtube ad-skip once: actions=$n"
    return
}

$startCfg = Get-AdSkipConfig
Write-WatcherLog "youtube ad-skip watcher started pollSeconds=$($startCfg.pollSeconds) resumePrompt=$($startCfg.resumePrompt) retrySeconds=$($startCfg.resumeRetrySeconds) adMaxDurationSeconds=$($startCfg.adMaxDurationSeconds)"
while ($true) {
    $cfg = Get-AdSkipConfig
    try { [void](Invoke-AdSkipOnce $cfg) } catch { Write-WatcherLog "ad-skip error=$($_.Exception.Message)" 'warn' }
    # No YouTube window: poll slowly. Window enumeration each second
    # was measurable CPU for nothing.
    $sleepSeconds = if ($script:ytPresent) { $cfg.pollSeconds } else { [Math]::Max($cfg.pollSeconds, 5) }
    Start-Sleep -Seconds $sleepSeconds
}
