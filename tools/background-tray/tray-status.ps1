# Tray indicator for background services started at logon.
# Hybrid: WMI process events update immediately, polling verifies periodically.
# Poll interval is configurable in tray-config.json (pollSeconds, 0 disables polling).
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Management

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$configPath = Join-Path $scriptDir 'tray-config.json'
$lastExit = @{}

$services = @(
    @{ Name = 'Freebuff Bridge'; Process = 'node'; Match = 'server.ts'; Port = 7799; Task = 'Freebuff Bridge' },
    @{ Name = 'Open Agent Relay'; Process = 'pythonw'; Match = 'middleware'; Port = 14674; Task = 'Open Agent Relay' },
    @{ Name = 'PhoneBox NAS Tunnel'; Process = 'ssh'; Match = '8770'; Port = 8770; Task = 'PhoneBox NAS Tunnel' },
    @{ Name = 'Hermes Gateway'; Process = 'python'; Match = 'hermes'; Port = 0; Task = '' }
)

function Get-PollInterval {
    try {
        $cfg = Get-Content $configPath -Raw | ConvertFrom-Json
        if ($null -ne $cfg.pollSeconds) { return [int]$cfg.pollSeconds }
    } catch { Write-Verbose $_.Exception.Message }
    return 60
}

function Test-Port([int]$port) {
    if ($port -le 0) { return $true }
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect('127.0.0.1', $port, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne(500)) { $client.EndConnect($iar); return $true }
        return $false
    } catch { return $false } finally { $client.Close() }
}

function Format-Uptime($start) {
    $span = (Get-Date) - $start
    if ($span.TotalHours -ge 1) { return ('{0}h {1}m' -f [int]$span.TotalHours, $span.Minutes) }
    return ('{0}m' -f [Math]::Max(0, [int]$span.TotalMinutes))
}

function Get-ServiceInfo {
    $infos = @()
    foreach ($s in $services) {
        $proc = Get-CimInstance Win32_Process -Filter "Name='$($s.Process).exe'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -like "*$($s.Match)*" } | Select-Object -First 1
        $alive = [bool]$proc
        $portOk = if ($alive) { Test-Port $s.Port } else { $false }
        if (-not $alive -and -not $lastExit.ContainsKey($s.Name)) { $lastExit[$s.Name] = Get-Date }
        if ($alive) { $lastExit.Remove($s.Name) }
        $dot = if ($alive -and $portOk) { [char]0x25CF } elseif ($alive) { [char]0x25D0 } else { [char]0x25CB }
        $detail = if ($alive) {
            $portText = if ($s.Port -gt 0) { if ($portOk) { "$($s.Port) ok" } else { "$($s.Port) no response" } } else { 'process only' }
            "$portText, up $(Format-Uptime $proc.CreationDate)"
        } else {
            "stopped since $($lastExit[$s.Name].ToString('HH:mm'))"
        }
        $infos += @{ Service = $s; Alive = $alive; PortOk = $portOk; Text = "$dot $($s.Name) - $detail" }
    }
    return $infos
}

function Get-DotIcon([System.Drawing.Color]$color) {
    $bmp = New-Object System.Drawing.Bitmap(16, 16)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $brush = New-Object System.Drawing.SolidBrush($color)
    $g.FillEllipse($brush, 1, 1, 14, 14)
    $g.Dispose(); $brush.Dispose()
    return [System.Drawing.Icon]::FromHandle($bmp.GetHicon())
}

$icon = New-Object System.Windows.Forms.NotifyIcon
$icon.Icon = Get-DotIcon ([System.Drawing.Color]::Gray)
$icon.Visible = $true
$menu = New-Object System.Windows.Forms.ContextMenuStrip
$icon.ContextMenuStrip = $menu

function Sync-TrayIcon {
    $infos = Get-ServiceInfo
    $ok = @($infos | Where-Object { $_.Alive -and $_.PortOk }).Count
    $text = "Background services $ok/$($services.Count) ok"
    $icon.Text = $text
    $color = if ($ok -eq $services.Count) { [System.Drawing.Color]::LimeGreen }
             elseif ($ok -eq 0) { [System.Drawing.Color]::Red }
             else { [System.Drawing.Color]::Orange }
    $icon.Icon = Get-DotIcon $color
    $menu.Items.Clear()
    foreach ($info in $infos) {
        $label = $info.Text
        if (-not $info.Alive -and $info.Service.Task) { $label += ' (click to restart)' }
        $item = $menu.Items.Add($label)
        if (-not $info.Alive -and $info.Service.Task) {
            $taskName = $info.Service.Task
            $item.Add_Click({ Start-ScheduledTask -TaskName $taskName; Start-Sleep 3; Sync-TrayIcon }.GetNewClosure())
        } else {
            $item.Enabled = $false
        }
    }
    $menu.Items.Add('-') | Out-Null
    $r = $menu.Items.Add('Refresh')
    $r.Add_Click({ Sync-TrayIcon })
    $e = $menu.Items.Add('Exit indicator')
    $e.Add_Click({ $icon.Visible = $false; [System.Windows.Forms.Application]::Exit() })
}

$names = ($services | ForEach-Object { "TargetInstance.Name = '$($_.Process).exe'" }) -join ' OR '
$watchers = @()
foreach ($evt in '__InstanceCreationEvent', '__InstanceDeletionEvent') {
    $query = "SELECT * FROM $evt WITHIN 2 WHERE TargetInstance ISA 'Win32_Process' AND ($names)"
    $watcher = New-Object System.Management.ManagementEventWatcher($query)
    Register-ObjectEvent -InputObject $watcher -EventName EventArrived -Action {
        $icon.ContextMenuStrip.BeginInvoke([Action]{ Sync-TrayIcon }) | Out-Null
    } | Out-Null
    $watcher.Start()
    $watchers += $watcher
}

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 1000
$script:elapsed = 0
$timer.Add_Tick({
    $script:elapsed++
    $poll = Get-PollInterval
    if ($poll -gt 0 -and $script:elapsed -ge $poll) {
        $script:elapsed = 0
        Sync-TrayIcon
    }
})
$timer.Start()

Sync-TrayIcon
[System.Windows.Forms.Application]::Run()
foreach ($w in $watchers) { $w.Stop(); $w.Dispose() }

