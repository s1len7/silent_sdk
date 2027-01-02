# Shared tray busy-action helpers (issue #209 Batch 0).
# Generalizes the PR #213 layout-fix busy pattern: Start-Job + 100ms WinForms
# Timer, Braille spinner in the tray tooltip/menu, busy icon, 3s delayed notice,
# watchdog, one completion path with finally restore, and *_ms logfmt records.
# Dot-sourcing defines defaults and functions only (no Add-Type compile, no UI
# or process side effects). tray-status.ps1 dot-sources this file.
# Batch 1 wires the individual tray actions to Invoke-TrayBusyAction and adds
# $script:trayBusy to the Sync-TrayIcon ownership guard.

$script:trayBusySpinnerFrames = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'
$script:trayBusyPollMs = 100
$script:trayBusySlowNoticeMs = 3000
$script:trayBusyWatchdogMs = 70000
$script:trayBusy = $null

function Get-TrayBusyIcon {
    # DeepSkyBlue dot + white badge matches the PR #213 busy icon and stays
    # distinct from service (gray/lime/orange/red) and SSH badge states.
    # Reuse the cached Get-DotIcon singleton so busy states cannot leak GDI handles.
    return (Get-DotIcon ([System.Drawing.Color]::DeepSkyBlue) ([System.Drawing.Color]::White))
}

function Format-TrayBusyText {
    # Prepend the current Braille spinner frame to a status phrase such as
    # '업데이트 확인 중...'. The frame advances on every poll tick.
    param([string]$Label, [int]$Frame = 0)
    $frames = $script:trayBusySpinnerFrames
    $spin = $frames[$Frame % $frames.Length]
    return "$spin $Label"
}

function Set-TrayBusyMenuItem {
    # Tray menu label/enabled state only (no system change, no ShouldProcess prompt).
    [Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSUseShouldProcessForStateChangingFunctions', '', Justification = 'Tray menu item text and enabled state only')]
    param([string]$Text, [bool]$Enabled, $Item = $null)
    try {
        $target = $Item
        if ($null -eq $target -and $null -ne $script:trayBusy) { $target = $script:trayBusy.MenuItem }
        if ($null -eq $target -or $target.IsDisposed) { return }
        if ($target.Text -ne $Text) { $target.Text = $Text }
        if ($target.Enabled -ne $Enabled) { $target.Enabled = $Enabled }
    } catch { Write-Verbose $_.Exception.Message }
}

function Clear-TrayBusyTimer {
    try {
        $state = $script:trayBusy
        if ($null -ne $state -and $null -ne $state.Timer) {
            $state.Timer.Stop()
            $state.Timer.Dispose()
            $state.Timer = $null
        }
    } catch { Write-Verbose $_.Exception.Message }
}

function Write-TrayBusyEvent {
    # logfmt record in tmp\logs\tray-events.log; a log failure never blocks the action.
    param([string]$Level, [string]$EventName, $Fields)
    try {
        $logPath = Join-Path $repoRoot 'tmp\logs\tray-events.log'
        $null = Write-LogfmtFile $logPath $Level $EventName $Fields
    } catch { $null = $_ }
}

function Invoke-TrayBusyFinish {
    # Single completion path (job exit, watchdog timeout, polling error):
    # receive the job output, measure total_ms, write the {Key}-done logfmt
    # record, run OnComplete (if any), then always restore timer, menu item,
    # busy flag and tray icon in finally.
    param([bool]$TimedOut = $false)
    $state = $script:trayBusy
    if ($null -eq $state) { return }
    $job = $state.Job
    $totalMs = if ($null -ne $state.Started) { [int][Math]::Round($state.Started.Elapsed.TotalMilliseconds) } else { 0 }
    $result = $null
    $jobError = ''
    $ok = $true
    $exitCode = 0
    try {
        if ($TimedOut) {
            $ok = $false
            $exitCode = -1
            if ($null -ne $job) {
                try { Stop-Job -Job $job -ErrorAction SilentlyContinue } catch { $null = $_ }
            }
        } elseif ($null -ne $job) {
            try {
                $result = Receive-Job -Job $job -ErrorAction Stop
            } catch {
                $ok = $false
                $exitCode = -1
                $jobError = (($_.Exception.Message) -replace '[\r\n]+', ' ').Trim()
            }
        }
        $metric = if ($state.Metric) { [string]$state.Metric } else { 'total' }
        $doneFields = @{
            key = $state.Key
            ok = $(if ($ok) { 1 } else { 0 })
            total_ms = $totalMs
            exit_code = $exitCode
            timed_out = $(if ($TimedOut) { 1 } else { 0 })
        }
        if ($metric -ne 'total') { $doneFields["$($metric)_ms"] = $totalMs }
        if ($jobError) { $doneFields['error'] = $jobError }
        Write-TrayBusyEvent -Level 'info' -EventName "$($state.Key)-done" -Fields $doneFields
        Write-LogConsole 'silent-hub' "$($state.Key) done total_ms=$totalMs exit_code=$exitCode timed_out=$([int]$TimedOut) ok=$ok"
        if ($TimedOut) {
            $seconds = [int]($state.WatchdogMs / 1000)
            Show-TrayNotice -Text "$($state.Label) 응답이 없어 중단했습니다 (${seconds}초)." -TipIcon 'Warning'
        } elseif (-not $ok -and $null -eq $state.OnComplete) {
            Show-TrayNotice -Text "$($state.Label) 실패: $jobError" -TipIcon 'Warning'
        }
        if ($null -ne $state.OnComplete) {
            $ctx = @{
                Key = $state.Key
                Label = $state.Label
                Ok = $ok
                TimedOut = $TimedOut
                Result = $result
                Error = $jobError
                TotalMs = $totalMs
                ExitCode = $exitCode
            }
            try { & $state.OnComplete $ctx } catch { Write-TrayError "$($state.Key)-complete" $_ }
        }
    } finally {
        Clear-TrayBusyTimer
        $item = $state.MenuItem
        if ($null -ne $item) {
            try {
                if (-not $item.IsDisposed) {
                    $item.Text = $state.MenuItemText
                    $item.Enabled = $state.MenuItemEnabled
                }
            } catch { Write-Verbose $_.Exception.Message }
        }
        if ($null -ne $job) {
            try { Remove-Job -Job $job -Force -ErrorAction SilentlyContinue } catch { $null = $_ }
        }
        $script:trayBusy = $null
        try { Sync-TrayIcon } catch { Write-Verbose $_.Exception.Message }
    }
}

function Invoke-TrayBusyTick {
    try {
        $state = $script:trayBusy
        if ($null -eq $state) { Clear-TrayBusyTimer; return }
        $job = $state.Job
        if ($null -ne $job -and $job.State -notin @('Running', 'NotStarted')) {
            Invoke-TrayBusyFinish -TimedOut $false
            return
        }
        $totalMs = if ($null -ne $state.Started) { [int]$state.Started.ElapsedMilliseconds } else { 0 }
        if ($totalMs -ge $state.WatchdogMs) {
            Write-LogConsole 'silent-hub' "tray-busy watchdog key=$($state.Key) after ${totalMs}ms"
            Invoke-TrayBusyFinish -TimedOut $true
            return
        }
        # Second of the two balloon cases: only when the run is taking 3s or more.
        if (-not $state.SlowNoticeShown -and $totalMs -ge $state.SlowNoticeMs) {
            $state.SlowNoticeShown = $true
            $slowText = if ($state.SlowNoticeText) { $state.SlowNoticeText } else { $state.Label }
            Show-TrayNotice -Text $slowText -TipIcon 'Info'
        }
        $state.Frame++
        $spinText = Format-TrayBusyText -Label $state.Label -Frame $state.Frame
        if ($null -ne $state.MenuItem) {
            Set-TrayBusyMenuItem -Text $spinText -Enabled $false -Item $state.MenuItem
        }
        if (-not $state.NoTooltip) {
            $tipText = "$script:appName · $spinText"
            if ($tipText.Length -gt 63) { $tipText = $tipText.Substring(0, 63) }
            if ($icon.Text -ne $tipText) { $icon.Text = $tipText }
        }
    } catch {
        Write-Verbose $_.Exception.Message
        if ($null -ne $script:trayBusy) {
            try { Invoke-TrayBusyFinish -TimedOut $true } catch { Write-TrayError 'tray-busy' $_ }
        } else {
            Write-TrayError 'tray-busy' $_
        }
    }
}

function Invoke-TrayBusyAction {
    # Asynchronous tray busy runner for user-triggered actions (issue #209).
    # Returns $true when the job started and $false when skipped or on a start error.
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][string]$Key,
        [Parameter(Mandatory = $true)][string]$Label,
        [Parameter(Mandatory = $true)][scriptblock]$Action,
        [object[]]$ActionArgs = @(),
        $MenuItem = $null,
        [string]$Metric = '',
        [int]$WatchdogMs = 0,
        [int]$SlowNoticeMs = 0,
        [int]$PollMs = 0,
        [string]$SlowNoticeText = '',
        [switch]$NoBusyIcon,
        [switch]$NoTooltip,
        [scriptblock]$OnComplete = $null
    )
    if ($null -ne $script:trayBusy) {
        Write-TrayBusyEvent -Level 'info' -EventName "$Key-skip" -Fields @{ reason = 'already-running'; busy = $script:trayBusy.Key }
        Write-LogConsole 'silent-hub' "$Key skip reason=already-running busy=$($script:trayBusy.Key)"
        return $false
    }
    if ($WatchdogMs -le 0) { $WatchdogMs = $script:trayBusyWatchdogMs }
    if ($SlowNoticeMs -le 0) { $SlowNoticeMs = $script:trayBusySlowNoticeMs }
    if ($PollMs -le 0) { $PollMs = $script:trayBusyPollMs }
    $metricName = if ($Metric) { $Metric } else { ($Key -replace '[^A-Za-z0-9_]+', '_') }
    $state = @{
        Key = $Key
        Label = $Label
        Metric = $metricName
        Job = $null
        Timer = $null
        MenuItem = $MenuItem
        MenuItemText = ''
        MenuItemEnabled = $true
        Frame = 0
        Started = $null
        WatchdogMs = $WatchdogMs
        SlowNoticeMs = $SlowNoticeMs
        SlowNoticeShown = $false
        SlowNoticeText = $SlowNoticeText
        OnComplete = $OnComplete
        NoTooltip = [bool]$NoTooltip
    }
    if ($null -ne $MenuItem) {
        $state.MenuItemText = [string]$MenuItem.Text
        $state.MenuItemEnabled = [bool]$MenuItem.Enabled
    }
    try {
        $script:trayBusy = $state
        $state.Started = [System.Diagnostics.Stopwatch]::StartNew()
        $job = Start-Job -ScriptBlock $Action -ArgumentList $ActionArgs
        if ($null -eq $job) { throw "Start-Job returned no job for $Key" }
        $state.Job = $job
        Write-TrayBusyEvent -Level 'info' -EventName "$Key-start" -Fields @{ key = $Key; job_id = $job.Id }
        Write-LogConsole 'silent-hub' "$Key started job_id=$($job.Id)"
        $spinText = Format-TrayBusyText -Label $Label -Frame 0
        if (-not $NoBusyIcon) { $icon.Icon = Get-TrayBusyIcon }
        if ($null -ne $MenuItem) { Set-TrayBusyMenuItem -Text $spinText -Enabled $false -Item $MenuItem }
        if (-not $NoTooltip) { Show-TrayBusyTip "$script:appName · $spinText" }
        Clear-TrayBusyTimer
        $busyTimer = New-Object System.Windows.Forms.Timer
        $busyTimer.Interval = $PollMs
        $busyTimer.Add_Tick({ Invoke-TrayBusyTick })
        $state.Timer = $busyTimer
        $busyTimer.Start()
        return $true
    } catch {
        Clear-TrayBusyTimer
        if ($null -ne $state.Job) {
            try { Remove-Job -Job $state.Job -Force -ErrorAction SilentlyContinue } catch { $null = $_ }
        }
        if ($null -ne $MenuItem) {
            try {
                if (-not $MenuItem.IsDisposed) {
                    $MenuItem.Text = $state.MenuItemText
                    $MenuItem.Enabled = $state.MenuItemEnabled
                }
            } catch { Write-Verbose $_.Exception.Message }
        }
        $script:trayBusy = $null
        Write-TrayError $Key $_
        try { Sync-TrayIcon } catch { Write-Verbose $_.Exception.Message }
        return $false
    }
}
