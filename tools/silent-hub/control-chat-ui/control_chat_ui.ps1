<#
Generic Windows Desktop Chat App UI Automation worker.
Reads an app profile JSON (e.g. profiles/pickle.json, profiles/muse.json,
profiles/chatgpt.json, profiles/claude.json) and performs status/inspect/read/send/voice
in the interactive user session (Session 1) via Scheduled Task.
#>
param([Parameter(Mandatory = $true)][string]$RequestFile)

$ErrorActionPreference = "Continue"

# Load silent-log if available (fallback to plain console write)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host "[$Module] $Msg" }
    }
}

$req = Get-Content -LiteralPath $RequestFile -Raw -Encoding UTF8 | ConvertFrom-Json
$profileData = $req.profile
$result = @{
    ok = $false
    action = $req.action
    profile = if ($profileData) { $profileData.name } else { "" }
}

function Save-Result {
    try {
        $fgAfter = [ChatUiWin32]::GetForegroundWindow()
        $result.focus_after = [string]$fgAfter
        $result.focus_stolen = ($script:focusBefore -ne $fgAfter)
        if ($result.focus_stolen) {
            Write-LogConsole 'control-chat-ui' "focus_stolen action=$($req.action) before=$($script:focusBefore) after=$fgAfter"
        }
    } catch { Write-Verbose "focus check failed: $_" }
    $result | ConvertTo-Json -Depth 8 | Out-File -LiteralPath $req.result_file -Encoding utf8
}

# 진단 로깅: 전송 단계별 결과를 result.diagnostics와 콘솔 logfmt 줄로 남긴다.
# 메시지 본문은 남기지 않고 길이와 앞부분 해시만 기록한다.
$script:diagStart = Get-Date
$script:diagnostics = New-Object 'System.Collections.Generic.List[object]'
function Add-Diag([string]$Step, $Fields = @{}) {
    $entry = [ordered]@{ step = $Step; elapsed_ms = [int]((Get-Date) - $script:diagStart).TotalMilliseconds }
    $parts = @("step=$Step")
    foreach ($k in $Fields.Keys) {
        $entry[$k] = $Fields[$k]
        $parts += "$k=$($Fields[$k])"
    }
    $script:diagnostics.Add($entry)
    $result.diagnostics = $script:diagnostics.ToArray()
    Write-LogConsole 'control-chat-ui' ("diag " + ($parts -join ' '))
}
function Get-TextHash([string]$Text) {
    if (-not $Text) { return '' }
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $bytes = $sha.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($Text))
        return ([System.BitConverter]::ToString($bytes) -replace '-', '').Substring(0, 8).ToLowerInvariant()
    } finally { $sha.Dispose() }
}
function Get-PatternNameList($el) {
    if (-not $el) { return '' }
    try {
        $names = @($el.GetSupportedPatterns() | ForEach-Object { $_.ProgrammaticName -replace 'PatternIdentifiers\.Pattern$','' -replace 'Pattern$','' })
        return ($names -join ',')
    } catch { return '' }
}
function Get-InputTextInfo($el) {
    if (-not $el) { return @{ text = ''; source = 'none' } }
    $vp = $null
    try {
        if ($el.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$vp)) {
            return @{ text = [string]$vp.Current.Value; source = 'ValuePattern' }
        }
    } catch { $null = $_ }
    $tp = $null
    try {
        if ($el.TryGetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern, [ref]$tp)) {
            return @{ text = [string]$tp.DocumentRange.GetText(-1); source = 'TextPattern' }
        }
    } catch { $null = $_ }
    return @{ text = ''; source = 'none' }
}
$script:clipboardSaved = $false
$script:clipboardOriginal = $null
function Restore-Clipboard {
    if (-not $script:clipboardSaved) { return }
    try {
        if ($null -ne $script:clipboardOriginal -and $script:clipboardOriginal.Length -gt 0) {
            Set-Clipboard -Value $script:clipboardOriginal
        } else {
            [System.Windows.Forms.Clipboard]::Clear()
        }
        Add-Diag 'clipboard_restored' @{ original_len = $(if ($script:clipboardOriginal) { $script:clipboardOriginal.Length } else { 0 }) }
    } catch {
        Add-Diag 'clipboard_restore_failed' @{ error = $_.Exception.Message }
    }
    $script:clipboardSaved = $false
}

Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public class ChatUiWin32 {
  public delegate bool EnumChildProc(IntPtr hWnd, IntPtr lParam);
  public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint idAttach, uint idAttachTo, bool fAttach);
  [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
  public static bool ForceForeground(IntPtr hWnd) {
    if (GetForegroundWindow() == hWnd) return true;
    uint fgPid; uint fgThread = GetWindowThreadProcessId(GetForegroundWindow(), out fgPid);
    uint curThread = GetCurrentThreadId();
    bool attached = false;
    try {
      if (fgThread != 0 && fgThread != curThread) attached = AttachThreadInput(curThread, fgThread, true);
      ShowWindow(hWnd, 9);
      BringWindowToTop(hWnd);
      SetForegroundWindow(hWnd);
    } finally {
      if (attached) AttachThreadInput(curThread, fgThread, false);
    }
    return GetForegroundWindow() == hWnd;
  }
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, uint dx, uint dy, uint dwData, UIntPtr dwExtraInfo);
  [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr hWndParent, EnumChildProc lpEnumFunc, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
  [DllImport("user32.dll", CharSet = CharSet.Auto)] public static extern int GetClassName(IntPtr hWnd, System.Text.StringBuilder lpClassName, int nMaxCount);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);
  [DllImport("user32.dll")] public static extern IntPtr SendMessageTimeout(IntPtr hWnd, uint Msg, IntPtr wParam, IntPtr lParam, uint fuFlags, uint uTimeout, out IntPtr lpdwResult);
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
      if (p != pid) { return true; }
      if (GetClass(h) == "Chrome_RenderWidgetHostHWND") { list.Add(h); }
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
  public static string GetClass(IntPtr hWnd) {
    var sb = new System.Text.StringBuilder(256);
    GetClassName(hWnd, sb, sb.Capacity);
    return sb.ToString();
  }
}
"@

function Get-AppPackageInfo($prof) {
    if (-not $prof.package_name) { return $null }
    return Get-AppxPackage -Name $prof.package_name -ErrorAction SilentlyContinue | Select-Object -First 1
}

# 창 제목 별칭은 config/agent-aliases.json 한 곳에만 둔다(server.py가 profile.agent_aliases로 넘겨준다).
function Get-AgentAliasList($prof) {
    if ($prof -and $prof.agent_aliases) { return @($prof.agent_aliases | ForEach-Object { [string]$_ }) }
    $key = if ($prof -and $prof.name) { [string]$prof.name } else { "" }
    if (-not $key) { return @() }
    $registryPath = Join-Path $PSScriptRoot '..\..\..\config\agent-aliases.json'
    try {
        if (-not (Test-Path -LiteralPath $registryPath)) { return @() }
        $registry = Get-Content -LiteralPath $registryPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $entry = $registry.agents.$key
        if ($entry -and $entry.aliases) { return @($entry.aliases | ForEach-Object { [string]$_ }) }
    } catch {
        Write-Verbose "alias registry read skipped: $($_.Exception.Message)"
    }
    return @()
}

function Test-AgentAliasTitle([string]$Title, [string[]]$Aliases) {
    if (-not $Title -or -not $Aliases) { return $false }
    foreach ($alias in $Aliases) {
        if ($alias -and $Title -like "*$alias*") { return $true }
    }
    return $false
}

function Get-VisibleWindowList {
    $items = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle } | ForEach-Object { "$($_.ProcessName): $($_.MainWindowTitle)" })
    return @($items | Select-Object -First 30)
}

function Find-AppWindow($prof) {
    $pkg = Get-AppPackageInfo $prof
    $pkgInstall = if ($pkg) { $pkg.InstallLocation } else { $null }
    $exactNames = @()
    if ($prof.process_names) { $exactNames = @($prof.process_names) }
    $procRegex = if ($prof.process_name_regex) { [string]$prof.process_name_regex } else { "" }
    $titleRegex = if ($prof.window_title_regex) { [string]$prof.window_title_regex } else { "" }
    $aliasNames = @(Get-AgentAliasList $prof)

    $browserNames = @("chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "whale", "arc", "waterfox", "librewolf")

    function Get-AppWindowMatch($pkgInstallPath) {
        $candidates = @(Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 })
        $ranked = foreach ($p in $candidates) {
            $tier = 0
            if ($exactNames -contains $p.ProcessName) { $tier = 1 }
            elseif ($procRegex -and $p.ProcessName -match $procRegex) { $tier = 2 }
            elseif ($pkgInstallPath -and $p.Path -and $p.Path.StartsWith($pkgInstallPath, [StringComparison]::OrdinalIgnoreCase)) { $tier = 3 }
            elseif ($titleRegex -and $p.MainWindowTitle -match $titleRegex -and ($browserNames -notcontains $p.ProcessName.ToLowerInvariant())) { $tier = 4 }
            elseif ((Test-AgentAliasTitle -Title $p.MainWindowTitle -Aliases $aliasNames) -and ($browserNames -notcontains $p.ProcessName.ToLowerInvariant())) { $tier = 5 }
            if ($tier -gt 0) {
                [PSCustomObject]@{ Tier = $tier; Proc = $p }
            }
        }
        $best = $ranked | Sort-Object Tier | Select-Object -First 1
        if ($best) { return $best.Proc }
        return $null
    }

    $proc = Get-AppWindowMatch $pkgInstall
    if (-not $proc -and $prof.launch_uri) {
        Start-Process ([string]$prof.launch_uri)
        for ($i = 0; $i -lt 20; $i++) {
            Start-Sleep -Milliseconds 500
            $proc = Get-AppWindowMatch $pkgInstall
            if ($proc) { break }
        }
    }

    if (-not $proc) { return @{ pkg = $pkg; proc = $null; win = $null } }
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $cond = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ProcessIdProperty, $proc.Id)
    $win = $root.FindFirst([System.Windows.Automation.TreeScope]::Children, $cond)
    return @{ pkg = $pkg; proc = $proc; win = $win }
}

function Get-ElementList($win, $rootHwnd = [IntPtr]::Zero, $prof = $null) {
    $seen = New-Object 'System.Collections.Generic.HashSet[string]'
    $out = New-Object 'System.Collections.Generic.List[System.Windows.Automation.AutomationElement]'
    $script:lastChildInfo = @()

    function Add-Tree($container) {
        if (-not $container) { return }
        try {
            $all = $container.FindAll([System.Windows.Automation.TreeScope]::Descendants,
                [System.Windows.Automation.Condition]::TrueCondition)
            foreach ($el in $all) {
                $rid = try { ($el.GetRuntimeId() -join '.') } catch { "" }
                if ($rid -and -not $seen.Add($rid)) { continue }
                $out.Add($el)
            }
        } catch {
            Write-Verbose "UIA tree read skipped: $($_.Exception.Message)"
        }
    }

    Add-Tree $win

    # WebView2 / Chromium apps host DOM inside child HWNDs owned by msedgewebview2.exe
    if ($rootHwnd -ne [IntPtr]::Zero) {
        $children = [ChatUiWin32]::GetChildHwnds($rootHwnd)
        foreach ($ch in $children) {
            $cls = [ChatUiWin32]::GetClass($ch)
            [uint32]$cpid = 0
            [ChatUiWin32]::GetWindowThreadProcessId($ch, [ref]$cpid) | Out-Null
            if ($cls -match 'Chrome_RenderWidgetHostHWND|Chrome_WidgetWin|WebView') {
                $script:lastChildInfo += "$cls(pid=$cpid)"
                # Nudge Chromium accessibility tree if dormant (WM_GETOBJECT = 0x003D)
                $resPtr = [IntPtr]::Zero
                [ChatUiWin32]::SendMessageTimeout($ch, 0x003D, [IntPtr]::Zero, [IntPtr](-4), 2, 1000, [ref]$resPtr) | Out-Null
                try {
                    $childEl = [System.Windows.Automation.AutomationElement]::FromHandle($ch)
                    Add-Tree $childEl
                } catch {
                    Write-Verbose "WebView2 child HWND read skipped: $($_.Exception.Message)"
                }
            }
        }
    }

    # Composition-hosted WebView2 keeps its render host in a hidden msedgewebview2 child process window tree
    if ($prof -and $prof.webview2) {
        $appPid = 0
        try { $appPid = [int]$win.Current.ProcessId } catch { $appPid = 0 }
        if ($appPid -gt 0) {
            $webProcs = @(Get-CimInstance Win32_Process -Filter "Name='msedgewebview2.exe'" -ErrorAction SilentlyContinue |
                Where-Object { $_.ParentProcessId -eq $appPid })
            foreach ($wp in $webProcs) {
                foreach ($rh in [ChatUiWin32]::GetRenderHostsByPid([uint32]$wp.ProcessId)) {
                    $resPtr = [IntPtr]::Zero
                    [ChatUiWin32]::SendMessageTimeout($rh, 0x003D, [IntPtr]::Zero, [IntPtr](-4), 2, 1000, [ref]$resPtr) | Out-Null
                    try {
                        $webEl = [System.Windows.Automation.AutomationElement]::FromHandle($rh)
                        Add-Tree $webEl
                        $tag = "WebView2(pid=$($wp.ProcessId))"
                        if ($script:lastChildInfo -notcontains $tag) { $script:lastChildInfo += $tag }
                    } catch {
                        Write-Verbose "WebView2 host HWND read skipped: $($_.Exception.Message)"
                    }
                }
            }
        }
    }
    return $out
}

function Get-RoomButtonList($elements, $prof) {
    $regex = if ($prof.rooms -and $prof.rooms.button_name_regex) { [string]$prof.rooms.button_name_regex } else { "" }
    $rooms = New-Object 'System.Collections.Generic.List[object]'
    if (-not $regex) { return $rooms }
    foreach ($el in $elements) {
        if ($el.Current.ControlType.ProgrammaticName -ne "ControlType.Button") { continue }
        $nm = $el.Current.Name
        if ($nm -and $nm -match $regex) {
            $title = if ($Matches.title) { $Matches.title.Trim() } else { $nm.Trim() }
            $rooms.Add(@{ title = $title; element = $el; unread = ($nm -match '읽지 않은') })
        }
    }
    return $rooms
}

function Get-RoomState($elements, $prof) {
    # 방 상태 판정: 프로필의 rooms.default_button_name_regex 버튼(예: "기본 채팅으로 돌아가기")이
    # 보이면 메인 방이 아니라 사이드 방이 화면에 떠 있는 것이다.
    # Muse(chat_room.mode=main)에서 이 값을 보고하지 않으면, 사이드 방 행을 메인 방 회신으로
    # 오독해 "새 메시지 없음"으로 조용히 실패한다.
    $defRegex = if ($prof.rooms -and $prof.rooms.default_button_name_regex) { [string]$prof.rooms.default_button_name_regex } else { "" }
    $sideOpen = $false
    if ($defRegex) {
        foreach ($el in $elements) {
            if ($el.Current.ControlType.ProgrammaticName -eq "ControlType.Button" -and $el.Current.Name -match $defRegex) {
                $sideOpen = $true
                break
            }
        }
    }
    $expected = if ($prof.chat_room -and $prof.chat_room.mode) { [string]$prof.chat_room.mode } else { "" }
    return @{ state = $(if ($sideOpen) { "side" } else { "main" }); expected = $expected }
}

function Write-RoomState($target, $elements, $prof) {
    if (-not $target -or -not $elements) { return }
    $rs = Get-RoomState $elements $prof
    $target.room_state = $rs.state
    if ($rs.expected) {
        $target.room_expected = $rs.expected
        $target.room_mismatch = ($rs.state -ne $rs.expected)
    }
}

function Test-QuotaLimited($elements, $prof) {
    $pat = if ($prof.quota_pattern) { [string]$prof.quota_pattern } else { "" }
    if (-not $pat) { return $false }
    # 채팅 메시지 본문에 문구가 인용돼도 한도로 오인하지 않게 메시지 행은 제외한다.
    $rowClasses = if ($prof.chat_row -and $prof.chat_row.class_names) { @($prof.chat_row.class_names) } else { @() }
    foreach ($el in $elements) {
        if ($rowClasses -contains $el.Current.ClassName) { continue }
        if ($el.Current.Name -match $pat) { return $true }
    }
    return $false
}

function Find-InputElement($elements, $prof) {
    $inCfg = $prof.input
    $allowedTypes = if ($inCfg -and $inCfg.control_types) { @($inCfg.control_types) } else { @("ControlType.Edit") }
    $aidRegex = if ($inCfg -and $inCfg.automation_id_regex) { [string]$inCfg.automation_id_regex } else { "" }
    $reqFocusDoc = ($inCfg -and $inCfg.require_focusable_for_document)

    $candidates = @($elements | Where-Object {
        if (-not $_.Current.IsEnabled) { return $false }
        $ct = $_.Current.ControlType.ProgrammaticName
        if ($allowedTypes -notcontains $ct) { return $false }
        if ($reqFocusDoc -and $ct -eq "ControlType.Document" -and -not $_.Current.IsKeyboardFocusable) { return $false }
        if ($aidRegex -and $_.Current.AutomationId -notmatch $aidRegex) { return $false }
        return $true
    })
    if ($candidates.Count -eq 0) { return $null }
    if ($inCfg -and $inCfg.prefer_bottom) {
        return $candidates | Sort-Object { $_.Current.BoundingRectangle.Top } -Descending | Select-Object -First 1
    }
    return $candidates | Select-Object -First 1
}

function Find-SendButton($elements, $prof, $inputEl) {
    $btnCfg = $prof.send_button
    $aidRegex = if ($btnCfg -and $btnCfg.automation_id_regex) { [string]$btnCfg.automation_id_regex } else { "" }
    $nameRegex = if ($btnCfg -and $btnCfg.name_regex) { [string]$btnCfg.name_regex } else { "" }

    $buttons = @($elements | Where-Object {
        if ($_.Current.ControlType.ProgrammaticName -ne "ControlType.Button") { return $false }
        $matchAid = ($aidRegex -and $_.Current.AutomationId -match $aidRegex)
        $matchName = ($nameRegex -and $_.Current.Name -match $nameRegex)
        return ($matchAid -or $matchName)
    })
    if ($buttons.Count -eq 1) { return $buttons[0] }
    if ($buttons.Count -gt 1 -and $inputEl) {
        $iy = $inputEl.Current.BoundingRectangle.Top
        return $buttons | Sort-Object { [Math]::Abs($_.Current.BoundingRectangle.Top - $iy) } | Select-Object -First 1
    }
    if ($buttons.Count -gt 1) { return $buttons | Select-Object -Last 1 }
    return $null
}

function Find-VoiceButton($elements, $prof) {
    $btnCfg = $prof.voice_button
    if (-not $btnCfg) { return $null }
    $aidRegex = if ($btnCfg.automation_id_regex) { [string]$btnCfg.automation_id_regex } else { "" }
    $nameRegex = if ($btnCfg.name_regex) { [string]$btnCfg.name_regex } else { "" }
    $buttons = @($elements | Where-Object {
        if ($_.Current.ControlType.ProgrammaticName -ne "ControlType.Button") { return $false }
        $matchAid = ($aidRegex -and $_.Current.AutomationId -match $aidRegex)
        $matchName = ($nameRegex -and $_.Current.Name -match $nameRegex)
        return ($matchAid -or $matchName)
    })
    if ($buttons.Count -ge 1) { return $buttons | Select-Object -Last 1 }
    return $null
}

function Test-RowGroupButton($groupEl, $pattern) {
    if (-not $pattern) { return $true }
    $cond = New-Object System.Windows.Automation.PropertyCondition(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::Button)
    try {
        $buttons = $groupEl.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
        foreach ($b in $buttons) {
            if ($b.Current.Name -match $pattern) { return $true }
        }
    } catch {
        Write-Verbose "row group button check skipped: $($_.Exception.Message)"
    }
    return $false
}

function Get-RowGroupText($groupEl, $rule) {
    $excludeRegex = if ($rule.exclude_text_regex) { [string]$rule.exclude_text_regex } else { "" }
    $parts = New-Object 'System.Collections.Generic.List[string]'
    $walker = [System.Windows.Automation.TreeWalker]::ControlViewWalker

    function Add-TextPart($node) {
        if (-not $node) { return }
        $ct = $node.Current.ControlType.ProgrammaticName
        $nm = $node.Current.Name
        $clean = if ($nm) { $nm.Trim() } else { "" }
        if ($ct -eq "ControlType.ListItem" -and $clean) {
            if (-not $excludeRegex -or $clean -notmatch $excludeRegex) {
                $parts.Add("`n" + $clean + "`n")
            }
            return
        }
        if ($ct -eq "ControlType.Text" -and $clean) {
            if (-not $excludeRegex -or $clean -notmatch $excludeRegex) {
                $parts.Add($nm)
            }
            return
        }
        if ($ct -in @("ControlType.Button", "ControlType.Image", "ControlType.Hyperlink")) {
            return
        }
        $child = $null
        try { $child = $walker.GetFirstChild($node) } catch { $child = $null }
        while ($child) {
            Add-TextPart $child
            try { $child = $walker.GetNextSibling($child) } catch { $child = $null }
        }
    }

    Add-TextPart $groupEl
    return ($parts -join "").Trim()
}

function Get-TextRowList($elements, $prof) {
    $rowCfg = $prof.chat_row
    $clsList = if ($rowCfg -and $rowCfg.class_names) { @($rowCfg.class_names) } else { @() }
    $typeList = if ($rowCfg -and $rowCfg.control_types) { @($rowCfg.control_types) } else { @() }
    $nameRegex = if ($rowCfg -and $rowCfg.name_regex) { [string]$rowCfg.name_regex } else { "" }
    $stripRegex = if ($rowCfg -and $rowCfg.strip_prefix_regex) { [string]$rowCfg.strip_prefix_regex } else { "" }
    $groupRules = if ($rowCfg -and $rowCfg.group_rules) { @($rowCfg.group_rules) } else { @() }

    $rows = New-Object 'System.Collections.Generic.List[string]'
    foreach ($el in $elements) {
        $nm = $el.Current.Name
        $ct = $el.Current.ControlType.ProgrammaticName
        $row = $null
        if ($nm -and $nm.Trim().Length -gt 0) {
            $matchCls = ($clsList.Count -gt 0 -and $clsList -contains $el.Current.ClassName)
            $matchType = ($typeList.Count -gt 0 -and $typeList -contains $ct)
            $matchName = ($nameRegex -and $nm -match $nameRegex)
            if ($matchCls -or $matchType -or $matchName) {
                $row = $nm.Trim()
                if ($stripRegex) { $row = ($row -replace $stripRegex, '').Trim() }
            }
        }
        if ($row) {
            $rows.Add($row)
            continue
        }
        if ($groupRules.Count -gt 0) {
            $cls = $el.Current.ClassName
            if (-not $cls) { continue }
            foreach ($rule in $groupRules) {
                $classRegex = if ($rule.class_regex) { [string]$rule.class_regex } else { "" }
                if (-not $classRegex -or $cls -notmatch $classRegex) { continue }
                $btnRegex = if ($rule.require_button_name_regex) { [string]$rule.require_button_name_regex } else { "" }
                if ($btnRegex -and -not (Test-RowGroupButton $el $btnRegex)) { continue }
                $text = Get-RowGroupText $el $rule
                if ($text) { $rows.Add($text) }
                break
            }
        }
    }
    return @($rows)
}

function Invoke-ElementClick($el) {
    $r = $el.Current.BoundingRectangle
    [ChatUiWin32]::SetCursorPos([int]($r.X + $r.Width / 2), [int]($r.Y + $r.Height / 2)) | Out-Null
    [ChatUiWin32]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
    [ChatUiWin32]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
}

try {
    $script:focusBefore = [ChatUiWin32]::GetForegroundWindow()
    $result.focus_before = [string]$script:focusBefore
    if (-not $profileData) {
        $result.error = "missing profile"
        Save-Result; exit 0
    }
    $ctx = Find-AppWindow $profileData
    $pkg = $ctx.pkg
    $result.installed = ($null -ne $pkg)
    if ($pkg) { $result.package_name = $pkg.PackageFullName }

    if (-not $ctx.proc -or -not $ctx.win) {
        $result.running = $false
        # 실패 원인을 찾을 수 있게 실제로 열려 있는 창 목록을 남긴다.
        $result.visible_windows = @(Get-VisibleWindowList)
        if ($req.action -eq "status") {
            $result.ok = $true
            $result.can_send = $false
            $result.reason = "window not running"
        }
        else {
            $result.error = "window not found"
        }
        Save-Result; exit 0
    }

    $proc = $ctx.proc
    $win = $ctx.win
    # 최소화 상태면 포커스를 뺏지 않고 복원한 뒤 요소를 다시 읽는다.
    if ([ChatUiWin32]::IsIconic($proc.MainWindowHandle)) {
        [ChatUiWin32]::ShowWindow($proc.MainWindowHandle, 4) | Out-Null
        Start-Sleep -Milliseconds 800
    }
    $elements = Get-ElementList -win $win -rootHwnd $proc.MainWindowHandle -prof $profileData
    Write-RoomState $result $elements $profileData
    $quota = Test-QuotaLimited $elements $profileData
    $inputEl = Find-InputElement $elements $profileData
    $sendBtn = Find-SendButton -elements $elements -prof $profileData -inputEl $inputEl

    $result.running = $true
    $result.process_name = $proc.ProcessName
    $result.pid = $proc.Id
    $result.window_title = $proc.MainWindowTitle
    $result.element_count = $elements.Count
    $result.child_windows = @($script:lastChildInfo)
    $result.quota_limited = $quota
    $result.has_input = ($null -ne $inputEl)
    $result.has_send_button = ($null -ne $sendBtn)
    $result.send_button_enabled = ($null -ne $sendBtn -and $sendBtn.Current.IsEnabled)
    $result.window_minimized = [ChatUiWin32]::IsIconic($proc.MainWindowHandle)
    $loginPattern = if ($profileData.login_pattern) { [string]$profileData.login_pattern } else { "(?i)로그인|sign in|log in" }
    $result.login_screen = (-not $inputEl) -and [bool]($elements | Where-Object { $_.Current.Name -match $loginPattern } | Select-Object -First 1)
    # 로그인 화면 세부 상태: 승인 대기(QR·승인 요청) / 진행 중 / 그 외 로그인 화면
    $result.login_state = "none"
    if ($result.login_screen) {
        $names = @($elements | ForEach-Object { $_.Current.Name })
        if ($names -match "(?i)승인해 주세요|QR 코드|approve") { $result.login_state = "approval" }
        elseif ($names -match "(?i)로그인 중|연결 중|확인 중|signing in|connecting") { $result.login_state = "in_progress" }
        else { $result.login_state = "login" }
    }

    if ($req.action -eq "send") {
        Add-Diag 'window_found' @{ pid = $proc.Id; elements = $elements.Count; quota_limited = $quota }
        if ($inputEl) {
            $ir = $inputEl.Current.BoundingRectangle
            Add-Diag 'input_found' @{
                type = $inputEl.Current.ControlType.ProgrammaticName
                class = $inputEl.Current.ClassName
                automation_id = $inputEl.Current.AutomationId
                patterns = (Get-PatternNameList $inputEl)
                focusable = $inputEl.Current.IsKeyboardFocusable
                has_focus = $inputEl.Current.HasKeyboardFocus
                rect = "$([int]$ir.X),$([int]$ir.Y),$([int]$ir.Width)x$([int]$ir.Height)"
            }
        } else {
            Add-Diag 'input_missing' @{}
        }
        if ($sendBtn) {
            Add-Diag 'send_button_found' @{
                automation_id = $sendBtn.Current.AutomationId
                enabled = $sendBtn.Current.IsEnabled
                patterns = (Get-PatternNameList $sendBtn)
            }
        } else {
            Add-Diag 'send_button_missing' @{}
        }
    }

    if ($req.action -eq "status") {
        $result.ok = $true
        $result.can_send = ((-not $quota) -and ($null -ne $inputEl))
    }
    elseif ($req.action -eq "inspect") {
        $limit = if ($req.limit) { [Math]::Min([Math]::Max([int]$req.limit, 1), 150) } else { 60 }
        $items = @()
        foreach ($el in $elements) {
            if ($items.Count -ge $limit) { break }
            $ct = $el.Current.ControlType.ProgrammaticName
            $aid = $el.Current.AutomationId
            $cls = $el.Current.ClassName
            $nm = $el.Current.Name
            if ($ct -in @("ControlType.Edit", "ControlType.Button", "ControlType.Document", "ControlType.ListItem", "ControlType.Text") -or $aid) {
                $shortName = if ($nm) {
                    $clean = ($nm -replace '\s+', ' ').Trim()
                    if ($clean.Length -gt 60) { $clean.Substring(0, 60) + "..." } else { $clean }
                } else { "" }
                $items += @{
                    type = $ct -replace '^ControlType\.', ''
                    id = $aid
                    class = $cls
                    name = $shortName
                    enabled = $el.Current.IsEnabled
                }
            }
        }
        $result.items = $items
        $result.ok = $true
    }
    elseif ($req.action -eq "list_rooms") {
        $rooms = @(Get-RoomButtonList $elements $profileData)
        $result.rooms = @($rooms | ForEach-Object { @{ title = $_.title; unread = [bool]$_.unread } })
        $result.ok = $true
    }
    elseif ($req.action -eq "select_room") {
        $target = if ($req.room) { ([string]$req.room).Trim() } else { "" }
        if (-not $target) {
            $result.error = "room is empty"
            Save-Result; exit 0
        }
        # Non-focus: restore minimized window without activating, then InvokePattern only.
        if ([ChatUiWin32]::IsIconic($proc.MainWindowHandle)) {
            [ChatUiWin32]::ShowWindow($proc.MainWindowHandle, 4) | Out-Null
            Start-Sleep -Milliseconds 300
        }
        $elements = Get-ElementList -win $win -rootHwnd $proc.MainWindowHandle -prof $profileData
        $rooms = @(Get-RoomButtonList $elements $profileData)
        $match = @($rooms | Where-Object { $_.title -eq $target })
        if ($target -eq "__main__" -and $match.Count -eq 0) {
            # 메인 방으로 돌아가는 버튼은 방 목록 패턴에서 제외돼 있어 따로 찾는다.
            $defRegex = if ($profileData.rooms -and $profileData.rooms.default_button_name_regex) { [string]$profileData.rooms.default_button_name_regex } else { "" }
            if ($defRegex) {
                $defBtn = @($elements | Where-Object { $_.Current.ControlType.ProgrammaticName -eq "ControlType.Button" -and $_.Current.Name -match $defRegex })
                if ($defBtn.Count -gt 0) { $match = @(@{ title = "__main__"; element = $defBtn[0] }) }
            }
            if ($match.Count -eq 0) {
                # 버튼이 없으면 이미 메인 방으로 본다.
                $result.selected = "__main__"
                $result.ok = $true
                Save-Result; exit 0
            }
        }
        if ($match.Count -eq 0) {
            $result.error = "room not found: $target"
            $result.rooms = @($rooms | ForEach-Object { $_.title })
            Save-Result; exit 0
        }
        $inv = $null
        if (-not $match[0].element.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$inv)) {
            $result.error = "room button not invokable: $target"
            Save-Result; exit 0
        }
        $inv.Invoke()
        Start-Sleep -Milliseconds 800
        $elements = Get-ElementList -win $win -rootHwnd $proc.MainWindowHandle -prof $profileData
        $inputAfter = Find-InputElement $elements $profileData
        $result.selected = $target
        $result.input_name = if ($inputAfter) { $inputAfter.Current.Name } else { "" }
        $result.ok = $true
    }
    elseif ($req.action -eq "voice") {
        # 음성인식(받아쓰기) 버튼을 InvokePattern으로 눌러 바로 켠다.
        # 포커스를 뺏지 않으며, 버튼이 없거나 비활성이면 오류로 알린다.
        $voiceBtn = Find-VoiceButton $elements $profileData
        if (-not $voiceBtn) {
            $result.error = "voice button not found (profile voice_button)"
            Save-Result; exit 0
        }
        $result.voice_button_name = $voiceBtn.Current.Name
        $result.voice_button_id = $voiceBtn.Current.AutomationId
        $result.voice_button_enabled = $voiceBtn.Current.IsEnabled
        if (-not $voiceBtn.Current.IsEnabled) {
            $result.error = "voice_button_disabled"
            Save-Result; exit 0
        }
        if ([ChatUiWin32]::IsIconic($proc.MainWindowHandle)) {
            [ChatUiWin32]::ShowWindow($proc.MainWindowHandle, 4) | Out-Null
            Start-Sleep -Milliseconds 300
        }
        $inv = $null
        if (-not $voiceBtn.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$inv)) {
            $result.error = "voice button not invokable"
            Save-Result; exit 0
        }
        $inv.Invoke()
        Start-Sleep -Milliseconds 1200
        $elementsAfter = Get-ElementList -win $win -rootHwnd $proc.MainWindowHandle -prof $profileData
        $voiceAfter = Find-VoiceButton $elementsAfter $profileData
        $result.voice_started = $true
        $result.voice_button_name_after = if ($voiceAfter) { $voiceAfter.Current.Name } else { "" }
        $result.voice_button_enabled_after = if ($voiceAfter) { $voiceAfter.Current.IsEnabled } else { $false }
        $result.ok = $true
    }
    elseif ($req.action -eq "read") {
        # 가상화 목록이라 최신 메시지가 안 보일 수 있어 맨 아래로 스크롤한다 (이미 하단이면 생략).
        foreach ($el in $elements) {
            try {
                $sp = $el.GetCurrentPattern([System.Windows.Automation.ScrollPattern]::Pattern)
                if ($sp.Current.VerticallyScrollable -and $sp.Current.VerticalScrollPercent -lt 99) {
                    $sp.SetScrollPercent(-1, 100)
                }
            } catch { Write-Verbose "scroll failed: $_" }
        }
        Start-Sleep -Milliseconds 500
        $elements = Get-ElementList -win $win -rootHwnd $proc.MainWindowHandle -prof $profileData
        $count = if ($req.count) { [Math]::Min([Math]::Max([int]$req.count, 1), 50) } else { 10 }
        $rows = @(Get-TextRowList $elements $profileData)
        $result.messages = @($rows | Select-Object -Last $count)
        $result.ok = $true
    }
    elseif ($req.action -eq "send") {
        if ($quota) {
            $result.error = "quota_limited"
            Save-Result; exit 0
        }
        if (-not $req.text -or -not $req.text.Trim()) {
            $result.error = "text is empty"
            Save-Result; exit 0
        }
        if (-not $inputEl) {
            $result.error = "input element not found (run inspect first)"
            Save-Result; exit 0
        }
        $sendMode = if ($profileData.send_mode) { [string]$profileData.send_mode } else { "legacy_focus" }
        Add-Diag 'send_start' @{ mode = $sendMode; text_len = $req.text.Length; text_hash = (Get-TextHash $req.text) }
        if ($profileData.send_mode -eq "uia_patterns") {
            # Minimized WebView2 drops UIA Invoke; restore without activating so the user's window keeps focus
            if ([ChatUiWin32]::IsIconic($proc.MainWindowHandle)) {
                [ChatUiWin32]::ShowWindow($proc.MainWindowHandle, 4) | Out-Null
                Start-Sleep -Milliseconds 300
            }
            $elements = Get-ElementList -win $win -rootHwnd $proc.MainWindowHandle -prof $profileData
            $inputEl = Find-InputElement $elements $profileData
            if (-not $inputEl) {
                $result.error = "input element not found (run inspect first)"
                Save-Result; exit 0
            }
            $vp = $null
            $vpOk = $inputEl.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$vp)
            Add-Diag 'uia_valuepattern_check' @{ available = [bool]$vpOk; readonly = $(if ($vpOk) { $vp.Current.IsReadOnly } else { '' }); patterns = (Get-PatternNameList $inputEl) }
            if (-not $vpOk -or $vp.Current.IsReadOnly) {
                $result.error = "input ValuePattern unavailable"
                Save-Result; exit 0
            }
            $originalValue = [string]$vp.Current.Value
            $hasDraft = -not [string]::IsNullOrWhiteSpace($originalValue)
            $normReq = ($req.text -replace "\r\n?", "`n").Trim()
            # WebView2 UIA는 SetValue가 한 호출 늦게 반영되므로 두 번 호출해 즉시 반영한다
            $vp.SetValue($req.text)
            $vp.SetValue($req.text)
            $sendBtn = $null
            $ready = $false
            $curVal = ""
            $valueMatched = $false
            $retried = $false
            for ($i = 0; $i -lt 24; $i++) {
                Start-Sleep -Milliseconds 250
                $elements = Get-ElementList -win $win -rootHwnd $proc.MainWindowHandle -prof $profileData
                $inputEl = Find-InputElement $elements $profileData
                $sendBtn = Find-SendButton -elements $elements -prof $profileData -inputEl $inputEl
                $curVal = ""
                $vpNow = $null
                if ($inputEl -and $inputEl.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$vpNow)) {
                    $curVal = [string]$vpNow.Current.Value
                }
                $normCur = ($curVal -replace "\r\n?", "`n").Trim()
                $valueMatched = ($normCur -eq $normReq)
                if ($valueMatched -and $sendBtn -and $sendBtn.Current.IsEnabled) { $ready = $true; break }
                # Existing draft or React state can swallow SetValue; reapply twice once and restore on failure
                if (-not $valueMatched -and -not $retried -and $i -ge 3 -and $inputEl) {
                    $vpRetry = $null
                    if ($inputEl.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$vpRetry) -and -not $vpRetry.Current.IsReadOnly) {
                        $vpRetry.SetValue($req.text)
                        $vpRetry.SetValue($req.text)
                        $retried = $true
                    }
                }
            }
            Add-Diag 'uia_setvalue_done' @{ value_matched = $valueMatched; input_len = $curVal.Length; ready = $ready; retried = $retried }
            $invoked = $false
            if ($ready) {
                # Chromium replaces DOM nodes on re-render; settle and re-resolve the button before invoking
                Start-Sleep -Milliseconds 200
                $elements = Get-ElementList -win $win -rootHwnd $proc.MainWindowHandle -prof $profileData
                $inputEl = Find-InputElement $elements $profileData
                $sendBtn = Find-SendButton -elements $elements -prof $profileData -inputEl $inputEl
                $ready = ($null -ne $sendBtn -and $sendBtn.Current.IsEnabled)
            }
            if ($ready) {
                $inv = $null
                if ($sendBtn.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$inv)) {
                    $inv.Invoke()
                    $invoked = $true
                }
            }
            Add-Diag 'uia_invoke_done' @{ invoked = $invoked; ready = $ready }
            if (-not $invoked) {
                $result.input_value_matched = $valueMatched
                $result.input_value_length = $curVal.Length
                $result.expected_text_length = $req.text.Length
                $result.draft_present = $hasDraft
                $result.retried_setvalue = $retried
                $vpRestore = $vp
                if ($inputEl) {
                    $vpRestoreNow = $null
                    if ($inputEl.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$vpRestoreNow)) {
                        $vpRestore = $vpRestoreNow
                    }
                }
                if ($vpRestore) {
                    try {
                        if ($hasDraft) {
                            $vpRestore.SetValue($originalValue)
                            $vpRestore.SetValue($originalValue)
                        }
                        elseif (-not $valueMatched) {
                            $vpRestore.SetValue("")
                            $vpRestore.SetValue("")
                        }
                    } catch {
                        Write-Verbose "restore failed: $($_.Exception.Message)"
                    }
                }
                if ($ready) { $result.error = "send button not invokable" }
                elseif (-not $valueMatched) { $result.error = "input value mismatch" }
                elseif (-not $sendBtn) { $result.error = "send button missing" }
                else { $result.error = "send button not enabled" }
                Save-Result; exit 0
            }
        }
        else {
            $script:clipboardOriginal = Get-Clipboard -Raw -ErrorAction SilentlyContinue
            $script:clipboardSaved = $true
            Add-Diag 'clipboard_saved' @{ original_len = $(if ($script:clipboardOriginal) { $script:clipboardOriginal.Length } else { 0 }) }
            $beforeInfo = Get-InputTextInfo $inputEl
            Add-Diag 'input_before' @{ len = $beforeInfo.text.Length; source = $beforeInfo.source; hash = (Get-TextHash $beforeInfo.text) }
            $fgOk = [ChatUiWin32]::ForceForeground($proc.MainWindowHandle)
            Start-Sleep -Milliseconds 600
            $isFg = ([ChatUiWin32]::GetForegroundWindow() -eq $proc.MainWindowHandle)
            Add-Diag 'focus_window' @{ set_foreground = $fgOk; is_foreground = $isFg }
            if (-not $isFg) {
                # 포그라운드가 아니면 SendKeys가 다른 앱으로 가므로 붙여넣기 전에 중단한다.
                Restore-Clipboard
                $result.error = "window could not be brought to foreground"
                Save-Result; exit 0
            }
            Invoke-ElementClick $inputEl
            Start-Sleep -Milliseconds 400
            $elements = Get-ElementList -win $win -rootHwnd $proc.MainWindowHandle -prof $profileData
            $inputAfterClick = Find-InputElement $elements $profileData
            if ($inputAfterClick) { $inputEl = $inputAfterClick }
            Add-Diag 'focus_input' @{ has_focus = $(if ($inputEl) { $inputEl.Current.HasKeyboardFocus } else { '' }) }
            Set-Clipboard -Value $req.text
            [System.Windows.Forms.SendKeys]::SendWait("^v")
            Start-Sleep -Milliseconds 600
            $elements = Get-ElementList -win $win -rootHwnd $proc.MainWindowHandle -prof $profileData
            $inputAfterPaste = Find-InputElement $elements $profileData
            if ($inputAfterPaste) { $inputEl = $inputAfterPaste }
            $pasteInfo = Get-InputTextInfo $inputEl
            $normPaste = ($pasteInfo.text -replace '\s+', ' ').Trim()
            $normReqText = ($req.text -replace '\s+', ' ').Trim()
            Add-Diag 'paste_done' @{
                input_len = $pasteInfo.text.Length
                source = $pasteInfo.source
                hash = (Get-TextHash $pasteInfo.text)
                matches_request = ($normPaste -eq $normReqText)
                contains_request = ($normPaste.Contains($normReqText))
                has_focus = $(if ($inputEl) { $inputEl.Current.HasKeyboardFocus } else { '' })
            }
            if (-not $normPaste.Contains($normReqText)) {
                Start-Sleep -Milliseconds 600
                $elements = Get-ElementList -win $win -rootHwnd $proc.MainWindowHandle -prof $profileData
                $inputAfterPaste = Find-InputElement $elements $profileData
                if ($inputAfterPaste) { $inputEl = $inputAfterPaste }
                $pasteInfo = Get-InputTextInfo $inputEl
                $normPaste = ($pasteInfo.text -replace '\s+', ' ').Trim()
                Add-Diag 'paste_recheck' @{ input_len = $pasteInfo.text.Length; source = $pasteInfo.source; contains_request = $normPaste.Contains($normReqText) }
            }
            if (-not $normPaste.Contains($normReqText)) {
                Restore-Clipboard
                $result.error = "paste did not reach input"
                Save-Result; exit 0
            }
            $sendBtn = Find-SendButton -elements $elements -prof $profileData -inputEl $inputEl
            Add-Diag 'send_button_before_click' @{
                found = ($null -ne $sendBtn)
                enabled = $(if ($sendBtn) { $sendBtn.Current.IsEnabled } else { '' })
                automation_id = $(if ($sendBtn) { $sendBtn.Current.AutomationId } else { '' })
                patterns = (Get-PatternNameList $sendBtn)
            }
            if ($sendBtn -and $sendBtn.Current.IsEnabled) {
                Invoke-ElementClick $sendBtn
                Add-Diag 'send_action' @{ method = 'button_click' }
            }
            elseif (-not $sendBtn) {
                [System.Windows.Forms.SendKeys]::SendWait("{ENTER}")
                Add-Diag 'send_action' @{ method = 'enter_key' }
            }
            else {
                [System.Windows.Forms.SendKeys]::SendWait("^a{DELETE}")
                Add-Diag 'send_action' @{ method = 'aborted_button_disabled' }
                Restore-Clipboard
                $result.error = "send button disabled"
                Save-Result; exit 0
            }
        }
        $waitSec = if ($profileData.send_wait_seconds) { [int]$profileData.send_wait_seconds } else { 3 }
        $prefix = $req.text.Trim().Substring(0, [Math]::Min(30, $req.text.Trim().Length))
        $normPrefix = ($prefix -replace '\s+', ' ')
        # 전송 후 한 번만 확인하면 렌더 지연으로 실패하므로, waitSec+10초까지 1초 간격으로 확인한다.
        $deadline = (Get-Date).AddSeconds([Math]::Max($waitSec, 12) + 10)
        Add-Diag 'verify_start' @{ deadline_sec = ([Math]::Max($waitSec, 12) + 10) }
        $found = $false
        $lastRowFound = $false
        $lastDraft = $false
        $lastInputInfo = @{ text = ''; source = 'none' }
        $lastRowCount = 0
        $polls = 0
        while ((Get-Date) -lt $deadline) {
            Start-Sleep -Seconds 1
            $polls++
            $elements = Get-ElementList -win $win -rootHwnd $proc.MainWindowHandle -prof $profileData
            foreach ($el in $elements) { try { $sp = $el.GetCurrentPattern([System.Windows.Automation.ScrollPattern]::Pattern); if ($sp.Current.VerticallyScrollable -and $sp.Current.VerticalScrollPercent -lt 99) { $sp.SetScrollPercent(-1, 100) } } catch { Write-Verbose "scroll failed: $_" } }
            Start-Sleep -Milliseconds 300
            $elements = Get-ElementList -win $win -rootHwnd $proc.MainWindowHandle -prof $profileData
            $rowsNow = @(Get-TextRowList $elements $profileData)
            $lastRowCount = $rowsNow.Count
            $rowFound = $false
            foreach ($row in $rowsNow) {
                $normRow = ([string]$row -replace '\s+', ' ')
                if ($normRow.IndexOf($normPrefix, [System.StringComparison]::Ordinal) -ge 0) { $rowFound = $true; break }
            }
            # 입력란 초안이 행으로 잡히는 경우를 막기 위해, 전송 후에도 같은 문구가 남아 있으면 아직 전송으로 보지 않는다.
            # ValuePattern이 없는 앱(Pickle)은 TextPattern으로 읽는다.
            $inputNow = Find-InputElement $elements $profileData
            $lastInputInfo = Get-InputTextInfo $inputNow
            $draft = (($lastInputInfo.text -replace '\s+', ' ').IndexOf($normPrefix, [System.StringComparison]::Ordinal) -ge 0)
            $lastRowFound = $rowFound
            $lastDraft = $draft
            $found = ($rowFound -and -not $draft)
            if ($found) { break }
        }
        Add-Diag 'verify_done' @{
            found = $found
            row_found = $lastRowFound
            draft_present = $lastDraft
            input_len = $lastInputInfo.text.Length
            input_source = $lastInputInfo.source
            rows = $lastRowCount
            polls = $polls
        }
        $result.sent = $found
        $result.ok = $found
        if (-not $found) {
            $result.error = if ($lastRowFound -and $lastDraft) { "message still in input draft" } else { "message not verified in chat" }
            # 남은 초안이 이번 요청 문구와 정확히 같을 때만 정리한다 (사용자 초안 보호).
            $normInput = ($lastInputInfo.text -replace '\s+', ' ').Trim()
            $normReqFull = ($req.text -replace '\s+', ' ').Trim()
            if ($sendMode -ne "uia_patterns" -and $normInput -eq $normReqFull) {
                $elements = Get-ElementList -win $win -rootHwnd $proc.MainWindowHandle -prof $profileData
                $inputCleanup = Find-InputElement $elements $profileData
                if ($inputCleanup) {
                    Invoke-ElementClick $inputCleanup
                    Start-Sleep -Milliseconds 300
                    [System.Windows.Forms.SendKeys]::SendWait("^a{DELETE}")
                    Start-Sleep -Milliseconds 300
                    $elements = Get-ElementList -win $win -rootHwnd $proc.MainWindowHandle -prof $profileData
                    $afterInfo = Get-InputTextInfo (Find-InputElement $elements $profileData)
                    Add-Diag 'draft_cleanup' @{ input_len_after = $afterInfo.text.Length; source = $afterInfo.source }
                }
            }
        }
        Restore-Clipboard
    }
    else {
        $result.error = "unknown action: $($req.action)"
    }
    if ($elements) { Write-RoomState $result $elements $profileData }
    if ($result.room_mismatch) {
        Write-LogConsole 'control-chat-ui' "room_mismatch action=$($req.action) state=$($result.room_state) expected=$($result.room_expected)"
    }
}
catch {
    Write-LogConsole 'control-chat-ui' "error: $($_.Exception.Message)"
    try { Add-Diag 'exception' @{ error = $_.Exception.Message; line = $_.InvocationInfo.ScriptLineNumber } } catch { $null = $_ }
    Restore-Clipboard
    $result.error = $_.Exception.Message
}
Save-Result
