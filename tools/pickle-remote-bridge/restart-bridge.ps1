<#
Detached self-restart helper for pickle-remote-bridge.
Schedules a delayed stop + headless restart of run.ps1 so the calling
/mcp HTTP response can complete cleanly before port 8790 cycles.
#>
param(
    [switch]$Execute,
    [int]$DelaySeconds = 2
)

$ErrorActionPreference = 'Continue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$runScript = Join-Path $here 'run.ps1'

$silentLogPath = Join-Path $here '..\silent-log\silent-log.ps1'
if (Test-Path -LiteralPath $silentLogPath) { . $silentLogPath }
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host "[$Module] $Msg" }
}

if (-not $Execute) {
    $argList = @(
        '--headless',
        'powershell.exe',
        '-NoProfile',
        '-ExecutionPolicy',
        'Bypass',
        '-File',
        ('"' + $MyInvocation.MyCommand.Path + '"'),
        '-Execute',
        '-DelaySeconds',
        [string]$DelaySeconds
    ) -join ' '
    $null = Start-Process -FilePath 'conhost.exe' -ArgumentList $argList -PassThru
    Write-LogConsole 'pickle-remote-bridge' "restart scheduled in ${DelaySeconds}s"
    exit 0
}

Start-Sleep -Seconds $DelaySeconds

Stop-ScheduledTask -TaskName 'Remote Bridge' -ErrorAction SilentlyContinue
$stopIds = @()
Get-NetTCPConnection -LocalPort 8790 -State Listen -ErrorAction SilentlyContinue | ForEach-Object {
    $stopIds += $_.OwningProcess
}
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
    $_.ProcessId -ne $PID -and (
        $_.CommandLine -like '*pickle-remote-bridge*run.ps1*' -or
        ($_.Name -in @('python.exe', 'pythonw.exe') -and $_.CommandLine -like '*pickle-remote-bridge*server.py*')
    )
} | ForEach-Object {
    $stopIds += $_.ProcessId
}
$stopIds | Select-Object -Unique | ForEach-Object {
    if ($_ -ne $PID) {
        Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue
        Write-LogConsole 'pickle-remote-bridge' "stopped PID $_"
    }
}

Start-Sleep -Seconds 1
$runArgs = @(
    '--headless',
    'powershell.exe',
    '-NoProfile',
    '-ExecutionPolicy',
    'Bypass',
    '-File',
    ('"' + $runScript + '"')
) -join ' '
$null = Start-Process -FilePath 'conhost.exe' -ArgumentList $runArgs -PassThru
Write-LogConsole 'pickle-remote-bridge' 'bridge restarted headless'
