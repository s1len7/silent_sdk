# Tray indicator for background services started at logon.
# Hybrid: WMI process events update immediately, polling verifies periodically.
# Watched services and poll interval live in tray-config.json (pollSeconds,
# 0 disables polling). The config is re-read on every refresh, so adding a
# service there shows up within one poll interval. A service whose process
# name is new also needs a tray restart for its WMI event watcher.
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Management
# DPI 인식 없이 메뉴를 열면 큰 크기로 한 번, 배율 적용 크기로 다시 그려진다.
try {
    Add-Type -TypeDefinition 'using System.Runtime.InteropServices; public static class TrayDpi { [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); }'
    [void][TrayDpi]::SetProcessDPIAware()
} catch { $null = $_ }
[System.Windows.Forms.Application]::EnableVisualStyles()

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$coreDir = Split-Path -Parent $scriptDir
$repoRoot = Split-Path -Parent (Split-Path -Parent $coreDir)
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')
. (Join-Path $repoRoot 'tools\shared\lib-python.ps1')
. (Join-Path $coreDir 'hub-errors.ps1')
. (Join-Path $scriptDir 'layout-fix-lib.ps1')
. (Join-Path $scriptDir 'tray-busy-lib.ps1')
$configPath = Join-Path $coreDir 'tray-config.json'
$script:appName = 'silent-hub'
$script:taskName = ''
# Layout fix (PowerToys Workspaces) state shared by the menu item, hotkey,
# busy icon/tooltip spinner and watchdog timer.
$script:layoutFixRunning = $false
$script:layoutFixProc = $null
$script:layoutFixTimer = $null
$script:layoutFixItem = $null
$script:layoutFixFrame = 0
$script:layoutFixStarted = $null
$script:layoutFixCliWatch = $null
$script:layoutFixWorkspace = 'work-set'
$script:layoutFixSlowNoticeShown = $false
$script:layoutFixSlowNoticeMs = 3000
$script:layoutFixWatchdogMs = 70000
$script:layoutFixSpinnerFrames = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'
try {
    $metaCfg = Get-Content $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($metaCfg.appName) { $script:appName = [string]$metaCfg.appName }
    if ($metaCfg.taskName) { $script:taskName = [string]$metaCfg.taskName }
} catch { Write-Verbose $_.Exception.Message }
# Event handlers run on the WinForms message loop; an unhandled exception
# there pops a .NET Framework dialog on the desktop (seen 2026-12-27:
# PipelineStoppedException from the timer tick). Guard every handler so a
# failure only logs one line and the tray keeps running.
function Write-TrayError {
    # 모든 트레이 오류의 단일 통로: 콘솔·tray-events.log 로그 + 오류 정본(tmp\hub-errors.json) 기록.
    # 팝업(·풍선·오류 창)을 띄우지 않고 TUI 상태 화면이 같은 기록을 읽는다.
    param([string]$Where, $Err)
    try {
        $msg = if ($Err -is [string]) { $Err }
               elseif ($Err -is [System.Exception]) { $Err.Message }
               elseif ($null -ne $Err -and $null -ne $Err.Exception) { $Err.Exception.Message }
               else { [string]$Err }
        $msg = (([string]$msg) -replace '[\r\n]+', ' ').Trim()
        Write-LogConsole 'silent-hub' "WARN handler=$Where error=$msg"
        try {
            $trayLog = Join-Path $repoRoot 'tmp\logs\tray-events.log'
            Write-LogfmtFile $trayLog 'error' "handler-$Where" @{ error = $msg }
        } catch { $null = $_ }
        Write-HubError -Source $Where -Message $msg -RepoRoot $repoRoot
        Show-TrayNotice "오류 ($Where): $msg" 'Error'
    } catch { $null = $_ }
}
[System.Windows.Forms.Application]::SetUnhandledExceptionMode([System.Windows.Forms.UnhandledExceptionMode]::CatchException)
[System.Windows.Forms.Application]::add_ThreadException({
    param($evtSender, $threadEventArgs)
    $null = $evtSender
    Write-TrayError 'thread' $threadEventArgs.Exception
})

# Child process Job Object: ties owned helper processes (monitor-server.py,
# youtube-ad-skip.ps1, youtube-auto-resume.ps1) to this tray process so Windows terminates them and
# their descendants automatically even on Stop-ScheduledTask, taskkill /F, or crash.
$script:childJob = $null
function Initialize-ChildJobObject {
    if ($null -ne $script:childJob) { return }
    try {
        if (-not ('SilentHub.ChildJob' -as [type])) {
            Add-Type -TypeDefinition @"
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;

namespace SilentHub {
    public sealed class ChildJob : IDisposable {
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        static extern IntPtr CreateJobObject(IntPtr lpJobAttributes, string lpName);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool SetInformationJobObject(IntPtr hJob, int infoClass, IntPtr lpInfo, uint cbInfo);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool AssignProcessToJobObject(IntPtr hJob, IntPtr hProcess);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool CloseHandle(IntPtr hObject);

        [StructLayout(LayoutKind.Sequential)]
        struct BASIC {
            public long PerProcessUserTimeLimit;
            public long PerJobUserTimeLimit;
            public uint LimitFlags;
            public UIntPtr MinimumWorkingSetSize;
            public UIntPtr MaximumWorkingSetSize;
            public uint ActiveProcessLimit;
            public UIntPtr Affinity;
            public uint PriorityClass;
            public uint SchedulingClass;
        }
        [StructLayout(LayoutKind.Sequential)]
        struct IO_COUNTERS {
            public ulong ReadOperationCount, WriteOperationCount, OtherOperationCount;
            public ulong ReadTransferCount, WriteTransferCount, OtherTransferCount;
        }
        [StructLayout(LayoutKind.Sequential)]
        struct EXTENDED {
            public BASIC Basic;
            public IO_COUNTERS Io;
            public UIntPtr ProcessMemoryLimit, JobMemoryLimit, PeakProcessMemoryUsed, PeakJobMemoryUsed;
        }

        const int JobObjectExtendedLimitInformation = 9;
        const uint JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000;
        // BREAKAWAY_OK lets the /api/update relaunch helper escape Job teardown.
        const uint JOB_OBJECT_LIMIT_BREAKAWAY_OK = 0x00000800;
        IntPtr _handle;

        public ChildJob() {
            _handle = CreateJobObject(IntPtr.Zero, null);
            if (_handle == IntPtr.Zero) return;
            var info = new EXTENDED();
            info.Basic.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_BREAKAWAY_OK;
            int size = Marshal.SizeOf(typeof(EXTENDED));
            IntPtr ptr = Marshal.AllocHGlobal(size);
            try {
                Marshal.StructureToPtr(info, ptr, false);
                if (!SetInformationJobObject(_handle, JobObjectExtendedLimitInformation, ptr, (uint)size)) {
                    CloseHandle(_handle);
                    _handle = IntPtr.Zero;
                }
            } finally {
                Marshal.FreeHGlobal(ptr);
            }
        }

        public bool Assign(Process proc) {
            if (_handle == IntPtr.Zero || proc == null || proc.HasExited) return false;
            return AssignProcessToJobObject(_handle, proc.Handle);
        }

        public void Dispose() {
            if (_handle != IntPtr.Zero) {
                CloseHandle(_handle);
                _handle = IntPtr.Zero;
            }
        }
    }
}
"@
        }
        $script:childJob = New-Object SilentHub.ChildJob
    } catch {
        Write-LogConsole 'silent-hub' "WARN child job init failed error=$($_.Exception.Message)"
        $script:childJob = $null
    }
}

function Register-ChildProcess {
    param([System.Diagnostics.Process]$Proc, [string]$Label)
    if ($null -eq $Proc) { return }
    # 세션 0에 뜨면 모니터가 명령줄을 못 읽어 죽은 것으로 표시되므로 경고한다
    try {
        if ($Proc.SessionId -eq 0) {
            Write-LogConsole 'silent-hub' "WARN session0 child label=$Label pid=$($Proc.Id)"
        }
    } catch { Write-LogConsole 'silent-hub' "WARN session check failed label=$Label" }
    Initialize-ChildJobObject
    if ($null -ne $script:childJob) {
        try {
            $ok = $script:childJob.Assign($Proc)
            if (-not $ok) {
                Write-LogConsole 'silent-hub' "WARN job assign failed label=$Label pid=$($Proc.Id)"
            }
        } catch {
            Write-LogConsole 'silent-hub' "WARN job assign error label=$Label pid=$($Proc.Id) error=$($_.Exception.Message)"
        }
    }
}

# Monitor page server (monitor-server.py): a phone on the same Wi-Fi can
# see and start/stop the watched services. Started headless with the tray;
# only the instance this tray started is stopped on exit.
$script:monitorPort = [int]((Get-Content (Join-Path $coreDir 'tray-config.json') -Raw | ConvertFrom-Json).monitorPort)
$script:monitorProc = $null
$monitorScript = Join-Path $coreDir 'monitor-server.py'
$monitorTokenPath = Join-Path $coreDir 'monitor-token.txt'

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
    $pythonw = Resolve-PythonExe -Windowed
    if (-not $pythonw) {
        Write-LogConsole 'silent-hub' 'WARN pythonw.exe not found, monitor server skipped'
        return
    }
    if ($PSCmdlet.ShouldProcess('monitor-server.py', 'Start')) {
        Get-MonitorToken | Out-Null
        $script:monitorProc = Start-Process -FilePath $pythonw.Exe `
            -ArgumentList "`"$monitorScript`" --port $script:monitorPort" `
            -PassThru
        Register-ChildProcess -Proc $script:monitorProc -Label 'monitor-server'
        Write-LogConsole 'silent-hub' "monitor server started pid=$($script:monitorProc.Id) port=$script:monitorPort"
    }
}

function Stop-MonitorServer {
    [CmdletBinding(SupportsShouldProcess)]
    param()
    if ($script:monitorProc -and -not $script:monitorProc.HasExited) {
        if ($PSCmdlet.ShouldProcess('monitor-server.py', 'Stop')) {
            Stop-Process -Id $script:monitorProc.Id -Force -ErrorAction SilentlyContinue
            Write-LogConsole 'silent-hub' "monitor server stopped pid=$($script:monitorProc.Id)"
        }
    }
}
# YouTube ad-skip watcher (youtube-ad-skip.ps1): polls the Chrome YouTube
# window for the skip button and clicks it via UIAutomation InvokePattern,
# without stealing focus. Autostarts with the tray when tray-config.json
# youtube.adSkip.enabled is true (no tray menu toggle).
$script:adSkipProc = $null
$adSkipScript = Join-Path $coreDir 'youtube\youtube-ad-skip.ps1'

function Test-AdSkipWatcher {
    return ($script:adSkipProc -and -not $script:adSkipProc.HasExited)
}

function Start-AdSkipWatcher {
    [CmdletBinding(SupportsShouldProcess)]
    param()
    if ((Test-AdSkipWatcher) -or -not (Test-Path $adSkipScript)) { return }
    if ($PSCmdlet.ShouldProcess('youtube-ad-skip.ps1', 'Start')) {
        $script:adSkipProc = Start-Process conhost.exe -PassThru -ArgumentList '--headless', 'powershell.exe',
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $adSkipScript, '-ConfigPath', $configPath
        Register-ChildProcess -Proc $script:adSkipProc -Label 'youtube-ad-skip'
        Write-LogConsole 'silent-hub' "youtube ad-skip watcher started pid=$($script:adSkipProc.Id)"
    }
}

function Stop-AdSkipWatcher {
    [CmdletBinding(SupportsShouldProcess)]
    param()
    if (Test-AdSkipWatcher) {
        if ($PSCmdlet.ShouldProcess('youtube-ad-skip.ps1', 'Stop')) {
            & taskkill.exe /PID $script:adSkipProc.Id /T /F 2>$null | Out-Null
            Write-LogConsole 'silent-hub' "youtube ad-skip watcher stopped pid=$($script:adSkipProc.Id)"
        }
    }
    $script:adSkipProc = $null
}
# YouTube auto-resume watcher (youtube-auto-resume.ps1): dismisses the
# continue-watching prompt (SMTC play first, foreground 예/Yes button fallback)
# and resumes ads paused in an inactive tab. Autostarts with the tray when
# youtube.autoResume.enabled is true (legacy youtube.resumePrompt.enabled is
# also accepted; no tray menu toggle).
$script:autoResumeProc = $null
$autoResumeScript = Join-Path $coreDir 'youtube\youtube-auto-resume.ps1'

function Test-AutoResumeWatcher {
    return ($script:autoResumeProc -and -not $script:autoResumeProc.HasExited)
}

# youtube.autoResume.enabled 우선, 없으면 전환 호환용 youtube.resumePrompt.enabled.
function Test-YouTubeAutoResumeEnabled {
    param($YouTubeCfg)
    if ($null -eq $YouTubeCfg) { return $false }
    if ($null -ne $YouTubeCfg.autoResume -and $null -ne $YouTubeCfg.autoResume.enabled) {
        return [bool]$YouTubeCfg.autoResume.enabled
    }
    if ($null -ne $YouTubeCfg.resumePrompt -and $null -ne $YouTubeCfg.resumePrompt.enabled) {
        return [bool]$YouTubeCfg.resumePrompt.enabled
    }
    return $false
}

function Start-AutoResumeWatcher {
    [CmdletBinding(SupportsShouldProcess)]
    param()
    if ((Test-AutoResumeWatcher) -or -not (Test-Path $autoResumeScript)) { return }
    if ($PSCmdlet.ShouldProcess('youtube-auto-resume.ps1', 'Start')) {
        $script:autoResumeProc = Start-Process conhost.exe -PassThru -ArgumentList '--headless', 'powershell.exe',
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $autoResumeScript, '-ConfigPath', $configPath
        Register-ChildProcess -Proc $script:autoResumeProc -Label 'youtube-auto-resume'
        Write-LogConsole 'silent-hub' "youtube auto-resume watcher started pid=$($script:autoResumeProc.Id)"
    }
}

function Stop-AutoResumeWatcher {
    [CmdletBinding(SupportsShouldProcess)]
    param()
    if (Test-AutoResumeWatcher) {
        if ($PSCmdlet.ShouldProcess('youtube-auto-resume.ps1', 'Stop')) {
            & taskkill.exe /PID $script:autoResumeProc.Id /T /F 2>$null | Out-Null
            Write-LogConsole 'silent-hub' "youtube auto-resume watcher stopped pid=$($script:autoResumeProc.Id)"
        }
    }
    $script:autoResumeProc = $null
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
        (Join-Path $lockDir 'silent-hub.lock'),
        [System.IO.FileMode]::OpenOrCreate,
        [System.IO.FileAccess]::ReadWrite,
        [System.IO.FileShare]::None)
} catch [System.IO.IOException] {
    Write-LogConsole 'silent-hub' 'another tray instance is running, exiting'
    return
}

# Fallback used only when tray-config.json is missing or has no services.
$defaultServices = @(
    @{ Name = 'Freebuff Bridge'; Process = 'node'; Match = 'server.ts'; Port = 7799; Task = 'Freebuff Bridge' },
    @{ Name = 'agent-bridge'; Process = 'pythonw'; Match = 'middleware'; Port = 14674; Task = 'agent-bridge' },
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

function Get-VoiceBackend {
    # 실행 중 바꾼 값은 git이 추적하지 않는 tmp\voice-backend.json에 있다(core_voice_backend와 같은 규칙).
    $statePath = Join-Path $repoRoot 'tmp\voice-backend.json'
    try {
        if (Test-Path -LiteralPath $statePath) {
            $state = Get-Content -LiteralPath $statePath -Raw -Encoding UTF8 | ConvertFrom-Json
            $override = ([string]$state.backend).Trim().ToLowerInvariant()
            if ($override -eq 'glassist') { return 'glassist' }
            if ($override -eq 'builtin') { return 'builtin' }
        }
    } catch { Write-Verbose $_.Exception.Message }
    $cfg = Get-TrayConfig
    if ($null -eq $cfg -or $null -eq $cfg.voice -or [string]::IsNullOrWhiteSpace([string]$cfg.voice.backend)) { return 'builtin' }
    $name = ([string]$cfg.voice.backend).Trim().ToLowerInvariant()
    if ($name -eq 'glassist') { return 'glassist' }
    return 'builtin'
}


# Module supervisor: silent-hub launches every submodule that has a
# "launch" entry in tray-config.json and relaunches it when it dies.
# Only the silent-hub scheduled task remains; modules no longer have
# their own tasks (a dead child used to go unnoticed). A module the user
# stopped from the monitor page leaves a stopped-<name> flag file under the
# repo tmp/ folder and is not relaunched until started again.
$script:moduleProcs = @{}
function Test-ModuleRunning {
    param($Svc)
    $match = ([string]$Svc.match).ToLowerInvariant()
    if (-not $match) { return $true }
    # Port-first liveness like Get-ServiceInfo/core.build_status: a listening
    # port proves the module is alive even when its command line is unreadable
    # or it was started outside the tray (for example pickle@remote-bridge).
    if ($null -ne $Svc.port -and [int]$Svc.port -gt 0 -and (Test-Port ([int]$Svc.port))) { return $true }
    # Filter by executable name like core_status.find_matches (python/pythonw
    # expand to both interpreters) so an unrelated app whose path contains the
    # match word, such as Discord.exe with match "discord", is never counted.
    # Empty process keeps the old all-process fallback.
    $procNames = @()
    foreach ($item in @($Svc.process)) {
        foreach ($part in (([string]$item) -split '[,;\s]+')) {
            $name = $part.Trim().ToLowerInvariant()
            if (-not $name) { continue }
            if ($name.EndsWith('.exe')) { $name = $name.Substring(0, $name.Length - 4) }
            if ($name -eq 'python' -or $name -eq 'pythonw') {
                $procNames += 'python.exe'
                $procNames += 'pythonw.exe'
            } else {
                $procNames += "$name.exe"
            }
        }
    }
    $procNames = @($procNames | Select-Object -Unique)
    $found = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object {
            (-not $procNames -or $procNames -contains ([string]$_.Name).ToLowerInvariant()) -and
            ($cmd = ([string]$_.CommandLine).ToLowerInvariant()) -and
            $cmd -notlike '*monitor-server.py*' -and
            $cmd -notlike '*tray-status.ps1*' -and
            $cmd.Contains($match)
        } |
        Select-Object -First 1
    return ($null -ne $found)
}
function Invoke-ModuleEnsure {
    $cfg = Get-TrayConfig
    if ($null -eq $cfg -or $null -eq $cfg.services) { return }
    $python = Resolve-PythonExe
    $inactiveVoice = @{}
    if ($null -ne $cfg.voice -and $null -ne $cfg.voice.backends) {
        $activeVoice = Get-VoiceBackend
        foreach ($prop in $cfg.voice.backends.PSObject.Properties) {
            if ($prop.Name -ne $activeVoice -and $null -ne $prop.Value.service) {
                $inactiveVoice[[string]$prop.Value.service] = $true
            }
        }
    }
    foreach ($svc in @($cfg.services)) {
        $name = [string]$svc.name
        if ($inactiveVoice.ContainsKey($name)) {
            if ($script:moduleProcs.ContainsKey($name)) {
                $oldProc = $script:moduleProcs[$name]
                try { & taskkill.exe /PID $oldProc.Id /T /F 2>$null | Out-Null } catch { Write-Verbose $_.Exception.Message }
                $script:moduleProcs.Remove($name)
                Write-LogConsole 'silent-hub' "voice backend stopped (inactive) name=$name"
            } elseif (Test-ModuleRunning $svc) {
                if ($python) {
                    try {
                        $pyExe = $python.Exe
                        $pyArgs = @($python.Args)
                        & $pyExe @pyArgs (Join-Path $coreDir 'cli.py') stop $name 2>$null | Out-Null
                        Write-LogConsole 'silent-hub' "voice backend stopped via cli (inactive) name=$name"
                    } catch { Write-Verbose $_.Exception.Message }
                } else {
                    Write-LogConsole 'silent-hub' "WARN python executable not found, voice backend stop skipped name=$name"
                }
            }
            continue
        }
        if ($null -eq $svc.launch) { continue }
        # core_service._stopped_flag writes <repo>/tmp/stopped-<name>.flag; keep both on the same path
        $flag = Join-Path $repoRoot ("tmp\stopped-" + ($name -replace '[^A-Za-z0-9_-]', '_') + ".flag")
        if (Test-Path $flag) { continue }
        if (Test-ModuleRunning $svc) { continue }
        try {
            $file = [string]$svc.launch.file
            $argStr = [string]$svc.launch.args
            $exe = switch ($file) {
                'pythonw' {
                    $windowed = Resolve-PythonExe -Windowed
                    if ($windowed) { $windowed.Exe }
                }
                'powershell' { 'conhost.exe' }
                'cmd' { 'conhost.exe' }
                default { $file }
            }
            if (-not $exe) { continue }
            $argsList = if ($file -eq 'powershell') { @('--headless', 'powershell.exe') + ($argStr -split ' ') }
                        elseif ($file -eq 'cmd') { @('--headless', 'cmd.exe') + ($argStr -split ' ') }
                        else { $argStr -split ' ' }
            $proc = Start-Process -FilePath $exe -PassThru -WorkingDirectory $coreDir -ArgumentList $argsList
            if ($null -ne $proc) {
                $script:moduleProcs[$name] = $proc
                Register-ChildProcess -Proc $proc -Label $name
                Write-LogConsole 'silent-hub' "module launched name=$name pid=$($proc.Id)"
                Clear-HubError -Source "module-$name" -RepoRoot $repoRoot
            }
        } catch { Write-TrayError "module-$name" $_ }
    }
}


# 트레이 종료 시 모듈 자손까지 먼저 끈다 (conhost 아래 powershell/uv/python 잔존 방지)
function Stop-ModuleTree {
    [CmdletBinding(SupportsShouldProcess)]
    param()
    if (-not $PSCmdlet.ShouldProcess('module processes', 'Stop')) { return }
    foreach ($proc in @($script:moduleProcs.Values)) {
        try { & taskkill.exe /PID $proc.Id /T /F 2>$null | Out-Null } catch { Write-Verbose $_.Exception.Message }
    }
    $script:moduleProcs = @{}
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
            $isOk = ($info.LastTaskResult -eq 0)
            $result = if ($isOk) { 'ok' } else { "result $($info.LastTaskResult)" }
            $next = if ($info.NextRunTime) { ", next $($info.NextRunTime.ToString('HH:mm'))" } else { '' }
            $text = "$([char]::ConvertFromUtf32(0x1F550)) $label - last $last $result$next"
        } catch {
            $isOk = $false
            $text = "$([char]::ConvertFromUtf32(0x1F550)) $label - task not found"
        }
        $infos += @{ Text = $text; Ok = $isOk }
    }
    return $infos
}

# SSH reachability from the Muse VM (vm-ssh-heartbeat.py on the VM):
# it SSHes to each device every minute and writes ssh-status.json here.
# When the VM -> desktop path breaks the file stops updating, so a stale
# file is itself the disconnected signal. State: ok / fail / stale / none
# (desktop entry of a fresh file, stale file, or no file yet).
function Get-SshStatus {
    $staleSeconds = 180
    $statusFile = 'ssh-status.json'
    $cfg = Get-TrayConfig
    if ($null -ne $cfg -and $null -ne $cfg.sshStatus) {
        if ($cfg.sshStatus.staleSeconds) { $staleSeconds = [int]$cfg.sshStatus.staleSeconds }
        if ($cfg.sshStatus.file) { $statusFile = [string]$cfg.sshStatus.file }
    }
    $path = if ([System.IO.Path]::IsPathRooted($statusFile)) { $statusFile } else { Join-Path $coreDir $statusFile }
    try {
        $raw = Get-Content $path -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json
        $updatedAt = [DateTimeOffset]::FromUnixTimeSeconds([int64]$raw.updatedAt)
        $age = [int]([DateTimeOffset]::Now - $updatedAt).TotalSeconds
        if ($age -lt 0) { $age = 0 }
        $devices = @($raw.devices)
        $desktop = $devices | Where-Object { $_.name -eq 'desktop' } | Select-Object -First 1
        $state = if ($age -gt $staleSeconds) { 'stale' }
                 elseif ($desktop -and $desktop.ok) { 'ok' }
                 else { 'fail' }
        return @{ State = $state; AgeSeconds = $age; UpdatedAt = $updatedAt; Devices = $devices }
    } catch {
        return @{ State = 'none'; AgeSeconds = $null; UpdatedAt = $null; Devices = @() }
    }
}

function Format-AgeText($ageSeconds) {
    if ($null -eq $ageSeconds) { return '' }
    if ($ageSeconds -lt 90) { return "${ageSeconds}s ago" }
    return "$([int][Math]::Round($ageSeconds / 60))m ago"
}

function Test-Port([int]$port) {
    if ($port -le 0) { return $true }
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect('127.0.0.1', $port, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne(150)) { $client.EndConnect($iar); return $true }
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
    # Single WMI snapshot for all watched services instead of one query per service.
    $allProcNames = @{}
    foreach ($s in $script:services) {
        if ($s.Process -in @('python', 'pythonw')) {
            $allProcNames['python.exe'] = $true
            $allProcNames['pythonw.exe'] = $true
        } else {
            $allProcNames["$($s.Process).exe"] = $true
        }
    }
    $procSnapshot = @()
    if ($allProcNames.Count -gt 0) {
        $combinedFilter = ($allProcNames.Keys | ForEach-Object { "Name='$_'" }) -join ' OR '
        $procSnapshot = @(Get-CimInstance Win32_Process -Filter $combinedFilter -ErrorAction SilentlyContinue)
    }
    foreach ($s in $script:services) {
        $procNames = if ($s.Process -in @('python', 'pythonw')) { @('python.exe', 'pythonw.exe') } else { @("$($s.Process).exe") }
        $needle = $s.Match.ToLowerInvariant()
        $proc = $procSnapshot |
            Where-Object {
                $_.Name -in $procNames -and
                ($cmd = ([string]$_.CommandLine).ToLowerInvariant()) -and
                $cmd -notlike '*monitor-server.py*' -and
                $cmd -notlike '*tray-status.ps1*' -and
                $cmd.Contains($needle)
            } | Select-Object -First 1

        # Port-first liveness: processes in another session/privilege may hide CommandLine,
        # so an open listening port proves the service is alive even without a process match.
        $hasPort = ($s.Port -gt 0)
        $portOk = if ($hasPort) { Test-Port $s.Port } else { $true }
        # CommandLine can be unreadable across integrity levels, so a
        # Running daemon task also proves liveness (slack@agent-bridge
        # looked dead while running).
        $taskRunning = $false
        if (-not $proc -and $s.Task) {
            try { $taskRunning = [string](Get-ScheduledTask -TaskName $s.Task -ErrorAction Stop).State -eq 'Running' }
            catch { Write-Verbose $_.Exception.Message }
        }
        $alive = if ($hasPort) { $portOk -or [bool]$proc -or $taskRunning } else { [bool]$proc -or $taskRunning }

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
# life of the process. The main dot keeps the service-health color
# (gray/green/orange/red); the small badge at the bottom right carries
# the Muse VM SSH state (blue ok / red stale-or-fail / gray no data),
# so at most twelve combinations. Creating a new icon on every refresh
# leaked GDI handles until the tray icon vanished.
$script:dotIcons = @{}
function Get-DotIcon([System.Drawing.Color]$color, [System.Drawing.Color]$badgeColor) {
    $key = "$($color.ToArgb())-$($badgeColor.ToArgb())"
    if ($script:dotIcons.ContainsKey($key)) { return $script:dotIcons[$key] }
    $bmp = New-Object System.Drawing.Bitmap(16, 16)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $brush = New-Object System.Drawing.SolidBrush($color)
    $badgeBrush = New-Object System.Drawing.SolidBrush($badgeColor)
    $badgePen = New-Object System.Drawing.Pen([System.Drawing.Color]::White, 1.5)
    try {
        $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
        $g.FillEllipse($brush, 1, 1, 14, 14)
        $g.FillEllipse($badgeBrush, 9, 9, 6, 6)
        $g.DrawEllipse($badgePen, 9, 9, 6, 6)
        $dotIcon = [System.Drawing.Icon]::FromHandle($bmp.GetHicon())
    } finally {
        $g.Dispose(); $brush.Dispose(); $badgeBrush.Dispose(); $badgePen.Dispose(); $bmp.Dispose()
    }
    $script:dotIcons[$key] = $dotIcon
    return $dotIcon
}

$icon = New-Object System.Windows.Forms.NotifyIcon
$icon.Icon = Get-DotIcon ([System.Drawing.Color]::Gray) ([System.Drawing.Color]::Gray)
$icon.Visible = $true
$menu = New-Object System.Windows.Forms.ContextMenuStrip
$menu.ShowImageMargin = $false
$menu.Padding = New-Object System.Windows.Forms.Padding(0)
$menu.Font = New-Object System.Drawing.Font('Segoe UI', 10)
$icon.ContextMenuStrip = $menu
# Menu styled after the running Windows version (detected by build) and
# the system light/dark theme; WinForms default is always white.
Add-Type -ReferencedAssemblies System.Windows.Forms,System.Drawing -TypeDefinition @"
using System.Drawing;
using System.Windows.Forms;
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
    if ($script:appliedThemeKey -eq $themeKey -and $menu.Visible) { return }
    $script:appliedThemeKey = $themeKey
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
            $item.TextAlign=[System.Drawing.ContentAlignment]::MiddleLeft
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
# Sync skipped while the menu was open (layout fix busy icon/tooltip may have changed):
# refresh once it closes so the tray icon and item state are never left stale.
$menu.Add_Closed({ try { Sync-TrayIcon } catch { Write-TrayError 'menu-closed' $_ } })
# Opening에서 테마를 다시 적용하면 메뉴가 두 번 그려진다.
Update-TrayMenuTheme

function Sync-TrayIcon {
    # Do not rebuild items while the menu is open; disposing items
    # under an open menu prevents outside-click/Esc closing.
    if ($menu.Visible) { return }
    Read-ServiceList
    $infos = Get-ServiceInfo
    $counted = @($infos | Where-Object { -not $_.ExpectedOff })
    $ok = @($counted | Where-Object { $_.Alive -and $_.PortOk }).Count
    $ssh = Get-SshStatus
    $script:lastSshState = $ssh.State
    $sshText = switch ($ssh.State) {
        'ok' { "SSH ok $(Format-AgeText $ssh.AgeSeconds)" }
        'stale' { "SSH stale $(Format-AgeText $ssh.AgeSeconds)" }
        'fail' { 'SSH fail' }
        default { 'SSH no data' }
    }
    $text = "Background services $ok/$($counted.Count) ok - $sshText"
    $color = if ($ok -eq $counted.Count) { [System.Drawing.Color]::LimeGreen }
             elseif ($ok -eq 0) { [System.Drawing.Color]::Red }
             else { [System.Drawing.Color]::Orange }
    $badgeColor = switch ($ssh.State) {
        'ok' { [System.Drawing.Color]::DodgerBlue }
        'none' { [System.Drawing.Color]::Gray }
        default { [System.Drawing.Color]::Red }
    }
    # While layout fix runs the spinner timer owns the tray icon and tooltip;
    # the 1s poll must not overwrite them. The menu still rebuilds (layoutFixRunning
    # is part of the signature) so the disabled spinner item is kept in sync.
    if (-not $script:layoutFixRunning) {
        if ($icon.Text -ne $text) { $icon.Text = $text }
        $dotIcon = Get-DotIcon $color $badgeColor
        if (-not [object]::ReferenceEquals($icon.Icon, $dotIcon)) { $icon.Icon = $dotIcon }
    }
    # 상태가 그대로면 메뉴를 다시 만들지 않는다. 매번 새로 만들면 열릴 때
    # 크기가 다시 계산돼 크게 한 번, 작게 한 번 두 번 그려진다.
    $voiceBackend = Get-VoiceBackend
    # 예약 작업은 실패한 것만 경고로 보여 준다.
    $periodic = @(Get-PeriodicTaskInfo | Where-Object { -not $_.Ok })
    $menuSig = ($infos | ForEach-Object { $_.Text }) -join '|'
    $menuSig += "|$sshText|voice=$voiceBackend|layout=$($script:layoutFixRunning)"
    $menuSig += '|' + (($periodic | ForEach-Object { $_.Text }) -join '|')
    if ($script:lastMenuSig -eq $menuSig -and $menu.Items.Count -gt 0) { return }
    $script:lastMenuSig = $menuSig
    # Dispose old items instead of only clearing; Clear alone leaks handles
    # the same way recreating the icon did.
    $menu.SuspendLayout()
    foreach ($oldItem in @($menu.Items)) { $oldItem.Dispose() }
    $menu.Items.Clear()
    # 개별 프로세스 목록은 TUI로 넘기고 메뉴에는 요약 1줄과 이상 경고만 남긴다.
    $summaryItem = $menu.Items.Add("실행 중 $ok / $($counted.Count)")
    $summaryItem.Enabled = $false
    $problemInfos = @($infos | Where-Object { (-not $_.ExpectedOff) -and ((-not $_.Alive) -or (-not $_.PortOk)) })
    foreach ($info in $problemInfos) {
        if (-not $info.Alive -and $info.Service.Task) {
            $item = $menu.Items.Add("⚠ $($info.Service.Name) - 중지됨 (클릭해 재시작)")
            $taskName = $info.Service.Task
            $logPath = Join-Path $repoRoot 'tmp\logs\tray-events.log'
            $item.Add_Click({
                # Async: Get/Start-ScheduledTask on the UI thread froze the
                # menu for seconds. Show a starting label at once, run the
                # start in a background job, poll it with a timer, and record
                # failures to the log + error store (no focus-stealing dialog).
                $clickedItem = $this
                $clickedItem.Text = "$taskName (starting...)"
                $clickedItem.Enabled = $false
                Write-LogfmtFile $logPath 'info' 'restart-click' @{ task = $taskName }
                $job = Start-Job -ScriptBlock {
                    $name = $using:taskName
                    $t = Get-ScheduledTask -TaskName $name -ErrorAction Stop
                    if ([string]$t.State -eq 'Running') { return 'already-running' }
                    $wasDisabled = -not $t.Settings.Enabled
                    if ($wasDisabled) { Enable-ScheduledTask -TaskName $name -ErrorAction Stop | Out-Null }
                    try { Start-ScheduledTask -TaskName $name -ErrorAction Stop; return 'started' }
                    finally { if ($wasDisabled) { Disable-ScheduledTask -TaskName $name | Out-Null } }
                }
                $timer = New-Object System.Windows.Forms.Timer
                $timer.Interval = 300
                $timer.Add_Tick({
                    if ($job.State -in @('Running', 'NotStarted')) { return }
                    $timer.Stop(); $timer.Dispose()
                    try {
                        $result = Receive-Job $job -ErrorAction Stop
                        Write-LogfmtFile $logPath 'info' "restart-$result" @{ task = $taskName }
                        if ($result -eq 'already-running') {
                            Write-LogConsole 'silent-hub' "task $taskName already running"
                        } else {
                            Clear-HubError -Source "task-restart:$taskName" -RepoRoot $repoRoot
                        }
                    } catch {
                        Write-TrayError "task-restart:$taskName" "시작 실패: $($_.Exception.Message) (log: $logPath)"
                    } finally {
                        Remove-Job $job -Force -ErrorAction SilentlyContinue
                        Sync-TrayIcon
                    }
                }.GetNewClosure())
                $timer.Start()
            }.GetNewClosure())
        } else {
            $detail = if (-not $info.Alive) { '중지됨' } else { "포트 $($info.Service.Port) 무응답" }
            $item = $menu.Items.Add("⚠ $($info.Service.Name) - $detail")
            $item.Enabled = $false
        }
    }
    if ($periodic.Count -gt 0) {
        $menu.Items.Add('-') | Out-Null
        foreach ($p in $periodic) {
            $item = $menu.Items.Add("⚠ $($p.Text)")
            $item.Enabled = $false
        }
    }
    $menu.Items.Add('-') | Out-Null
    # SSH status from the Muse VM (see Get-SshStatus): submenu lists
    # every device; the icon badge only carries the desktop state.
    $sshMenu = New-Object System.Windows.Forms.ToolStripMenuItem("$([char]::ConvertFromUtf32(0x1F50C)) SSH 연결 상태 - $sshText")
    $sshHeaderText = if ($ssh.State -eq 'none') {
        'Muse VM 갱신 기록 없음'
    } elseif ($ssh.State -eq 'stale') {
        "Muse VM 갱신 끊김, 마지막 $($ssh.UpdatedAt.ToString('HH:mm:ss')) ($(Format-AgeText $ssh.AgeSeconds))"
    } else {
        "Muse VM 확인 $($ssh.UpdatedAt.ToString('HH:mm:ss')) ($(Format-AgeText $ssh.AgeSeconds))"
    }
    $sshHeader = New-Object System.Windows.Forms.ToolStripMenuItem($sshHeaderText)
    $sshHeader.Enabled = $false
    $sshMenu.DropDownItems.Add($sshHeader) | Out-Null
    foreach ($dev in @($ssh.Devices)) {
        $dot = if ($ssh.State -ne 'stale' -and $ssh.State -ne 'none' -and $dev.ok) { [char]0x25CF } else { [char]0x25CB }
        $detail = if ($dev.ok) { "ok $($dev.ms)ms" } else { "fail $($dev.error)" }
        if ($ssh.State -eq 'stale') { $detail += ' (stale)' }
        $devItem = New-Object System.Windows.Forms.ToolStripMenuItem("$dot $($dev.name) - $detail")
        $devItem.Enabled = $false
        $sshMenu.DropDownItems.Add($devItem) | Out-Null
    }
    $menu.Items.Add($sshMenu) | Out-Null
    $menu.Items.Add('-') | Out-Null
    # 음성 백엔드(내장/glassist) 배타 전환: 현재 활성 백엔드에 체크 표시하고,
    # 클릭 시 cli.py voice-switch를 백그라운드 작업으로 실행해 트레이가 멈추지 않게 한다.
    $voiceMenu = New-Object System.Windows.Forms.ToolStripMenuItem("$([char]::ConvertFromUtf32(0x1F3A4)) 음성 백엔드")
    foreach ($voiceTarget in @('builtin', 'glassist')) {
        $voiceLabel = switch ($voiceTarget) { 'builtin' { '내장 음성 (builtin)' } 'glassist' { 'GLaSSIST (glassist)' } }
        $voiceItem = New-Object System.Windows.Forms.ToolStripMenuItem($voiceLabel)
        $voiceItem.Checked = ($voiceBackend -eq $voiceTarget)
        $voiceItem.Add_Click({
            if ($script:voiceSwitchBusy) { return }
            $script:voiceSwitchBusy = $true
            $clickedItem = $this
            $clickedItem.Enabled = $false
            $target = [string]$voiceTarget
            $voiceLogPath = Join-Path $repoRoot 'tmp\logs\tray-events.log'
            Write-LogfmtFile $voiceLogPath 'info' 'voice-switch-click' @{ backend = $target }
            $python = Resolve-PythonExe
            if (-not $python) {
                $script:voiceSwitchBusy = $false
                $clickedItem.Enabled = $true
                Write-TrayError 'voice-switch' "음성 백엔드 전환 실패 ($target): Python 실행 파일을 찾지 못했습니다 (log: $voiceLogPath)"
                return
            }
            $voicePythonExe = [string]$python.Exe
            $voicePythonArgs = @($python.Args)
            Write-LogfmtFile $voiceLogPath 'info' 'voice-switch-python' @{ backend = $target; exe = $voicePythonExe; args = ($voicePythonArgs -join ' ') }
            try {
                $job = Start-Job -ScriptBlock {
                    $dir = $using:coreDir
                    $backend = $using:target
                    $exe = $using:voicePythonExe
                    $prefixArgs = @($using:voicePythonArgs)
                    $out = & $exe @prefixArgs (Join-Path $dir 'cli.py') voice-switch $backend 2>&1
                    $code = if ($null -ne $LASTEXITCODE) { $LASTEXITCODE } else { -1 }
                    return @{ code = $code; out = (($out | Out-String).Trim()) }
                }
            } catch {
                $script:voiceSwitchBusy = $false
                $clickedItem.Enabled = $true
                Write-TrayError 'voice-switch' "음성 백엔드 전환 실패 ($target): $($_.Exception.Message)"
                return
            }
            $voiceTimer = New-Object System.Windows.Forms.Timer
            $voiceTimer.Interval = 300
            $voiceTimer.Add_Tick({
                if ($job.State -in @('Running', 'NotStarted')) { return }
                $voiceTimer.Stop(); $voiceTimer.Dispose()
                try {
                    $res = Receive-Job $job -ErrorAction Stop
                    if ($res -and $res.code -eq 0) {
                        Write-LogfmtFile $voiceLogPath 'info' 'voice-switch' @{ backend = $target }
                        Clear-HubError -Source 'voice-switch' -RepoRoot $repoRoot
                    } else {
                        $code = if ($res) { $res.code } else { 'unknown' }
                        $detail = if ($res -and $res.out) { $res.out } else { '(no output)' }
                        Write-TrayError 'voice-switch' "음성 백엔드 전환 실패 ($target, exit $code): $detail"
                    }
                } catch {
                    Write-TrayError 'voice-switch' "음성 백엔드 전환 실패 ($target): $($_.Exception.Message)"
                } finally {
                    Remove-Job $job -Force -ErrorAction SilentlyContinue
                    $script:voiceSwitchBusy = $false
                    try { Invoke-ModuleEnsure } catch { Write-TrayError 'voice-switch-ensure' $_ }
                    Sync-TrayIcon
                }
            }.GetNewClosure())
            $voiceTimer.Start()
        }.GetNewClosure())
        $voiceMenu.DropDownItems.Add($voiceItem) | Out-Null
    }
    $menu.Items.Add($voiceMenu) | Out-Null
    $menu.Items.Add('-') | Out-Null
    $openMonitor = $menu.Items.Add('🌐 Nexus 웹 열기')
    $openMonitor.Add_Click({
        try { Start-Process "http://127.0.0.1:$script:monitorPort/tui?view=nexus&t=$(Get-MonitorToken)" }
        catch { Write-TrayError 'open-monitor' $_ }
    })
    $copyMonitor = $menu.Items.Add('📋 Nexus 웹 주소 복사')
    $copyMonitor.Add_Click({
        try {
            $hostName = $env:COMPUTERNAME.ToLower()
            [System.Windows.Forms.Clipboard]::SetText("http://$hostName.local:$script:monitorPort/tui?view=nexus&t=$(Get-MonitorToken)")
        } catch { Write-TrayError 'copy-monitor' $_ }
    })
    $tuiItem = $menu.Items.Add('TUI 열기')
    $tuiItem.Add_Click({ Open-Tui })
    if ($script:layoutFixRunning) {
        # Processing state: disabled item with the same Braille spinner as the TUI;
        # the 100ms timer updates this text in place while the menu is open.
        $layoutItem = $menu.Items.Add((Format-LayoutFixMenuText))
        $layoutItem.Enabled = $false
    } else {
        $layoutItem = $menu.Items.Add('🧩 레이아웃 바로잡기 (Ctrl+Alt+W)')
        $layoutItem.Add_Click({ Invoke-LayoutFix })
    }
    $script:layoutFixItem = $layoutItem
    # YouTube singleton (tools/silent-hub/youtube/youtube-singleton.ps1): play focuses the existing YouTube
    # tab or opens the configured autoplay URL once; pause uses the
    # Windows media session so focus is not stolen.
    foreach ($ytMode in @('play', 'pause', 'find', 'widget')) {
        $ytLabel = switch ($ytMode) { 'play' { '▶ YouTube 재생' } 'pause' { '⏸ YouTube 일시정지' } 'find' { '🔍 YouTube 창 찾기' } 'widget' { '🪟 YouTube 위젯 창' } }
        $ytItem = $menu.Items.Add($ytLabel)
        $ytItem.Add_Click({
            try {
                $ytScript = Join-Path $coreDir 'youtube\youtube-singleton.ps1'
                $ytConfig = Join-Path $coreDir 'tray-config.json'
                Start-Process conhost.exe -ArgumentList '--headless', 'powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $ytScript, '-Mode', $ytMode, '-ConfigPath', $ytConfig
            } catch { Write-TrayError "youtube-$ytMode" $_ }
        }.GetNewClosure())
    }
    # Android phone connect (tools/silent-hub/scrcpy/connect-scrcpy.ps1):
    # opens a console so a first-time pairing code can be typed there;
    # the scrcpy window itself opens in this user session. Optional
    # tray-config.json scrcpy.devices entries ({name, serial}) add one
    # submenu item per phone; serial is a substring match on the phone
    # serial, and every matching phone opens.
    $scrcpyCfg = Get-TrayConfig
    $scrcpyDevices = @()
    if ($null -ne $scrcpyCfg -and $null -ne $scrcpyCfg.scrcpy -and $null -ne $scrcpyCfg.scrcpy.devices) {
        $scrcpyDevices = @($scrcpyCfg.scrcpy.devices)
    }
    $openScrcpy = {
        param([string]$Serial, [string]$Name)
        try {
            $scrcpyScript = Join-Path $coreDir 'scrcpy\connect-scrcpy.ps1'
            $scrcpyArgs = @('-NoExit', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $scrcpyScript)
            if ($Serial) { $scrcpyArgs += @('-Serial', $Serial) }
            if ($Name) { $scrcpyArgs += @('-Name', $Name) }
            # headless-ok: user-clicked console (pairing code prompt)
            Start-Process powershell.exe -ArgumentList $scrcpyArgs
        } catch { Write-TrayError 'scrcpy-connect' $_ }
    }
    if ($scrcpyDevices.Count -eq 0) {
        $scrcpyItem = $menu.Items.Add('📱 안드로이드 폰 연결')
        $scrcpyItem.Add_Click({ & $openScrcpy '' '' }.GetNewClosure())
    } else {
        $scrcpyMenu = New-Object System.Windows.Forms.ToolStripMenuItem('📱 안드로이드 폰 연결')
        $allItem = New-Object System.Windows.Forms.ToolStripMenuItem('전체 연결')
        $allItem.Add_Click({ & $openScrcpy '' '' }.GetNewClosure())
        $scrcpyMenu.DropDownItems.Add($allItem) | Out-Null
        foreach ($dev in $scrcpyDevices) {
            $devName = [string]$dev.name
            $devSerial = [string]$dev.serial
            $devItem = New-Object System.Windows.Forms.ToolStripMenuItem($devName)
            $devItem.Add_Click({ & $openScrcpy $devSerial $devName }.GetNewClosure())
            $scrcpyMenu.DropDownItems.Add($devItem) | Out-Null
        }
        $menu.Items.Add($scrcpyMenu) | Out-Null
    }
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
    $runningLabel = if ($script:trayVersion) { $script:trayVersion } else { 'unknown' }
    $verItem = $menu.Items.Add("$script:appName $runningLabel")
    $verItem.Enabled = $false
    $updItem = $menu.Items.Add('🔄 업데이트 확인 / 재시작')
    $updItem.Add_Click({
        try {
            Invoke-TraySelfUpdate
        } catch { Write-TrayError 'update' $_ }
    })
    $restartItem = $menu.Items.Add('🔁 트레이 재시작')
    $restartItem.Add_Click({
        try {
            Write-LogConsole 'silent-hub' 'tray restart requested'
            if (-not (Invoke-HubRelaunch)) { return }
            try { Stop-MonitorServer; Stop-ModuleTree; Close-TuiProcess } catch { Write-Verbose $_.Exception.Message }
            $icon.Visible = $false
            [System.Windows.Forms.Application]::Exit()
        } catch { Write-TrayError 'restart' $_ }
    })
    $r = $menu.Items.Add('Refresh')
    $r.Add_Click({ try { Sync-TrayIcon } catch { Write-TrayError 'refresh' $_ } })
    $e = $menu.Items.Add('Exit indicator')
    Update-TrayMenuTheme
    $menu.ResumeLayout($false)
    $menu.PerformLayout()
    $e.Add_Click({ try { Close-TuiProcess; Stop-MonitorServer } catch { Write-TrayError 'exit' $_ }; $icon.Visible = $false; [System.Windows.Forms.Application]::Exit() })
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
            if (-not $icon.ContextMenuStrip.IsHandleCreated) { return }
            $icon.ContextMenuStrip.BeginInvoke([Action]{
                try { Sync-TrayIcon } catch { Write-TrayError 'wmi-event' $_ }
            }) | Out-Null
        } catch { Write-TrayError 'wmi-event' $_ }
    } | Out-Null
    $watcher.Start()
    $watchers += $watcher
}

# MCP 연결/해제 알림 기준선: 트레이가 시작될 때 이미 있던 이벤트(seq)는 다시 울리지 않는다.
$script:mcpSessionEventPath = Join-Path $repoRoot 'tmp\mcp-session-event.json'
$script:lastMcpSessionEventSeq = [int64]0
try {
    if (Test-Path -LiteralPath $script:mcpSessionEventPath) {
        $mcpEventSeed = Get-Content -LiteralPath $script:mcpSessionEventPath -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json
        $script:lastMcpSessionEventSeq = [int64]$mcpEventSeed.seq
    }
} catch { Write-Verbose $_.Exception.Message }

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 1000
$script:elapsed = 0
$timer.Add_Tick({
    try {
        # 공식 종료 요청 파일: 재시작 스크립트가 만들면 정리 후 종료한다
        $exitFlag = Join-Path $repoRoot 'tmp\tray-exit.flag'
        if (Test-Path $exitFlag) {
            Remove-Item $exitFlag -Force -ErrorAction SilentlyContinue
            try { Stop-MonitorServer; Stop-ModuleTree; Close-TuiProcess } catch { Write-Verbose $_.Exception.Message }
            $icon.Visible = $false
            [System.Windows.Forms.Application]::Exit()
            return
        }
        Invoke-TrayNoticeQueue
        Invoke-McpSessionNotice
        $script:elapsed++
        $poll = Get-PollInterval
        if ($poll -gt 0 -and $script:elapsed -ge $poll) {
            $script:elapsed = 0
            Invoke-ModuleEnsure
            Sync-TrayIcon
        } elseif ($script:elapsed % 15 -eq 0) {
            # SSH badge must flip to stale even between service polls
            # (and when polling is off): cheap file read every 15s.
            if ((Get-SshStatus).State -ne $script:lastSshState) { Sync-TrayIcon }
        }
    } catch [System.Management.Automation.PipelineStoppedException] {
        Write-TrayError 'timer' $_
    } catch {
        Write-TrayError 'timer' $_
    }
})
$timer.Start()

# Freeze running version at startup so later git pulls can be compared against it.
function Get-GitTrayVersion {
    param([string]$Ref = '')
    try {
        $argsList = @('-C', $coreDir, 'log', '-1')
        if ($Ref) { $argsList += $Ref }
        $argsList += @('--format=%cd %h', '--date=format-local:%Y.%m.%d.%H%M', '--', '.')
        $out = & git @argsList 2>$null
        if ($LASTEXITCODE -eq 0 -and $out) {
            $parts = ($out.Trim() -split '\s+')
            if ($parts.Count -eq 2) {
                return @{ Version = $parts[0]; Commit = $parts[1]; Label = "v$($parts[0]) ($($parts[1]))" }
            }
        }
    } catch { Write-Verbose $_.Exception.Message }
    return @{ Version = 'unknown'; Commit = ''; Label = 'unknown' }
}

$script:lastBalloonByText = @{}
function Show-TrayNotice {
    # 오류·알림 정본 하나: 로그 기록 + 트레이 풍선 알림을 함께 한다.
    # 포커스를 뺏는 창(메시지 박스·오류 폼)은 쓰지 않는다. 같은 문구의
    # 풍선은 60초 안에 한 번만 띄우고 로그는 매번 남긴다.
    param([string]$Text, [string]$TipIcon = 'Info', [string]$Title = '')
    try {
        $level = switch ($TipIcon) { 'Warning' { 'warn' } 'Error' { 'error' } default { 'info' } }
        $now = Get-Date
        $balloon = -not ($script:lastBalloonByText.ContainsKey($Text) -and
            ($now - $script:lastBalloonByText[$Text]).TotalSeconds -lt 60)
        $logPath = Join-Path $repoRoot 'tmp\logs\tray-events.log'
        $null = Write-LogfmtFile $logPath $level 'tray-notice' @{
            text = ($Text -replace '[\r\n]+', ' ')
            balloon = $(if ($balloon) { 1 } else { 0 })
        }
        if (-not $balloon) { return }
        $script:lastBalloonByText[$Text] = $now
        if ($null -ne $icon -and $icon.Visible) {
            $tipTitle = if ($Title) { $Title } else { $script:appName }
            if ($tipTitle.Length -gt 63) { $tipTitle = $tipTitle.Substring(0, 63) }
            $tipText = $Text
            if ($tipText.Length -gt 255) { $tipText = $tipText.Substring(0, 255) }
            $tipIconEnum = switch ($TipIcon) {
                'Warning' { [System.Windows.Forms.ToolTipIcon]::Warning }
                'Error' { [System.Windows.Forms.ToolTipIcon]::Error }
                default { [System.Windows.Forms.ToolTipIcon]::Info }
            }
            $icon.ShowBalloonTip(5000, $tipTitle, $tipText, $tipIconEnum)
        }
    } catch { Write-Verbose $_.Exception.Message }
}

function Invoke-TrayNoticeQueue {
    # 트레이 밖 오류(show-silent-error.ps1 등)는 큐 파일로 들어와 같은
    # 정본(Show-TrayNotice)으로 로그+풍선 표시된다.
    try {
        $queue = Join-Path $repoRoot 'tmp\tray-notice-queue.jsonl'
        if (-not (Test-Path -LiteralPath $queue)) { return }
        $processing = "$queue.processing.$PID"
        Move-Item -LiteralPath $queue -Destination $processing -Force -ErrorAction Stop
        try {
            foreach ($line in @(Get-Content -LiteralPath $processing -Encoding UTF8 -ErrorAction SilentlyContinue)) {
                if (-not $line.Trim()) { continue }
                try { $notice = $line | ConvertFrom-Json } catch { continue }
                $noticeLevel = if ($notice.level) { [string]$notice.level } else { 'Error' }
                Show-TrayNotice -Text ([string]$notice.text) -TipIcon $noticeLevel -Title ([string]$notice.title)
            }
        } finally {
            Remove-Item -LiteralPath $processing -Force -ErrorAction SilentlyContinue
        }
    } catch { Write-Verbose $_.Exception.Message }
}

function Invoke-McpSessionNotice {
    # remote-mcp가 tmp\mcp-session-event.json에 남긴 MCP 연결/해제 이벤트를 읽어
    # 새 seq일 때만 정본 Show-TrayNotice(로그+풍선, Windows 알림음)로 한 번 알린다.
    # tools/call 실행이나 1초 경과 시간 갱신은 이 파일을 쓰지 않아 소리가 나지 않는다.
    try {
        if (-not (Test-Path -LiteralPath $script:mcpSessionEventPath)) { return }
        $raw = Get-Content -LiteralPath $script:mcpSessionEventPath -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json
        $seq = [int64]$raw.seq
        if ($seq -le 0) { return }
        if ($seq -le $script:lastMcpSessionEventSeq) {
            if ($seq -lt $script:lastMcpSessionEventSeq) { $script:lastMcpSessionEventSeq = $seq }
            return
        }
        $script:lastMcpSessionEventSeq = $seq
        $kind = [string]$raw.kind
        $text = ([string]$raw.text).Trim()
        if ($kind -ne 'connected' -and $kind -ne 'disconnected') { return }
        if (-not $text) { return }
        Show-TrayNotice -Text $text -TipIcon 'Info'
    } catch { Write-Verbose $_.Exception.Message }
}

$script:updating = $false

function Show-TrayBusyTip {
    param([string]$Text)
    try {
        $safe = if ($Text.Length -gt 63) { $Text.Substring(0, 63) } else { $Text }
        $icon.Text = $safe
        [System.Windows.Forms.Application]::DoEvents()
    } catch { Write-Verbose $_.Exception.Message }
}

function Get-RestartTaskName {
    if ($script:taskName) { return "$($script:taskName)-restart" }
    return 'silent-hub-restart'
}

function Invoke-HubRelaunch {
    # 재시작 도우미(restart-hub.ps1)는 별도 예약 작업으로 띄운다. 트레이
    # 자신은 예약 작업 Job 안에 있어 CREATE_BREAKAWAY_FROM_JOB이 거부되고
    # (win32=5, 2027-01-02 실측), 자식으로 띄운 도우미는 트레이 종료와
    # 함께 죽어 허브가 돌아오지 않았다. 예약 작업으로 띄운 도우미는
    # 트레이 Job 밖이라 종료 뒤에도 살아 재시작을 끝까지 실행한다.
    # 시작에 실패하면 $false를 돌려 호출부가 트레이를 종료하지 않는다.
    $helper = Join-Path $coreDir 'restart-hub.ps1'
    $restartTask = Get-RestartTaskName
    $logPath = Join-Path $repoRoot 'tmp\logs\tray-events.log'
    try {
        if (-not (Test-Path -LiteralPath $helper)) { throw "restart-hub.ps1 not found: $helper" }
        $actionArgs = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$helper`""
        $existing = Get-ScheduledTask -TaskName $restartTask -ErrorAction SilentlyContinue
        $correct = $existing -and @($existing.Actions).Count -eq 1 -and
            $existing.Actions[0].Execute -eq 'conhost.exe' -and
            $existing.Actions[0].Arguments -eq $actionArgs
        if (-not $correct) {
            $action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument $actionArgs
            $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
            $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew `
                -ExecutionTimeLimit (New-TimeSpan -Minutes 5) `
                -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
            Register-ScheduledTask -TaskName $restartTask -Action $action `
                -Principal $principal -Settings $settings -Force -ErrorAction Stop | Out-Null
        }
        Start-ScheduledTask -TaskName $restartTask -ErrorAction Stop
        Write-LogConsole 'silent-hub' "relaunch helper started via scheduled task $restartTask"
        try { $null = Write-LogfmtFile $logPath 'info' 'relaunch-task-started' @{ task = $restartTask } } catch { $null = $_ }
        return $true
    } catch {
        Write-LogConsole 'silent-hub' "WARN relaunch task failed error=$($_.Exception.Message)"
        try { $null = Write-LogfmtFile $logPath 'error' 'relaunch-task-failed' @{ task = $restartTask; error = $_.Exception.Message } } catch { $null = $_ }
        Show-TrayNotice "재시작을 시작하지 못해 트레이를 종료하지 않았습니다.`n$($_.Exception.Message)" 'Error'
        return $false
    }
}

function Invoke-TraySelfUpdate {
    if ($script:updating) {
        Write-LogConsole 'silent-hub' 'update check already running'
        return
    }
    $script:updating = $true
    $prevTip = $icon.Text
    $restarting = $false
    try {
        Show-TrayBusyTip "$script:appName · 업데이트 확인 중..."
        Write-LogConsole 'silent-hub' 'update check started'
        [System.Windows.Forms.Application]::DoEvents()

        $fetchOut = & git -C $repoRoot fetch origin main 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-TrayError 'update' "git fetch 실패: $((($fetchOut | Out-String).Trim()))"
            return
        }
        $localVer = Get-GitTrayVersion

        # 자동 pull 정본은 safe_pull.py 하나다. 로컬 변경이 있어도 건너뛰지 않고,
        # 겹치지 않으면 그대로 둔 채, 겹치면 보관·복원하며 fast-forward로 당긴다.
        # silent-hub를 건드리지 않는 커밋도 저장소 전체를 최신으로 맞춘다.
        Show-TrayBusyTip "$script:appName · 업데이트 내려받는 중..."
        [System.Windows.Forms.Application]::DoEvents()
        $python = Resolve-PythonExe
        if (-not $python) {
            Show-TrayNotice 'python을 찾지 못해 업데이트를 확인하지 못했습니다.' 'Warning'
            Write-LogConsole 'silent-hub' 'WARN update skipped: python executable not found'
            return
        }
        $safePull = Join-Path $coreDir 'safe_pull.py'
        $pyArgs = @($python.Args) + @($safePull, '--repo', $repoRoot, '--branch', 'main', '--apply')
        $pullOut = & $python.Exe @pyArgs 2>$null
        $pullReport = $null
        try { $pullReport = ($pullOut | Select-Object -Last 1) | ConvertFrom-Json } catch { $pullReport = $null }
        if (-not $pullReport) {
            Show-TrayNotice '자동 pull 결과를 읽지 못했습니다. 수동 확인이 필요합니다.' 'Warning'
            Write-LogConsole 'silent-hub' 'WARN update pull report unreadable'
            return
        }
        if ($pullReport.status -eq 'conflict') {
            Show-TrayNotice "로컬 변경이 새 버전과 충돌해 원래 상태로 되돌렸습니다.`n로컬 변경은 그대로 있습니다." 'Warning'
            Write-LogConsole 'silent-hub' "WARN update conflict overlap=$(@($pullReport.overlap_files).Count)"
            return
        }
        if ($pullReport.status -notin @('updated', 'up_to_date')) {
            Show-TrayNotice "자동 pull을 하지 못했습니다: $($pullReport.status)`n$($pullReport.message)" 'Warning'
            Write-LogConsole 'silent-hub' "WARN update pull status=$($pullReport.status)"
            return
        }
        if ($pullReport.status -eq 'updated') {
            Write-LogConsole 'silent-hub' "update pulled behind=$($pullReport.behind) restored=$($pullReport.restored)"
        }
        $localVer = Get-GitTrayVersion

        if ($script:trayCommit -and $localVer.Commit -and $localVer.Commit -ne $script:trayCommit) {
            $restarting = $true
            Show-TrayBusyTip "$script:appName · 재시작 중..."
            Write-LogConsole 'silent-hub' "restarting for update from=$script:trayVersion to=$($localVer.Label)"
            Clear-HubError -Source 'update' -RepoRoot $repoRoot
            Show-TrayNotice "새 버전 적용을 위해 재시작합니다: $($localVer.Label)" 'Info'
            # Intentionally NOT assigned to Job Object so the relaunch helper survives tray exit.
            if (-not (Invoke-HubRelaunch)) { $restarting = $false; return }
            Close-TuiProcess
            Stop-AdSkipWatcher
            Stop-AutoResumeWatcher
            Stop-MonitorServer
            $icon.Visible = $false
            [System.Windows.Forms.Application]::Exit()
            return
        }

        Clear-HubError -Source 'update' -RepoRoot $repoRoot
        Write-LogConsole 'silent-hub' "update check: up to date ($script:trayVersion)"
    } finally {
        $script:updating = $false
        if (-not $restarting) {
            Show-TrayBusyTip $prevTip
        }
    }
}

$script:tuiProcs = @()

function Initialize-TuiWindowApi {
    # TUI 콘솔 창의 복원·중앙 배치·포커스 이동(Show-TuiWindow, Set-TuiWindowCentered,
    # Invoke-TuiWindowForeground)과 창 진단(Get-TuiProcessWindowInfo)이 함께 쓰는 user32/win32 선언이다.
    # 타입은 프로세스당 한 번만 정의한다.
    if ('SilentHub.TuiWindow' -as [type]) { return }
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
using System.Text;
namespace SilentHub {
    public static class TuiWindow {
        [StructLayout(LayoutKind.Sequential)]
        public struct RECT { public int Left; public int Top; public int Right; public int Bottom; }
        [StructLayout(LayoutKind.Sequential)]
        public struct POINT { public int X; public int Y; }
        [StructLayout(LayoutKind.Sequential)]
        public struct MONITORINFO { public int cbSize; public RECT rcMonitor; public RECT rcWork; public uint dwFlags; }
        public const uint MONITOR_DEFAULTTOPRIMARY = 1;
        public const uint MONITOR_DEFAULTTONEAREST = 2;
        public delegate bool EnumWindowsCallback(IntPtr hWnd, IntPtr lParam);
        [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
        [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
        // headless-ok: user double-click on the tray icon focuses the existing TUI console
        [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
        // headless-ok: foreground-lock fallback for the same tray TUI focus
        [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
        [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint processId);
        [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint idAttach, uint idAttachTo, bool fAttach);
        [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
        [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
        [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr after, int x, int y, int w, int ht, uint flags);
        [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr hWnd);
        [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
        [DllImport("user32.dll")] public static extern IntPtr MonitorFromPoint(POINT pt, uint flags);
        [DllImport("user32.dll")] public static extern IntPtr MonitorFromWindow(IntPtr hWnd, uint flags);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern bool GetMonitorInfoW(IntPtr hMonitor, ref MONITORINFO info);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetClassNameW(IntPtr hWnd, StringBuilder name, int maxCount);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowTextW(IntPtr hWnd, StringBuilder text, int maxCount);
        [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsCallback callback, IntPtr lParam);

        // Windows Terminal이 호스팅한 TUI처럼 MainWindowHandle이 0이면 프로세스 소유 창
        // (숨은 PseudoConsoleWindow 포함)을 찾아 진단용 클래스·제목·좌표를 남길 수 있게 한다.
        public static IntPtr FindProcessWindow(int processId) {
            IntPtr visible = IntPtr.Zero;
            IntPtr hidden = IntPtr.Zero;
            EnumWindows(delegate(IntPtr hWnd, IntPtr lParam) {
                uint owner;
                GetWindowThreadProcessId(hWnd, out owner);
                if (owner != (uint)processId) { return true; }
                if (IsWindowVisible(hWnd)) { visible = hWnd; return false; }
                if (hidden == IntPtr.Zero) { hidden = hWnd; }
                return true;
            }, IntPtr.Zero);
            return visible != IntPtr.Zero ? visible : hidden;
        }
    }
}
"@
}

function Write-TuiEvent {
    # TUI 창 싱글톤 이벤트(tui-center·tui-center-skip·tui-focus·tui-handle-zero)를
    # tmp\logs\tray-events.log(logfmt 정본)에 남긴다. 예약 작업 트레이는 conhost --headless라
    # Write-LogConsole의 표준 출력이 파일로 남지 않으므로 실기 확인 때는 이 기록이 단서다.
    param(
        [Parameter(Mandatory = $true)][string]$Level,
        [Parameter(Mandatory = $true)][string]$EventName,
        [string]$Hwnd = '-',
        [string]$ProcessId = '-',
        [string]$Before = '-',
        [string]$After = '-',
        [string]$WorkArea = '-',
        [string]$Reason = '',
        [string]$Process = '-',
        [string]$WindowClass = '-',
        [string]$WindowTitle = '-',
        [string]$Visible = 'false',
        [string]$Offset = '-',
        [string]$ProbeHwnd = '-'
    )
    try {
        $fields = [ordered]@{
            hwnd = $Hwnd
            pid = $ProcessId
            before = $Before
            after = $After
            work_area = $WorkArea
            reason = $Reason
            process = $Process
            window_class = $WindowClass
            window_title = $WindowTitle
            visible = $Visible
            offset = $Offset
            probe_hwnd = $ProbeHwnd
        }
        $trayLog = Join-Path $repoRoot 'tmp\logs\tray-events.log'
        Write-LogfmtFile $trayLog $Level $EventName $fields
    } catch {
        Write-LogConsole 'silent-hub' "WARN tui event log failed event=$EventName error=$($_.Exception.Message)"
    }
}

function Get-TuiWindowRectInfo {
    # GetWindowRect 결과를 좌표·크기와 logfmt용 "left,top,right,bottom" 문자열로 돌려준다.
    param([IntPtr]$Hwnd)
    if ($Hwnd -eq [IntPtr]::Zero) { return $null }
    $rect = New-Object SilentHub.TuiWindow+RECT
    if (-not [SilentHub.TuiWindow]::GetWindowRect($Hwnd, [ref]$rect)) { return $null }
    return [pscustomobject]@{
        Left = [int]$rect.Left
        Top = [int]$rect.Top
        Right = [int]$rect.Right
        Bottom = [int]$rect.Bottom
        Width = [int]($rect.Right - $rect.Left)
        Height = [int]($rect.Bottom - $rect.Top)
        Text = "$($rect.Left),$($rect.Top),$($rect.Right),$($rect.Bottom)"
    }
}

function Get-TuiPrimaryWorkArea {
    # 1번(주) 모니터의 작업 영역(rcWork, 작업 표시줄 제외)을 Win32 GetMonitorInfoW로 읽는다.
    # MonitorFromPoint({0,0}, MONITOR_DEFAULTTOPRIMARY)은 점을 무시하고 주 모니터를 돌려주며,
    # rcWork는 GetWindowRect·SetWindowPos와 같은 좌표계라 DPI 배율이 다른 모니터 구성에서도
    # 중앙 계산이 어긋나지 않는다. Win32 호출이 실패할 때만 WinForms WorkingArea로 폴백한다.
    Initialize-TuiWindowApi
    $point = New-Object SilentHub.TuiWindow+POINT
    $point.X = 0
    $point.Y = 0
    $monitor = [SilentHub.TuiWindow]::MonitorFromPoint($point, [SilentHub.TuiWindow]::MONITOR_DEFAULTTOPRIMARY)
    if ($monitor -ne [IntPtr]::Zero) {
        $info = New-Object SilentHub.TuiWindow+MONITORINFO
        $info.cbSize = [System.Runtime.InteropServices.Marshal]::SizeOf([type][SilentHub.TuiWindow+MONITORINFO])
        if ([SilentHub.TuiWindow]::GetMonitorInfoW($monitor, [ref]$info)) {
            $work = $info.rcWork
            return [pscustomobject]@{
                Monitor = $monitor
                Source = 'GetMonitorInfoW'
                Left = [int]$work.Left
                Top = [int]$work.Top
                Width = [int]($work.Right - $work.Left)
                Height = [int]($work.Bottom - $work.Top)
                Right = [int]$work.Right
                Bottom = [int]$work.Bottom
            }
        }
    }
    $fallback = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
    return [pscustomobject]@{
        Monitor = [IntPtr]::Zero
        Source = 'WinForms'
        Left = [int]$fallback.X
        Top = [int]$fallback.Y
        Width = [int]$fallback.Width
        Height = [int]$fallback.Height
        Right = [int]($fallback.X + $fallback.Width)
        Bottom = [int]($fallback.Y + $fallback.Height)
    }
}

function Get-TuiProcessWindowInfo {
    # 프로세스의 창 진단 정보(핸들·클래스·제목·표시 여부·사각형). MainWindowHandle이 0이거나
    # 숨은 콘솔(Windows Terminal 호스팅의 PseudoConsoleWindow 등)일 때 원인을 로그로 남기려고 쓴다.
    param([System.Diagnostics.Process]$Proc, [IntPtr]$Hwnd = [IntPtr]::Zero)
    $info = [pscustomobject]@{ Hwnd = [IntPtr]::Zero; Class = '-'; Title = '-'; Visible = $false; Rect = '-' }
    $target = $Hwnd
    if ($target -eq [IntPtr]::Zero -and $null -ne $Proc) {
        $target = [SilentHub.TuiWindow]::FindProcessWindow($Proc.Id)
    }
    if ($target -eq [IntPtr]::Zero) { return $info }
    $info.Hwnd = $target
    $cls = New-Object System.Text.StringBuilder
    [void]$cls.EnsureCapacity(256)
    [void][SilentHub.TuiWindow]::GetClassNameW($target, $cls, $cls.Capacity)
    $title = New-Object System.Text.StringBuilder
    [void]$title.EnsureCapacity(256)
    [void][SilentHub.TuiWindow]::GetWindowTextW($target, $title, $title.Capacity)
    if ($cls.Length -gt 0) { $info.Class = $cls.ToString() }
    if ($title.Length -gt 0) { $info.Title = $title.ToString() }
    $info.Visible = [SilentHub.TuiWindow]::IsWindowVisible($target)
    $rectInfo = Get-TuiWindowRectInfo -Hwnd $target
    if ($null -ne $rectInfo) { $info.Rect = $rectInfo.Text }
    return $info
}

function Set-TuiWindowCentered {
    # TUI 콘솔 창을 1번 메인모니터 작업 영역(rcWork) 정중앙에 놓는다.
    # 새로 연 창(-Proc: 핸들이 붙을 때까지 기다림)과 이미 떠 있는 창(-Hwnd) 모두 같은 계산을 쓴다.
    # 작업 영역은 Win32 MonitorFromPoint+GetMonitorInfoW의 rcWork(GetWindowRect·SetWindowPos와 같은
    # 좌표계)를 쓴다. 이동 뒤 GetWindowRect로 실제 결과를 다시 확인하고 2px 넘게 어긋나면 한 번 더 보정한다.
    # 최대화된 창이 다른 모니터에 있으면 SW_RESTORE(9)로 복원해 1번 모니터 중앙으로 옮기고,
    # 이미 1번 모니터에서 최대화된 창만 옮기지 않고 건너뛴다.
    [CmdletBinding(SupportsShouldProcess = $true)]
    param([System.Diagnostics.Process]$Proc, [IntPtr]$Hwnd = [IntPtr]::Zero, [int]$TimeoutMs = 3000)
    try {
        if ($null -eq $Proc -and $Hwnd -eq [IntPtr]::Zero) { return }
        $label = if ($null -ne $Proc) { "pid=$($Proc.Id)" } else { "hwnd=$Hwnd" }
        if (-not $PSCmdlet.ShouldProcess($label, 'Center TUI console window')) { return }
        Initialize-TuiWindowApi
        $procName = if ($null -ne $Proc) { $Proc.ProcessName } else { '-' }
        $pidText = if ($null -ne $Proc) { [string]$Proc.Id } else { '-' }
        $workArea = Get-TuiPrimaryWorkArea
        $workText = "$($workArea.Left),$($workArea.Top),$($workArea.Right),$($workArea.Bottom)"
        if ($Hwnd -eq [IntPtr]::Zero) {
            $deadline = [DateTime]::UtcNow.AddMilliseconds($TimeoutMs)
            while ([DateTime]::UtcNow -lt $deadline) {
                if ($Proc.HasExited) { return }
                $Proc.Refresh()
                $Hwnd = $Proc.MainWindowHandle
                if ($Hwnd -ne [IntPtr]::Zero) { break }
                Start-Sleep -Milliseconds 100
            }
        }
        if ($Hwnd -eq [IntPtr]::Zero) {
            Write-TuiEvent -Level 'warn' -EventName 'tui-handle-zero' -ProcessId $pidText -WorkArea $workText -Reason 'handle-zero-timeout' -Process $procName
            return
        }
        $hwndText = [string]$Hwnd
        $rectBefore = Get-TuiWindowRectInfo -Hwnd $Hwnd
        $beforeText = if ($null -ne $rectBefore) { $rectBefore.Text } else { '-' }
        $reason = 'centered'
        if ([SilentHub.TuiWindow]::IsZoomed($Hwnd)) {
            $winMonitor = [SilentHub.TuiWindow]::MonitorFromWindow($Hwnd, [SilentHub.TuiWindow]::MONITOR_DEFAULTTONEAREST)
            if ($workArea.Monitor -ne [IntPtr]::Zero -and $winMonitor -eq $workArea.Monitor) {
                # 이미 1번 모니터에서 최대화: 최대화 크기·상태를 그대로 두고 앞으로만 가져온다.
                Write-LogConsole 'silent-hub' "tui center skipped (maximized) $label"
                Write-TuiEvent -Level 'info' -EventName 'tui-center-skip' -Hwnd $hwndText -ProcessId $pidText -Before $beforeText -WorkArea $workText -Reason 'maximized-primary' -Process $procName
                return
            }
            # 다른 모니터에서 최대화: 그 모니터 기준 크기를 1번 모니터로 옮기면 넘치므로
            # SW_RESTORE(9)로 복원한 뒤 1번 모니터 중앙으로 옮긴다.
            [void][SilentHub.TuiWindow]::ShowWindow($Hwnd, 9)
            $zoomDeadline = [DateTime]::UtcNow.AddMilliseconds(500)
            while ([SilentHub.TuiWindow]::IsZoomed($Hwnd) -and [DateTime]::UtcNow -lt $zoomDeadline) {
                Start-Sleep -Milliseconds 50
            }
            $reason = 'maximized-other-monitor'
            $rectBefore = Get-TuiWindowRectInfo -Hwnd $Hwnd
            $beforeText = if ($null -ne $rectBefore) { $rectBefore.Text } else { '-' }
        }
        $rect = New-Object SilentHub.TuiWindow+RECT
        if (-not [SilentHub.TuiWindow]::GetWindowRect($Hwnd, [ref]$rect)) {
            Write-TuiEvent -Level 'warn' -EventName 'tui-center-skip' -Hwnd $hwndText -ProcessId $pidText -Before $beforeText -WorkArea $workText -Reason 'get-window-rect-failed' -Process $procName
            return
        }
        $winW = [int]($rect.Right - $rect.Left)
        $winH = [int]($rect.Bottom - $rect.Top)
        if ($winW -le 0 -or $winH -le 0) {
            Write-TuiEvent -Level 'warn' -EventName 'tui-center-skip' -Hwnd $hwndText -ProcessId $pidText -Before $beforeText -WorkArea $workText -Reason 'empty-window-rect' -Process $procName
            return
        }
        $x = [int]$workArea.Left + [Math]::Max(0, [int](($workArea.Width - $winW) / 2))
        $y = [int]$workArea.Top + [Math]::Max(0, [int](($workArea.Height - $winH) / 2))
        # SWP_NOZORDER 0x0004 | SWP_NOACTIVATE 0x0010
        $moveOk = [SilentHub.TuiWindow]::SetWindowPos($Hwnd, [IntPtr]::Zero, $x, $y, $winW, $winH, 0x0014)
        $actual = Get-TuiWindowRectInfo -Hwnd $Hwnd
        $offTarget = ($null -eq $actual) -or ([Math]::Abs($actual.Left - $x) -gt 2) -or ([Math]::Abs($actual.Top - $y) -gt 2)
        if ($offTarget -or (-not $moveOk)) {
            # GetWindowRect로 다시 확인한 결과가 2px 넘게 어긋나면 현재 크기로 한 번만 재보정한다.
            if ($null -ne $actual -and $actual.Width -gt 0 -and $actual.Height -gt 0) {
                $winW = $actual.Width
                $winH = $actual.Height
                $x = [int]$workArea.Left + [Math]::Max(0, [int](($workArea.Width - $winW) / 2))
                $y = [int]$workArea.Top + [Math]::Max(0, [int](($workArea.Height - $winH) / 2))
                # SWP_NOZORDER 0x0004 | SWP_NOACTIVATE 0x0010
                $moveOk = [SilentHub.TuiWindow]::SetWindowPos($Hwnd, [IntPtr]::Zero, $x, $y, $winW, $winH, 0x0014)
            }
            $actual = Get-TuiWindowRectInfo -Hwnd $Hwnd
        }
        $afterText = if ($null -ne $actual) { $actual.Text } else { '-' }
        $offsetText = if ($null -ne $actual) { "$($actual.Left - $x),$($actual.Top - $y)" } else { '-' }
        $afterOffTarget = ($null -eq $actual) -or ([Math]::Abs($actual.Left - $x) -gt 2) -or ([Math]::Abs($actual.Top - $y) -gt 2)
        if ($afterOffTarget -or (-not $moveOk)) {
            $failReason = if (-not $moveOk) { 'setwindowpos-failed' } else { 'move-offset' }
            Write-LogConsole 'silent-hub' "WARN tui center off-target $label expected=$x,$y after=$afterText offset=$offsetText"
            Write-TuiEvent -Level 'warn' -EventName 'tui-center' -Hwnd $hwndText -ProcessId $pidText -Before $beforeText -After $afterText -WorkArea $workText -Reason $failReason -Process $procName -Visible 'true' -Offset $offsetText
            return
        }
        Write-LogConsole 'silent-hub' "tui centered $label at=$x,$y size=${winW}x${winH}"
        Write-TuiEvent -Level 'info' -EventName 'tui-center' -Hwnd $hwndText -ProcessId $pidText -Before $beforeText -After $afterText -WorkArea $workText -Reason $reason -Process $procName -Visible 'true' -Offset $offsetText
    } catch { Write-TrayError 'tui-center' $_ }
}

function Invoke-TuiWindowForeground {
    # 이미 떠 있는 TUI 콘솔에 키보드 포커스를 준다. SetForegroundWindow는 다른 프로세스가
    # 포그라운드를 쥐고 있으면 Windows 포그라운드 락 때문에 조용히 실패할 수 있어,
    # 그때는 포그라운드 스레드 입력 큐에 AttachThreadInput(Alt 키 주입 없음)한 뒤
    # BringWindowToTop + SetForegroundWindow를 다시 시도하고 분리한다.
    # 창을 앞으로 가져왔으면 $true, 끝내 실패하면 $false를 돌려 호출자가 실패 로그를 남긴다.
    param([IntPtr]$Hwnd)
    try {
        # headless-ok: user double-click on the tray icon focuses the existing TUI console
        if ([SilentHub.TuiWindow]::SetForegroundWindow($Hwnd)) { return $true }
        $fg = [SilentHub.TuiWindow]::GetForegroundWindow()
        [uint32]$fgPid = 0
        $fgThread = if ($fg -ne [IntPtr]::Zero) { [SilentHub.TuiWindow]::GetWindowThreadProcessId($fg, [ref]$fgPid) } else { [uint32]0 }
        $thisThread = [SilentHub.TuiWindow]::GetCurrentThreadId()
        $attached = $false
        if ($fgThread -ne 0 -and $fgThread -ne $thisThread) {
            $attached = [SilentHub.TuiWindow]::AttachThreadInput($thisThread, $fgThread, $true)
        }
        try {
            # headless-ok: user double-click on the tray icon focuses the existing TUI console
            [void][SilentHub.TuiWindow]::BringWindowToTop($Hwnd)
            # headless-ok: user double-click on the tray icon focuses the existing TUI console
            if ([SilentHub.TuiWindow]::SetForegroundWindow($Hwnd)) { return $true }
        } finally {
            if ($attached) { [void][SilentHub.TuiWindow]::AttachThreadInput($thisThread, $fgThread, $false) }
        }
        return $false
    } catch {
        Write-TrayError 'tui-focus' $_
        return $false
    }
}

function Show-TuiWindow {
    # Bring an existing TUI console to the front on the primary monitor:
    # SW_RESTORE (9) un-minimizes it, Set-TuiWindowCentered moves it to the primary
    # monitor rcWork center (GetMonitorInfoW, same coordinate space as GetWindowRect/
    # SetWindowPos; a maximized window on another monitor is restored first, one already
    # maximized on the primary is left as it is), then Invoke-TuiWindowForeground gives
    # it keyboard focus. Outcomes also go to tmp\logs\tray-events.log as logfmt
    # (tui-focus, tui-handle-zero, tui-center, tui-center-skip) because a headless
    # conhost tray has no console log file.
    param([System.Diagnostics.Process]$Proc)
    try {
        $Proc.Refresh()
        $hwnd = $Proc.MainWindowHandle
        $pidText = [string]$Proc.Id
        $procName = $Proc.ProcessName
        Initialize-TuiWindowApi
        $workArea = Get-TuiPrimaryWorkArea
        $workText = "$($workArea.Left),$($workArea.Top),$($workArea.Right),$($workArea.Bottom)"
        if ($hwnd -eq [IntPtr]::Zero) {
            # Hidden or just-starting console: never spawn a duplicate, only log.
            # MainWindowHandle이 0이면 프로세스 소유 창(숨은 PseudoConsoleWindow 포함)을 찾아
            # 프로세스명·핸들값·클래스·좌표를 진단 로그에 남긴다(Windows Terminal 호스팅 진단).
            $diag = Get-TuiProcessWindowInfo -Proc $Proc -Hwnd $hwnd
            $diagVisible = if ($diag.Visible) { 'true' } else { 'false' }
            $probeText = if ($diag.Hwnd -ne [IntPtr]::Zero) { [string]$diag.Hwnd } else { '-' }
            Write-LogConsole 'silent-hub' "tui alive but window handle is 0, skip relaunch pid=$($Proc.Id)"
            Write-TuiEvent -Level 'warn' -EventName 'tui-handle-zero' -ProcessId $pidText -Before $diag.Rect -WorkArea $workText -Reason 'main-window-handle-zero' -Process $procName -WindowClass $diag.Class -WindowTitle $diag.Title -Visible $diagVisible -ProbeHwnd $probeText
            return
        }
        $winInfo = Get-TuiProcessWindowInfo -Proc $Proc -Hwnd $hwnd
        if ((-not $winInfo.Visible) -or ($winInfo.Class -eq 'PseudoConsoleWindow')) {
            # Windows Terminal이 호스팅한 숨은 콘솔(PseudoConsoleWindow)처럼 화면에 보이지 않는
            # 창은 옮겨도 사용자에게 보이지 않으므로 중앙 이동을 건너뛰고 진단 정보만 남긴다.
            Write-LogConsole 'silent-hub' "tui center skipped (hidden console) pid=$($Proc.Id)"
            Write-TuiEvent -Level 'warn' -EventName 'tui-center-skip' -Hwnd ([string]$hwnd) -ProcessId $pidText -Before $winInfo.Rect -WorkArea $workText -Reason 'hidden-console' -Process $procName -WindowClass $winInfo.Class -WindowTitle $winInfo.Title -Visible 'false'
            return
        }
        # SW_RESTORE (9) restores a minimized window synchronously; wait briefly until
        # IsIconic clears so the center calculation reads the restored window rect.
        if ([SilentHub.TuiWindow]::IsIconic($hwnd)) {
            [void][SilentHub.TuiWindow]::ShowWindow($hwnd, 9)
            $restoreDeadline = [DateTime]::UtcNow.AddMilliseconds(500)
            while ([SilentHub.TuiWindow]::IsIconic($hwnd) -and [DateTime]::UtcNow -lt $restoreDeadline) {
                Start-Sleep -Milliseconds 50
            }
        }
        Set-TuiWindowCentered -Hwnd $hwnd -Proc $Proc
        $rectBefore = Get-TuiWindowRectInfo -Hwnd $hwnd
        $beforeText = if ($null -ne $rectBefore) { $rectBefore.Text } else { '-' }
        if (Invoke-TuiWindowForeground -Hwnd $hwnd) {
            Write-LogConsole 'silent-hub' "tui focused pid=$($Proc.Id)"
            $rectAfter = Get-TuiWindowRectInfo -Hwnd $hwnd
            $afterText = if ($null -ne $rectAfter) { $rectAfter.Text } else { '-' }
            Write-TuiEvent -Level 'info' -EventName 'tui-focus' -Hwnd ([string]$hwnd) -ProcessId $pidText -Before $beforeText -After $afterText -WorkArea $workText -Reason 'focused' -Process $procName -WindowClass $winInfo.Class -WindowTitle $winInfo.Title -Visible 'true'
        } else {
            Write-LogConsole 'silent-hub' "WARN tui focus failed pid=$($Proc.Id)"
            Write-TuiEvent -Level 'warn' -EventName 'tui-focus' -Hwnd ([string]$hwnd) -ProcessId $pidText -Before $beforeText -After $beforeText -WorkArea $workText -Reason 'focus-failed' -Process $procName -WindowClass $winInfo.Class -WindowTitle $winInfo.Title -Visible 'true'
        }
    } catch { Write-TrayError 'tui-focus' $_ }
}

function Close-TuiProcess {
    foreach ($p in $script:tuiProcs) {
        try {
            if ($null -ne $p -and -not $p.HasExited) {
                # /T also kills the python tui.py child running inside the console wrapper.
                & taskkill.exe /PID $p.Id /T /F 2>$null | Out-Null
            }
        } catch { Write-Verbose $_.Exception.Message }
    }
    $script:tuiProcs = @()
    # Also stop any manually started tui.py under this repo folder (python child and console wrapper).
    try {
        Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe' OR Name='powershell.exe'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -like '*silent-hub*tui.py*' } |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    } catch { Write-Verbose $_.Exception.Message }
}

function Open-Tui {
    try {
        # Drop dead handles first so a closed TUI window does not block a new one.
        $script:tuiProcs = @($script:tuiProcs | Where-Object { $null -ne $_ -and -not $_.HasExited })
        if ($script:tuiProcs.Count -gt 0) {
            # Singleton: focus the existing TUI instead of opening a second console.
            Show-TuiWindow -Proc $script:tuiProcs[0]
            return
        }
        $python = Resolve-PythonExe
        if (-not $python) {
            Write-LogConsole 'silent-hub' 'WARN python executable not found, TUI not started'
            return
        }
        $tuiScript = Join-Path $coreDir 'tui.py'
        $commandParts = @("& '$($python.Exe)'")
        foreach ($prefixArg in @($python.Args)) { $commandParts += "'$prefixArg'" }
        $commandParts += "'$tuiScript'"
        # headless-ok: user-clicked console
        $proc = Start-Process powershell.exe -PassThru -ArgumentList '-NoProfile', '-Command', ($commandParts -join ' ')
        if ($null -ne $proc) {
            $script:tuiProcs += $proc
            # Job Object: closing the tray (even crash/force kill) closes the TUI tree too.
            Register-ChildProcess -Proc $proc -Label 'tui'
            Write-LogConsole 'silent-hub' "tui started pid=$($proc.Id)"
            # 새 TUI 창을 1번 메인 모니터 작업 영역(rcWork) 정중앙에 배치한다.
            Set-TuiWindowCentered -Proc $proc
        }
    } catch { Write-TrayError 'tui' $_ }
}

$icon.Add_DoubleClick({ Open-Tui })

$bootVer = Get-GitTrayVersion
$script:trayVersion = $bootVer.Label
$script:trayCommit = $bootVer.Commit

Start-MonitorServer
Invoke-ModuleEnsure
$bootCfg = Get-TrayConfig
if ($null -ne $bootCfg -and $null -ne $bootCfg.youtube -and $null -ne $bootCfg.youtube.adSkip -and $bootCfg.youtube.adSkip.enabled) {
    Start-AdSkipWatcher
}
if ($null -ne $bootCfg -and $null -ne $bootCfg.youtube -and (Test-YouTubeAutoResumeEnabled $bootCfg.youtube)) {
    Start-AutoResumeWatcher
}
function Get-LayoutFixBusyIcon {
    # DeepSkyBlue dot + white badge is not used by service (gray/lime/orange/red)
    # or SSH badge (blue/red/gray) states, so the busy icon is visibly distinct.
    return (Get-DotIcon ([System.Drawing.Color]::DeepSkyBlue) ([System.Drawing.Color]::White))
}

function Format-LayoutFixMenuText {
    $frames = $script:layoutFixSpinnerFrames
    $spin = $frames[$script:layoutFixFrame % $frames.Length]
    return "$spin 레이아웃 정렬 중..."
}

function Set-LayoutFixMenuItem {
    # Tray menu label/enabled state only (no system change, no ShouldProcess prompt).
    [Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSUseShouldProcessForStateChangingFunctions', '', Justification = 'Tray menu item text and enabled state only')]
    param([string]$Text, [bool]$Enabled)
    try {
        $item = $script:layoutFixItem
        if ($null -eq $item -or $item.IsDisposed) { return }
        if ($item.Text -ne $Text) { $item.Text = $Text }
        if ($item.Enabled -ne $Enabled) { $item.Enabled = $Enabled }
    } catch { Write-Verbose $_.Exception.Message }
}

function Clear-LayoutFixTimer {
    try {
        if ($null -ne $script:layoutFixTimer) {
            $script:layoutFixTimer.Stop()
            $script:layoutFixTimer.Dispose()
        }
    } catch { Write-Verbose $_.Exception.Message }
    $script:layoutFixTimer = $null
}

function Invoke-LayoutFixFinish {
    # Single completion path (normal exit, watchdog timeout, polling error):
    # measure, re-apply saved rects, log, notify only on failure, then always
    # restore running state, menu item, tray icon and tooltip in finally.
    param([int]$ExitCode = -1, [bool]$TimedOut = $false)
    $proc = $script:layoutFixProc
    $cliSw = $script:layoutFixCliWatch
    $totalSw = $script:layoutFixStarted
    $wsName = $script:layoutFixWorkspace
    $cliMs = if ($null -ne $cliSw) { [int][Math]::Round($cliSw.Elapsed.TotalMilliseconds) } else { 0 }
    $totalMs = if ($null -ne $totalSw) { [int][Math]::Round($totalSw.Elapsed.TotalMilliseconds) } else { 0 }
    $correctMs = 0
    $corrected = 0
    $skipped = 0
    $missing = 0
    $recorrected = 0
    $adjustErr = $null
    try {
        if ($TimedOut -and $null -ne $proc) {
            try { if (-not $proc.HasExited) { $proc.Kill() } } catch { $null = $_ }
        }
        if ($null -ne $proc) {
            try { $proc.Dispose() } catch { $null = $_ }
        }
        $script:layoutFixProc = $null
        if (-not $TimedOut) {
            # Cross-DPI moves make Windows rescale the window after Workspaces sets it.
            $correctSw = [System.Diagnostics.Stopwatch]::StartNew()
            try {
                $adjust = Sync-LayoutFixWindow -Workspace $wsName
                if ($null -ne $adjust) {
                    $corrected = [int]$adjust.Corrected
                    $skipped = [int]$adjust.Skipped
                    $missing = [int]$adjust.Missing
                    $recorrected = [int]$adjust.Recorrected
                    if ($adjust.Errors.Count -gt 0) { $adjustErr = ($adjust.Errors -join '; ') }
                }
            } catch { $adjustErr = (($_.Exception.Message) -replace '[\r\n]+', ' ') }
            $correctSw.Stop()
            $correctMs = [int][Math]::Round($correctSw.Elapsed.TotalMilliseconds)
        }
        $outcome = if ($TimedOut) {
            [pscustomobject]@{ Ok = $false; TipIcon = 'Warning'; Text = "레이아웃 정렬 응답이 없어 중단했습니다 ($([int]($script:layoutFixWatchdogMs / 1000))초)." }
        } else {
            Get-LayoutFixOutcome -ExitCode $ExitCode
        }
        $logPath = Join-Path $repoRoot 'tmp\logs\tray-events.log'
        $doneFields = @{
            workspace = $wsName
            exit_code = $ExitCode
            cli_ms = $cliMs
            correct_ms = $correctMs
            total_ms = $totalMs
            corrected = $corrected
            skipped = $skipped
            missing = $missing
            recorrected = $recorrected
        }
        if ($TimedOut) { $doneFields['timed_out'] = 1 }
        if ($adjustErr) { $doneFields['correct_error'] = 1 }
        try { $null = Write-LogfmtFile $logPath 'info' 'layout-fix-done' $doneFields } catch { $null = $_ }
        Write-LogConsole 'silent-hub' "layout-fix done workspace=$wsName exit_code=$ExitCode cli_ms=$cliMs correct_ms=$correctMs total_ms=$totalMs corrected=$corrected skipped=$skipped missing=$missing recorrected=$recorrected timed_out=$([int]$TimedOut)"
        if (-not $outcome.Ok) {
            # Failure notice (one of the only two balloon cases): code-specific wording.
            $elapsedSec = [Math]::Round($totalMs / 1000.0, 1)
            $noticeText = "$($outcome.Text) ($wsName, ${elapsedSec}초)"
            if ($adjustErr) { $noticeText = "$noticeText`n창 크기 보정 오류: $adjustErr" }
            Show-TrayNotice -Text $noticeText -TipIcon $outcome.TipIcon
        } elseif ($adjustErr) {
            Show-TrayNotice -Text "레이아웃은 맞췄지만 창 크기 보정에 문제가 있었습니다: $adjustErr" -TipIcon 'Warning'
        }
    } finally {
        Clear-LayoutFixTimer
        $script:layoutFixRunning = $false
        $script:layoutFixProc = $null
        $script:layoutFixStarted = $null
        $script:layoutFixCliWatch = $null
        $script:layoutFixSlowNoticeShown = $false
        Set-LayoutFixMenuItem -Text '🧩 레이아웃 바로잡기 (Ctrl+Alt+W)' -Enabled $true
        try { Sync-TrayIcon } catch { Write-Verbose $_.Exception.Message }
    }
}

function Invoke-LayoutFixTick {
    try {
        $proc = $script:layoutFixProc
        if ($null -eq $proc) { Clear-LayoutFixTimer; return }
        $script:layoutFixFrame++
        if ($proc.HasExited) {
            Invoke-LayoutFixFinish -ExitCode $proc.ExitCode -TimedOut $false
            return
        }
        $totalMs = if ($null -ne $script:layoutFixStarted) { [int]$script:layoutFixStarted.ElapsedMilliseconds } else { 0 }
        if ($totalMs -ge $script:layoutFixWatchdogMs) {
            Write-LogConsole 'silent-hub' "layout-fix watchdog expired after ${totalMs}ms pid=$($proc.Id)"
            Invoke-LayoutFixFinish -ExitCode -1 -TimedOut $true
            return
        }
        # Second of the two balloon cases: only when the run is taking 3s or more.
        if (-not $script:layoutFixSlowNoticeShown -and $totalMs -ge $script:layoutFixSlowNoticeMs) {
            $script:layoutFixSlowNoticeShown = $true
            Show-TrayNotice -Text "레이아웃 정렬 중... ($($script:layoutFixWorkspace))" -TipIcon 'Info'
        }
        $spinText = Format-LayoutFixMenuText
        Set-LayoutFixMenuItem -Text $spinText -Enabled $false
        $tipText = "$script:appName · $spinText"
        if ($tipText.Length -gt 63) { $tipText = $tipText.Substring(0, 63) }
        if ($icon.Text -ne $tipText) { $icon.Text = $tipText }
    } catch {
        Write-Verbose $_.Exception.Message
        if ($script:layoutFixRunning) {
            try { Invoke-LayoutFixFinish -ExitCode -1 -TimedOut $true } catch { Write-TrayError 'layout-fix' $_ }
        } else {
            Write-TrayError 'layout-fix' $_
        }
    }
}

function Invoke-LayoutFix {
    # PowerToys Workspaces: put the work-set windows back in place.
    # Runs WorkspacesCLI directly from the tray (no child PowerShell/conhost),
    # polls it on the 100ms UI timer with an icon/tooltip/menu spinner, and
    # re-applies saved rects after exit. Already-running apps are moved.
    if ($script:layoutFixRunning) {
        try {
            $skipLogPath = Join-Path $repoRoot 'tmp\logs\tray-events.log'
            $null = Write-LogfmtFile $skipLogPath 'info' 'layout-fix-skip' @{ reason = 'already-running' }
        } catch { $null = $_ }
        Write-LogConsole 'silent-hub' 'layout-fix skip reason=already-running'
        return
    }
    try {
        $cfg = Get-TrayConfig
        $wsName = 'work-set'
        if ($null -ne $cfg -and $null -ne $cfg.layoutFix -and $cfg.layoutFix.workspace) { $wsName = [string]$cfg.layoutFix.workspace }
        $cli = Get-LayoutFixCliPath
        if (-not $cli) { Write-TrayError 'layout-fix' 'PowerToys WorkspacesCLI를 찾지 못했습니다.'; return }
        # No stdout/stderr redirect: nothing can fill a pipe and deadlock the CLI.
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $cli
        $psi.Arguments = "launch --name `"$($wsName -replace '"', '')`" --timeout 60"
        $psi.UseShellExecute = $false
        $psi.CreateNoWindow = $true
        $proc = [System.Diagnostics.Process]::Start($psi)
        if ($null -eq $proc) { Write-TrayError 'layout-fix' 'PowerToys WorkspacesCLI를 시작하지 못했습니다.'; return }
        $script:layoutFixRunning = $true
        $script:layoutFixProc = $proc
        $script:layoutFixWorkspace = $wsName
        $script:layoutFixFrame = 0
        $script:layoutFixSlowNoticeShown = $false
        $script:layoutFixStarted = [System.Diagnostics.Stopwatch]::StartNew()
        $script:layoutFixCliWatch = [System.Diagnostics.Stopwatch]::StartNew()
        $startFields = @{ workspace = $wsName; pid = $proc.Id }
        try {
            $startLogPath = Join-Path $repoRoot 'tmp\logs\tray-events.log'
            $null = Write-LogfmtFile $startLogPath 'info' 'layout-fix-start' $startFields
        } catch { $null = $_ }
        Write-LogConsole 'silent-hub' "layout-fix started workspace=$wsName pid=$($proc.Id)"
        # Immediate always-on feedback: busy icon + tooltip + disabled spinner menu
        # item. No start/success balloon (a 1-2s job would spam 5s balloons).
        $icon.Icon = Get-LayoutFixBusyIcon
        $spinText = Format-LayoutFixMenuText
        Set-LayoutFixMenuItem -Text $spinText -Enabled $false
        Show-TrayBusyTip "$script:appName · $spinText"
        Clear-LayoutFixTimer
        $layoutTimer = New-Object System.Windows.Forms.Timer
        $layoutTimer.Interval = 100
        $layoutTimer.Add_Tick({ Invoke-LayoutFixTick })
        $script:layoutFixTimer = $layoutTimer
        $layoutTimer.Start()
    } catch {
        Clear-LayoutFixTimer
        try { if ($null -ne $script:layoutFixProc -and -not $script:layoutFixProc.HasExited) { $script:layoutFixProc.Kill() } } catch { $null = $_ }
        $script:layoutFixProc = $null
        $script:layoutFixRunning = $false
        $script:layoutFixStarted = $null
        $script:layoutFixCliWatch = $null
        Set-LayoutFixMenuItem -Text '🧩 레이아웃 바로잡기 (Ctrl+Alt+W)' -Enabled $true
        Write-TrayError 'layout-fix' $_
        try { Sync-TrayIcon } catch { Write-Verbose $_.Exception.Message }
    }
}

# Muse voice toggle hotkey (Ctrl+Alt+M): state shared by the hotkey handler,
# the 100ms exit-poll timer and the watchdog. The helper script runs in a
# hidden child PowerShell so the tray UI thread never blocks and no console
# window flashes. Rapid repeated presses skip while a toggle is still running.
$script:museVoiceRunning = $false
$script:museVoiceProc = $null
$script:museVoiceTimer = $null
$script:museVoiceStarted = $null
$script:museVoiceWatchdogMs = 60000
$script:museVoiceScript = Join-Path $coreDir 'control-chat-ui\muse-voice-toggle.ps1'

function Clear-MuseVoiceTimer {
    try {
        if ($null -ne $script:museVoiceTimer) {
            $script:museVoiceTimer.Stop()
            $script:museVoiceTimer.Dispose()
        }
    } catch { Write-Verbose $_.Exception.Message }
    $script:museVoiceTimer = $null
}

function Invoke-MuseVoiceToggleFinish {
    # Single completion path (normal exit, watchdog timeout, poll error):
    # log the outcome, surface failures through the canonical Show-TrayNotice
    # with the hub-errors.ps1 entry the helper wrote, then always restore state.
    param([int]$ExitCode = -1, [bool]$TimedOut = $false)
    $proc = $script:museVoiceProc
    $totalMs = if ($null -ne $script:museVoiceStarted) { [int][Math]::Round($script:museVoiceStarted.Elapsed.TotalMilliseconds) } else { 0 }
    try {
        if ($TimedOut -and $null -ne $proc) {
            try { if (-not $proc.HasExited) { $proc.Kill() } } catch { $null = $_ }
        }
        if ($null -ne $proc) {
            try { $proc.Dispose() } catch { $null = $_ }
        }
        $script:museVoiceProc = $null
        $ok = (-not $TimedOut) -and ($ExitCode -eq 0)
        $logPath = Join-Path $repoRoot 'tmp\logs\tray-events.log'
        $doneFields = @{
            exit_code = $ExitCode
            total_ms = $totalMs
            ok = $(if ($ok) { 1 } else { 0 })
        }
        if ($TimedOut) { $doneFields['timed_out'] = 1 }
        try { $null = Write-LogfmtFile $logPath 'info' 'muse-voice-done' $doneFields } catch { $null = $_ }
        Write-LogConsole 'silent-hub' "muse-voice done exit_code=$ExitCode total_ms=$totalMs ok=$ok timed_out=$([int]$TimedOut)"
        if (-not $ok) {
            if ($TimedOut) {
                $seconds = [int]($script:museVoiceWatchdogMs / 1000)
                $timeoutText = "뮤즈 음성 토글 응답이 없어 중단했습니다 (${seconds}초)."
                try { Write-HubError -Source 'muse-voice-toggle' -Message $timeoutText -RepoRoot $repoRoot } catch { $null = $_ }
                Show-TrayNotice -Text $timeoutText -TipIcon 'Warning'
            } else {
                $errorText = ''
                try {
                    $store = Read-HubErrorStore -Path (Get-HubErrorStorePath -RepoRoot $repoRoot)
                    if ($store.ContainsKey('muse-voice-toggle')) { $errorText = [string]$store['muse-voice-toggle'].error }
                } catch { $null = $_ }
                if ($errorText) {
                    Show-TrayNotice -Text "뮤즈 음성 토글 실패: $errorText" -TipIcon 'Warning'
                } else {
                    $fallbackText = "뮤즈 음성 토글에 실패했습니다 (코드 $ExitCode)."
                    try { Write-HubError -Source 'muse-voice-toggle' -Message $fallbackText -RepoRoot $repoRoot } catch { $null = $_ }
                    Show-TrayNotice -Text $fallbackText -TipIcon 'Warning'
                }
            }
        }
    } finally {
        Clear-MuseVoiceTimer
        $script:museVoiceRunning = $false
        $script:museVoiceProc = $null
        $script:museVoiceStarted = $null
    }
}

function Invoke-MuseVoiceToggleTick {
    try {
        $proc = $script:museVoiceProc
        if ($null -eq $proc) { Clear-MuseVoiceTimer; return }
        if ($proc.HasExited) {
            Invoke-MuseVoiceToggleFinish -ExitCode $proc.ExitCode -TimedOut $false
            return
        }
        $totalMs = if ($null -ne $script:museVoiceStarted) { [int]$script:museVoiceStarted.ElapsedMilliseconds } else { 0 }
        if ($totalMs -ge $script:museVoiceWatchdogMs) {
            Write-LogConsole 'silent-hub' "muse-voice watchdog expired after ${totalMs}ms pid=$($proc.Id)"
            Invoke-MuseVoiceToggleFinish -ExitCode -1 -TimedOut $true
        }
    } catch {
        Write-Verbose $_.Exception.Message
        if ($script:museVoiceRunning) {
            try { Invoke-MuseVoiceToggleFinish -ExitCode -1 -TimedOut $true } catch { Write-TrayError 'muse-voice-toggle' $_ }
        } else {
            Write-TrayError 'muse-voice-toggle' $_
        }
    }
}

function Invoke-MuseVoiceToggle {
    # Global hotkey Ctrl+Alt+M: toggle Muse voice recording/send via the
    # control-chat-ui helper. ProcessStartInfo with CreateNoWindow and
    # UseShellExecute=$false starts powershell.exe without a console window;
    # no stdout/stderr redirect so the child can never deadlock on a full pipe.
    if ($script:museVoiceRunning) {
        try {
            $skipLogPath = Join-Path $repoRoot 'tmp\logs\tray-events.log'
            $null = Write-LogfmtFile $skipLogPath 'info' 'muse-voice-skip' @{ reason = 'already-running' }
        } catch { $null = $_ }
        Write-LogConsole 'silent-hub' 'muse-voice skip reason=already-running'
        return
    }
    try {
        if (-not (Test-Path -LiteralPath $script:museVoiceScript)) {
            Write-TrayError 'muse-voice-toggle' "Muse voice toggle script not found: $($script:museVoiceScript)"
            return
        }
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = 'powershell.exe'
        $psi.Arguments = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$($script:museVoiceScript)`" -Action toggle"
        $psi.UseShellExecute = $false
        $psi.CreateNoWindow = $true
        $proc = [System.Diagnostics.Process]::Start($psi)
        if ($null -eq $proc) { Write-TrayError 'muse-voice-toggle' 'Muse voice toggle process did not start.'; return }
        $script:museVoiceRunning = $true
        $script:museVoiceProc = $proc
        $script:museVoiceStarted = [System.Diagnostics.Stopwatch]::StartNew()
        try {
            $startLogPath = Join-Path $repoRoot 'tmp\logs\tray-events.log'
            $null = Write-LogfmtFile $startLogPath 'info' 'muse-voice-start' @{ pid = $proc.Id }
        } catch { $null = $_ }
        Write-LogConsole 'silent-hub' "muse-voice started pid=$($proc.Id)"
        Clear-MuseVoiceTimer
        $museTimer = New-Object System.Windows.Forms.Timer
        $museTimer.Interval = 100
        $museTimer.Add_Tick({ Invoke-MuseVoiceToggleTick })
        $script:museVoiceTimer = $museTimer
        $museTimer.Start()
    } catch {
        Clear-MuseVoiceTimer
        try { if ($null -ne $script:museVoiceProc -and -not $script:museVoiceProc.HasExited) { $script:museVoiceProc.Kill() } } catch { $null = $_ }
        $script:museVoiceProc = $null
        $script:museVoiceRunning = $false
        $script:museVoiceStarted = $null
        Write-TrayError 'muse-voice-toggle' $_
    }
}

# Global hotkeys (hidden message window): id 1 = Ctrl+Alt+W layout fix,
# id 2 = Ctrl+Alt+M Muse voice toggle.
Add-Type -ReferencedAssemblies System.Windows.Forms -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
using System.Windows.Forms;
public class TrayHotkeyForm : Form {
  [DllImport("user32.dll")] public static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);
  [DllImport("user32.dll")] public static extern bool UnregisterHotKey(IntPtr hWnd, int id);
  public event EventHandler HotkeyPressed;
  public event EventHandler MuseVoiceHotkeyPressed;
  protected override void WndProc(ref Message m) {
    if (m.Msg == 0x0312) {
      int id = m.WParam.ToInt32();
      if (id == 2 && MuseVoiceHotkeyPressed != null) MuseVoiceHotkeyPressed(this, EventArgs.Empty);
      else if (id == 1 && HotkeyPressed != null) HotkeyPressed(this, EventArgs.Empty);
    }
    base.WndProc(ref m);
  }
  protected override void SetVisibleCore(bool value) { base.SetVisibleCore(false); }
}
"@
$script:hotkeyForm = New-Object TrayHotkeyForm
$script:hotkeyForm.Add_HotkeyPressed({ Invoke-LayoutFix })
$script:hotkeyForm.Add_MuseVoiceHotkeyPressed({ Invoke-MuseVoiceToggle })
# MOD_ALT 0x0001 | MOD_CONTROL 0x0002 | MOD_NOREPEAT 0x4000, VK_W 0x57
if (-not [TrayHotkeyForm]::RegisterHotKey($script:hotkeyForm.Handle, 1, 0x4003, 0x57)) {
    Write-LogConsole 'silent-hub' 'WARN Ctrl+Alt+W hotkey registration failed (already in use?)'
}
# MOD_ALT | MOD_CONTROL | MOD_NOREPEAT, VK_M 0x4D
if (-not [TrayHotkeyForm]::RegisterHotKey($script:hotkeyForm.Handle, 2, 0x4003, 0x4D)) {
    Write-LogConsole 'silent-hub' 'WARN Ctrl+Alt+M hotkey registration failed (already in use?)'
    try {
        $hotkeyLogPath = Join-Path $repoRoot 'tmp\logs\tray-events.log'
        $null = Write-LogfmtFile $hotkeyLogPath 'warn' 'muse-voice-hotkey-failed' @{ combo = 'Ctrl+Alt+M' }
    } catch { $null = $_ }
}

# Precompile the layout-fix user32 declarations once at startup so the first
# click pays no Add-Type compile cost (the guard makes a retry harmless).
try { Initialize-LayoutFixApi } catch { Write-Verbose $_.Exception.Message }

Sync-TrayIcon
Write-LogConsole 'silent-hub' "tray started services=$($script:services.Count) monitor_port=$script:monitorPort"
[System.Windows.Forms.Application]::Run()
try {
    [TrayHotkeyForm]::UnregisterHotKey($script:hotkeyForm.Handle, 1) | Out-Null
    [TrayHotkeyForm]::UnregisterHotKey($script:hotkeyForm.Handle, 2) | Out-Null
    $script:hotkeyForm.Dispose()
} catch { Write-Verbose $_.Exception.Message }
Close-TuiProcess
Stop-AdSkipWatcher
Stop-AutoResumeWatcher
Stop-MonitorServer
Clear-LayoutFixTimer
Clear-MuseVoiceTimer
$timer.Stop(); $timer.Dispose()
foreach ($w in $watchers) { $w.Stop(); $w.Dispose() }
$icon.Visible = $false
$icon.Dispose()
$menu.Dispose()
foreach ($dotIcon in $script:dotIcons.Values) { $dotIcon.Dispose() }
if ($null -ne $script:childJob) { $script:childJob.Dispose() }
$script:singletonLock.Dispose()
Write-LogConsole 'silent-hub' 'tray stopped'
