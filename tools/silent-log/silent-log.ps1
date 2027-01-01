# Logging helpers for the Windows setup entry points: devices\desktop\setup.ps1,
# devices\generic-windows\setup.ps1, devices\titan-s260\setup.ps1, devices\thinkpad-s2-2g\setup.ps1).
# Dot-source after the repo is available:
#   Start-SetupLog     move the bootstrap transcript into <repo>\logs\<platform>-<stamp>\ and write an environment header
#   Invoke-Step        run one setup step, keep going on failure, return its result (OK / SKIP / FAIL)
#                      A step reports "already set up" by setting $global:SetupStepSkipped = $true before returning
#   Write-SetupSummary print the result table

# 공용 로그 형식 (설계: docs/architecture/setup-log-format.md)
# 콘솔은 datetime > 앱 > 모듈 > 메시지, 파일 로그는 logfmt 원본 한 줄을 함께 남긴다.
# 앱 이름은 환경변수 SILENT_LOG_APP으로 바꿔 끼우고, 없으면 silent_sdk다.

# logfmt 값 이스케이프: 비었거나 공백·=·"·\·제어문자가 있으면 큰따옴표로 감싼다.
# 탭·개행·CR 말고 다른 제어문자는 터미널 이스케이프 오염을 막기 위해 지운다.
function ConvertTo-LogfmtValue([AllowEmptyString()][string]$Value) {
    if ($null -eq $Value) { $Value = '' }
    $v = $Value -replace '[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', ''
    if ($v -eq '' -or $v -match '[ \t\r\n=\"\\]') {
        $v = $v.Replace('\', '\\').Replace('"', '\"')
        $v = $v.Replace("`r", '\r').Replace("`n", '\n').Replace("`t", '\t')
        return "`"$v`""
    }
    return $v
}

# 콘솔 한 줄: YYYY-MM-DD HH:MM:SS.fff [<app>][<module>] <msg>
function Write-LogConsole([string]$Module, [string]$Msg) {
    $app = $env:SILENT_LOG_APP
    if (-not $app) { $app = 'silent_sdk' }
    $cleanModule = ($Module -replace '[\r\n]', ' ') -replace '[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', ''
    $clean = ($Msg -replace '[\r\n]', ' ') -replace '[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', ''
    Write-Host "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss.fff') [$app][$cleanModule] $clean"
}

# logfmt 한 줄 병기: 기존 사람이 읽는 줄은 그대로 두고, 기계가 뽑을 수 있는
# 줄을 함께 남긴다 (grep 'level=' 로 단계 결과와 소요 시간을 추출)
function Format-LogfmtLine([string]$Level, [string]$Msg, $Fields) {
    $ts = Get-Date -Format 'yyyy-MM-ddTHH:mm:sszzz'
    $hostName = "$env:COMPUTERNAME".ToLowerInvariant()
    if (-not $hostName) { $hostName = 'unknown' }
    $line = "ts=$ts level=$Level msg=$(ConvertTo-LogfmtValue $Msg) host=$(ConvertTo-LogfmtValue $hostName)"
    foreach ($key in $Fields.Keys) {
        # 키 형식이 아닌 항목은 파싱을 깨뜨리므로 버린다.
        if ("$key" -notmatch '^[A-Za-z0-9_]+$') { continue }
        if ($key -in @('ts', 'level', 'msg', 'host')) { continue }
        if ($null -eq $Fields[$key]) { continue }
        $line += " $key=$(ConvertTo-LogfmtValue "$($Fields[$key])")"
    }
    return $line
}

function Write-Logfmt([string]$Level, [string]$Msg, $Fields) {
    Write-Host (Format-LogfmtLine -Level $Level -Msg $Msg -Fields $Fields)
}

# 파일 로그 회전 상한: 1 MB × 3개 보관, 회전본 보관 기간 14일
# (silent_log.py의 MAX_LOG_BYTES·LOG_KEEP·LOG_KEEP_DAYS와 같은 기준)
$script:LogMaxBytes = 1000000
$script:LogKeep = 3
$script:LogKeepDays = 14

# 상한에 닿은 로그 파일을 회전하고 보관 기간이 지난 회전본을 지운다.
# 회전본은 <FullPath>.1(가장 최근) ~ <FullPath>.<Keep>이고, 원본은 <FullPath>.1로 옮긴다.
function Invoke-LogRotation {
    param(
        [Parameter(Mandatory = $true)][string]$FullPath,
        [long]$MaxBytes = $script:LogMaxBytes,
        [int]$Keep = $script:LogKeep,
        [int]$KeepDays = $script:LogKeepDays
    )
    try {
        if ($KeepDays -gt 0) {
            $cutoff = (Get-Date).AddDays(-$KeepDays)
            for ($index = 1; $index -le $Keep; $index++) {
                $rotated = "${FullPath}.$index"
                if (-not [System.IO.File]::Exists($rotated)) { continue }
                if ([System.IO.File]::GetLastWriteTime($rotated) -lt $cutoff) {
                    [System.IO.File]::Delete($rotated)
                }
            }
        }
        if (-not [System.IO.File]::Exists($FullPath)) { return $false }
        if ((New-Object System.IO.FileInfo($FullPath)).Length -lt $MaxBytes) { return $false }
        for ($index = $Keep - 1; $index -ge 1; $index--) {
            $src = "${FullPath}.$index"
            if (-not [System.IO.File]::Exists($src)) { continue }
            $dst = "${FullPath}.$($index + 1)"
            if ([System.IO.File]::Exists($dst)) { [System.IO.File]::Delete($dst) }
            [System.IO.File]::Move($src, $dst)
        }
        $first = "${FullPath}.1"
        if ([System.IO.File]::Exists($first)) { [System.IO.File]::Delete($first) }
        [System.IO.File]::Move($FullPath, $first)
        return $true
    } catch {
        Write-Verbose "Log rotation failed for ${FullPath}: $($_.Exception.Message)"
        return $false
    }
}

# logfmt 한 줄을 파일에 덧붙인다. 폴더가 없으면 만들고, 상한을 넘으면 먼저 회전한다.
function Write-LogfmtFile([string]$Path, [string]$Level, [string]$Msg, $Fields) {
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    $fullPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path)
    Invoke-LogRotation -FullPath $fullPath
    [System.IO.File]::AppendAllText($fullPath, (Format-LogfmtLine -Level $Level -Msg $Msg -Fields $Fields) + "`n", (New-Object System.Text.UTF8Encoding($false)))
}

function Start-SetupLog([string]$Repo, [string]$Platform, [string]$Stamp, [string]$BootstrapLog) {
    $logDir = Join-Path $Repo "logs\$Platform-$Stamp"
    New-Item -ItemType Directory -Force $logDir | Out-Null

    # Continue the transcript started before the repo existed, now inside the repo
    $log = Join-Path $logDir 'setup.log'
    Stop-Transcript | Out-Null
    Move-Item $BootstrapLog $log -Force
    Start-Transcript -Path $log -Append | Out-Null

    # Step scripts write installer logs here (falls back to TEMP when run alone)
    $env:SILENT_SDK_LOG_DIR = $logDir

    # Full path: a session opened before Git was installed does not have it on PATH
    $git = "$env:ProgramFiles\Git\cmd\git.exe"
    $commit = 'unknown (no git)'
    if (-not (Test-Path "$Repo\.git")) {
        # Only when getting the repo failed and an older zip download is used as is
        $commit = 'not a git clone (older zip download)'
    } elseif (Test-Path $git) {
        $commit = & $git -C $Repo rev-parse --short HEAD
        $tag = & $git -C $Repo describe --tags --abbrev=0 2>$null
        if ($tag) { $commit = "$tag ($commit)" }
    }
    Write-Host "Repo:       $Repo @ $commit"
    Write-Host "Logs:       $logDir"
    return $logDir
}

function Invoke-Step([string]$Name, [scriptblock]$Action) {
    Write-Host ''
    Write-LogConsole -Module $Name -Msg 'started'
    Write-Logfmt -Level 'info' -Msg 'Step started' -Fields ([ordered]@{ module = $Name })
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $result = 'OK'
    $message = ''
    $global:SetupStepSkipped = $false
    try {
        # Route all output through the host so native tool output also lands in the transcript
        & $Action | Out-Host
        if ($global:SetupStepSkipped) { $result = 'SKIP' }
    } catch {
        $result = 'FAIL'
        $message = $_.Exception.Message
        Write-Host "ERROR: $message" -ForegroundColor Red
        Write-Host $_.ScriptStackTrace
    }
    $timer.Stop()
    $time = $timer.Elapsed.ToString('mm\:ss')
    $seconds = [int]$timer.Elapsed.TotalSeconds
    if ($message) {
        Write-LogConsole -Module $Name -Msg "$result (${seconds}s) - $message"
    } else {
        Write-LogConsole -Module $Name -Msg "$result (${seconds}s)"
    }
    $level = if ($result -eq 'FAIL') { 'error' } else { 'info' }
    $fields = [ordered]@{ module = $Name; result = $result; seconds = $seconds }
    if ($message) { $fields['reason'] = $message }
    Write-Logfmt -Level $level -Msg 'Step finished' -Fields $fields
    [pscustomobject]@{ Step = $Name; Result = $result; Time = $time; Error = $message }
}

function Write-SetupSummary($Results, [string]$LogDir) {
    $failed = @($Results | Where-Object Result -eq 'FAIL').Count
    $ok = @($Results | Where-Object Result -eq 'OK').Count
    $skipped = @($Results | Where-Object Result -eq 'SKIP').Count
    Write-Host ''
    Write-LogConsole -Module 'setup' -Msg "summary total=$($Results.Count) ok=$ok skipped=$skipped failed=$failed"
    $Results | Format-Table -AutoSize -Wrap | Out-String -Width 200 | Write-Host
    if ($failed) {
        Write-Host "$failed of $($Results.Count) steps failed. See the logs, then run the setup again (finished steps are skipped)." -ForegroundColor Red
    } else {
        Write-Host "All $($Results.Count) steps succeeded or were already set up." -ForegroundColor Green
    }
    Write-Host "Logs: $LogDir"
    $ips = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notlike '169.254.*' -and $_.IPAddress -ne '127.0.0.1' } |
        ForEach-Object IPAddress)
    if ($ips.Count) {
        Write-Host "Host: $env:COMPUTERNAME  User: $env:USERNAME  IP: $($ips -join ', ')"
    } else {
        Write-Host "Host: $env:COMPUTERNAME  User: $env:USERNAME  IP: (none found)"
    }
    $level = if ($failed) { 'error' } else { 'info' }
    Write-Logfmt -Level $level -Msg 'Setup summary' -Fields ([ordered]@{ total = $Results.Count; ok = $ok; skipped = $skipped; failed = $failed; user = $env:USERNAME })
}
