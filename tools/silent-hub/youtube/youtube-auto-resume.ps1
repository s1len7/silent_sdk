# 유튜브 자동 재개 감시 (silent-hub 서브기능, 광고 건너뛰기와 분리).
# 비방해 원칙: 창을 전면으로 올리거나 포커스를 바꾸는 API는 쓰지 않는다.
# - 이어서 시청 프롬프트("동영상이 일시중지되었습니다. 이어서 시청하시겠어요?" 등):
#   ① 미디어 세션(SMTC) TryPlayAsync()로 재생을 먼저 시도한다(포커스 비변화).
#   ② 재생이 재개되지 않았고 유튜브 창이 이미 전면일 때만 예/Yes 버튼을
#      InvokePattern으로 누른다(폴백). 배경 창이면 포커스를 뺏지 않도록 누르지 않고
#      background-skipped로 남긴다.
#   실제 시도 경로는 path=smtc-resumed · path=dialog-clicked ·
#   path=background-skipped · path=dialog-not-found로 로그에 남긴다.
# - 비활성 탭 광고 일시정지: 유튜브 창이 없어도 미디어 세션을 본다.
#   본영상 제목과 다르고 길이가 짧은 경우, 또는 광고 소재 형식 제목인
#   경우에만 광고로 판정해 재개한다. 본영상을 일부러 멈춘 경우는
#   제목이 본영상과 같아 재개하지 않는다.
# - 유튜브 창 제목 판정·SMTC·UIA·로그·잠금은 공용 youtube-common.ps1에 둔다.
# -Once: 한 번만 검사하고 종료한다 (검증용).
# -Diagnose: 버튼을 누르지 않고 보이는 창 제목·유튜브 창 판정·프롬프트 문구·
#   예/Yes 버튼 이름·미디어 세션만 출력한다 (Windows 디버깅용).
# 설정은 tray-config.json의 youtube.autoResume { enabled, pollSeconds,
# retrySeconds, adMaxDurationSeconds, adTitlePatterns }에서 읽는다. 예전
# youtube.resumePrompt 키만 남아 있으면 그 값을 대신 읽는다(전환 호환).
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
$logPath = Join-Path $logDir 'youtube-auto-resume.log'
$script:watcherLogPath = $logPath
. (Join-Path $scriptDir 'youtube-common.ps1')

# 이어서 시청 프롬프트 문구 (한국어·영어). 이 문구가 있을 때만 재개를 시도한다.
$resumeTextPattern = '동영상이\s*일시중지되었습니다|이어서\s*시청하시겠어요|Video\s+paused|Continue\s+watching|Are\s+you\s+still\s+watching'
# 프롬프트의 확인 버튼 이름 (한국어·영어). 아니요/No는 누르지 않는다.
$resumeConfirmNamePattern = '^\s*(?:예|Yes)\s*$'

function Test-ResumeConfirmButtonName([string]$ButtonName) {
    if (-not $ButtonName) { return $false }
    return ($ButtonName -match $resumeConfirmNamePattern)
}

# 설정 키 하나를 youtube.autoResume → youtube.resumePrompt(구 키) 순서로 읽는다.
function Get-AutoResumeSetting {
    param($Primary, $Legacy, [string]$Name)
    if ($null -ne $Primary -and $null -ne $Primary.$Name) { return $Primary.$Name }
    if ($null -ne $Legacy -and $null -ne $Legacy.$Name) { return $Legacy.$Name }
    return $null
}

function Get-AutoResumeConfig {
    $cfg = @{
        enabled = $true
        pollSeconds = 1
        retrySeconds = 10
        adMaxDurationSeconds = 180
        # Ad creative titles carry production specs (duration and
        # resolution) that a main video title does not.
        adTitlePatterns = @('\b\d+s\b.*\b\d{3,4}x\d{3,4}\b')
    }
    $json = Read-TrayConfigCached $ConfigPath
    if (-not $json -or -not $json.youtube) { return $cfg }
    # autoResume가 새 키이고 resumePrompt는 전환 호환용 예전 키다.
    # 둘 다 있으면 autoResume의 값이 이긴다.
    $auto = $json.youtube.autoResume
    $legacy = $json.youtube.resumePrompt
    if ($auto -and $null -ne $auto.pollSeconds) {
        $cfg.pollSeconds = [Math]::Max(1, [int]$auto.pollSeconds)
    }
    $value = Get-AutoResumeSetting $auto $legacy 'enabled'
    if ($null -ne $value) { $cfg.enabled = [bool]$value }
    $value = Get-AutoResumeSetting $auto $legacy 'retrySeconds'
    if ($null -ne $value) { $cfg.retrySeconds = [Math]::Max(1, [int]$value) }
    $value = Get-AutoResumeSetting $auto $legacy 'adMaxDurationSeconds'
    if ($null -ne $value) { $cfg.adMaxDurationSeconds = [Math]::Max(1, [int]$value) }
    $value = Get-AutoResumeSetting $auto $legacy 'adTitlePatterns'
    if ($null -ne $value) { $cfg.adTitlePatterns = @($value | ForEach-Object { [string]$_ }) }
    return $cfg
}

# 싱글톤: 파일 잠금 (트레이와 같은 방식, 세션 범위 뮤텍스 금지)
if (-not $Once -and -not $Diagnose) {
    $script:lock = Enter-YouTubeWatcherLock (Join-Path $scriptDir 'youtube-auto-resume.lock')
    if ($null -eq $script:lock) {
        Write-LogConsole 'silent-hub' 'youtube auto-resume watcher already running, exiting'
        return
    }
}

$script:textCond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
    [System.Windows.Automation.ControlType]::Text)
$script:buttonCond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
    [System.Windows.Automation.ControlType]::Button)

# Chrome 미디어 세션으로 재생한다. 예 버튼 클릭과 달리 포커스가 바뀌지 않는다.
# Resumed는 실제 재생 상태가 Playing이 되었을 때만 참이다. TryPlayAsync가
# 참을 돌려줘도 팝업이 막고 있으면 Paused로 남을 수 있다.
function Invoke-ResumePlay {
    param($Media)
    if (-not $Media) { $Media = Get-ChromeMediaSession }
    if (-not $Media) { return @{ Resumed = $false; Detail = 'no-chrome-session' } }
    if ($Media.Status -eq 'Playing') { return @{ Resumed = $true; Detail = 'already-playing' } }
    $played = Wait-WinRt ($Media.Session.TryPlayAsync()) ([bool])
    Start-Sleep -Milliseconds 500
    $after = "$($Media.Session.GetPlaybackInfo().PlaybackStatus)"
    return @{ Resumed = ($after -eq 'Playing'); Detail = "play-result=$played status=$($Media.Status)->$after" }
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
$script:lastAdPausedLog = ''
# 비활성 탭이라 유튜브 창이 없어도 광고 일시정지는 여기서 잡는다.
# 미디어 세션 조회는 재시도 간격으로만 한다.
function Invoke-AdPausedResume {
    param($cfg)
    if (((Get-Date) - $script:lastAdCheck).TotalSeconds -lt $cfg.retrySeconds) { return 0 }
    $script:lastAdCheck = Get-Date
    $media = Get-ChromeMediaSession
    if (-not $media) { return 0 }
    if ($media.Status -eq 'Playing' -and
        $media.DurationSeconds -gt $cfg.adMaxDurationSeconds -and $media.Title) {
        $script:mainTitle = $media.Title
        $script:lastAdPausedLog = ''
        return 0
    }
    if ($media.Status -ne 'Paused') { $script:lastAdPausedLog = ''; return 0 }
    if (-not (Test-AdTitle -media $media -cfg $cfg -mainTitle $script:mainTitle)) {
        $script:lastAdPausedLog = ''
        return 0
    }
    $play = Invoke-ResumePlay $media
    $path = if ($play.Resumed) { 'smtc-resumed' } else { 'smtc-not-resumed' }
    $msg = "youtube ad paused: path=$path media-session $($play.Detail) title=$($media.Title) artist=$($media.Artist) duration=$([int]$media.DurationSeconds)s main=$($script:mainTitle)"
    # 같은 결과를 재시도 간격마다 반복 기록하지 않는다(결과가 바뀔 때만).
    if ($script:lastAdPausedLog -ne $msg) {
        $script:lastAdPausedLog = if ($play.Resumed) { '' } else { $msg }
        Write-YouTubeWatcherLog $msg
    }
    if ($play.Resumed) { return 1 }
    return 0
}

# 프롬프트 문구 찾기: 유튜브 창의 텍스트 요소에서 이어서 시청 문구를 찾는다.
function Get-ResumePromptText {
    param($Window)
    foreach ($txt in $Window.FindAll([System.Windows.Automation.TreeScope]::Descendants, $script:textCond)) {
        try { $name = [string]$txt.Current.Name } catch { continue }
        if ($name -match $resumeTextPattern) { return $name }
    }
    return $null
}

# 프롬프트의 예/Yes 버튼 찾기. 꺼진 버튼은 누를 수 없으므로 쓰지 않는다.
function Find-ResumeConfirmButton {
    param($Window)
    foreach ($cand in $Window.FindAll([System.Windows.Automation.TreeScope]::Descendants, $script:buttonCond)) {
        try {
            if ([string]$cand.Current.Name -notmatch $resumeConfirmNamePattern) { continue }
            if (-not $cand.Current.IsEnabled) { continue }
            return $cand
        } catch { continue } # UIA 트리 재구성 중 사라진 요소는 건너뛴다
    }
    return $null
}

# 예/Yes 버튼을 못 찾았을 때 로그에 남길 비슷한 이름(최대 5개).
function Get-ResumeLikeButtonLabel {
    param($Window)
    $names = @()
    foreach ($cand in $Window.FindAll([System.Windows.Automation.TreeScope]::Descendants, $script:buttonCond)) {
        try {
            $name = [string]$cand.Current.Name
            if ($name -and $name -match '(?i)예|yes|계속|continue|다시|resume' -and $names.Count -lt 5) { $names += $name }
        } catch { continue } # UIA 트리 재구성 중 사라진 요소는 건너뛴다
    }
    return $names
}

$script:lastPromptLog = ''
# 같은 결과를 재시도 간격마다 반복 기록하지 않는다(경로가 바뀌면 다시 남긴다).
function Write-ResumePromptLog {
    param([string]$Msg, [string]$Level = 'info')
    if ($script:lastPromptLog -eq $Msg) { return }
    $script:lastPromptLog = $Msg
    Write-YouTubeWatcherLog $Msg $Level
}

# 이어서 시청 프롬프트 해제:
# ① SMTC TryPlayAsync() 우선(포커스 비변화) → ② 재생이 재개되지 않고
#    유튜브 창이 이미 전면일 때만 예/Yes 버튼 InvokePattern 클릭(폴백).
#    배경 창이면 포커스를 뺏지 않도록 누르지 않고 background-skipped로 남긴다.
function Invoke-ResumePrompt {
    param($Window, [string]$PromptText, [bool]$IsForeground, [string]$WindowTitle)
    $play = Invoke-ResumePlay
    if ($play.Resumed) {
        Write-ResumePromptLog "youtube resume prompt: path=smtc-resumed detail=$($play.Detail) prompt=[$PromptText] title=[$WindowTitle]"
        return $true
    }
    if (-not $IsForeground) {
        Write-ResumePromptLog "youtube resume prompt: path=background-skipped detail=$($play.Detail) prompt=[$PromptText] title=[$WindowTitle]"
        return $false
    }
    $btn = Find-ResumeConfirmButton -Window $Window
    if (-not $btn) {
        $nearMiss = @(Get-ResumeLikeButtonLabel -Window $Window)
        Write-ResumePromptLog "youtube resume prompt: path=dialog-not-found detail=$($play.Detail) nearMiss=[$($nearMiss -join ' | ')] prompt=[$PromptText] title=[$WindowTitle]" 'warn'
        return $false
    }
    try {
        $invoke = $btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
        $invoke.Invoke()
        Start-Sleep -Milliseconds 700
        $media = Get-ChromeMediaSession
        $status = if ($media) { $media.Status } else { 'no-chrome-session' }
        Write-ResumePromptLog "youtube resume prompt: path=dialog-clicked button=$($btn.Current.Name) status=$status prompt=[$PromptText] title=[$WindowTitle]"
        return $true
    } catch {
        Write-ResumePromptLog "youtube resume prompt: path=dialog-click-failed button=$($btn.Current.Name) error=$($_.Exception.Message)" 'warn'
        return $false
    }
}

$script:lastPromptCheck = [DateTime]::MinValue
$script:ytPresent = $false
function Invoke-AutoResumeOnce {
    param($cfg)
    if (-not $cfg) { $cfg = Get-AutoResumeConfig }
    if (-not $cfg.enabled) { return 0 }
    $actions = 0
    # 비활성 탭이라 유튜브 창이 없어도 광고 일시정지는 여기서 잡는다.
    try { $actions += Invoke-AdPausedResume $cfg }
    catch { Write-YouTubeWatcherLog "youtube ad paused check failed error=$($_.Exception.Message)" 'warn' }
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
        # 프롬프트 문구 전체 탐색은 비싸므로 재시도 간격(retrySeconds)마다만 한다.
        if (((Get-Date) - $script:lastPromptCheck).TotalSeconds -lt $cfg.retrySeconds) { continue }
        $script:lastPromptCheck = Get-Date
        $promptText = Get-ResumePromptText -Window $win
        if (-not $promptText) {
            $script:lastPromptLog = ''
            continue
        }
        if (Invoke-ResumePrompt -Window $win -PromptText $promptText -IsForeground $isForeground -WindowTitle $winTitle) {
            $actions++
        }
    }
    return $actions
}

# 읽기 전용 진단: 버튼을 누르지 않고 보이는 창 제목·유튜브 창 판정·프롬프트
# 문구·예/Yes 버튼 이름·미디어 세션만 출력한다 (Windows 디버깅용).
function Invoke-AutoResumeDiagnose {
    $cfg = Get-AutoResumeConfig
    Write-Output "youtube auto-resume diagnose: textPattern=$resumeTextPattern confirmPattern=$resumeConfirmNamePattern"
    Write-Output "config: enabled=$($cfg.enabled) pollSeconds=$($cfg.pollSeconds) retrySeconds=$($cfg.retrySeconds) adMaxDurationSeconds=$($cfg.adMaxDurationSeconds) adTitlePatterns=[$($cfg.adTitlePatterns -join ' | ')]"
    $allTitles = @([ForegroundCheck]::ListVisibleTitles($false))
    Write-Output "visible windows ($($allTitles.Count)):"
    foreach ($title in $allTitles) {
        $mark = if (Test-YouTubeWindowTitle $title) { 'MATCH' } else { 'no' }
        Write-Output "  [$mark] $title"
    }
    $ytWin = Get-YouTubeWindow
    if (-not $ytWin) {
        Write-Output 'youtube window: not found'
    } else {
        $winTitle = [string]$ytWin.Current.Name
        $winHandle = [IntPtr]$ytWin.Current.NativeWindowHandle
        $winForeground = ($winHandle -eq [ForegroundCheck]::GetForegroundWindow())
        Write-Output "youtube window: hwnd=$winHandle foreground=$winForeground title=[$winTitle]"
        $promptText = Get-ResumePromptText -Window $ytWin
        Write-Output "resume prompt: $(if ($promptText) { "FOUND [$promptText]" } else { 'not found' })"
        $names = @()
        foreach ($b in $ytWin.FindAll([System.Windows.Automation.TreeScope]::Descendants, $script:buttonCond)) {
            try { $n = [string]$b.Current.Name } catch { continue } # UIA 트리 재구성 중 사라진 요소는 건너뛴다
            if (-not $n) { continue }
            $tag = if (Test-ResumeConfirmButtonName $n) { ' [RESUME-CONFIRM]' } elseif ($n -match '(?i)예|yes|계속|continue|다시|resume') { ' [resume-like]' } else { '' }
            $names += "$n$tag"
        }
        Write-Output "buttons ($($names.Count)):"
        foreach ($line in @($names | Select-Object -First 80)) { Write-Output "  $line" }
    }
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
    Invoke-AutoResumeDiagnose
    return
}

if ($Once) {
    $n = Invoke-AutoResumeOnce
    Write-Output "youtube auto-resume once: actions=$n"
    return
}

$startCfg = Get-AutoResumeConfig
Write-YouTubeWatcherLog "youtube auto-resume watcher started enabled=$($startCfg.enabled) pollSeconds=$($startCfg.pollSeconds) retrySeconds=$($startCfg.retrySeconds) adMaxDurationSeconds=$($startCfg.adMaxDurationSeconds)"
while ($true) {
    $cfg = Get-AutoResumeConfig
    try { [void](Invoke-AutoResumeOnce $cfg) } catch { Write-YouTubeWatcherLog "auto-resume error=$($_.Exception.Message)" 'warn' }
    # 유튜브 창이 없으면 천천히 폴링한다.
    $sleepSeconds = if ($script:ytPresent) { $cfg.pollSeconds } else { [Math]::Max($cfg.pollSeconds, 5) }
    Start-Sleep -Seconds $sleepSeconds
}
