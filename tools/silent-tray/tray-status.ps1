# Tray indicator for background services started at logon.
# Hybrid: WMI process events update immediately, polling verifies periodically.
# Watched services and poll interval live in tray-config.json (pollSeconds,
# 0 disables polling). The config is re-read on every refresh, so adding a
# service there shows up within one poll interval. A service whose process
# name is new also needs a tray restart for its WMI event watcher.
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Management

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = Split-Path -Parent (Split-Path -Parent $scriptDir)
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')
$configPath = Join-Path $scriptDir 'tray-config.json'
# Event handlers run on the WinForms message loop; an unhandled exception
# there pops a .NET Framework dialog on the desktop (seen 2026-12-27:
# PipelineStoppedException from the timer tick). Guard every handler so a
# failure only logs one line and the tray keeps running.
function Write-TrayError {
    param([string]$Where, $Err)
    try {
        $msg = if ($Err -is [System.Exception]) { $Err.Message } else { $Err.Exception.Message }
        Write-LogConsole 'silent-tray' "WARN handler=$Where error=$msg"
    } catch { $null = $_ }
}
[System.Windows.Forms.Application]::SetUnhandledExceptionMode([System.Windows.Forms.UnhandledExceptionMode]::CatchException)
[System.Windows.Forms.Application]::add_ThreadException({
    param($evtSender, $threadEventArgs)
    $null = $evtSender
    Write-TrayError 'thread' $threadEventArgs.Exception
})

# Monitor page server (monitor-server.py): a phone on the same Wi-Fi can
# see and start/stop the watched services. Started headless with the tray;
# only the instance this tray started is stopped on exit.
$script:monitorPort = 8777
$script:monitorProc = $null
$monitorScript = Join-Path $scriptDir 'monitor-server.py'
$monitorTokenPath = Join-Path $scriptDir 'monitor-token.txt'

function Get-MonitorToken {
    if (Test-Path $monitorTokenPath) {
        $token = (Get-Content $monitorTokenPath -Raw -Encoding UTF8).Trim()
        if ($token) { return $token }
    }
    $bytes = New-Object byte[] 18
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $token = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
    Set-Content -Path $monitorTokenPath -Value $token -Encoding ASCII
    return $token
}

function Start-MonitorServer {
    [CmdletBinding(SupportsShouldProcess)]
    param()
    if (-not (Test-Path $monitorScript)) { return }
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect('127.0.0.1', $script:monitorPort, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne(300)) { $client.EndConnect($iar); return }
    } catch { Write-Verbose $_.Exception.Message } finally { $client.Close() }
    $pythonw = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\pythonw.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1
    if (-not $pythonw) {
        Write-LogConsole 'silent-tray' 'WARN pythonw.exe not found, monitor server skipped'
        return
    }
    if ($PSCmdlet.ShouldProcess('monitor-server.py', 'Start')) {
        Get-MonitorToken | Out-Null
        $script:monitorProc = Start-Process -FilePath $pythonw.FullName `
            -ArgumentList "`"$monitorScript`" --port $script:monitorPort" `
            -PassThru
        Write-LogConsole 'silent-tray' "monitor server started pid=$($script:monitorProc.Id) port=$script:monitorPort"
    }
}

function Stop-MonitorServer {
    [CmdletBinding(SupportsShouldProcess)]
    param()
    if ($script:monitorProc -and -not $script:monitorProc.HasExited) {
        if ($PSCmdlet.ShouldProcess('monitor-server.py', 'Stop')) {
            Stop-Process -Id $script:monitorProc.Id -Force -ErrorAction SilentlyContinue
            Write-LogConsole 'silent-tray' "monitor server stopped pid=$($script:monitorProc.Id)"
        }
    }
}
$lastExit = @{}

# Singleton: one tray indicator per user. A second launch (task restart,
# manual run, SSH session) exits instead of stacking another icon. A file
# lock is used instead of a named mutex because Local\ mutexes are scoped
# to a logon session, so an SSH launch would not see the desktop instance.
$lockDir = $PSScriptRoot
if (-not (Test-Path $lockDir)) { New-Item -ItemType Directory -Path $lockDir | Out-Null }
try {
    $script:singletonLock = [System.IO.File]::Open(
        (Join-Path $lockDir 'silent-tray.lock'),
        [System.IO.FileMode]::OpenOrCreate,
        [System.IO.FileAccess]::ReadWrite,
        [System.IO.FileShare]::None)
} catch [System.IO.IOException] {
    Write-LogConsole 'silent-tray' 'another tray instance is running, exiting'
    return
}

# Fallback used only when tray-config.json is missing or has no services.
$defaultServices = @(
    @{ Name = 'Freebuff Bridge'; Process = 'node'; Match = 'server.ts'; Port = 7799; Task = 'Freebuff Bridge' },
    @{ Name = 'Open Agent Relay'; Process = 'pythonw'; Match = 'middleware'; Port = 14674; Task = 'Open Agent Relay' },
    @{ Name = 'PhoneBox NAS Tunnel'; Process = 'ssh'; Match = '8770'; Port = 8770; Task = 'PhoneBox NAS Tunnel' },
    @{ Name = 'Hermes Gateway'; Process = 'python'; Match = 'hermes_cli.main gateway'; Port = 0; Task = '' }
)
$script:services = $defaultServices

function Get-TrayConfig {
    try {
        return (Get-Content $configPath -Raw -Encoding UTF8 | ConvertFrom-Json)
    } catch { Write-Verbose $_.Exception.Message }
    return $null
}

function Get-PollInterval {
    $cfg = Get-TrayConfig
    if ($null -ne $cfg -and $null -ne $cfg.pollSeconds) { return [int]$cfg.pollSeconds }
    return 60
}

function Read-ServiceList {
    $cfg = Get-TrayConfig
    if ($null -eq $cfg -or $null -eq $cfg.services -or @($cfg.services).Count -eq 0) {
        $script:services = $defaultServices
        return
    }
    $script:services = @($cfg.services | ForEach-Object {
        @{
            Name = [string]$_.name
            Process = [string]$_.process
            Match = [string]$_.match
            Port = if ($null -ne $_.port) { [int]$_.port } else { 0 }
            Task = [string]$_.task
        }
    })
}

function Get-PeriodicTaskInfo {
    $cfg = Get-TrayConfig
    $infos = @()
    if ($null -eq $cfg -or $null -eq $cfg.periodicTasks) { return $infos }
    foreach ($t in @($cfg.periodicTasks)) {
        $name = [string]$t.task
        $label = if ($t.name) { [string]$t.name } else { $name }
        try {
            $info = Get-ScheduledTaskInfo -TaskName $name -ErrorAction Stop
            $last = $info.LastRunTime.ToString('MM-dd HH:mm')
            $result = if ($info.LastTaskResult -eq 0) { 'ok' } else { "result $($info.LastTaskResult)" }
            $next = if ($info.NextRunTime) { ", next $($info.NextRunTime.ToString('HH:mm'))" } else { '' }
            $text = "$([char]::ConvertFromUtf32(0x1F550)) $label - last $last $result$next"
        } catch {
            $text = "$([char]::ConvertFromUtf32(0x1F550)) $label - task not found"
        }
        $infos += @{ Text = $text }
    }
    return $infos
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
    foreach ($s in $script:services) {
        $procNames = if ($s.Process -in @('python', 'pythonw')) { @('python.exe', 'pythonw.exe') } else { @("$($s.Process).exe") }
        $filter = ($procNames | ForEach-Object { "Name='$_'" }) -join ' OR '
        $needle = $s.Match.ToLowerInvariant()
        $proc = Get-CimInstance Win32_Process -Filter $filter -ErrorAction SilentlyContinue |
            Where-Object {
                $cmd = ([string]$_.CommandLine).ToLowerInvariant()
                $cmd -and $cmd -notlike '*monitor-server.py*' -and $cmd -notlike '*tray-status.ps1*' -and $cmd.Contains($needle)
            } | Select-Object -First 1

        # Port-first liveness: processes in another session/privilege may hide CommandLine,
        # so an open listening port proves the service is alive even without a process match.
        $hasPort = ($s.Port -gt 0)
        $portOk = if ($hasPort) { Test-Port $s.Port } else { $true }
        $alive = if ($hasPort) { $portOk -or [bool]$proc } else { [bool]$proc }

        # A dead service whose task is disabled was turned off on purpose;
        # it must not count as a failure in the tray total.
        $expectedOff = $false
        if (-not $alive -and $s.Task) {
            try {
                $task = Get-ScheduledTask -TaskName $s.Task -ErrorAction Stop
                $expectedOff = -not $task.Settings.Enabled
            } catch { Write-Verbose $_.Exception.Message }
        }
        if (-not $alive -and -not $lastExit.ContainsKey($s.Name)) { $lastExit[$s.Name] = Get-Date }
        if ($alive) { $lastExit.Remove($s.Name) }
        $dot = if ($alive -and $portOk) { [char]0x25CF } elseif ($alive) { [char]0x25D0 } else { [char]0x25CB }
        $detail = if ($alive) {
            $portText = if ($hasPort) {
                if ($portOk) { "$($s.Port) ok" } else { "$($s.Port) no response" }
            } else { 'process only' }
            if ($proc) { "$portText, up $(Format-Uptime $proc.CreationDate)" } else { $portText }
        } elseif ($expectedOff) {
            'off (task disabled)'
        } else {
            "stopped since $($lastExit[$s.Name].ToString('HH:mm'))"
        }
        $infos += @{ Service = $s; Alive = $alive; PortOk = $portOk; ExpectedOff = $expectedOff; Text = "$dot $($s.Name) - $detail" }
    }
    return $infos
}

# Singleton per color: each dot icon is created once and reused for the
# life of the process (gray/green/orange/red, so at most four). Creating a
# new icon on every refresh leaked GDI handles until the tray icon vanished.
$script:dotIcons = @{}
function Get-DotIcon([System.Drawing.Color]$color) {
    $key = $color.ToArgb()
    if ($script:dotIcons.ContainsKey($key)) { return $script:dotIcons[$key] }
    $bmp = New-Object System.Drawing.Bitmap(16, 16)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $brush = New-Object System.Drawing.SolidBrush($color)
    try {
        $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
        $g.FillEllipse($brush, 1, 1, 14, 14)
        $dotIcon = [System.Drawing.Icon]::FromHandle($bmp.GetHicon())
    } finally {
        $g.Dispose(); $brush.Dispose(); $bmp.Dispose()
    }
    $script:dotIcons[$key] = $dotIcon
    return $dotIcon
}

$icon = New-Object System.Windows.Forms.NotifyIcon
$icon.Icon = Get-DotIcon ([System.Drawing.Color]::Gray)
$icon.Visible = $true
$menu = New-Object System.Windows.Forms.ContextMenuStrip
$icon.ContextMenuStrip = $menu
# Menu styled after the running Windows version (detected by build) and
# the system light/dark theme; WinForms default is always white.
Add-Type -ReferencedAssemblies System.Windows.Forms,System.Drawing -TypeDefinition @"
using System.Drawing;
using System.Windows.Forms;
public static class TrayWindowPos {
  [System.Runtime.InteropServices.DllImport("user32.dll")]
  private static extern bool SetWindowPos(System.IntPtr hWnd, System.IntPtr hWndInsertAfter,
      int X, int Y, int cx, int cy, uint uFlags);
  public static void Move(System.IntPtr hWnd, int x, int y) {
    // SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE
    SetWindowPos(hWnd, System.IntPtr.Zero, x, y, 0, 0, 0x0001 | 0x0004 | 0x0010);
  }
}
public class TrayMenuColorTable : ProfessionalColorTable {
  public Color Bg, Hover, Border, Sep;
  public override Color ToolStripDropDownBackground { get { return Bg; } }
  public override Color ImageMarginGradientBegin { get { return Bg; } }
  public override Color ImageMarginGradientMiddle { get { return Bg; } }
  public override Color ImageMarginGradientEnd { get { return Bg; } }
  public override Color MenuItemSelected { get { return Hover; } }
  public override Color MenuItemSelectedGradientBegin { get { return Hover; } }
  public override Color MenuItemSelectedGradientEnd { get { return Hover; } }
  public override Color MenuItemBorder { get { return Hover; } }
  public override Color MenuBorder { get { return Border; } }
  public override Color SeparatorDark { get { return Sep; } }
  public override Color SeparatorLight { get { return Sep; } }
}
"@
function Update-TrayMenuTheme {
    [Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSUseShouldProcessForStateChangingFunctions','',Justification='UI theme only')]
param()

    $light = $true
    try {
        $v = Get-ItemPropertyValue 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize' -Name AppsUseLightTheme -ErrorAction Stop
        $light = ($v -ne 0)
    } catch { $null = $_ }
    # Match the running environment: build 22000+ is Windows 11,
    # 10240-21999 is Windows 10, older keeps the native WinForms look.
    $build = [Environment]::OSVersion.Version.Build
    if ($build -lt 10240) { return }
    $isWin11 = $build -ge 22000
    $ct = New-Object TrayMenuColorTable
    if ($isWin11 -and $light) {
        $ct.Bg=[System.Drawing.Color]::FromArgb(249,249,249); $ct.Hover=[System.Drawing.Color]::FromArgb(238,238,238)
        $ct.Border=[System.Drawing.Color]::FromArgb(220,220,220); $ct.Sep=[System.Drawing.Color]::FromArgb(229,229,229)
        $menu.ForeColor=[System.Drawing.Color]::FromArgb(27,27,27)
    } elseif ($isWin11) {
        $ct.Bg=[System.Drawing.Color]::FromArgb(44,44,44); $ct.Hover=[System.Drawing.Color]::FromArgb(62,62,62)
        $ct.Border=[System.Drawing.Color]::FromArgb(62,62,62); $ct.Sep=[System.Drawing.Color]::FromArgb(62,62,62)
        $menu.ForeColor=[System.Drawing.Color]::White
    } elseif ($light) {
        $ct.Bg=[System.Drawing.Color]::FromArgb(242,242,242); $ct.Hover=[System.Drawing.Color]::FromArgb(229,229,229)
        $ct.Border=[System.Drawing.Color]::FromArgb(204,204,204); $ct.Sep=[System.Drawing.Color]::FromArgb(220,220,220)
        $menu.ForeColor=[System.Drawing.Color]::Black
    } else {
        $ct.Bg=[System.Drawing.Color]::FromArgb(43,43,43); $ct.Hover=[System.Drawing.Color]::FromArgb(65,65,65)
        $ct.Border=[System.Drawing.Color]::FromArgb(63,63,63); $ct.Sep=[System.Drawing.Color]::FromArgb(63,63,63)
        $menu.ForeColor=[System.Drawing.Color]::White
    }
    # Cache renderer/font per environment+theme; recreating them on every
    # refresh and menu opening makes the tray feel heavy.
    $themeKey = "$build-$light"
    if (-not $script:themeCache) { $script:themeCache = @{} }
    if (-not $script:themeCache.ContainsKey($themeKey)) {
        $fontName = if ($isWin11 -and [System.Drawing.FontFamily]::Families.Name -contains 'Segoe UI Variable Text') { 'Segoe UI Variable Text' } else { 'Segoe UI' }
        $script:themeCache[$themeKey] = @{
            Renderer = New-Object System.Windows.Forms.ToolStripProfessionalRenderer($ct)
            Font = New-Object System.Drawing.Font($fontName, $(if ($isWin11) { 10 } else { 9 }))
        }
    }
    $cached = $script:themeCache[$themeKey]
    $menu.BackColor=$ct.Bg
    $menu.Renderer=$cached.Renderer
    $menu.ShowImageMargin=$false
    $menu.Padding=New-Object System.Windows.Forms.Padding(0)
    $menu.Font=$cached.Font
    # Walk every item recursively: a submenu dropdown is a separate
    # ToolStripDropDownMenu and inherits neither renderer nor colors,
    # so theming only the top level leaves submenu text unreadable.
    $applyTheme = {
        param($items)
        foreach ($item in @($items)) {
            $item.Padding=if ($isWin11) { New-Object System.Windows.Forms.Padding(12,7,24,7) } else { New-Object System.Windows.Forms.Padding(10,4,20,4) }
            $item.ForeColor=$menu.ForeColor
            $item.BackColor=$ct.Bg
            if ($item -is [System.Windows.Forms.ToolStripMenuItem] -and $item.HasDropDownItems) {
                $drop = $item.DropDown
                $drop.BackColor=$ct.Bg
                $drop.ForeColor=$menu.ForeColor
                $drop.Renderer=$cached.Renderer
                $drop.ShowImageMargin=$false
                $drop.Font=$menu.Font
                $drop.Padding=New-Object System.Windows.Forms.Padding(0)
                & $applyTheme $item.DropDownItems
            }
        }
    }
    & $applyTheme $menu.Items
}
$menu.Add_KeyDown({ if ($_.KeyCode -eq 'Escape') { $menu.Close() } })
$menu.Add_Opening({ try { Update-TrayMenuTheme } catch { Write-TrayError 'menu-theme' $_ } })
Update-TrayMenuTheme

function Sync-TrayIcon {
    # Do not rebuild items while the menu is open; disposing items
    # under an open menu prevents outside-click/Esc closing.
    if ($menu.Visible) { return }
    Read-ServiceList
    $infos = Get-ServiceInfo
    $counted = @($infos | Where-Object { -not $_.ExpectedOff })
    $ok = @($counted | Where-Object { $_.Alive -and $_.PortOk }).Count
    $text = "Background services $ok/$($counted.Count) ok"
    if ($icon.Text -ne $text) { $icon.Text = $text }
    $color = if ($ok -eq $counted.Count) { [System.Drawing.Color]::LimeGreen }
             elseif ($ok -eq 0) { [System.Drawing.Color]::Red }
             else { [System.Drawing.Color]::Orange }
    $dotIcon = Get-DotIcon $color
    if (-not [object]::ReferenceEquals($icon.Icon, $dotIcon)) { $icon.Icon = $dotIcon }
    # Dispose old items instead of only clearing; Clear alone leaks handles
    # the same way recreating the icon did.
    foreach ($oldItem in @($menu.Items)) { $oldItem.Dispose() }
    $menu.Items.Clear()
    foreach ($info in $infos) {
        $label = $info.Text
        if (-not $info.Alive -and $info.Service.Task) { $label += ' (click to restart)' }
        $item = $menu.Items.Add($label)
        if (-not $info.Alive -and $info.Service.Task) {
            $taskName = $info.Service.Task
            $logPath = Join-Path $scriptDir 'tray-events.log'
            $item.Add_Click({
                # File log: the tray console is headless, so a failed click
                # otherwise leaves no trace to debug from.
                try {
                    Add-Content $logPath "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') restart-click task=$taskName"
                    # Mirror monitor-server.py: enable a disabled task only for
                    # this start, then restore the disabled state.
                    $t = Get-ScheduledTask -TaskName $taskName -ErrorAction Stop
                    $wasDisabled = -not $t.Settings.Enabled
                    if ($wasDisabled) { Enable-ScheduledTask -TaskName $taskName -ErrorAction Stop | Out-Null }
                    try { Start-ScheduledTask -TaskName $taskName -ErrorAction Stop }
                    finally { if ($wasDisabled) { Disable-ScheduledTask -TaskName $taskName | Out-Null } }
                    Add-Content $logPath "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') restart-started task=$taskName wasDisabled=$wasDisabled"
                    Sync-TrayIcon
                } catch {
                    Add-Content $logPath "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') restart-failed task=$taskName error=$($_.Exception.Message)"
                    Write-TrayError 'restart-click' $_
                }
            }.GetNewClosure())
        } else {
            $item.Enabled = $false
        }
    }
    $periodic = Get-PeriodicTaskInfo
    if (@($periodic).Count -gt 0) {
        $menu.Items.Add('-') | Out-Null
        foreach ($p in $periodic) {
            $item = $menu.Items.Add($p.Text)
            $item.Enabled = $false
        }
    }
    $menu.Items.Add('-') | Out-Null
    $openMonitor = $menu.Items.Add('Monitor page (this PC)')
    $openMonitor.Add_Click({
        try { Start-Process "http://127.0.0.1:$script:monitorPort/?t=$(Get-MonitorToken)" }
        catch { Write-TrayError 'open-monitor' $_ }
    })
    $copyMonitor = $menu.Items.Add('Copy iPhone monitor URL')
    $copyMonitor.Add_Click({
        try {
            $hostName = $env:COMPUTERNAME.ToLower()
            [System.Windows.Forms.Clipboard]::SetText("http://$hostName.local:$script:monitorPort/?t=$(Get-MonitorToken)")
        } catch { Write-TrayError 'copy-monitor' $_ }
    })
    # Repository size (repo-size.py): depth is chosen by the user in the
    # submenu, with no fixed cap in code. Opens a console on click only.
    $sizeMenu = New-Object System.Windows.Forms.ToolStripMenuItem('Repository size')
    # Windows leaves a few pixels between a submenu and its menu; pin the
    # submenu to the parent item's right edge after it opens (setting the
    # location in Opening is overwritten by the framework positioning)
    # (flip to the left when it would leave the working area).
    $sizeMenu.DropDown.Add_Opened({
        try {
            $drop = $sizeMenu.DropDown
            # Item bounds can be wider than the menu itself, so anchor X to
            # the menu's right edge and keep the framework-chosen Y.
            $point = New-Object System.Drawing.Point(($menu.Right - 2), $drop.Location.Y)
            $area = [System.Windows.Forms.Screen]::FromPoint($point).WorkingArea
            if ($point.X + $drop.Width -gt $area.Right) {
                $point.X = $menu.Left - $drop.Width + 2
            }
            [TrayWindowPos]::Move($drop.Handle, $point.X, $point.Y)
        } catch { Write-TrayError 'repo-size-menu' $_ }
    }.GetNewClosure())
    foreach ($depthChoice in @('1', '2', '3', '5', 'all')) {
        $depthItem = New-Object System.Windows.Forms.ToolStripMenuItem("Depth $depthChoice")
        $depthItem.Add_Click({
            try {
                $python = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue |
                    Sort-Object FullName -Descending | Select-Object -First 1
                $pythonCmd = if ($python) { $python.FullName } else { 'python' }
                $sizeScript = Join-Path $scriptDir 'repo-size.py'
                # headless-ok: user clicked menu, console output is the point
                Start-Process powershell.exe -ArgumentList '-NoExit', '-Command', "& '$pythonCmd' '$sizeScript' --depth $depthChoice"
            } catch { Write-TrayError 'repo-size' $_ }
        }.GetNewClosure())
        $sizeMenu.DropDownItems.Add($depthItem) | Out-Null
    }
    $menu.Items.Add($sizeMenu) | Out-Null
    $cfg = Get-TrayConfig
    if ($null -ne $cfg -and $null -ne $cfg.shortcuts) {
        foreach ($sc in @($cfg.shortcuts)) {
            $target = [Environment]::ExpandEnvironmentVariables([string]$sc.target)
            $label = if ($sc.name) { [string]$sc.name } else { $target }
            $item = $menu.Items.Add($label)
            if (Test-Path -LiteralPath $target) {
                $item.Add_Click({ try { Start-Process $target } catch { Write-TrayError 'shortcut' $_ } }.GetNewClosure())
            } elseif ($sc.installUrl) {
                $item.Text = "$label (not installed - open install page)"
                $installUrl = [string]$sc.installUrl
                $item.Add_Click({ try { Start-Process $installUrl } catch { Write-TrayError 'shortcut-install' $_ } }.GetNewClosure())
            } else {
                $item.Text = "$label (not installed)"
                $item.Enabled = $false
            }
        }
    }
    $r = $menu.Items.Add('Refresh')
    $r.Add_Click({ try { Sync-TrayIcon } catch { Write-TrayError 'refresh' $_ } })
    $e = $menu.Items.Add('Exit indicator')
    Update-TrayMenuTheme
    $e.Add_Click({ try { Stop-MonitorServer } catch { Write-TrayError 'exit' $_ }; $icon.Visible = $false; [System.Windows.Forms.Application]::Exit() })
}

Read-ServiceList
$processNames = @($script:services | ForEach-Object {
    if ($_.Process -in @('python', 'pythonw')) { 'python', 'pythonw' } else { $_.Process }
} | Select-Object -Unique)
$names = ($processNames | ForEach-Object { "TargetInstance.Name = '$_.exe'" }) -join ' OR '
$watchers = @()
foreach ($evt in '__InstanceCreationEvent', '__InstanceDeletionEvent') {
    $query = "SELECT * FROM $evt WITHIN 2 WHERE TargetInstance ISA 'Win32_Process' AND ($names)"
    $watcher = New-Object System.Management.ManagementEventWatcher($query)
    Register-ObjectEvent -InputObject $watcher -EventName EventArrived -Action {
        try {
            $icon.ContextMenuStrip.BeginInvoke([Action]{
                try { Sync-TrayIcon } catch { Write-TrayError 'wmi-event' $_ }
            }) | Out-Null
        } catch { Write-TrayError 'wmi-event' $_ }
    } | Out-Null
    $watcher.Start()
    $watchers += $watcher
}

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 1000
$script:elapsed = 0
$timer.Add_Tick({
    try {
        $script:elapsed++
        $poll = Get-PollInterval
        if ($poll -gt 0 -and $script:elapsed -ge $poll) {
            $script:elapsed = 0
            Sync-TrayIcon
        }
    } catch [System.Management.Automation.PipelineStoppedException] {
        Write-TrayError 'timer' $_
    } catch {
        Write-TrayError 'timer' $_
    }
})
$timer.Start()

Start-MonitorServer
Sync-TrayIcon
Write-LogConsole 'silent-tray' "tray started services=$($script:services.Count) monitor_port=$script:monitorPort"
[System.Windows.Forms.Application]::Run()
Stop-MonitorServer
$timer.Stop(); $timer.Dispose()
foreach ($w in $watchers) { $w.Stop(); $w.Dispose() }
$icon.Visible = $false
$icon.Dispose()
$menu.Dispose()
foreach ($dotIcon in $script:dotIcons.Values) { $dotIcon.Dispose() }
$script:singletonLock.Dispose()
Write-LogConsole 'silent-tray' 'tray stopped'

