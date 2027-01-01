# Patch poll delivery fields in config.json (without printing secrets) and restart the Discord bridge.
$ErrorActionPreference = 'Stop'
$discordDir = $PSScriptRoot
$repoRoot = (Resolve-Path (Join-Path $discordDir '..\..\..\..')).Path
. (Join-Path $repoRoot 'tools\silent-log\silent-log.ps1')

$cfgPath = Join-Path $discordDir 'config.json'
if (Test-Path -LiteralPath $cfgPath) {
    $raw = Get-Content -LiteralPath $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $changed = $false
    foreach ($name in @('pickle', 'muse')) {
        $prop = $raw.profiles.PSObject.Properties[$name]
        if ($null -ne $prop) {
            $p = $prop.Value
            if ($p.delivery -ne 'poll') {
                $p | Add-Member -NotePropertyName 'delivery' -NotePropertyValue 'poll' -Force
                $changed = $true
            }
            if ($p.poll_grace_seconds -ne 600) {
                $p | Add-Member -NotePropertyName 'poll_grace_seconds' -NotePropertyValue 600 -Force
                $changed = $true
            }
        }
    }
    $pickleProp = $raw.profiles.PSObject.Properties['pickle']
    if ($null -ne $pickleProp -and [string]::IsNullOrWhiteSpace([string]$pickleProp.Value.application_id)) {
        $pickleProp.Value | Add-Member -NotePropertyName 'application_id' -NotePropertyValue '1585735255921397812' -Force
        $changed = $true
    }
    $pickleId = '1585735255921397812'
    $allowedBots = @()
    if ($null -ne $raw.PSObject.Properties['allowed_bot_ids'] -and $null -ne $raw.allowed_bot_ids) {
        $allowedBots = @($raw.allowed_bot_ids | ForEach-Object { [string]$_ })
    }
    if ($allowedBots -notcontains $pickleId) {
        $allowedBots += $pickleId
        $raw | Add-Member -NotePropertyName 'allowed_bot_ids' -NotePropertyValue $allowedBots -Force
        $changed = $true
    }
    if ($changed) {
        $json = $raw | ConvertTo-Json -Depth 10
        [System.IO.File]::WriteAllText($cfgPath, $json + "`n", (New-Object System.Text.UTF8Encoding($false)))
        Write-LogConsole 'discord' 'config.json updated: pickle/muse set to delivery=poll poll_grace_seconds=600'
    } else {
        Write-LogConsole 'discord' 'config.json already has delivery=poll poll_grace_seconds=600'
    }
} else {
    Write-LogConsole 'discord' 'config.json not found; skipping config patch'
}

$procs = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
    $_.CommandLine -and ($_.CommandLine -match 'bridge\.py.*agent-bridge[\\/]+discord[\\/]+config')
}
$stopped = 0
foreach ($proc in $procs) {
    try {
        Stop-Process -Id $proc.ProcessId -Force -ErrorAction Stop
        $stopped++
        Write-LogConsole 'discord' "stopped bridge pid=$($proc.ProcessId)"
    } catch {
        Write-LogConsole 'discord' "could not stop pid=$($proc.ProcessId): $($_.Exception.Message)"
    }
}
Write-LogConsole 'discord' "stopped_count=$stopped"

# SSH 세션에서 직접 띄우면 토큰 로드(bw-session)가 실패할 수 있어
# 예약 작업이 있으면 그쪽으로 시작한다.
$task = Get-ScheduledTask -TaskName 'discord-agent-bridge' -ErrorAction SilentlyContinue
if ($task) {
    Start-ScheduledTask -TaskName 'discord-agent-bridge'
    Write-LogConsole 'discord' 'started via scheduled task discord-agent-bridge'
} else {
    $runScript = Join-Path $discordDir 'run.ps1'
    $logDir = Join-Path $repoRoot 'tmp\logs'
    if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Force -Path $logDir | Out-Null }
    $logPath = Join-Path $logDir 'discord-bridge.log'
    $started = Start-Process -FilePath 'conhost.exe' -ArgumentList @('--headless', 'powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $runScript, '-LogPath', $logPath) -WorkingDirectory $discordDir -PassThru
    Start-Sleep -Seconds 2
    $alive = -not $started.HasExited
    Write-LogConsole 'discord' "started pid=$($started.Id) alive=$alive"
}
