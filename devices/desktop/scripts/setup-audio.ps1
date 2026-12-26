# 전체 셋업이 기본 오디오 출력 장치를 바꿔놓지 않게 지킨다.
# 시작할 때 지금 기본 출력 장치를 적어두고(Backup), 셋업이 끝난 뒤
# 적어둔 장치로 다시 돌려놓는다(Restore). 장치 이름을 코드에 박지 않으므로
# 모니터를 바꾸거나 다른 장비에서 돌려도 그대로 된다.
# Telemetry: none (local Windows audio settings only)
param(
    [ValidateSet('Backup', 'Restore')]
    [string]$Mode = 'Backup',
    [string]$StateFile = (Join-Path $env:TEMP 'silent-sdk-audio-backup.json')
)

if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
$module = 'setup-audio'
$global:SetupStepSkipped = $false

if (-not ('SilentAudioV2.AudioDefault' -as [type])) {
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
namespace SilentAudioV2 {
    [ComImport, Guid("F8679F50-850A-41CF-9C72-430F290290C8")]
    [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IPolicyConfig {
        int GetMixFormat(string deviceId, IntPtr format);
        int GetDeviceFormat(string deviceId, int defaultFormat, IntPtr format);
        int ResetDeviceFormat(string deviceId);
        int SetDeviceFormat(string deviceId, IntPtr endpointFormat, IntPtr mixFormat);
        int GetProcessingPeriod(string deviceId, int defaultPeriod, IntPtr period, IntPtr minPeriod);
        int SetProcessingPeriod(string deviceId, IntPtr period);
        int GetShareMode(string deviceId, IntPtr mode);
        int SetShareMode(string deviceId, IntPtr mode);
        int GetPropertyValue(string deviceId, IntPtr key, IntPtr value);
        int SetPropertyValue(string deviceId, IntPtr key, IntPtr value);
        int SetDefaultEndpoint(string deviceId, int role);
        int SetEndpointVisibility(string deviceId, int visible);
    }
    [ComImport, Guid("870AF99C-171D-4F9E-AF0D-E63DF40C2BC9")]
    public class PolicyConfig { }

    [ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F")]
    [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IMMDevice {
        int Activate(ref Guid iid, int clsCtx, IntPtr activationParams, out IntPtr iface);
        int OpenPropertyStore(int access, out IntPtr properties);
        int GetId([MarshalAs(UnmanagedType.LPWStr)] out string id);
        int GetState(out int state);
    }
    [ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6")]
    [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IMMDeviceEnumerator {
        int EnumAudioEndpoints(int dataFlow, int stateMask, out IntPtr devices);
        int GetDefaultAudioEndpoint(int dataFlow, int role, out IMMDevice device);
        int GetDevice([MarshalAs(UnmanagedType.LPWStr)] string id, out IMMDevice device);
        int RegisterEndpointNotificationCallback(IntPtr client);
        int UnregisterEndpointNotificationCallback(IntPtr client);
    }
    [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
    public class MMDeviceEnumerator { }

    public static class AudioDefault {
        public static int SetDefault(string deviceId, int role) {
            var policy = (IPolicyConfig)new PolicyConfig();
            try { return policy.SetDefaultEndpoint(deviceId, role); }
            finally { Marshal.ReleaseComObject(policy); }
        }
        // DEVICE_STATE_ACTIVE(1)인 엔드포인트만 실제로 쓸 수 있다.
        public static bool IsActive(string deviceId) {
            var enumerator = (IMMDeviceEnumerator)new MMDeviceEnumerator();
            IMMDevice device = null;
            try {
                int hr = enumerator.GetDevice(deviceId, out device);
                if (hr != 0 || device == null) { return false; }
                int state;
                hr = device.GetState(out state);
                return hr == 0 && state == 1;
            } finally {
                if (device != null) { Marshal.ReleaseComObject(device); }
                Marshal.ReleaseComObject(enumerator);
            }
        }
        // eRender(0) 기준 역할별 현재 기본 장치 id. 없으면 null.
        public static string GetDefault(int role) {
            var enumerator = (IMMDeviceEnumerator)new MMDeviceEnumerator();
            IMMDevice device = null;
            try {
                int hr = enumerator.GetDefaultAudioEndpoint(0, role, out device);
                if (hr != 0 || device == null) { return null; }
                string id;
                hr = device.GetId(out id);
                return hr == 0 ? id : null;
            } finally {
                if (device != null) { Marshal.ReleaseComObject(device); }
                Marshal.ReleaseComObject(enumerator);
            }
        }
    }
}
"@
}

function Get-DeviceName([string]$EndpointId) {
    $device = Get-PnpDevice -Class AudioEndpoint -ErrorAction SilentlyContinue |
        Where-Object { $_.InstanceId -like "*$EndpointId" } | Select-Object -First 1
    if ($device) { return $device.FriendlyName }
    return $EndpointId
}

# 역할 0,1,2 = eConsole, eMultimedia, eCommunications
if ($Mode -eq 'Backup') {
    $saved = @{}
    foreach ($role in 0, 1, 2) {
        $id = [SilentAudioV2.AudioDefault]::GetDefault($role)
        if ($id) { $saved["$role"] = $id }
    }
    if ($saved.Count -eq 0) {
        Write-LogConsole $module 'no default audio output to back up, skipped'
        $global:SetupStepSkipped = $true
        return
    }
    $saved | ConvertTo-Json | Set-Content -LiteralPath $StateFile -Encoding UTF8
    $names = @($saved.Values | Select-Object -Unique | ForEach-Object { Get-DeviceName $_ })
    Write-LogConsole $module "default audio output backed up: $($names -join ', ')"
    return
}

# Restore
if (-not (Test-Path -LiteralPath $StateFile)) {
    Write-LogConsole $module 'no audio backup found, skipped'
    $global:SetupStepSkipped = $true
    return
}
$saved = Get-Content -LiteralPath $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
$changed = $false
$unrestored = @()
foreach ($role in 0, 1, 2) {
    $id = $saved."$role"
    if (-not $id) { continue }
    $current = [SilentAudioV2.AudioDefault]::GetDefault($role)
    if ($current -ieq $id) { continue }
    if (-not [SilentAudioV2.AudioDefault]::IsActive($id)) {
        Write-LogConsole $module "backed-up audio output is not active, role $role left as is: $(Get-DeviceName $id)"
        $unrestored += $role
        continue
    }
    $hr = [SilentAudioV2.AudioDefault]::SetDefault($id, $role)
    if ($hr -ne 0) { throw "SetDefaultEndpoint failed for role $role (hr=$hr)" }
    $after = [SilentAudioV2.AudioDefault]::GetDefault($role)
    if ($after -ine $id) { throw "default audio output for role $role is '$after', expected '$id'" }
    $changed = $true
}
if ($unrestored.Count -eq 0) {
    Remove-Item -LiteralPath $StateFile -Force -ErrorAction SilentlyContinue
}
if ($changed) {
    $names = @($saved.PSObject.Properties.Value | Select-Object -Unique | ForEach-Object { Get-DeviceName $_ })
    Write-LogConsole $module "default audio output restored: $($names -join ', ')"
} elseif ($unrestored.Count -eq 0) {
    Write-LogConsole $module 'default audio output already as backed up, skipped'
    $global:SetupStepSkipped = $true
}
