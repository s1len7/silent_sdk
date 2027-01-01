# Reconnect loop for the PhoneBox NAS tunnel.
# The scheduled task runs this through conhost --headless, and conhost drops
# the child exit code, so Task Scheduler restart-on-failure never fires.
# This wrapper restarts ssh itself whenever it exits, whatever the reason
# (NAS reboot, sshd restart, network drop), and logs each exit.
# Registered by setup-phonebox-nas-tunnel.ps1 in this folder.
# Intentional exception to device-and-setup.md section 5: the tunnel must keep
# reconnecting after a NAS reboot or network drop, so this loop never gives up.

$ErrorActionPreference = 'Continue'

. (Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1')

$sshExe = Join-Path $env:SystemRoot 'System32\OpenSSH\ssh.exe'
$sshArgs = @(
    '-N',
    '-o', 'BatchMode=yes',
    '-o', 'ExitOnForwardFailure=yes',
    '-o', 'ServerAliveInterval=30',
    '-o', 'ServerAliveCountMax=3',
    '-L', '8770:127.0.0.1:8770',
    'silent_nas'
)
$logDir = Join-Path $env:LOCALAPPDATA 'silent-sdk'
$logFile = Join-Path $logDir 'phonebox-nas-tunnel.log'
$retrySeconds = 5

function Write-TunnelLog {
    param([string]$Message)
    try {
        if (-not (Test-Path -LiteralPath $logDir)) {
            New-Item -ItemType Directory -Path $logDir -Force | Out-Null
        }
        if ((Test-Path -LiteralPath $logFile) -and (Get-Item -LiteralPath $logFile).Length -gt 1MB) {
            $tail = Get-Content -LiteralPath $logFile -Tail 200
            Set-Content -LiteralPath $logFile -Value $tail -Encoding UTF8
        }
        Write-LogfmtFile -Path $logFile -Level 'info' -Msg $Message -Fields ([ordered]@{ module = 'phonebox-nas-tunnel' })
    } catch {
        # Logging must never stop the tunnel loop.
        Write-Verbose "Tunnel log write failed: $_"
    }
}

Write-TunnelLog 'PhoneBox NAS tunnel wrapper started'
while ($true) {
    $started = Get-Date
    Write-TunnelLog 'Starting ssh tunnel to silent_nas (local 8770)'
    & $sshExe @sshArgs 2>&1 | ForEach-Object { Write-TunnelLog "ssh: $_" }
    $exitCode = $LASTEXITCODE
    $ranSeconds = [int]((Get-Date) - $started).TotalSeconds
    Write-TunnelLog "ssh exited code=$exitCode after ${ranSeconds}s, restarting in ${retrySeconds}s"
    Start-Sleep -Seconds $retrySeconds
}
