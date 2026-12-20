# Logging helpers for the Windows setup entry points (devices\desktop\setup.ps1,
# devices\generic-windows\setup.ps1, devices\titan-s260\setup.ps1, devices\thinkpad-s2-2g\setup.ps1).
# Dot-source after the repo is available:
#   Start-SetupLog     move the bootstrap transcript into <repo>\logs\<platform>-<stamp>\ and write an environment header
#   Invoke-Step        run one setup step, keep going on failure, return its result (OK / SKIP / FAIL)
#                      A step reports "already set up" by setting $global:SetupStepSkipped = $true before returning
#   Write-SetupSummary print the result table

# logfmt 한 줄 병기: 기존 사람이 읽는 줄은 그대로 두고, 기계가 뽑을 수 있는
# 줄을 함께 남긴다 (grep 'level=' 로 단계 결과와 소요 시간을 추출)
function Write-Logfmt([string]$Level, [string]$Msg, $Fields) {
    $ts = Get-Date -Format 'yyyy-MM-ddTHH:mm:sszzz'
    $line = "ts=$ts level=$Level msg=`"$Msg`" host=$env:COMPUTERNAME"
    foreach ($key in $Fields.Keys) { $line += " $key=$($Fields[$key])" }
    Write-Host $line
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

    $os = Get-CimInstance Win32_OperatingSystem
    $edition = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').EditionID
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
    $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    Write-Host "Platform:   $Platform"
    Write-Host "Hostname:   $env:COMPUTERNAME / User: $env:USERNAME"
    Write-Host "OS:         $($os.Caption) ($edition, $($os.Version))"
    $system = Get-CimInstance Win32_ComputerSystem
    $board = Get-CimInstance Win32_BaseBoard
    Write-Host "Hardware:   $($system.Manufacturer) $($system.Model) / board: $($board.Manufacturer) $($board.Product)"
    Write-Host "PowerShell: $($PSVersionTable.PSVersion)"
    Write-Host "Admin:      $isAdmin"
    Write-Host "Repo:       $Repo @ $commit"
    Write-Host "Logs:       $logDir"
    return $logDir
}

function Invoke-Step([string]$Name, [scriptblock]$Action) {
    Write-Host ''
    Write-Host "=== [$Name] started $(Get-Date -Format 'HH:mm:ss')"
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
    Write-Host "=== [$Name] $result ($time)"
    $level = if ($result -eq 'FAIL') { 'error' } else { 'info' }
    Write-Logfmt -Level $level -Msg 'Step finished' -Fields ([ordered]@{ module = $Name; result = $result; seconds = [int]$timer.Elapsed.TotalSeconds })
    [pscustomobject]@{ Step = $Name; Result = $result; Time = $time; Error = $message }
}

function Write-SetupSummary($Results, [string]$LogDir) {
    Write-Host ''
    Write-Host '=== Summary'
    $Results | Format-Table -AutoSize -Wrap | Out-String -Width 200 | Write-Host
    $failed = @($Results | Where-Object Result -eq 'FAIL').Count
    if ($failed) {
        Write-Host "$failed of $($Results.Count) steps failed. See the logs, then run the setup again (finished steps are skipped)." -ForegroundColor Red
    } else {
        Write-Host "All $($Results.Count) steps succeeded or were already set up." -ForegroundColor Green
    }
    Write-Host "Logs: $LogDir"
    $ok = @($Results | Where-Object Result -eq 'OK').Count
    $skipped = @($Results | Where-Object Result -eq 'SKIP').Count
    $level = if ($failed) { 'error' } else { 'info' }
    Write-Logfmt -Level $level -Msg 'Setup summary' -Fields ([ordered]@{ total = $Results.Count; ok = $ok; skipped = $skipped; failed = $failed })
}
