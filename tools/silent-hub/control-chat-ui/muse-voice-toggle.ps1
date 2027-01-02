<#
.SYNOPSIS
Muse voice recording/send toggle helper for Windows (silent-hub control-chat-ui).

.DESCRIPTION
One press of the toggle (first press, idle -> recording):
  1. find Muse (launch it if needed), restore a minimized window, move it to the
     center of the primary monitor WorkingArea, and bring it to the foreground
  2. click the configured microphone/recording button through UIAutomation

Second press (recording -> idle):
  3. click the configured stop button (or re-click the mic button when
     stopReclickMic is true)
  4. wait briefly for the send button to become enabled, then click it
     (default selector: AutomationId "trailing", the same control
     backends/legacy_focus.ps1 clicks at send time)

Actions: toggle | start | stop | inspect | status
State file: tmp/muse-voice-state.json (atomic temp-file + move write; a stale
"recording" state expires after stateTtlSeconds, default 120).
Selector overrides: tmp/muse-voice-config.json (schema documented in
tools/silent-hub/control-chat-ui/README.md).

Muse button IDs are never guessed: when micButton is unset, the scan looks for
visible Button controls whose AutomationId, Name, or HelpText matches
mic|마이크|voice|음성|record|녹음. Zero or multiple matches fail with a clear
error that points to "-Action inspect" instead of clicking an arbitrary control.
#>
[CmdletBinding()]
param(
    [ValidateSet('toggle', 'start', 'stop', 'inspect', 'status')]
    [string]$Action = 'toggle',
    [string]$ConfigPath = '',
    [string]$StatePath = '',
    [string]$ProfilePath = ''
)

$ErrorActionPreference = 'Stop'

$script:RepoRoot = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
$script:LogModule = 'muse-voice-toggle'
$script:DefaultStatePath = Join-Path -Path (Join-Path -Path $script:RepoRoot -ChildPath 'tmp') -ChildPath 'muse-voice-state.json'
$script:DefaultConfigPath = Join-Path -Path (Join-Path -Path $script:RepoRoot -ChildPath 'tmp') -ChildPath 'muse-voice-config.json'
$script:DefaultProfilePath = Join-Path -Path $PSScriptRoot -ChildPath 'profiles\muse.json'
$script:LogFilePath = Join-Path -Path (Join-Path -Path (Join-Path -Path $script:RepoRoot -ChildPath 'tmp') -ChildPath 'logs') -ChildPath 'muse-voice-toggle.log'
$script:MicCandidatePattern = '(?i)(mic|마이크|voice|음성|record|녹음)'

# Shared logfmt logger (tools/silent-log) and shared hub error store (hub-errors.ps1).
$silentLogPath = Join-Path -Path $PSScriptRoot -ChildPath '..\..\silent-log\silent-log.ps1'
if (Test-Path -LiteralPath $silentLogPath) { . $silentLogPath }
if (-not (Get-Command -Name Write-LogConsole -ErrorAction SilentlyContinue)) {
    function Write-LogConsole {
        param([string]$Module, [string]$Msg)
        Write-Host "[$Module] $Msg"
    }
}
$hubErrorsPath = Join-Path -Path $PSScriptRoot -ChildPath '..\hub-errors.ps1'
if (Test-Path -LiteralPath $hubErrorsPath) { . $hubErrorsPath }

Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Windows.Forms
if (-not ('MuseVoice.Win32' -as [type])) {
    Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
namespace MuseVoice {
    public struct Rect { public int Left; public int Top; public int Right; public int Bottom; }
    public static class Win32 {
        public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
        // headless-ok: the requested toggle macro activates the Muse window before clicking
        [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
        // headless-ok: foreground-lock fallback for the same requested Muse activation
        [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
        [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint idAttach, uint idAttachTo, bool fAttach);
        [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
        [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
        [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr hWnd);
        [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out Rect rect);
        [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr after, int x, int y, int w, int ht, uint flags);
        [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
        [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, uint dx, uint dy, uint dwData, UIntPtr dwExtraInfo);
        [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
        [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint processId);
        [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr hWndParent, EnumWindowsProc lpEnumFunc, IntPtr lParam);
        [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
        [DllImport("user32.dll", CharSet = CharSet.Auto)] public static extern int GetClassName(IntPtr hWnd, System.Text.StringBuilder lpClassName, int nMaxCount);
        [DllImport("user32.dll")] public static extern IntPtr SendMessageTimeout(IntPtr hWnd, uint Msg, IntPtr wParam, IntPtr lParam, uint fuFlags, uint uTimeout, out IntPtr lpdwResult);
        public static string GetClass(IntPtr hWnd) {
            var sb = new System.Text.StringBuilder(256);
            GetClassName(hWnd, sb, sb.Capacity);
            return sb.ToString();
        }
        public static List<IntPtr> GetChildHwnds(IntPtr parent) {
            var list = new List<IntPtr>();
            EnumChildWindows(parent, (h, l) => { list.Add(h); return true; }, IntPtr.Zero);
            return list;
        }
        public static List<IntPtr> GetRenderHostsByPid(uint pid) {
            var list = new List<IntPtr>();
            EnumWindows((h, l) => {
                uint p;
                GetWindowThreadProcessId(h, out p);
                if (p == pid && GetClass(h) == "Chrome_RenderWidgetHostHWND") { list.Add(h); }
                EnumChildWindows(h, (c, cl) => {
                    uint cp;
                    GetWindowThreadProcessId(c, out cp);
                    if (cp == pid && GetClass(c) == "Chrome_RenderWidgetHostHWND") { list.Add(c); }
                    return true;
                }, IntPtr.Zero);
                return true;
            }, IntPtr.Zero);
            return list;
        }
        public static bool ForceForeground(IntPtr hWnd) {
            if (GetForegroundWindow() == hWnd) { return true; }
            uint fgPid;
            uint fgThread = GetWindowThreadProcessId(GetForegroundWindow(), out fgPid);
            uint curThread = GetCurrentThreadId();
            bool attached = false;
            try {
                if (fgThread != 0 && fgThread != curThread) { attached = AttachThreadInput(curThread, fgThread, true); }
                ShowWindow(hWnd, 9);
                // headless-ok: foreground-lock fallback for requested Muse activation
                BringWindowToTop(hWnd);
                // headless-ok: foreground-lock fallback for requested Muse activation
                SetForegroundWindow(hWnd);
            } finally {
                if (attached) { AttachThreadInput(curThread, fgThread, false); }
            }
            return GetForegroundWindow() == hWnd;
        }
    }
}
"@
}

function Write-MuseVoiceLog {
    param(
        [string]$Level = 'info',
        [string]$Message = '',
        [hashtable]$Fields = @{}
    )
    $tag = if ($Level -eq 'error') { 'ERROR' } elseif ($Level -eq 'warn') { 'WARN' } else { 'info' }
    Write-LogConsole -Module $script:LogModule -Msg "$tag $Message"
    if (Get-Command -Name Write-LogfmtFile -ErrorAction SilentlyContinue) {
        try {
            Write-LogfmtFile -Path $script:LogFilePath -Level $Level -Msg $Message -Fields $Fields
        } catch {
            Write-Verbose $_.Exception.Message
        }
    }
}

function Read-JsonFileOrNull {
    param([string]$Path)
    if (-not $Path -or -not (Test-Path -LiteralPath $Path)) { return $null }
    $raw = [System.IO.File]::ReadAllText($Path, [System.Text.Encoding]::UTF8)
    if (-not $raw -or -not $raw.Trim()) { return $null }
    return ($raw | ConvertFrom-Json)
}

function ConvertTo-SelectorSpec {
    param($Value, [string]$Name)
    if ($null -eq $Value) { return $null }
    $spec = @{ automation_id_regex = ''; name_regex = ''; help_text_regex = '' }
    foreach ($key in @('automation_id_regex', 'name_regex', 'help_text_regex')) {
        $field = $Value.PSObject.Properties[$key]
        if ($null -eq $field -or $null -eq $field.Value) { continue }
        $text = [string]$field.Value
        if (-not $text.Trim()) { continue }
        try {
            $null = [regex]::new($text)
        } catch {
            throw "config $Name.$key is not a valid regex: $text"
        }
        $spec[$key] = $text
    }
    if (-not $spec.automation_id_regex -and -not $spec.name_regex -and -not $spec.help_text_regex) {
        throw "config $Name must set at least one of automation_id_regex, name_regex, help_text_regex"
    }
    return $spec
}

function Get-MuseVoiceConfig {
    param([string]$Path)
    $config = @{
        micButton = $null
        stopButton = $null
        stopReclickMic = $false
        sendButton = @{ automation_id_regex = '^trailing$'; name_regex = ''; help_text_regex = '' }
        stateTtlSeconds = 120
        windowWaitTimeoutMs = 20000
        buttonWaitTimeoutMs = 3000
        stopWaitTimeoutMs = 5000
        stopSettleMs = 500
        pollIntervalMs = 150
    }
    if (-not $Path -or -not (Test-Path -LiteralPath $Path)) { return $config }
    $data = Read-JsonFileOrNull -Path $Path
    if ($null -eq $data) { return $config }

    if ($data.PSObject.Properties['micButton']) { $config.micButton = ConvertTo-SelectorSpec -Value $data.micButton -Name 'micButton' }
    if ($data.PSObject.Properties['stopButton']) { $config.stopButton = ConvertTo-SelectorSpec -Value $data.stopButton -Name 'stopButton' }
    if ($data.PSObject.Properties['sendButton'] -and $null -ne $data.sendButton) {
        $config.sendButton = ConvertTo-SelectorSpec -Value $data.sendButton -Name 'sendButton'
    }
    if ($data.PSObject.Properties['stopReclickMic'] -and $null -ne $data.stopReclickMic) {
        if ($data.stopReclickMic -isnot [bool]) { throw 'config stopReclickMic must be true or false' }
        $config.stopReclickMic = [bool]$data.stopReclickMic
    }

    $ranges = @{
        stateTtlSeconds = @(1, 86400)
        windowWaitTimeoutMs = @(100, 120000)
        buttonWaitTimeoutMs = @(100, 60000)
        stopWaitTimeoutMs = @(100, 60000)
        stopSettleMs = @(0, 10000)
        pollIntervalMs = @(50, 2000)
    }
    foreach ($key in $ranges.Keys) {
        $prop = $data.PSObject.Properties[$key]
        if ($null -eq $prop -or $null -eq $prop.Value) { continue }
        if ($prop.Value -is [bool]) { throw "config $key must be an integer" }
        $number = 0
        try {
            $number = [int]$prop.Value
        } catch {
            throw "config $key must be an integer"
        }
        if ($number -lt $ranges[$key][0] -or $number -gt $ranges[$key][1]) {
            throw "config $key is out of range ($($ranges[$key][0])..$($ranges[$key][1])): $number"
        }
        $config[$key] = $number
    }
    return $config
}

function Read-MuseProfile {
    param([string]$Path)
    $prof = Read-JsonFileOrNull -Path $Path
    if ($null -eq $prof) { throw "Muse profile not found: $Path" }
    return $prof
}

function Read-MuseVoiceState {
    param([string]$Path)
    $state = @{
        state = 'idle'
        updatedAt = [int64]0
        startedAt = [int64]0
        ttlSeconds = 0
        lastAction = ''
        lastError = ''
        corrupt = $false
    }
    if (-not $Path -or -not (Test-Path -LiteralPath $Path)) { return $state }
    try {
        $data = Read-JsonFileOrNull -Path $Path
        if ($null -eq $data) { return $state }
        if ($data.PSObject.Properties['state'] -and $data.state) { $state.state = [string]$data.state }
        if ($data.PSObject.Properties['updatedAt']) { $state.updatedAt = [int64]$data.updatedAt }
        if ($data.PSObject.Properties['startedAt']) { $state.startedAt = [int64]$data.startedAt }
        if ($data.PSObject.Properties['ttlSeconds']) { $state.ttlSeconds = [int]$data.ttlSeconds }
        if ($data.PSObject.Properties['lastAction']) { $state.lastAction = [string]$data.lastAction }
        if ($data.PSObject.Properties['lastError']) { $state.lastError = [string]$data.lastError }
        if ($state.state -notin @('idle', 'recording')) {
            $state.state = 'idle'
            $state.corrupt = $true
        }
    } catch {
        $state.state = 'idle'
        $state.corrupt = $true
        Write-Verbose "muse voice state read failed: $($_.Exception.Message)"
    }
    return $state
}

function Get-EffectiveMuseVoiceState {
    param($State, $Config, [int64]$Now = 0)
    if ($Now -le 0) { $Now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() }
    if ($State.state -ne 'recording') {
        return @{ state = 'idle'; expired = $false; ageSeconds = [int64]0 }
    }
    $age = $Now - [int64]$State.updatedAt
    if ($age -lt 0) { $age = [int64]0 }
    if ([int64]$State.updatedAt -le 0 -or $age -gt [int64]$Config.stateTtlSeconds) {
        return @{ state = 'idle'; expired = $true; ageSeconds = $age }
    }
    return @{ state = 'recording'; expired = $false; ageSeconds = $age }
}

function Write-MuseVoiceState {
    param(
        [string]$Path,
        [string]$State = 'idle',
        [int64]$StartedAt = 0,
        [int]$TtlSeconds = 120,
        [string]$LastAction = '',
        [string]$LastError = ''
    )
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $payload = [ordered]@{
        state = $State
        updatedAt = $now
        startedAt = $StartedAt
        ttlSeconds = $TtlSeconds
        lastAction = $LastAction
        lastError = $LastError
    }
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
    $json = $payload | ConvertTo-Json -Depth 4
    $tmp = "$Path.$PID.tmp"
    [System.IO.File]::WriteAllText($tmp, $json, (New-Object System.Text.UTF8Encoding($false)))
    Move-Item -LiteralPath $tmp -Destination $Path -Force
}

function Find-MuseWindow {
    param($Prof)
    $procRegex = if ($Prof.process_name_regex) { [string]$Prof.process_name_regex } else { '' }
    $titleRegex = if ($Prof.window_title_regex) { [string]$Prof.window_title_regex } else { '' }
    $exactNames = @()
    if ($Prof.process_names) { $exactNames = @($Prof.process_names | ForEach-Object { [string]$_ }) }
    $candidates = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 })
    $best = $null
    $bestScore = 0
    foreach ($candidate in $candidates) {
        $procMatch = (($exactNames -contains $candidate.ProcessName) -or ($procRegex -and $candidate.ProcessName -match $procRegex))
        $titleMatch = ($titleRegex -and $candidate.MainWindowTitle -match $titleRegex)
        if (-not $procMatch -and -not $titleMatch) { continue }
        $score = 0
        if ($titleMatch) { $score += 2 }
        if ($procMatch) { $score += 1 }
        if ($score -gt $bestScore) {
            $best = $candidate
            $bestScore = $score
        }
    }
    return $best
}

function Resolve-MuseLaunchTarget {
    param($Prof)
    $launchUri = if ($Prof.launch_uri) { [string]$Prof.launch_uri } else { '' }
    if ($launchUri) { return $launchUri }
    $pkgName = if ($Prof.package_name) { [string]$Prof.package_name } else { '' }
    if (-not $pkgName) { throw 'Muse launch target is not configured: set package_name or launch_uri in profiles/muse.json' }
    $pkg = Get-AppxPackage -Name $pkgName -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($null -eq $pkg) { throw "Muse package is not installed: $pkgName" }
    $appId = ''
    try {
        $manifest = Get-AppxPackageManifest -Package $pkg.PackageFullName
        $apps = @($manifest.Package.Applications.Application)
        if ($apps.Count -gt 0 -and $apps[0].Id) { $appId = [string]$apps[0].Id }
    } catch {
        Write-Verbose "Muse package manifest read skipped: $($_.Exception.Message)"
    }
    if (-not $appId) { throw "Muse application id not found in the package manifest ($pkgName); start Muse manually or set launch_uri in profiles/muse.json" }
    return "shell:AppsFolder\$($pkg.PackageFamilyName)!$appId"
}

function Invoke-MuseLaunch {
    param($Prof, $Config)
    $target = Resolve-MuseLaunchTarget -Prof $Prof
    Write-MuseVoiceLog -Level 'info' -Message 'launching Muse' -Fields @{ target = $target }
    Start-Process -FilePath $target
    $deadline = [DateTime]::UtcNow.AddMilliseconds($Config.windowWaitTimeoutMs)
    $proc = $null
    while ($null -eq $proc -and [DateTime]::UtcNow -lt $deadline) {
        Start-Sleep -Milliseconds 500
        $proc = Find-MuseWindow -Prof $Prof
    }
    if ($null -eq $proc) {
        throw "Muse window did not appear within $($Config.windowWaitTimeoutMs)ms (launch target: $target)"
    }
    return $proc
}

function Invoke-MuseWindowCenter {
    param([IntPtr]$Hwnd)
    if ([MuseVoice.Win32]::IsZoomed($Hwnd)) {
        Write-MuseVoiceLog -Level 'info' -Message 'center skipped (maximized)' -Fields @{ hwnd = $Hwnd }
        return
    }
    $rect = New-Object -TypeName 'MuseVoice.Rect'
    if (-not [MuseVoice.Win32]::GetWindowRect($Hwnd, [ref]$rect)) { return }
    $winW = [int]($rect.Right - $rect.Left)
    $winH = [int]($rect.Bottom - $rect.Top)
    if ($winW -le 0 -or $winH -le 0) { return }
    $area = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
    $x = $area.X + [Math]::Max(0, [int](($area.Width - $winW) / 2))
    $y = $area.Y + [Math]::Max(0, [int](($area.Height - $winH) / 2))
    # SWP_NOZORDER 0x0004 | SWP_NOACTIVATE 0x0010
    [void][MuseVoice.Win32]::SetWindowPos($Hwnd, [IntPtr]::Zero, $x, $y, $winW, $winH, 0x0014)
    Write-MuseVoiceLog -Level 'info' -Message ('window centered at={0},{1} size={2}x{3}' -f $x, $y, $winW, $winH) -Fields @{ hwnd = $Hwnd }
}

function Invoke-MuseWindowShow {
    param($Proc, [switch]$Center)
    $Proc.Refresh()
    $hwnd = $Proc.MainWindowHandle
    if ($hwnd -eq [IntPtr]::Zero) { throw "Muse window handle is 0 (pid=$($Proc.Id))" }
    if ([MuseVoice.Win32]::IsIconic($hwnd)) {
        [void][MuseVoice.Win32]::ShowWindow($hwnd, 9)
        $deadline = [DateTime]::UtcNow.AddMilliseconds(500)
        while ([MuseVoice.Win32]::IsIconic($hwnd) -and [DateTime]::UtcNow -lt $deadline) {
            Start-Sleep -Milliseconds 50
        }
    }
    if ($Center) { Invoke-MuseWindowCenter -Hwnd $hwnd }
    # headless-ok: the requested toggle macro activates Muse so recording and send state are visible
    $focused = [MuseVoice.Win32]::SetForegroundWindow($hwnd)
    if (-not $focused) {
        $focused = [MuseVoice.Win32]::ForceForeground($hwnd)
    }
    if ($focused) {
        Write-MuseVoiceLog -Level 'info' -Message "window focused pid=$($Proc.Id)" -Fields @{ pid = $Proc.Id }
    } else {
        Write-MuseVoiceLog -Level 'warn' -Message "window focus failed pid=$($Proc.Id)" -Fields @{ pid = $Proc.Id }
    }
    return $focused
}

function Get-MuseUiaWindow {
    param($Proc)
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ProcessIdProperty, $Proc.Id)
    return $root.FindFirst([System.Windows.Automation.TreeScope]::Children, $cond)
}

function Get-MuseElementList {
    param($Win, $Proc, $Prof)
    $seen = New-Object 'System.Collections.Generic.HashSet[string]'
    $out = New-Object 'System.Collections.Generic.List[System.Windows.Automation.AutomationElement]'

    function Add-Tree {
        param($Container)
        if ($null -eq $Container) { return }
        try {
            $all = $Container.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
            foreach ($el in $all) {
                $rid = try { ($el.GetRuntimeId() -join '.') } catch { '' }
                if ($rid -and -not $seen.Add($rid)) { continue }
                $out.Add($el)
            }
        } catch {
            Write-Verbose "UIA tree read skipped: $($_.Exception.Message)"
        }
    }

    Add-Tree -Container $Win

    if ($Proc -and $Proc.MainWindowHandle -ne [IntPtr]::Zero) {
        $children = [MuseVoice.Win32]::GetChildHwnds($Proc.MainWindowHandle)
        foreach ($ch in $children) {
            $cls = [MuseVoice.Win32]::GetClass($ch)
            if ($cls -match 'Chrome_RenderWidgetHostHWND|Chrome_WidgetWin|WebView') {
                [uint32]$childPid = 0
                [MuseVoice.Win32]::GetWindowThreadProcessId($ch, [ref]$childPid) | Out-Null
                $resPtr = [IntPtr]::Zero
                [MuseVoice.Win32]::SendMessageTimeout($ch, 0x003D, [IntPtr]::Zero, [IntPtr](-4), 2, 1000, [ref]$resPtr) | Out-Null
                try {
                    $childEl = [System.Windows.Automation.AutomationElement]::FromHandle($ch)
                    Add-Tree -Container $childEl
                } catch {
                    Write-Verbose "WebView2 child HWND read skipped: $($_.Exception.Message)"
                }
            }
        }
    }

    # Composition-hosted WebView2 keeps its render host in a hidden msedgewebview2 child process.
    if ($Prof -and $Prof.webview2) {
        $appPid = 0
        try { $appPid = [int]$Win.Current.ProcessId } catch { $appPid = 0 }
        if ($appPid -gt 0) {
            $webProcs = @(Get-CimInstance -ClassName Win32_Process -Filter "Name='msedgewebview2.exe'" -ErrorAction SilentlyContinue |
                Where-Object { $_.ParentProcessId -eq $appPid })
            foreach ($wp in $webProcs) {
                foreach ($rh in [MuseVoice.Win32]::GetRenderHostsByPid([uint32]$wp.ProcessId)) {
                    $resPtr = [IntPtr]::Zero
                    [MuseVoice.Win32]::SendMessageTimeout($rh, 0x003D, [IntPtr]::Zero, [IntPtr](-4), 2, 1000, [ref]$resPtr) | Out-Null
                    try {
                        $webEl = [System.Windows.Automation.AutomationElement]::FromHandle($rh)
                        Add-Tree -Container $webEl
                    } catch {
                        Write-Verbose "WebView2 host HWND read skipped: $($_.Exception.Message)"
                    }
                }
            }
        }
    }
    return $out
}

function Get-MuseVisibleButtonList {
    param($Elements)
    $list = New-Object 'System.Collections.Generic.List[object]'
    foreach ($el in $Elements) {
        try {
            if ($el.Current.ControlType.ProgrammaticName -ne 'ControlType.Button') { continue }
            $rect = $el.Current.BoundingRectangle
            if ($rect.Width -le 0 -or $rect.Height -le 0) { continue }
            $list.Add($el)
        } catch {
            Write-Verbose "skip button: $($_.Exception.Message)"
        }
    }
    return $list
}

function Format-MuseButtonLabel {
    param($Element)
    $cur = $Element.Current
    $aid = [string]$cur.AutomationId
    $nm = (([string]$cur.Name) -replace '\s+', ' ').Trim()
    if ($nm.Length -gt 80) { $nm = $nm.Substring(0, 77) + '...' }
    if ($aid -and $nm) { return "AutomationId=$aid Name=$nm" }
    if ($aid) { return "AutomationId=$aid" }
    if ($nm) { return "Name=$nm" }
    return '(no AutomationId/Name)'
}

function Test-SelectorMatch {
    param($Element, $Selector)
    if ($null -eq $Selector -or $null -eq $Element) { return $false }
    $cur = $Element.Current
    $aid = [string]$cur.AutomationId
    $nm = [string]$cur.Name
    $help = [string]$cur.HelpText
    if ($Selector.automation_id_regex -and $aid -match $Selector.automation_id_regex) { return $true }
    if ($Selector.name_regex -and $nm -match $Selector.name_regex) { return $true }
    if ($Selector.help_text_regex -and $help -match $Selector.help_text_regex) { return $true }
    return $false
}

function Test-MicCandidateMatch {
    param($Element)
    $cur = $Element.Current
    foreach ($text in @([string]$cur.AutomationId, [string]$cur.Name, [string]$cur.HelpText)) {
        if ($text -and $text -match $script:MicCandidatePattern) { return $true }
    }
    return $false
}

function Find-SelectedButton {
    param($ButtonList, $Selector)
    return @($ButtonList | Where-Object { Test-SelectorMatch -Element $_ -Selector $Selector })
}

function Resolve-MicButton {
    param($ButtonList, $Config, [switch]$AllowMissing)
    if ($null -ne $Config.micButton) {
        $hits = @(Find-SelectedButton -ButtonList $ButtonList -Selector $Config.micButton)
        if ($hits.Count -eq 1) { return $hits[0] }
        if ($hits.Count -eq 0) {
            if ($AllowMissing) { return $null }
            throw 'micButton selector matched 0 visible buttons: run "muse-voice-toggle.ps1 -Action inspect" and update tmp/muse-voice-config.json'
        }
        $labels = @($hits | ForEach-Object { Format-MuseButtonLabel -Element $_ }) -join '; '
        throw "mic button is ambiguous (micButton selector matched $($hits.Count) visible buttons): $labels - run -Action inspect and narrow micButton"
    }
    $candidates = @($ButtonList | Where-Object { Test-MicCandidateMatch -Element $_ })
    if ($candidates.Count -eq 1) { return $candidates[0] }
    if ($candidates.Count -eq 0) {
        if ($AllowMissing) { return $null }
        throw 'mic button not found: no visible Button matched mic candidates (mic|마이크|voice|음성|record|녹음) - run "muse-voice-toggle.ps1 -Action inspect" and set micButton in tmp/muse-voice-config.json'
    }
    $labels = @($candidates | ForEach-Object { Format-MuseButtonLabel -Element $_ }) -join '; '
    throw "mic button is ambiguous ($($candidates.Count) candidate buttons matched mic|마이크|voice|음성|record|녹음): $labels - run -Action inspect and set micButton in tmp/muse-voice-config.json"
}

function Resolve-MuseStopButton {
    param($ButtonList, $Config, [switch]$AllowMissing)
    if ($null -ne $Config.stopButton) {
        $hits = @(Find-SelectedButton -ButtonList $ButtonList -Selector $Config.stopButton)
        if ($hits.Count -eq 1) { return $hits[0] }
        if ($hits.Count -eq 0) {
            if ($AllowMissing) { return $null }
            throw 'stopButton selector matched 0 visible buttons: run "muse-voice-toggle.ps1 -Action inspect" and update tmp/muse-voice-config.json'
        }
        $labels = @($hits | ForEach-Object { Format-MuseButtonLabel -Element $_ }) -join '; '
        throw "stop button is ambiguous (stopButton selector matched $($hits.Count) visible buttons): $labels - run -Action inspect and narrow stopButton"
    }
    if ($Config.stopReclickMic) {
        return Resolve-MicButton -ButtonList $ButtonList -Config $Config -AllowMissing:$AllowMissing
    }
    throw 'stopButton is not configured: run -Action inspect, then set stopButton in tmp/muse-voice-config.json (or set stopReclickMic=true if the mic button toggles recording off)'
}

function Wait-MuseMicButton {
    param($Proc, $Win, $Prof, $Config)
    $deadline = [DateTime]::UtcNow.AddMilliseconds($Config.buttonWaitTimeoutMs)
    $buttons = @()
    $button = $null
    while ($null -eq $button -and [DateTime]::UtcNow -lt $deadline) {
        $elements = Get-MuseElementList -Win $Win -Proc $Proc -Prof $Prof
        $buttons = Get-MuseVisibleButtonList -Elements $elements
        $button = Resolve-MicButton -ButtonList $buttons -Config $Config -AllowMissing
        if ($null -eq $button) { Start-Sleep -Milliseconds $Config.pollIntervalMs }
    }
    if ($null -ne $button) { return $button }
    return (Resolve-MicButton -ButtonList $buttons -Config $Config)
}

function Wait-MuseStopButton {
    param($Proc, $Win, $Prof, $Config)
    $deadline = [DateTime]::UtcNow.AddMilliseconds($Config.buttonWaitTimeoutMs)
    $buttons = @()
    $button = $null
    while ($null -eq $button -and [DateTime]::UtcNow -lt $deadline) {
        $elements = Get-MuseElementList -Win $Win -Proc $Proc -Prof $Prof
        $buttons = Get-MuseVisibleButtonList -Elements $elements
        $button = Resolve-MuseStopButton -ButtonList $buttons -Config $Config -AllowMissing
        if ($null -eq $button) { Start-Sleep -Milliseconds $Config.pollIntervalMs }
    }
    if ($null -ne $button) { return $button }
    return (Resolve-MuseStopButton -ButtonList $buttons -Config $Config)
}

function Wait-MuseSendButtonReady {
    param($Proc, $Win, $Prof, $Config)
    $deadline = [DateTime]::UtcNow.AddMilliseconds($Config.stopWaitTimeoutMs)
    $lastReason = 'send button not found'
    while ([DateTime]::UtcNow -lt $deadline) {
        $elements = Get-MuseElementList -Win $Win -Proc $Proc -Prof $Prof
        $buttons = Get-MuseVisibleButtonList -Elements $elements
        $hits = @(Find-SelectedButton -ButtonList $buttons -Selector $Config.sendButton)
        if ($hits.Count -eq 1) {
            if ($hits[0].Current.IsEnabled) { return $hits[0] }
            $lastReason = 'send button is disabled'
        } elseif ($hits.Count -eq 0) {
            $lastReason = 'send button not found'
        } else {
            $labels = @($hits | ForEach-Object { Format-MuseButtonLabel -Element $_ }) -join '; '
            throw "send button is ambiguous (sendButton selector matched $($hits.Count) visible buttons): $labels - run -Action inspect and narrow sendButton"
        }
        Start-Sleep -Milliseconds $Config.pollIntervalMs
    }
    throw "send button not ready within $($Config.stopWaitTimeoutMs)ms ($lastReason): run -Action inspect and check sendButton"
}

function Invoke-MuseButtonClick {
    param($Element, [string]$Label)
    if (-not $Element.Current.IsEnabled) {
        throw "$Label is disabled: $(Format-MuseButtonLabel -Element $Element)"
    }
    $invokePattern = $null
    if ($Element.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$invokePattern)) {
        $invokePattern.Invoke()
        return 'invoke'
    }
    $rect = $Element.Current.BoundingRectangle
    if ($rect.Width -le 0 -or $rect.Height -le 0) {
        throw "$Label has no clickable bounds: $(Format-MuseButtonLabel -Element $Element)"
    }
    $cx = [int]($rect.X + $rect.Width / 2)
    $cy = [int]($rect.Y + $rect.Height / 2)
    [MuseVoice.Win32]::SetCursorPos($cx, $cy) | Out-Null
    [MuseVoice.Win32]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
    [MuseVoice.Win32]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
    return 'mouse'
}

function Show-MuseVoiceInspect {
    param($Prof, $Config)
    $proc = Find-MuseWindow -Prof $Prof
    if ($null -eq $proc) { throw 'Muse window is not running: open Muse first, then run -Action inspect' }
    $hwnd = $proc.MainWindowHandle
    if ([MuseVoice.Win32]::IsIconic($hwnd)) {
        [void][MuseVoice.Win32]::ShowWindow($hwnd, 4)
        Start-Sleep -Milliseconds 800
    }
    $win = Get-MuseUiaWindow -Proc $proc
    if ($null -eq $win) { throw "Muse UIA window not found (pid=$($proc.Id))" }
    $elements = Get-MuseElementList -Win $win -Proc $proc -Prof $Prof
    $buttons = Get-MuseVisibleButtonList -Elements $elements
    $rows = @()
    foreach ($btn in $buttons) {
        try {
            $cur = $btn.Current
            $rect = $cur.BoundingRectangle
            $aid = [string]$cur.AutomationId
            $name = (([string]$cur.Name) -replace '\s+', ' ').Trim()
            $help = (([string]$cur.HelpText) -replace '\s+', ' ').Trim()
            if ($name.Length -gt 80) { $name = $name.Substring(0, 77) + '...' }
            if ($help.Length -gt 80) { $help = $help.Substring(0, 77) + '...' }
            $roles = @()
            if ($null -ne $Config.micButton) {
                if (Test-SelectorMatch -Element $btn -Selector $Config.micButton) { $roles += 'micButton' }
            } elseif (Test-MicCandidateMatch -Element $btn) {
                $roles += 'mic-candidate'
            }
            if ($null -ne $Config.stopButton -and (Test-SelectorMatch -Element $btn -Selector $Config.stopButton)) { $roles += 'stopButton' }
            if (Test-SelectorMatch -Element $btn -Selector $Config.sendButton) { $roles += 'sendButton' }
            $rows += [PSCustomObject]@{
                AutomationId = $aid
                Name = $name
                HelpText = $help
                BoundingRectangle = ('{0},{1} {2}x{3}' -f [int]$rect.X, [int]$rect.Y, [int]$rect.Width, [int]$rect.Height)
                Enabled = [bool]$cur.IsEnabled
                Match = ($roles -join ',')
            }
        } catch {
            Write-Verbose "inspect skip button: $($_.Exception.Message)"
        }
    }
    Write-Output "Muse window: pid=$($proc.Id) title=$($proc.MainWindowTitle) buttons=$($rows.Count)"
    if ($rows.Count -gt 0) {
        $rows | Format-Table -Property @('AutomationId', 'Name', 'HelpText', 'BoundingRectangle', 'Enabled', 'Match') -AutoSize | Out-String -Width 4096 | Write-Output
    } else {
        Write-Output 'No visible Button controls found. Make sure Muse is showing a chat and is not minimized.'
    }
    Write-Output 'Selector override: tmp/muse-voice-config.json (micButton / stopButton / sendButton; fields automation_id_regex, name_regex, help_text_regex).'
}

function Invoke-MuseVoiceStart {
    param($Config, $Prof, [string]$StateFile)
    $state = Read-MuseVoiceState -Path $StateFile
    $effective = Get-EffectiveMuseVoiceState -State $state -Config $Config
    if ($effective.state -eq 'recording') {
        Write-MuseVoiceLog -Level 'info' -Message 'start skipped reason=already-recording' -Fields @{ age_s = $effective.ageSeconds }
        return "state=recording already=true age=$($effective.ageSeconds)s"
    }
    if ($effective.expired) {
        Write-MuseVoiceLog -Level 'warn' -Message 'stale recording state expired' -Fields @{ age_s = $effective.ageSeconds; ttl_s = $Config.stateTtlSeconds }
        Write-MuseVoiceState -Path $StateFile -State 'idle' -TtlSeconds $Config.stateTtlSeconds -LastAction 'expire' -LastError ''
    }
    $script:RecoveryState = 'idle'
    $script:RecoveryStartedAt = [int64]0

    $proc = Find-MuseWindow -Prof $Prof
    if ($null -eq $proc) { $proc = Invoke-MuseLaunch -Prof $Prof -Config $Config }
    Invoke-MuseWindowShow -Proc $proc -Center | Out-Null
    Start-Sleep -Milliseconds 200

    $win = Get-MuseUiaWindow -Proc $proc
    if ($null -eq $win) { throw "Muse UIA window not found (pid=$($proc.Id))" }
    $micButton = Wait-MuseMicButton -Proc $proc -Win $win -Prof $Prof -Config $Config
    $micLabel = Format-MuseButtonLabel -Element $micButton
    $method = Invoke-MuseButtonClick -Element $micButton -Label 'mic button'
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $script:RecoveryState = 'recording'
    $script:RecoveryStartedAt = $now
    Write-MuseVoiceState -Path $StateFile -State 'recording' -StartedAt $now -TtlSeconds $Config.stateTtlSeconds -LastAction 'start' -LastError ''
    Write-MuseVoiceLog -Level 'info' -Message 'recording started' -Fields @{ method = $method; button = $micLabel; pid = $proc.Id }
    return "state=recording mic=[$micLabel] method=$method pid=$($proc.Id)"
}

function Invoke-MuseVoiceStop {
    param($Config, $Prof, [string]$StateFile)
    $state = Read-MuseVoiceState -Path $StateFile
    $effective = Get-EffectiveMuseVoiceState -State $state -Config $Config
    if ($effective.state -ne 'recording') {
        if ($effective.expired) {
            throw "not recording: recording state expired after $($effective.ageSeconds)s (ttl $($Config.stateTtlSeconds)s); state reset to idle"
        }
        throw 'not recording: state is idle (press toggle/start first)'
    }
    $script:RecoveryState = 'recording'
    $script:RecoveryStartedAt = [int64]$state.startedAt

    $proc = Find-MuseWindow -Prof $Prof
    if ($null -eq $proc) {
        $script:RecoveryState = 'idle'
        $script:RecoveryStartedAt = [int64]0
        throw 'Muse window not found during stop; state reset to idle'
    }
    Invoke-MuseWindowShow -Proc $proc | Out-Null
    Start-Sleep -Milliseconds 200

    $win = Get-MuseUiaWindow -Proc $proc
    if ($null -eq $win) { throw "Muse UIA window not found (pid=$($proc.Id))" }
    $stopButton = Wait-MuseStopButton -Proc $proc -Win $win -Prof $Prof -Config $Config
    $stopLabel = Format-MuseButtonLabel -Element $stopButton
    $stopMethod = Invoke-MuseButtonClick -Element $stopButton -Label 'stop button'
    # The stop click ends recording; from here a failure leaves the macro idle.
    $script:RecoveryState = 'idle'
    $script:RecoveryStartedAt = [int64]0

    if ($Config.stopSettleMs -gt 0) { Start-Sleep -Milliseconds $Config.stopSettleMs }
    $sendButton = Wait-MuseSendButtonReady -Proc $proc -Win $win -Prof $Prof -Config $Config
    $sendLabel = Format-MuseButtonLabel -Element $sendButton
    $sendMethod = Invoke-MuseButtonClick -Element $sendButton -Label 'send button'

    Write-MuseVoiceState -Path $StateFile -State 'idle' -TtlSeconds $Config.stateTtlSeconds -LastAction 'stop' -LastError ''
    Write-MuseVoiceLog -Level 'info' -Message 'recording stopped and sent' -Fields @{ stop_method = $stopMethod; stop_button = $stopLabel; send_method = $sendMethod; send_button = $sendLabel; pid = $proc.Id }
    return "state=idle stop=[$stopLabel] stop_method=$stopMethod send=[$sendLabel] send_method=$sendMethod pid=$($proc.Id)"
}

$configFile = if ($ConfigPath) { $ConfigPath } else { $script:DefaultConfigPath }
$stateFile = if ($StatePath) { $StatePath } else { $script:DefaultStatePath }
$profileFile = if ($ProfilePath) { $ProfilePath } else { $script:DefaultProfilePath }

$exitCode = 0
$mutex = $null
$mutexOwned = $false
$config = $null
$script:RecoveryState = 'idle'
$script:RecoveryStartedAt = [int64]0

try {
    if ($ConfigPath -and -not (Test-Path -LiteralPath $ConfigPath)) {
        throw "config file not found: $ConfigPath"
    }
    $config = Get-MuseVoiceConfig -Path $configFile
    if ($Action -eq 'status') {
        $state = Read-MuseVoiceState -Path $stateFile
        $effective = Get-EffectiveMuseVoiceState -State $state -Config $config
        $out = [ordered]@{
            state = $effective.state
            expired = $effective.expired
            ageSeconds = $effective.ageSeconds
            ttlSeconds = $config.stateTtlSeconds
            startedAt = $state.startedAt
            updatedAt = $state.updatedAt
            lastAction = $state.lastAction
            lastError = $state.lastError
            corrupt = $state.corrupt
            statePath = $stateFile
            configPath = $configFile
            configExists = (Test-Path -LiteralPath $configFile)
        }
        Write-Output ($out | ConvertTo-Json -Depth 4)
    } else {
        $prof = Read-MuseProfile -Path $profileFile
        if ($Action -eq 'inspect') {
            Show-MuseVoiceInspect -Prof $prof -Config $config
        } else {
            $mutex = New-Object System.Threading.Mutex($false, 'Local\silent-hub-muse-voice-toggle')
            try {
                $mutexOwned = $mutex.WaitOne(0, $false)
            } catch [System.Threading.AbandonedMutexException] {
                $mutexOwned = $true
            }
            if (-not $mutexOwned) {
                $exitCode = 1
                Write-Output 'muse-voice-toggle: busy (another toggle is still running)'
            } elseif ($Action -eq 'start') {
                $message = Invoke-MuseVoiceStart -Config $config -Prof $prof -StateFile $stateFile
                Write-Output "muse-voice-toggle: $message"
            } elseif ($Action -eq 'stop') {
                $message = Invoke-MuseVoiceStop -Config $config -Prof $prof -StateFile $stateFile
                Write-Output "muse-voice-toggle: $message"
            } elseif ($Action -eq 'toggle') {
                $state = Read-MuseVoiceState -Path $stateFile
                $effective = Get-EffectiveMuseVoiceState -State $state -Config $config
                if ($effective.state -eq 'recording') {
                    $message = Invoke-MuseVoiceStop -Config $config -Prof $prof -StateFile $stateFile
                } else {
                    $message = Invoke-MuseVoiceStart -Config $config -Prof $prof -StateFile $stateFile
                }
                Write-Output "muse-voice-toggle: $message"
            }
            if ($exitCode -eq 0 -and (Get-Command -Name Clear-HubError -ErrorAction SilentlyContinue)) {
                Clear-HubError -Source $script:LogModule
            }
        }
    }
} catch {
    $errorMessage = $_.Exception.Message
    $exitCode = 1
    if ($Action -in @('toggle', 'start', 'stop') -and $null -ne $config) {
        try {
            Write-MuseVoiceState -Path $stateFile -State $script:RecoveryState -StartedAt $script:RecoveryStartedAt -TtlSeconds $config.stateTtlSeconds -LastAction $Action -LastError $errorMessage
        } catch {
            Write-Verbose "state recovery write failed: $($_.Exception.Message)"
        }
    }
    if (Get-Command -Name Write-HubError -ErrorAction SilentlyContinue) {
        try {
            Write-HubError -Source $script:LogModule -Message $errorMessage -RepoRoot $script:RepoRoot
        } catch {
            Write-Verbose $_.Exception.Message
        }
    }
    Write-MuseVoiceLog -Level 'error' -Message "action=$Action failed: $errorMessage"
    Write-Output "muse-voice-toggle: ERROR $errorMessage"
} finally {
    if ($mutexOwned -and $null -ne $mutex) {
        try { $mutex.ReleaseMutex() } catch { Write-Verbose $_.Exception.Message }
    }
    if ($null -ne $mutex) { $mutex.Dispose() }
}
exit $exitCode
