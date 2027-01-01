# 유튜브 광고 건너뛰기 감시 (silent-hub 서브기능).
# 비방해 원칙: UIAutomation InvokePattern 클릭은 Chromium 창을 전면으로
# 끌어올려 키보드 포커스를 뺏으므로 배경 창에는 쓰지 않는다. 클릭 후
# 포커스를 되돌리는 것도 포커스를 두 번 바꾸는 것이라 하지 않는다.
# - 광고 건너뛰기: 미디어 세션에 대체 수단이 없어, 유튜브 창이 이미
#   전면일 때만 InvokePattern으로 누른다. 배경이면 누르지 않는다.
# - 건너뛰기 버튼 판정: 한국어·영어 이름을 정규식으로 비교한다(대소문자와
#   "Skip in 3" 같은 카운트다운을 허용하고 "Skip navigation"은 제외). 매 폴링은
#   알려진 이름의 UIA 조건으로 빠르게 찾고, 없을 때만 deepSkipScanSeconds 간격으로
#   버튼 전체를 정규식 재검사해 새 이름도 잡고 비슷한 이름을 debug 로그로 남긴다.
# - 유튜브 창 제목 판정·SMTC·창 캐시·로그·잠금은 공용 youtube-common.ps1에 둔다.
# - 이어서 시청 팝업 해제와 비활성 탭 광고 일시정지 자동 재개는
#   youtube-auto-resume.ps1로 분리했다(이 파일에는 없다).
# -Once: 한 번만 검사하고 종료한다 (검증용).
# -Diagnose: 버튼을 누르지 않고 보이는 창 제목·유튜브 창 판정·버튼 이름·
#   미디어 세션만 출력한다 (Windows 디버깅용).
# 설정은 tray-config.json의 youtube.adSkip { enabled, pollSeconds }에서 읽는다.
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
# 로그는 소스 폴더가 아니라 저장소 tmp\logs\에 남긴다(없으면 만든다).
$logDir = Join-Path $repoRoot 'tmp\logs'
if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null }
$logPath = Join-Path $logDir 'youtube-ad-skip.log'
$script:watcherLogPath = $logPath
. (Join-Path $scriptDir 'youtube-common.ps1')

# 건너뛰기 버튼 이름 판정 (한국어·영어, 대소문자 무시).
$skipNamePattern = '^\s*(?:skip(?:\s+(?:ad|ads|advertisement))?|skip\s+in\s+.+|광고\s*건너뛰기|동영상\s*건너뛰기|건너뛰기|광고\s*스킵|스킵)\s*[»>›▶·.]*\s*$'
# 알려진 이름으로 못 찾았을 때 버튼 전체를 정규식 재검사하는 간격(초).
$deepSkipScanSeconds = 10

function Test-SkipButtonName([string]$ButtonName) {
    if (-not $ButtonName) { return $false }
    return ($ButtonName -match $skipNamePattern)
}

# 설정은 youtube.adSkip만 읽는다. 이어서 시청 팝업·비활성 탭 광고 재개 설정은
# youtube-auto-resume.ps1이 youtube.autoResume(구 youtube.resumePrompt)에서 읽는다.
function Get-AdSkipConfig {
    $cfg = @{ pollSeconds = 1 }
    $json = Read-TrayConfigCached $ConfigPath
    try {
        if ($json -and $json.youtube -and $json.youtube.adSkip -and $json.youtube.adSkip.pollSeconds) {
            $cfg.pollSeconds = [Math]::Max(1, [int]$json.youtube.adSkip.pollSeconds)
        }
    } catch { $null = $_ }
    return $cfg
}

# 싱글톤: 파일 잠금 (트레이와 같은 방식, 세션 범위 뮤텍스 금지)
if (-not $Once -and -not $Diagnose) {
    $script:lock = Enter-YouTubeWatcherLock (Join-Path $scriptDir 'youtube-ad-skip.lock')
    if ($null -eq $script:lock) {
        Write-LogConsole 'silent-hub' 'youtube ad-skip watcher already running, exiting'
        return
    }
}

# UIA 조건에 쓰는 알려진 건너뛰기 버튼 이름(빠른 길). 여기에 없는 이름은
# deepSkipScanSeconds 간격의 정규식 재검사($skipNamePattern)가 잡는다.
$skipNames = @(
    'Skip', 'Skip ad', 'Skip Ad', 'Skip ads', 'Skip Ads', 'Skip advertisement',
    '건너뛰기', '광고 건너뛰기', '동영상 건너뛰기', '광고 스킵', '스킵'
)

$script:lastDeepSkipScan = [DateTime]::MinValue
$script:lastSkipNearMissLog = ''
$script:lastSkipDisabledLog = [DateTime]::MinValue
$script:ytPresent = $false
# UIA conditions are built once and reused; rebuilding them per poll
# plus FindAll over every descendant button each second was the
# watcher's steady CPU cost.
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

function Invoke-AdSkipOnce {
    param($cfg)
    if (-not $cfg) { $cfg = Get-AdSkipConfig }
    $actions = 0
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
            Write-YouTubeWatcherLog "youtube window title no longer matched title=[$winTitle]" 'debug'
            continue
        }
        $handle = [IntPtr]$win.Current.NativeWindowHandle
        $isForeground = ($handle -eq [ForegroundCheck]::GetForegroundWindow())
        Write-YouTubeWindowLog -Handle "$handle" -WindowTitle $winTitle -IsForeground $isForeground
        # Background windows are never clicked (focus), so scanning
        # them for the skip button every poll is pure waste. Only scan
        # when the YouTube window is already foreground. FindFirst with
        # known button names stops at the first match instead of
        # materializing every button in the window.
        $btn = $null
        if ($isForeground) {
            $btn = $win.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $script:skipCond)
            # 알려진 이름으로 못 찾으면 deepSkipScanSeconds 간격으로 버튼 전체를
            # 정규식 재검사한다(새 이름 대응, 비슷한 이름 debug 로그).
            if (-not $btn -and
                ((Get-Date) - $script:lastDeepSkipScan).TotalSeconds -ge $deepSkipScanSeconds) {
                $script:lastDeepSkipScan = Get-Date
                $nearMiss = @()
                foreach ($cand in $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, $script:buttonCond)) {
                    try { $candName = [string]$cand.Current.Name } catch { continue } # UIA 트리 재구성 중 사라진 요소는 건너뛴다
                    if (Test-SkipButtonName $candName) { $btn = $cand; break }
                    if ($candName -and $candName -match '(?i)skip|건너뛰|스킵' -and $nearMiss.Count -lt 5) {
                        $nearMiss += $candName
                    }
                }
                # 같은 비슷한 이름 목록을 재검사 간격마다 반복 기록하지 않는다(목록이 바뀔 때만).
                $nearKey = $nearMiss -join ' | '
                if (-not $btn -and $nearMiss.Count -gt 0 -and $script:lastSkipNearMissLog -ne $nearKey) {
                    $script:lastSkipNearMissLog = $nearKey
                    Write-YouTubeWatcherLog "youtube skip-like button names not matched names=[$nearKey]" 'debug'
                }
            }
        }
        if ($btn) {
            if (-not $btn.Current.IsEnabled) {
                # 카운트다운 중 비활성 버튼은 누를 수 없다. 다음 폴링에서 다시 본다.
                if (((Get-Date) - $script:lastSkipDisabledLog).TotalSeconds -ge 30) {
                    $script:lastSkipDisabledLog = Get-Date
                    Write-YouTubeWatcherLog "youtube skip button not enabled yet button=$($btn.Current.Name)" 'debug'
                }
                continue
            }
            try {
                $invoke = $btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
                $invoke.Invoke()
                $actions++
                Write-YouTubeWatcherLog "youtube ad skipped button=$($btn.Current.Name) title=[$winTitle]"
            } catch {
                Write-YouTubeWatcherLog "youtube ad skip invoke failed button=$($btn.Current.Name) error=$($_.Exception.Message)" 'warn'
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
    Write-Output "config: pollSeconds=$($cfg.pollSeconds) deepSkipScanSeconds=$deepSkipScanSeconds"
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
Write-YouTubeWatcherLog "youtube ad-skip watcher started pollSeconds=$($startCfg.pollSeconds) deepSkipScanSeconds=$deepSkipScanSeconds"
while ($true) {
    $cfg = Get-AdSkipConfig
    try { [void](Invoke-AdSkipOnce $cfg) } catch { Write-YouTubeWatcherLog "ad-skip error=$($_.Exception.Message)" 'warn' }
    # No YouTube window: poll slowly. Window enumeration each second
    # was measurable CPU for nothing.
    $sleepSeconds = if ($script:ytPresent) { $cfg.pollSeconds } else { [Math]::Max($cfg.pollSeconds, 5) }
    Start-Sleep -Seconds $sleepSeconds
}
