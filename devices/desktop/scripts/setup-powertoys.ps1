# Setup the latest PowerToys (machine-wide x64) from GitHub releases. Run as admin.
# Telemetry: PowerToys telemetry follows the Windows diagnostic data setting; no separate module switch.
#
# Also guarantees the desktop monitor 3 setup so a reinstall restores it:
#   - Samsung U32J59x (portrait 2160x3840) DPI scale 175% (recommended 150% + 1 step)
#   - FancyZones custom grid layout "monitor3-2rows-top2": row 1 has 2 columns, row 2 has 1 column (50/50 rows, 50/50 columns), spacing 16
#   - PowerToys autostart on, FancyZones, ZoomIt and Workspaces enabled (settings.json, user can toggle)
# Monitor identity (instance, serial) is read from the device at runtime, never hardcoded.

param([switch]$SyncOnly)

$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($repoRoot) { Join-Path $repoRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
$heartbeatLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-heartbeat.ps1' }
if (Test-Path -LiteralPath $heartbeatLib) { . $heartbeatLib }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# Installer logs go to the setup log folder (TEMP when run alone)
$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }

# PowerToys policies (HKLM\SOFTWARE\Policies\PowerToys, read by PowerToys at startup):
#   DoNotShowWhatsNewAfterUpdates: no "What's new" window on first run or after updates
# ZoomIt is enabled in settings.json instead of a policy, so it can be toggled
# in the PowerToys settings UI; a legacy ConfigureEnabledUtilityZoomIt policy
# value is removed below.
$policy = 'HKLM:\SOFTWARE\Policies\PowerToys'
$ptData = "$env:LOCALAPPDATA\Microsoft\PowerToys"
$fzData = "$ptData\FancyZones"

# Monitor 3 layout constants (see header)
# Desired state lives in powertoys.json next to this script; edit that file
# to change DPI scale or layout ratios without touching code.
$configPath = Join-Path $PSScriptRoot 'powertoys.json'
if (-not (Test-Path $configPath)) { throw "config not found: $configPath" }
$config = Get-Content $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
$monitorModel = $config.monitorModel
$dpiTarget = $config.dpiScalePercent
$dpiScaleRel = $config.dpiScaleRel   # steps above the recommended scale for this monitor
$layoutUuid = $config.layout.uuid
$layoutName = $config.layout.name
$layoutRowsPercentage = @($config.layout.rowsPercentage)
$layoutColumnsPercentage = @($config.layout.columnsPercentage)
$layoutCellChildMap = @($config.layout.cellChildMap | ForEach-Object { , @($_) })
$layoutSpacing = $config.layout.spacing
$script:changed = 0

function Write-JsonFile([string]$Path, $Object) {
    $json = $Object | ConvertTo-Json -Depth 8
    [IO.File]::WriteAllText($Path, $json, (New-Object Text.UTF8Encoding($false)))
    $script:changed++
}

function Read-JsonFile([string]$Path) {
    if (-not (Test-Path $Path)) { return $null }
    return (Get-Content $Path -Raw | ConvertFrom-Json)
}

# Identity of the target monitor from WMI, or $null when it is not connected
function Get-TargetMonitor {
    $mon = Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorID -ErrorAction SilentlyContinue |
        Where-Object {
            $name = -join ($_.UserFriendlyName | Where-Object { $_ -ne 0 } | ForEach-Object { [char]$_ })
            $name -eq $monitorModel
        } | Select-Object -First 1
    if (-not $mon) { return $null }
    $parts = $mon.InstanceName -split '\\'
    return [pscustomobject]@{
        Code     = $parts[1]
        Instance = $parts[2] -replace '_\d+$', ''
        Serial   = -join ($mon.SerialNumberID | Where-Object { $_ -ne 0 } | ForEach-Object { [char]$_ })
    }
}

function Sync-PowerToysSetting {
    New-Item -ItemType Directory -Force $ptData | Out-Null
    $path = "$ptData\settings.json"
    $settings = Read-JsonFile $path
    if (-not $settings) { $settings = [pscustomobject]@{} }
    $dirty = $false
    if ($settings.startup -ne $true) {
        $settings | Add-Member -NotePropertyName startup -NotePropertyValue $true -Force
        $dirty = $true
    }
    if (-not $settings.enabled) {
        $settings | Add-Member -NotePropertyName enabled -NotePropertyValue ([pscustomobject]@{}) -Force
    }
    foreach ($utility in @('FancyZones', 'ZoomIt', 'Workspaces')) {
        if ($settings.enabled.$utility -ne $true) {
            $settings.enabled | Add-Member -NotePropertyName $utility -NotePropertyValue $true -Force
            $dirty = $true
        }
    }
    if ($dirty) {
        Write-JsonFile $path $settings
        Write-LogConsole 'setup-powertoys' 'PowerToys settings: startup on, FancyZones, ZoomIt and Workspaces enabled'
    }
    # Autostart registration (the settings flag alone does not register it)
    $exe = "$env:ProgramFiles\PowerToys\PowerToys.exe"
    if (-not (Test-Path $exe)) { $exe = "$env:LOCALAPPDATA\PowerToys\PowerToys.exe" }
    $runKey = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Run'
    $current = (Get-ItemProperty $runKey -ErrorAction SilentlyContinue).PowerToys
    if ($current -ne "`"$exe`"") {
        Set-ItemProperty $runKey -Name PowerToys -Value "`"$exe`""
        $script:changed++
        Write-LogConsole 'setup-powertoys' 'PowerToys autostart registered in Run key'
    }
}

function Sync-FancyZonesLayout($Monitor) {
    New-Item -ItemType Directory -Force $fzData | Out-Null
    $layout = [ordered]@{
        uuid = $layoutUuid
        name = $layoutName
        type = 'grid'
        info = [ordered]@{
            rows                  = $layoutRowsPercentage.Count
            columns               = $layoutColumnsPercentage.Count
            'rows-percentage'     = $layoutRowsPercentage
            'columns-percentage'  = $layoutColumnsPercentage
            'cell-child-map'      = $layoutCellChildMap
            'show-spacing'        = $true
            spacing               = $layoutSpacing
            'sensitivity-radius'  = 20
        }
    }
    $customPath = "$fzData\custom-layouts.json"
    $custom = Read-JsonFile $customPath
    $others = @()
    if ($custom) {
        $others = @($custom.'custom-layouts' | Where-Object { $_.uuid -ne $layoutUuid -and $_.name -ne $layoutName })
    }
    $wantedJson = ([ordered]@{ 'custom-layouts' = @($others + $layout) } | ConvertTo-Json -Depth 8 -Compress)
    $currentJson = if ($custom) { $custom | ConvertTo-Json -Depth 8 -Compress } else { '' }
    if ($wantedJson -ne $currentJson) {
        Write-JsonFile $customPath ([ordered]@{ 'custom-layouts' = @($others + $layout) })
        Write-LogConsole 'setup-powertoys' "FancyZones custom layout '$layoutName' written"
    }

    if (-not $Monitor) {
        Write-LogConsole 'setup-powertoys' "WARN monitor $monitorModel not found, applied layout and DPI skipped"
        return
    }
    $appliedPath = "$fzData\applied-layouts.json"
    $applied = Read-JsonFile $appliedPath
    $entries = @()
    $monitorNumber = 3
    if ($applied) {
        $old = $applied.'applied-layouts' | Where-Object { $_.device.monitor -eq $Monitor.Code } | Select-Object -First 1
        if ($old -and $old.device.'monitor-number') { $monitorNumber = $old.device.'monitor-number' }
        $entries = @($applied.'applied-layouts' | Where-Object { $_.device.monitor -ne $Monitor.Code })
    }
    $entries += [pscustomobject][ordered]@{
        device           = [ordered]@{
            monitor            = $Monitor.Code
            'monitor-instance' = $Monitor.Instance
            'serial-number'    = $Monitor.Serial
            'monitor-number'   = $monitorNumber
            'virtual-desktop'  = '{00000000-0000-0000-0000-000000000000}'
        }
        'applied-layout' = [ordered]@{
            uuid                 = $layoutUuid
            type                 = 'custom'
            'show-spacing'       = $true
            spacing              = $layoutSpacing
            'zone-count'         = 3
            'sensitivity-radius' = 20
        }
    }
    # The running engine rewrites this file in its own key order; compare semantically
    $alreadyApplied = $false
    if ($applied) {
        $cur = $applied.'applied-layouts' | Where-Object { $_.device.monitor -eq $Monitor.Code } | Select-Object -First 1
        $alreadyApplied = $cur -and $cur.'applied-layout'.uuid -eq $layoutUuid -and
            $cur.'applied-layout'.type -eq 'custom' -and $cur.'applied-layout'.spacing -eq $layoutSpacing
    }
    if (-not $alreadyApplied) {
        Write-JsonFile $appliedPath ([ordered]@{ 'applied-layouts' = $entries })
        Write-LogConsole 'setup-powertoys' "FancyZones layout applied to $($Monitor.Code) in applied-layouts.json"
    }
    # A running FancyZones only picks the custom layout up through its CLI;
    # writing the file alone falls back to the default rows layout on launch.
    $cli = "$env:ProgramFiles\PowerToys\FancyZonesCLI.exe"
    if ((Test-Path $cli) -and (Get-Process PowerToys.FancyZones -ErrorAction SilentlyContinue)) {
        try {
            $monitors = & $cli get-monitors 2>$null | Out-String
            $index = $monitorNumber
            if ($monitors -match ('(?ms)Monitor (\d+):\s+Monitor: ' + [regex]::Escape($Monitor.Code))) {
                $index = $matches[1]
            }
            & $cli set-layout $layoutUuid --monitor $index 2>$null | Out-Null
            Write-LogConsole 'setup-powertoys' "FancyZones CLI set-layout $layoutName on monitor $index"
        } catch {
            Write-LogConsole 'setup-powertoys' "WARN FancyZones CLI set-layout failed: $($_.Exception.Message)"
        }
    }
}

function Sync-MonitorDpi($Monitor) {
    if (-not $Monitor) { return }
    # Do not trust the registry DpiValue: after a reboot it can stay at the
    # target step while Windows displays the recommended scale. Compare
    # against the actual current scale from DisplayConfig instead.
    # Undocumented DisplayConfig DPI scale packets; needs the interactive session
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class SilentDispCfg {
    [StructLayout(LayoutKind.Sequential)] public struct LUID { public uint LowPart; public int HighPart; }
    [StructLayout(LayoutKind.Sequential)] public struct RATIONAL { public uint Numerator; public uint Denominator; }
    [StructLayout(LayoutKind.Sequential)] public struct PATH_SOURCE { public LUID adapterId; public uint id; public uint modeInfoIdx; public uint statusFlags; }
    [StructLayout(LayoutKind.Sequential)] public struct PATH_TARGET {
        public LUID adapterId; public uint id; public uint modeInfoIdx;
        public int outputTechnology; public int rotation; public int scaling;
        public RATIONAL refreshRate; public int scanLineOrdering;
        [MarshalAs(UnmanagedType.Bool)] public bool targetAvailable; public uint statusFlags;
    }
    [StructLayout(LayoutKind.Sequential)] public struct PATH_INFO { public PATH_SOURCE sourceInfo; public PATH_TARGET targetInfo; public uint flags; }
    [StructLayout(LayoutKind.Sequential, Size = 64)] public struct MODE_INFO { public int infoType; public uint id; public LUID adapterId; }
    [StructLayout(LayoutKind.Sequential)] public struct DEV_HEADER { public int type; public uint size; public LUID adapterId; public uint id; }
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] public struct TARGET_NAME {
        public DEV_HEADER header; public uint flags; public int outputTechnology;
        public ushort edidManufactureId; public ushort edidProductCodeId; public uint connectorInstance;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 64)] public string monitorFriendlyDeviceName;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string monitorDevicePath;
    }
    [StructLayout(LayoutKind.Sequential)] public struct DPI_SCALE_SET {
        public DEV_HEADER header; public int scaleRel;
    }
    [StructLayout(LayoutKind.Sequential)] public struct DPI_SCALE_GET {
        public DEV_HEADER header; public int minScaleRel; public int curScaleRel; public int maxScaleRel;
    }
    [DllImport("user32.dll")] public static extern int GetDisplayConfigBufferSizes(uint flags, out uint numPath, out uint numMode);
    [DllImport("user32.dll")] public static extern int QueryDisplayConfig(uint flags, ref uint numPath, [Out] PATH_INFO[] paths, ref uint numMode, [Out] MODE_INFO[] modes, IntPtr topologyId);
    [DllImport("user32.dll")] public static extern int DisplayConfigGetDeviceInfo(ref TARGET_NAME request);
    [DllImport("user32.dll")] public static extern int DisplayConfigSetDeviceInfo(ref DPI_SCALE_SET request);
    [DllImport("user32.dll")] public static extern int DisplayConfigGetDeviceInfo(ref DPI_SCALE_GET request);
}
'@
    $numPath = 0; $numMode = 0
    [void][SilentDispCfg]::GetDisplayConfigBufferSizes(2, [ref]$numPath, [ref]$numMode)
    if ($numPath -eq 0) {
        Write-LogConsole 'setup-powertoys' "WARN no active displays in this session, DPI $dpiTarget% not applied (run in the interactive session)"
        return
    }
    $paths = New-Object 'SilentDispCfg+PATH_INFO[]' $numPath
    $modes = New-Object 'SilentDispCfg+MODE_INFO[]' $numMode
    $rc = [SilentDispCfg]::QueryDisplayConfig(2, [ref]$numPath, $paths, [ref]$numMode, $modes, [IntPtr]::Zero)
    if ($rc -ne 0) { throw "QueryDisplayConfig rc=$rc" }
    for ($i = 0; $i -lt $numPath; $i++) {
        $p = $paths[$i]
        $tn = New-Object 'SilentDispCfg+TARGET_NAME'
        $h = New-Object 'SilentDispCfg+DEV_HEADER'
        $h.type = 2; $h.size = [Runtime.InteropServices.Marshal]::SizeOf($tn)
        $h.adapterId = $p.targetInfo.adapterId; $h.id = $p.targetInfo.id
        $tn.header = $h
        [void][SilentDispCfg]::DisplayConfigGetDeviceInfo([ref]$tn)
        if ($tn.monitorFriendlyDeviceName -ne $monitorModel) { continue }
        $dg = New-Object 'SilentDispCfg+DPI_SCALE_GET'
        $h3 = New-Object 'SilentDispCfg+DEV_HEADER'
        $h3.type = -3; $h3.size = [Runtime.InteropServices.Marshal]::SizeOf($dg)
        $h3.adapterId = $p.sourceInfo.adapterId; $h3.id = $p.sourceInfo.id
        $dg.header = $h3
        $rc = [SilentDispCfg]::DisplayConfigGetDeviceInfo([ref]$dg)
        if ($rc -eq 0 -and $dg.curScaleRel -eq $dpiScaleRel) {
            Write-LogConsole 'setup-powertoys' "Monitor $monitorModel DPI already $dpiTarget%"
            return
        }
        $ds = New-Object 'SilentDispCfg+DPI_SCALE_SET'
        $h2 = New-Object 'SilentDispCfg+DEV_HEADER'
        $h2.type = -4; $h2.size = [Runtime.InteropServices.Marshal]::SizeOf($ds)
        $h2.adapterId = $p.sourceInfo.adapterId; $h2.id = $p.sourceInfo.id
        $ds.header = $h2
        $ds.scaleRel = $dpiScaleRel
        $rc = [SilentDispCfg]::DisplayConfigSetDeviceInfo([ref]$ds)
        if ($rc -ne 0) { throw "SET_DPI_SCALE rc=$rc" }
        $script:changed++
        Write-LogConsole 'setup-powertoys' "Monitor $monitorModel DPI set to $dpiTarget%"
        return
    }
    Write-LogConsole 'setup-powertoys' "WARN monitor $monitorModel not in active display paths, DPI skipped"
}

# Guarantee the Workspaces set defined in powertoys.json (workspace section).
# The definition in git holds only app name, app user model id and position;
# monitor configuration and packaged-app paths are captured on this device
# with the snapshot tool, so nothing device-specific is committed.
function Sync-Workspace {
    $def = $config.workspace
    if (-not $def) { return }
    $wsDir = "$ptData\Workspaces"
    $wsFile = "$wsDir\workspaces.json"
    $tempFile = "$wsDir\temp-workspaces.json"
    $snapExe = "$env:ProgramFiles\PowerToys\PowerToys.WorkspacesSnapshotTool.exe"
    if (-not (Test-Path $snapExe)) { $snapExe = "$env:LOCALAPPDATA\PowerToys\PowerToys.WorkspacesSnapshotTool.exe" }
    if (-not (Test-Path $snapExe)) {
        Write-LogConsole 'setup-powertoys' 'WARN Workspaces snapshot tool not found, set not synced'
        return
    }
    New-Item -ItemType Directory -Force $wsDir | Out-Null
    Remove-Item $tempFile -ErrorAction SilentlyContinue
    $snap = Start-Process $snapExe -PassThru
    if (-not $snap.WaitForExit(30000)) { $snap.Kill(); Write-LogConsole 'setup-powertoys' 'WARN Workspaces snapshot timeout, set not synced'; return }
    if (-not (Test-Path $tempFile)) { Write-LogConsole 'setup-powertoys' 'WARN Workspaces snapshot missing, set not synced'; return }
    # Captured Korean app names may be CP949; try strict UTF-8 first
    $rawBytes = [IO.File]::ReadAllBytes($tempFile)
    try { $raw = (New-Object Text.UTF8Encoding($false, $true)).GetString($rawBytes) }
    catch { $raw = [Text.Encoding]::GetEncoding(949).GetString($rawBytes) }
    $captured = $raw | ConvertFrom-Json

    $apps = @()
    foreach ($want in $def.applications) {
        $hit = @($captured.applications | Where-Object { $_.'app-user-model-id' -eq $want.appUserModelId } | Select-Object -First 1)
        if ($hit) {
            $app = $hit[0]
            $app.title = $want.application
        } else {
            $app = [pscustomobject][ordered]@{
                id = '{' + [guid]::NewGuid().ToString().ToUpper() + '}'
                application = $want.application
                'application-path' = $(if ($want.applicationPath) { [Environment]::ExpandEnvironmentVariables($want.applicationPath) } else { '' })
                title = $want.application
                'package-full-name' = ''
                'app-user-model-id' = $want.appUserModelId
                'pwa-app-id' = ''
                'command-line-arguments' = ''
                'is-elevated' = $false
                'can-launch-elevated' = $true
                minimized = $false
                maximized = $false
                position = $null
                monitor = 0
                version = '1'
            }
        }
        if ($want.applicationPath) { $app.'application-path' = [Environment]::ExpandEnvironmentVariables($want.applicationPath) }
        $app.position = [pscustomobject]@{ X = $want.position.x; Y = $want.position.y; width = $want.position.width; height = $want.position.height }
        $app.monitor = $want.monitor
        $app.maximized = [bool]$want.maximized
        $app.minimized = $false
        $apps += $app
    }

    $existing = @()
    $current = $null
    if (Test-Path $wsFile) {
        $existing = @((Read-JsonFile $wsFile).workspaces)
        $current = $existing | Where-Object { $_.name -eq $def.name } | Select-Object -First 1
    }
    $same = $false
    if ($current -and @($current.applications).Count -eq $apps.Count) {
        $same = $true
        foreach ($want in $def.applications) {
            $cur = $current.applications | Where-Object { $_.'app-user-model-id' -eq $want.appUserModelId } | Select-Object -First 1
            if (-not $cur -or $cur.monitor -ne $want.monitor -or $cur.maximized -ne [bool]$want.maximized -or
                $cur.position.X -ne $want.position.x -or $cur.position.Y -ne $want.position.y -or
                $cur.position.width -ne $want.position.width -or $cur.position.height -ne $want.position.height) { $same = $false }
        }
    }
    # PowerToys rewrites this file as one line; restore the indented form
    if ($same -and (Get-Content $wsFile -Raw -Encoding UTF8) -notmatch "`n") { $same = $false }
    if (-not $same) {
        $project = [pscustomobject][ordered]@{
            id = $(if ($current) { $current.id } else { '{' + [guid]::NewGuid().ToString().ToUpper() + '}' })
            'creation-time' = $(if ($current) { $current.'creation-time' } else { [int][DateTimeOffset]::UtcNow.ToUnixTimeSeconds() })
            name = $def.name
            'is-shortcut-needed' = $true
            'move-existing-windows' = [bool]$def.moveExistingWindows
            'monitor-configuration' = $captured.'monitor-configuration'
            applications = $apps
        }
        $others = @($existing | Where-Object { $_.name -ne $def.name })
        Write-JsonFile $wsFile ([ordered]@{ workspaces = @($others + $project) })
        Write-LogConsole 'setup-powertoys' "Workspaces set '$($def.name)' synced ($($apps.Count) apps)"
    }

    if ($def.shortcutName) {
        $lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) "$($def.shortcutName).lnk"
        $cli = "$env:ProgramFiles\PowerToys\PowerToys.WorkspacesCLI.exe"
        if (-not (Test-Path $cli)) { $cli = "$env:LOCALAPPDATA\PowerToys\PowerToys.WorkspacesCLI.exe" }
        $needLnk = $true
        if (Test-Path $lnk) {
            $shell = New-Object -ComObject WScript.Shell
            $cur = $shell.CreateShortcut($lnk)
            if ($cur.TargetPath -eq $cli -and $cur.Arguments -eq "launch --name $($def.name) --timeout 60") { $needLnk = $false }
        }
        if ($needLnk) {
            $shell = New-Object -ComObject WScript.Shell
            $sc = $shell.CreateShortcut($lnk)
            $sc.TargetPath = $cli
            $sc.Arguments = "launch --name $($def.name) --timeout 60"
            $sc.Save()
            $script:changed++
            Write-LogConsole 'setup-powertoys' "Workspaces shortcut '$($def.shortcutName).lnk' created"
        }
    }
}


function Confirm-LogonSyncTask {
    # Windows can revert the monitor scale on reboot while the saved value
    # stays, so re-run the sync part at every logon (headless, no focus).
    $taskName = 'silent-powertoys-sync'
    $scriptPath = Join-Path $PSScriptRoot 'setup-powertoys.ps1'
    $arg = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`" -SyncOnly"
    $existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if ($existing -and $existing.Actions[0].Execute -eq 'conhost.exe' -and $existing.Actions[0].Arguments -eq $arg) { return }
    $action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument $arg
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $trigger.Delay = 'PT30S'
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Force | Out-Null
    $script:changed++
    Write-LogConsole 'setup-powertoys' "Logon sync task $taskName registered"
}

if (-not $SyncOnly) {
# Already installed (machine-wide or per-user; the machine-wide installer fails over a per-user one)
$installed = (Test-Path "$env:ProgramFiles\PowerToys\PowerToys.exe") -or (Test-Path "$env:LOCALAPPDATA\PowerToys\PowerToys.exe")

# Settings first, so the installer's first launch already sees them
$values = Get-ItemProperty $policy -ErrorAction SilentlyContinue
if ($values.DoNotShowWhatsNewAfterUpdates -ne 1 -or $null -ne $values.ConfigureEnabledUtilityZoomIt) {
    try {
        if (-not (Test-Path $policy)) { New-Item $policy | Out-Null }
        if ($values.DoNotShowWhatsNewAfterUpdates -ne 1) {
            Set-ItemProperty $policy DoNotShowWhatsNewAfterUpdates 1 -Type DWord
        }
        if ($null -ne $values.ConfigureEnabledUtilityZoomIt) {
            Remove-ItemProperty $policy -Name ConfigureEnabledUtilityZoomIt
        }
        $script:changed++
    } catch {
        Write-LogConsole 'setup-powertoys' "WARN PowerToys policy not written (admin required): $($_.Exception.Message)"
    }
}

# Skip the welcome (OOBE) window that opens on first run when this file is missing
New-Item -ItemType Directory -Force $ptData | Out-Null
if (-not (Test-Path "$ptData\oobe_settings.json")) {
    Set-Content "$ptData\oobe_settings.json" '{"openedAtFirstLaunch":true}' -Encoding Ascii
    $script:changed++
}

if (-not $installed) {
    $release = Invoke-RestMethod https://api.github.com/repos/microsoft/PowerToys/releases/latest -UseBasicParsing -TimeoutSec 30
    $asset = $release.assets | Where-Object name -match '^PowerToysSetup-[\d.]+-x64\.exe$' | Select-Object -First 1
    $exe = "$env:TEMP\$($asset.name)"
    Write-LogConsole 'setup-powertoys' "Downloading $(Split-Path $exe -Leaf)"
    & curl.exe -fL --progress-bar -o $exe $asset.browser_download_url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }

    $p = Wait-ProcessWithHeartbeat -FilePath $exe -ArgumentList "/quiet /norestart /log `"$logDir\powertoys-install.log`"" -Label 'installing PowerToys'
    if ($p.ExitCode -notin 0, 3010) { throw "PowerToys installer failed: exit code $($p.ExitCode)" }
    $script:changed++
    Write-LogConsole 'setup-powertoys' "PowerToys $($release.tag_name) installed"
}

}

# Guaranteed desktop settings (repair only what differs, every run)
if (-not $SyncOnly) { Sync-PowerToysSetting }
$monitor = Get-TargetMonitor
Sync-FancyZonesLayout $monitor
Sync-MonitorDpi $monitor
Sync-Workspace
Confirm-LogonSyncTask

if ($script:changed -eq 0) {
    # PowerToys keeps itself up to date
    Write-LogConsole 'setup-powertoys' 'PowerToys already installed and configured, skipped'
    $global:SetupStepSkipped = $true
} else {
    Write-LogConsole 'setup-powertoys' "PowerToys setup done ($script:changed change(s))"
}
