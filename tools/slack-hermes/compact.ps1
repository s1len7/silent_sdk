# Restarts the Slack Hermes gateway so a new session starts (compact).
# Optionally records a summary. Auto mode restarts only when the Hermes
# session store grows past the threshold.
[CmdletBinding()]
param(
    [string]$Summary,
    [switch]$Auto,
    [int]$ThresholdMB = 50
)
$ErrorActionPreference = 'Stop'
$repo = "$HOME\silent_sdk"
$stateFile = Join-Path $repo 'tools\slack-hermes\compact-state.json'
$summaryFile = Join-Path $repo 'tools\slack-hermes\compact-summary.md'
$hermesHome = Join-Path $env:LOCALAPPDATA 'hermes'

if ($Auto) {
    $bytes = 0
    foreach ($name in 'state.db', 'sessions') {
        $path = Join-Path $hermesHome $name
        if (Test-Path -LiteralPath $path -PathType Leaf) { $bytes += (Get-Item -LiteralPath $path).Length }
        elseif (Test-Path -LiteralPath $path) {
            $bytes += (Get-ChildItem -LiteralPath $path -Recurse -File -ErrorAction SilentlyContinue |
                Measure-Object Length -Sum).Sum
        }
    }
    $mb = [math]::Round($bytes / 1MB, 1)
    if ($mb -lt $ThresholdMB) {
        Write-Output "compact skip: storeMB=$mb thresholdMB=$ThresholdMB"
        exit 0
    }
    # Restarting does not shrink the store. Require another threshold worth
    # of growth since the last compact, or this would restart every hour.
    if (Test-Path -LiteralPath $stateFile -PathType Leaf) {
        try {
            $state = Get-Content -LiteralPath $stateFile -Raw -Encoding UTF8 | ConvertFrom-Json
            $baseline = [double]$state.storeMB
            if ($baseline -gt 0 -and ($mb - $baseline) -lt $ThresholdMB) {
                Write-Output "compact skip: storeMB=$mb baselineMB=$baseline thresholdMB=$ThresholdMB"
                exit 0
            }
        } catch { Write-Verbose "compact state unreadable: $($_.Exception.Message)" }
    }
    Write-Output "compact auto: storeMB=$mb thresholdMB=$ThresholdMB"
}

if ($Summary) {
    $stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    Set-Content -Path $summaryFile -Value "# Compact summary ($stamp)`n`n$Summary" -Encoding UTF8
    Write-Output "summary written: $summaryFile"
}

# Stop the gateway, then start it through the Slack Hermes task so the
# Slack tokens from the repo .env are mapped again.
$bytes = 0
foreach ($name in 'state.db', 'sessions') {
    $path = Join-Path $hermesHome $name
    if (Test-Path -LiteralPath $path -PathType Leaf) { $bytes += (Get-Item -LiteralPath $path).Length }
    elseif (Test-Path -LiteralPath $path) {
        $bytes += (Get-ChildItem -LiteralPath $path -Recurse -File -ErrorAction SilentlyContinue |
            Measure-Object Length -Sum).Sum
    }
}
$storeMB = [math]::Round($bytes / 1MB, 1)
$hermes = Join-Path $hermesHome 'bin\hermes.exe'
if (Test-Path -LiteralPath $hermes) { & $hermes gateway stop 2>$null | Out-Null }
Start-Sleep -Seconds 2
Start-ScheduledTask -TaskName 'Slack Hermes'
@{ lastCompact = (Get-Date -Format 'o'); auto = [bool]$Auto; storeMB = $storeMB } |
    ConvertTo-Json | Set-Content -Path $stateFile -Encoding UTF8
Write-Output 'compact done: Slack Hermes gateway restarted'
