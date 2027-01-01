# 유튜브 감시 공용 도우미 (youtube-ad-skip.ps1 · youtube-auto-resume.ps1가 dot-source로 함께 쓴다).
# 호출하는 스크립트가 먼저 tools\silent-log\silent-log.ps1을 dot-source하고
# $script:watcherLogPath를 자기 로그 파일 경로로 정한다.
# - 유튜브 창 제목 판정: 일반 Chrome 탭 창("... - Google Chrome", "... - Chrome")과
#   --app= 위젯 창("YouTube", "<영상 제목> - YouTube")을 모두 찾는다. YouTube Studio·
#   YouTube Music·검색 결과처럼 유튜브 시청 창이 아닌 제목은 잡지 않는다.
# - ForegroundCheck: 전면 창 확인·유튜브 창 탐색·진단용 창 제목 목록. 포커스를 바꾸는
#   API는 없다.
# - WinRT SMTC 도우미: Wait-WinRt·Get-ChromeMediaSession(Chrome 미디어 세션 조회).
# - 싱글톤 파일 잠금(Enter-YouTubeWatcherLock)과 tray-config.json 캐시(Read-TrayConfigCached).
# - 유튜브 창 캐시 조회(Get-YouTubeWindow)와 창 판정 로그.

# 유튜브 창 제목 판정. 일반 Chrome 탭 창은 "... - Google Chrome" (또는
# "... - Chrome")으로 끝나고, --app= 위젯 창은 브라우저 이름 없이 "YouTube"
# 또는 "<영상 제목> - YouTube"로 끝난다.
$youTubeTitlePattern = '^(?:.* - )?YouTube(?: - (?:Google Chrome|Chrome|Chromium|Microsoft(?:®)? Edge|Brave|Whale))?$'

function Test-YouTubeWindowTitle([string]$WindowTitle) {
    if (-not $WindowTitle) { return $false }
    return ($WindowTitle -match $youTubeTitlePattern)
}

# 감시 로그: 콘솔(silent-log)과 자기 로그 파일($script:watcherLogPath)에 함께 남긴다.
function Write-YouTubeWatcherLog {
    param([string]$Msg, [string]$Level = 'info')
    Write-LogConsole 'silent-hub' $(if ($Level -eq 'info') { $Msg } else { "$($Level.ToUpperInvariant()) $Msg" })
    if ($script:watcherLogPath) {
        try { Write-LogfmtFile $script:watcherLogPath $Level $Msg @{} } catch { $null = $_ }
    }
}

# 싱글톤: 파일 잠금 (트레이와 같은 방식, 세션 범위 뮤텍스 금지).
# 잠금을 잡지 못하면 다른 감시 프로세스가 이미 실행 중이므로 $null을 돌려준다.
function Enter-YouTubeWatcherLock {
    param([string]$LockPath)
    try {
        return [System.IO.File]::Open(
            $LockPath,
            [System.IO.FileMode]::OpenOrCreate,
            [System.IO.FileAccess]::ReadWrite,
            [System.IO.FileShare]::None)
    } catch [System.IO.IOException] {
        return $null
    }
}

# tray-config.json 파싱 결과 캐시 (mtime+length 키). 폴링마다 다시 읽고 파싱하지 않는다.
$script:trayConfigCacheKey = ''
$script:trayConfigCache = $null
function Read-TrayConfigCached {
    param([string]$Path)
    try {
        $file = Get-Item -LiteralPath $Path -ErrorAction Stop
        $key = "$($file.LastWriteTimeUtc.Ticks)-$($file.Length)"
        if ($script:trayConfigCacheKey -eq $key -and $null -ne $script:trayConfigCache) {
            return $script:trayConfigCache
        }
        $json = Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json
        $script:trayConfigCache = $json
        $script:trayConfigCacheKey = $key
        return $json
    } catch {
        return $null
    }
}

Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes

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

$script:lastWindowLog = ''
$script:lastUnmatchedLog = [DateTime]::MinValue
$script:ytWindow = $null

# 유튜브 창으로 판정한 결과가 바뀔 때만 남긴다(폴링마다 같은 줄을 쓰지 않는다).
function Write-YouTubeWindowLog {
    param([string]$Handle, [string]$WindowTitle, [bool]$IsForeground)
    $key = "$Handle|$WindowTitle|$IsForeground"
    if ($script:lastWindowLog -eq $key) { return }
    $script:lastWindowLog = $key
    Write-YouTubeWatcherLog "youtube window matched hwnd=$Handle foreground=$IsForeground title=[$WindowTitle]"
}

# 유튜브 창을 못 찾았을 때, 제목에 YouTube가 들어가는데 판정에 걸리지 않은
# 창을 60초에 한 번 warn으로 남긴다. 제목 형식이 바뀌었을 때 바로 보인다.
function Write-UnmatchedYouTubeWindowLog {
    if (((Get-Date) - $script:lastUnmatchedLog).TotalSeconds -lt 60) { return }
    $script:lastUnmatchedLog = Get-Date
    $likeTitles = @()
    try { $likeTitles = @([ForegroundCheck]::ListVisibleTitles($true)) } catch { $null = $_ }
    if ($likeTitles.Count -gt 0) {
        Write-YouTubeWatcherLog "youtube-like window title not matched count=$($likeTitles.Count) titles=[$($likeTitles -join ' | ')]" 'warn'
    } else {
        Write-YouTubeWatcherLog 'youtube window not found' 'debug'
    }
}

function Get-YouTubeWindow {
    # Cache the window element: enumerating every top-level window each
    # poll plus a full descendant walk for buttons was the watcher's
    # steady CPU. Re-find only when the cached element is gone or no
    # longer a YouTube window title. 전면 창이 다른 유튜브 창이면 캐시
    # 대신 그 창을 쓴다(유튜브 창이 둘일 때 전면 창을 놓치지 않는다).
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
        Write-YouTubeWatcherLog "youtube window open failed hwnd=$handle error=$($_.Exception.Message)" 'warn'
        $script:ytWindow = $null
        return $null
    }
}
