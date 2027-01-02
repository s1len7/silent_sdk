# Install Sunshine plus the Virtual Display Driver and guarantee the phone
# extended-monitor settings used on this PC: the virtual display is a
# 354x768 portrait extended screen, Sunshine captures only that display,
# stream audio is off so sound stays on the PC, background update checks
# are off, and the firewall rules are narrowed to LAN plus tailnet.
# Sunshine admin account creation and phone pairing stay user steps; no
# credential or pairing data is stored here.
param([switch]$ElevatedRetry)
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
$sunshineExe = Join-Path $env:ProgramFiles 'Sunshine\Sunshine.exe'
$sunshineConf = Join-Path $env:ProgramFiles 'Sunshine\config\sunshine.conf'
$sunshineLog = Join-Path $env:ProgramFiles 'Sunshine\config\sunshine.log'
$systemDrive = if ($env:SystemDrive) { $env:SystemDrive -replace '\\+$', '' } else { 'C:' }
$vddDir = Join-Path "$systemDrive\" 'VirtualDisplayDriver'
$vddSettings = Join-Path $vddDir 'vdd_settings.xml'
$targetWidth = 354
$targetHeight = 768
$wantedResolutions = @(@(1280, 720), @(960, 540), @(768, 432), @(640, 360), @(640, 480), @(320, 240), @(520, 240), @(768, 354))
$fwScope = @('LocalSubnet', '100.64.0.0/10', 'fd7a:115c:a1e0::/48') # secret-ok: intentional, tracked in improvement item 1.1
function Skip-Step($reason) {
    Write-LogConsole 'setup-sunshine' "Sunshine setup skipped: $reason"
    $global:SetupStepSkipped = $true
}

function Get-ConfValue($key) {
    if (-not (Test-Path $sunshineConf)) { return $null }
    foreach ($line in Get-Content $sunshineConf) {
        if ($line -match "^\s*$key\s*=\s*(.+?)\s*$") { return $Matches[1] }
    }
    return $null
}

function Write-ConfValue($key, $value) {
    $lines = @()
    if (Test-Path $sunshineConf) { $lines = @(Get-Content $sunshineConf) }
    $found = $false
    $out = foreach ($line in $lines) {
        if ($line -match "^\s*$key\s*=") { $found = $true; "$key = $value" } else { $line }
    }
    if (-not $found) { $out = @($out) + "$key = $value" }
    $dir = Split-Path $sunshineConf -Parent
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    if (Test-Path $sunshineConf) { Copy-Item $sunshineConf "$sunshineConf.bak" -Force }
    [IO.File]::WriteAllLines($sunshineConf, [string[]]$out, (New-Object Text.UTF8Encoding($false)))
}

function Test-FirewallScoped {
    $rules = @(Get-NetFirewallRule -DisplayName 'Sunshine' -ErrorAction SilentlyContinue)
    $protocols = @()
    foreach ($rule in $rules) {
        if ($rule.Enabled -ne 'True' -or $rule.Direction -ne 'Inbound' -or $rule.Action -ne 'Allow') { continue }
        $remote = @($rule | Get-NetFirewallAddressFilter | ForEach-Object { $_.RemoteAddress })
        if ($remote -contains 'Any') { continue }
        $scoped = $true
        foreach ($scope in $fwScope) { $alt = $scope -replace '/10$', '/255.192.0.0'; if (($remote -notcontains $scope) -and ($remote -notcontains $alt)) { $scoped = $false } }
        if (-not $scoped) { continue }
        $program = ($rule | Get-NetFirewallApplicationFilter).Program
        if ($program -and $program -ne $sunshineExe) { continue }
        $protocols += ($rule | Get-NetFirewallPortFilter).Protocol
    }
    return ($protocols -contains 'TCP') -and ($protocols -contains 'UDP')
}

function Get-VddSettingsOk {
    if (-not (Test-Path $vddSettings)) { return $false }
    try { [xml]$x = Get-Content $vddSettings } catch { return $false }
    if ($x.vdd_settings.monitors.count -ne '1') { return $false }
    foreach ($r in $wantedResolutions) {
        $hit = $x.vdd_settings.resolutions.resolution |
            Where-Object { $_.width -eq $r[0] -and $_.height -eq $r[1] }
        if (-not $hit) { return $false }
    }
    return $true
}

$displayCode = @'
using System;
using System.Runtime.InteropServices;
public class SdkDisplay {
  [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Ansi)]
  public struct DISPLAY_DEVICE { public int cb; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string DeviceName; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=128)] public string DeviceString; public int StateFlags; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=128)] public string DeviceID; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=128)] public string DeviceKey; }
  [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Ansi)]
  public struct DEVMODE { [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string dmDeviceName; public short dmSpecVersion; public short dmDriverVersion; public short dmSize; public short dmDriverExtra; public int dmFields; public int dmPositionX; public int dmPositionY; public int dmDisplayOrientation; public int dmDisplayFixedOutput; public short dmColor; public short dmDuplex; public short dmYResolution; public short dmTTOption; public short dmCollate; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=32)] public string dmFormName; public short dmLogPixels; public int dmBitsPerPel; public int dmPelsWidth; public int dmPelsHeight; public int dmDisplayFlags; public int dmDisplayFrequency; public int dmICMMethod; public int dmICMIntent; public int dmMediaType; public int dmDitherType; public int dmReserved1; public int dmReserved2; public int dmPanningWidth; public int dmPanningHeight; }
  [DllImport("user32.dll", CharSet=CharSet.Ansi)] public static extern bool EnumDisplayDevices(IntPtr dev, uint i, ref DISPLAY_DEVICE dd, uint flags);
  [DllImport("user32.dll", CharSet=CharSet.Ansi)] public static extern bool EnumDisplaySettings(string dev, int mode, ref DEVMODE dm);
  [DllImport("user32.dll", CharSet=CharSet.Ansi)] public static extern int ChangeDisplaySettingsEx(string dev, ref DEVMODE dm, IntPtr hwnd, uint flags, IntPtr param);
}

'@
if (-not ('SdkDisplay' -as [type])) { Add-Type -TypeDefinition $displayCode }
function Get-VddDisplay {
    for ($i = 0; $i -lt 16; $i++) {
        $d = New-Object SdkDisplay+DISPLAY_DEVICE; $d.cb = 424
        if (-not [SdkDisplay]::EnumDisplayDevices([IntPtr]::Zero, $i, [ref]$d, 0)) { continue }
        if ($d.DeviceString -ne 'Virtual Display Driver') { continue }
        $dm = New-Object SdkDisplay+DEVMODE; $dm.dmSize = 156
        $has = [SdkDisplay]::EnumDisplaySettings($d.DeviceName, -1, [ref]$dm)
        return [pscustomobject]@{
            Gdi = $d.DeviceName; HasMode = $has
            Width = $dm.dmPelsWidth; Height = $dm.dmPelsHeight
            Freq = $dm.dmDisplayFrequency; X = $dm.dmPositionX; Y = $dm.dmPositionY
            Orientation = $dm.dmDisplayOrientation
        }
    }
    return $null
}

function Get-SunshineDeviceId($gdi) {
    if (-not $gdi -or -not (Test-Path $sunshineLog)) { return $null }
    $text = Get-Content $sunshineLog -Raw -ErrorAction SilentlyContinue
    if (-not $text) { return $null }
    $escaped = [regex]::Escape($gdi.Replace('\', '\\'))
    $pattern = '"device_id":\s*"(\{[^}]+\})",\s*"display_name":\s*"' + $escaped + '"'
    $m = [regex]::Match($text, $pattern)
    if ($m.Success) { return $m.Groups[1].Value }
    return $null
}

function Get-PrimaryHeight {
    for ($i = 0; $i -lt 16; $i++) {
        $d = New-Object SdkDisplay+DISPLAY_DEVICE; $d.cb = 424
        if (-not [SdkDisplay]::EnumDisplayDevices([IntPtr]::Zero, $i, [ref]$d, 0)) { continue }
        if ($d.StateFlags -band 4) {
            $dm = New-Object SdkDisplay+DEVMODE; $dm.dmSize = 156
            if ([SdkDisplay]::EnumDisplaySettings($d.DeviceName, -1, [ref]$dm)) { return $dm.dmPelsHeight }
        }
    }
    return 1080
}

function Get-State {
    $svc = Get-Service -Name 'SunshineService' -ErrorAction SilentlyContinue
    $vddDev = Get-PnpDevice -Class Display -FriendlyName 'Virtual Display Driver' -ErrorAction SilentlyContinue |
        Select-Object -First 1
    $disp = Get-VddDisplay
    $deviceId = if ($disp) { Get-SunshineDeviceId $disp.Gdi } else { $null }
    $listener = Get-NetTCPConnection -LocalPort 47990 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    $port = [bool]($listener -and (Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue).ProcessName -match '^(Sunshine|sunshinesvc)$')
    $primaryHeight = Get-PrimaryHeight
    return [ordered]@{
        SunshineExe = Test-Path $sunshineExe
        Service = [bool]($svc -and $svc.Status -eq 'Running' -and $svc.StartType -eq 'Automatic')
        VddDevice = [bool]($vddDev -and $vddDev.Status -eq 'OK')
        VddSettings = Get-VddSettingsOk
        DisplayMode = [bool]($disp -and $disp.HasMode -and $disp.Width -eq $targetWidth -and
            $disp.Height -eq $targetHeight -and $disp.Orientation -eq 1 -and $disp.X -eq 0 -and $disp.Y -eq $primaryHeight)
        StreamAudioOff = (Get-ConfValue 'stream_audio') -eq 'disabled'
        UpdateCheckOff = (Get-ConfValue 'update_check_interval') -eq '0'
        OutputName = [bool]($deviceId -and (Get-ConfValue 'output_name') -eq $deviceId)
        Firewall = Test-FirewallScoped
        Port = $port
        Display = $disp
        DeviceId = $deviceId
    }
}

$state = Get-State
$checks = @('SunshineExe','Service','VddDevice','VddSettings','DisplayMode','StreamAudioOff','UpdateCheckOff','OutputName','Firewall','Port')
$missing = @($checks | Where-Object { -not $state[$_] })
Write-LogConsole 'setup-sunshine' "Sunshine state: missing $($missing -join ', ')"
if ($missing.Count -eq 0) {
    Skip-Step "Sunshine and the virtual display are already configured ($($state.Display.Gdi) ${targetWidth}x${targetHeight} portrait, stream audio off)"
    return
}

if ((Get-Process -Id $PID).SessionId -eq 0) {
    Skip-Step 'session 0 (SSH/service) cannot see or set the virtual display; run the setup in the interactive desktop session'
    return
}

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
$isElevated = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isElevated) {
    $canElevate = [bool]($identity.Groups | Where-Object { $_.Value -eq 'S-1-5-32-544' })
    if (-not $canElevate -or $ElevatedRetry) {
        Skip-Step "no admin rights for $($identity.Name); Sunshine and the virtual display driver need an administrator install"
        return
    }
    Write-LogConsole 'setup-sunshine' 'Sunshine setup needs admin rights, relaunching elevated (UAC prompt)'
    try {
        $proc = Start-Process powershell -Verb RunAs -Wait -PassThru -ArgumentList @(
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-ElevatedRetry')
    } catch {
        Skip-Step "elevation was declined or failed: $($_.Exception.Message)"
        return
    }
    if ($proc.ExitCode -ne 0) { throw "Elevated Sunshine setup failed: exit code $($proc.ExitCode)" }
    Write-LogConsole 'setup-sunshine' 'Sunshine setup done in the elevated window'
    return
}

function Get-ReleaseAsset($repo, $namePattern) {
    $release = Invoke-RestMethod "https://api.github.com/repos/$repo/releases/latest" -UseBasicParsing -TimeoutSec 30
    $asset = $release.assets | Where-Object { $_.name -match $namePattern } | Select-Object -First 1
    if (-not $asset) { throw "$repo release $($release.tag_name) has no asset matching $namePattern" }
    return @{ Release = $release; Asset = $asset }
}

function Save-VerifiedAsset($asset) {
    $path = Join-Path $env:TEMP $asset.name
    Write-LogConsole 'setup-sunshine' "Downloading $($asset.name)"
    & curl.exe -fL --progress-bar -o $path $asset.browser_download_url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: $($asset.name) exit code $LASTEXITCODE" }
    if ($asset.digest -notmatch '^sha256:([0-9a-f]+)$') { throw "No SHA-256 digest published for $($asset.name); refusing unverified install" }
    if ($asset.digest -match '^sha256:([0-9a-f]+)$') {
        $hash = (Get-FileHash $path -Algorithm SHA256).Hash.ToLower()
        if ($hash -ne $Matches[1]) { throw "SHA-256 mismatch for $($asset.name): $hash" }
        Write-LogConsole 'setup-sunshine' "SHA-256 verified: $($asset.name)"
    }
    return $path
}

if (-not $state.SunshineExe -or -not (Get-Service -Name 'SunshineService' -ErrorAction SilentlyContinue)) {
    $found = Get-ReleaseAsset 'LizardByte/Sunshine' '^Sunshine-Windows-AMD64-installer\.msi$'
    $msi = Save-VerifiedAsset $found.Asset
    $proc = Start-Process msiexec.exe -ArgumentList '/i', "`"$msi`"", '/quiet', '/norestart' -Wait -PassThru
    if ($proc.ExitCode -notin 0, 3010) { throw "Sunshine installer failed with exit code $($proc.ExitCode)" }
    if ($proc.ExitCode -eq 3010) { Write-Warning 'Sunshine installer asks for a reboot; continuing, a reboot may be needed before the service starts' }
    if (-not (Test-Path $sunshineExe)) { throw "Sunshine installer finished but $sunshineExe is missing" }
    Write-LogConsole 'setup-sunshine' "Sunshine $($found.Release.tag_name) installed"
}

$existingVdd = Get-PnpDevice -Class Display -FriendlyName 'Virtual Display Driver' -ErrorAction SilentlyContinue | Select-Object -First 1
if ($existingVdd -and $existingVdd.Status -ne 'OK') {
    Enable-PnpDevice -InstanceId $existingVdd.InstanceId -Confirm:$false -ErrorAction SilentlyContinue
    & pnputil.exe /restart-device $existingVdd.InstanceId | Write-Host
    Start-Sleep -Seconds 5
    $state = Get-State
}

if (-not $state.VddDevice -and -not $existingVdd) {
    $found = Get-ReleaseAsset 'VirtualDrivers/Virtual-Display-Driver' '^VirtualDisplayDriver-x64\.Driver\.Only\.zip$'
    $zip = Save-VerifiedAsset $found.Asset
    if (-not (Test-Path $vddDir)) { New-Item -ItemType Directory -Path $vddDir -Force | Out-Null }
    $keepSettings = $null
    if (Test-Path $vddSettings) { $keepSettings = Get-Content $vddSettings -Raw }
    Expand-Archive $zip -DestinationPath $vddDir -Force
    if ($keepSettings) { $keepSettings | Set-Content $vddSettings -Encoding UTF8 }
    & pnputil.exe /add-driver (Join-Path $vddDir 'MttVDD.inf') /install | Write-Host
    if ($LASTEXITCODE -ne 0) { throw "pnputil /add-driver failed with exit code $LASTEXITCODE" }
    # pnputil installs the package but cannot create the root device node;
    # create Root\\MttVDD through SetupAPI, the devcon install equivalent.
    $setupCode = @'
using System;
using System.Runtime.InteropServices;
public class SdkRootDevice {
  [StructLayout(LayoutKind.Sequential)] public struct SP_DEVINFO_DATA { public uint cbSize; public Guid ClassGuid; public uint DevInst; public IntPtr Reserved; }
  [DllImport("setupapi.dll", CharSet=CharSet.Unicode, SetLastError=true)] public static extern IntPtr SetupDiCreateDeviceInfoList(ref Guid classGuid, IntPtr hwnd);
  [DllImport("setupapi.dll", CharSet=CharSet.Unicode, SetLastError=true)] public static extern bool SetupDiCreateDeviceInfo(IntPtr list, string name, ref Guid classGuid, string desc, IntPtr hwnd, uint flags, ref SP_DEVINFO_DATA data);
  [DllImport("setupapi.dll", CharSet=CharSet.Unicode, SetLastError=true)] public static extern bool SetupDiSetDeviceRegistryProperty(IntPtr list, ref SP_DEVINFO_DATA data, uint prop, byte[] buf, uint size);
  [DllImport("setupapi.dll", SetLastError=true)] public static extern bool SetupDiCallClassInstaller(uint func, IntPtr list, ref SP_DEVINFO_DATA data);
  [DllImport("setupapi.dll", CharSet=CharSet.Unicode, SetLastError=true)] public static extern bool UpdateDriverForPlugAndPlayDevices(IntPtr hwnd, string hwId, string inf, uint flags, out bool reboot);
  public static string Create(string inf) {
    Guid classGuid = new Guid("4d36e968-e325-11ce-bfc1-08002be10318");
    IntPtr list = SetupDiCreateDeviceInfoList(ref classGuid, IntPtr.Zero);
    if (list == new IntPtr(-1)) return "CreateDeviceInfoList " + Marshal.GetLastWin32Error();
    SP_DEVINFO_DATA data = new SP_DEVINFO_DATA(); data.cbSize = (uint)Marshal.SizeOf(typeof(SP_DEVINFO_DATA));
    if (!SetupDiCreateDeviceInfo(list, "Display", ref classGuid, null, IntPtr.Zero, 1, ref data))
      return "CreateDeviceInfo " + Marshal.GetLastWin32Error();
    byte[] hw = System.Text.Encoding.Unicode.GetBytes("Root\\MttVDD\\0\\0");
    if (!SetupDiSetDeviceRegistryProperty(list, ref data, 1, hw, (uint)hw.Length))
      return "SetHardwareId " + Marshal.GetLastWin32Error();
    if (!SetupDiCallClassInstaller(0x19, list, ref data))
      return "RegisterDevice " + Marshal.GetLastWin32Error();
    bool reboot;
    if (!UpdateDriverForPlugAndPlayDevices(IntPtr.Zero, "Root\\MttVDD", inf, 5, out reboot))
      return "UpdateDriver " + Marshal.GetLastWin32Error();
    return "OK";
  }
}

'@
    if (-not ('SdkRootDevice' -as [type])) { Add-Type -TypeDefinition $setupCode }
    $created = [SdkRootDevice]::Create((Join-Path $vddDir 'MttVDD.inf'))
    if ($created -ne 'OK') { throw "Virtual display device creation failed: $created" }
    $deadline = (Get-Date).AddSeconds(60)
    do {
        Start-Sleep -Seconds 3
        $vddDev = Get-PnpDevice -Class Display -FriendlyName 'Virtual Display Driver' -ErrorAction SilentlyContinue |
            Select-Object -First 1
    } while ((-not $vddDev -or $vddDev.Status -ne 'OK') -and (Get-Date) -lt $deadline)
    if (-not $vddDev -or $vddDev.Status -ne 'OK') { throw 'Virtual Display Driver device did not become OK after install' }
    Write-LogConsole 'setup-sunshine' "Virtual Display Driver $($found.Release.tag_name) installed"
}

if (-not (Get-VddSettingsOk)) {
    if (-not (Test-Path $vddSettings)) {
        $found = Get-ReleaseAsset 'VirtualDrivers/Virtual-Display-Driver' '^VirtualDisplayDriver-x64\.Driver\.Only\.zip$'
        $zip = Save-VerifiedAsset $found.Asset
        if (-not (Test-Path $vddDir)) { New-Item -ItemType Directory -Path $vddDir -Force | Out-Null }
        Expand-Archive $zip -DestinationPath $vddDir -Force
        Write-LogConsole 'setup-sunshine' 'Restored default vdd_settings.xml from the driver package'
    }
    [xml]$x = Get-Content $vddSettings
    $x.vdd_settings.monitors.count = '1'
    foreach ($r in $wantedResolutions) {
        $hit = $x.vdd_settings.resolutions.resolution |
            Where-Object { $_.width -eq $r[0] -and $_.height -eq $r[1] }
        if (-not $hit) {
            $node = $x.CreateElement('resolution')
            foreach ($kv in @(@('width', $r[0]), @('height', $r[1]), @('refresh_rate', 60))) {
                $e = $x.CreateElement($kv[0]); $e.InnerText = $kv[1]; [void]$node.AppendChild($e)
            }
            [void]$x.vdd_settings.resolutions.AppendChild($node)
        }
    }
    $x.Save($vddSettings)
    $vddDev = Get-PnpDevice -Class Display -FriendlyName 'Virtual Display Driver' -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($vddDev) {
        & pnputil.exe /restart-device $vddDev.InstanceId | Write-Host
        Start-Sleep -Seconds 5
    }
    Write-LogConsole 'setup-sunshine' 'Virtual display resolutions updated (1280x720, 960x540, 768x432 added for portrait use)'
}

$disp = Get-VddDisplay
if (-not $disp) {
    throw 'Virtual display not found in this session; run the setup in the interactive desktop session'
}

if (-not $disp.HasMode -or $disp.Width -ne $targetWidth -or $disp.Height -ne $targetHeight -or $disp.Orientation -ne 1) {
    $dm = New-Object SdkDisplay+DEVMODE; $dm.dmSize = 156
    [void][SdkDisplay]::EnumDisplaySettings($disp.Gdi, -1, [ref]$dm)
    $dm.dmPelsWidth = $targetWidth; $dm.dmPelsHeight = $targetHeight
    $dm.dmDisplayFrequency = 60; $dm.dmDisplayOrientation = 1
    $dm.dmFields = 0x80000 -bor 0x100000 -bor 0x400000 -bor 0x80
    $r = [SdkDisplay]::ChangeDisplaySettingsEx($disp.Gdi, [ref]$dm, [IntPtr]::Zero, 0x01, [IntPtr]::Zero)
    if ($r -eq 1) { Write-Warning 'Display mode change asks for a restart to fully apply' }
    elseif ($r -ne 0) { throw "Setting virtual display to ${targetWidth}x${targetHeight} portrait failed: $r" }
    Start-Sleep -Seconds 2
    $disp = Get-VddDisplay
    Write-LogConsole 'setup-sunshine' "Virtual display set to ${targetWidth}x${targetHeight} portrait on $($disp.Gdi)"
}

if (-not (Test-FirewallScoped)) {
    $rules = @(Get-NetFirewallRule -DisplayName 'Sunshine' -ErrorAction SilentlyContinue)
    if ($rules.Count -eq 0) {
        foreach ($proto in 'TCP', 'UDP') {
            New-NetFirewallRule -DisplayName 'Sunshine' -Direction Inbound -Action Allow -Protocol $proto `
                -Program $sunshineExe -RemoteAddress $fwScope -Profile Any | Out-Null
        }
    } else {
        foreach ($rule in $rules) {
            $rule | Set-NetFirewallRule -Enabled True -Direction Inbound -Action Allow -RemoteAddress $fwScope
            $rule | Get-NetFirewallApplicationFilter | Set-NetFirewallApplicationFilter -Program $sunshineExe
        }
    }
    Write-LogConsole 'setup-sunshine' 'Sunshine firewall rules scoped to LocalSubnet and tailnet ranges'
}

$confChanged = $false
if ((Get-ConfValue 'stream_audio') -ne 'disabled') { Write-ConfValue 'stream_audio' 'disabled'; $confChanged = $true }
if ((Get-ConfValue 'update_check_interval') -ne '0') { Write-ConfValue 'update_check_interval' '0'; $confChanged = $true }
$svc = Get-Service -Name 'SunshineService' -ErrorAction SilentlyContinue
if (-not $svc) { throw 'SunshineService is missing after install' }
if ($svc.StartType -ne 'Automatic') { Set-Service -Name 'SunshineService' -StartupType Automatic }
$dispNow = Get-VddDisplay
$knownDeviceId = if ($dispNow) { Get-SunshineDeviceId $dispNow.Gdi } else { $null }
if ($confChanged -or $svc.Status -ne 'Running' -or -not $knownDeviceId) {
    Restart-Service -Name 'SunshineService' -Force
    Write-LogConsole 'setup-sunshine' 'Sunshine service restarted to apply configuration'
}

# The capture target is the virtual display device_id from the Sunshine
# startup log; the GDI name (DISPLAYn) changes when the driver restarts.
$deadline = (Get-Date).AddSeconds(90)
do {
    Start-Sleep -Seconds 3
    $disp = Get-VddDisplay
    $deviceId = if ($disp) { Get-SunshineDeviceId $disp.Gdi } else { $null }
    $listener = Get-NetTCPConnection -LocalPort 47990 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    $port = [bool]($listener -and (Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue).ProcessName -match '^(Sunshine|sunshinesvc)$')
} while ((-not $deviceId -or -not $port) -and (Get-Date) -lt $deadline)
if (-not $deviceId) { throw "Sunshine log has no device_id for $($disp.Gdi); check $sunshineLog" }
if ((Get-ConfValue 'output_name') -ne $deviceId) {
    Write-ConfValue 'output_name' $deviceId
    Restart-Service -Name 'SunshineService' -Force
    Write-LogConsole 'setup-sunshine' "Sunshine capture target set to the virtual display ($($disp.Gdi))"
    $deadline = (Get-Date).AddSeconds(90)
    do {
        Start-Sleep -Seconds 3
        $listener = Get-NetTCPConnection -LocalPort 47990 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    $port = [bool]($listener -and (Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue).ProcessName -match '^(Sunshine|sunshinesvc)$')
    } while (-not $port -and (Get-Date) -lt $deadline)
}

$state = Get-State
$missing = @($checks | Where-Object { -not $state[$_] })
if ($missing.Count -gt 0) {
    throw "Sunshine setup incomplete, still missing: $($missing -join ', ')"
}

Write-LogConsole 'setup-sunshine' "Sunshine setup done: virtual display $($state.Display.Gdi) ${targetWidth}x${targetHeight} portrait, stream audio off, capture target pinned, firewall scoped. Create the admin account and pair the phone at https://localhost:47990"
