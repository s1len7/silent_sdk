# 공용 하트비트 헬퍼 (오래 걸리는 설치·압축 해제 중 멈춤 여부 확인용)

# silent-log: status lines go through Write-LogConsole; fall back to plain
# Write-Host output when the helper is not available (standalone copy).
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLog = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLog -and (Test-Path -LiteralPath $silentLog)) { . $silentLog }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
    Remove-Variable silentLog -ErrorAction SilentlyContinue
}

function Wait-ProcessWithHeartbeat {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$FilePath,

        [Parameter()]
        [object]$ArgumentList,

        [Parameter()]
        [string]$Label = 'running installer',

        [Parameter()]
        [int]$IntervalSeconds = 5
    )

    $params = @{
        FilePath = $FilePath
        PassThru = $true
    }
    if ($null -ne $ArgumentList) {
        $params.ArgumentList = $ArgumentList
    }
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $proc = Start-Process @params
    while (-not $proc.HasExited) {
        Start-Sleep -Seconds $IntervalSeconds
        Write-Host ("  still {0}... ({1}s elapsed)" -f $Label, [int]$sw.Elapsed.TotalSeconds)
    }
    Write-LogConsole 'lib-heartbeat' ("  {0} exited ({1}) in {2}s" -f $Label, $proc.ExitCode, [int]$sw.Elapsed.TotalSeconds)
    return $proc
}

function Expand-ArchiveWithHeartbeat {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)]
        [string]$LiteralPath,

        [Parameter(Mandatory = $true)]
        [string]$DestinationPath,

        [Parameter()]
        [switch]$Force,

        [Parameter()]
        [int]$IntervalSeconds = 3
    )

    $label = Split-Path -Leaf $LiteralPath
    Write-LogConsole 'lib-heartbeat' "Extracting $label..."
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $forceFlag = [bool]$Force
    $destPath = $DestinationPath
    $job = Start-Job -ScriptBlock {
        if ($using:forceFlag) {
            Expand-Archive -LiteralPath $using:LiteralPath -DestinationPath $using:destPath -Force
        } else {
            Expand-Archive -LiteralPath $using:LiteralPath -DestinationPath $using:destPath
        }
    }

    while ($job.State -eq 'Running') {
        Start-Sleep -Seconds $IntervalSeconds
        Write-Host ("  still extracting {0}... ({1}s elapsed)" -f $label, [int]$sw.Elapsed.TotalSeconds)
    }
    try {
        Receive-Job -Job $job -ErrorAction Stop | Out-Null
    } finally {
        Remove-Job -Job $job -Force -ErrorAction SilentlyContinue
    }
    Write-LogConsole 'lib-heartbeat' ("  extracted {0} in {1}s" -f $label, [int]$sw.Elapsed.TotalSeconds)
}
