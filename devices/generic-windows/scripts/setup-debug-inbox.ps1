# Open the silent-inbox debug page with a one-time session (no PIN typing).
# ASCII-only (Windows PowerShell 5.1, no BOM).
# - Creates a one-time code on this device, registers its hash on the server,
#   and opens <inbox>/s/<code> in the default browser. The session expires
#   after 24 hours and only sees messages tagged with its session id.
# - The code and the write-only token are never printed to console or log.
# - Non-interactive runs skip: never steal screen or focus over SSH.
# - A failure here never fails the setup; it only leaves a log line.
# Telemetry: none. Ads: none.
param(
    [string]$InboxUrl = '',
    [string]$Device = 'generic-windows',
    [switch]$NoOpen
)

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

# Public wrapping entry point (not a personal address). Override with
# -InboxUrl or SILENT_INBOX_URL (env or repo .env); SILENT_INBOX_URL wins
# over the default, -InboxUrl wins over both.
$defaultInboxUrl = 'https://silent-inbox.s1lentium.workers.dev'
if (-not $InboxUrl) { $InboxUrl = $env:SILENT_INBOX_URL }
if (-not $InboxUrl) {
    . (Join-Path $PSScriptRoot '..\..\_shared\lib-env-file.ps1')
    $dir = $PSScriptRoot
    while ($dir) {
        $envFile = Join-Path $dir '.env'
        [void](Initialize-EnvFile -EnvFile $envFile)
        if (Test-Path $envFile) {
            $line = Get-Content $envFile | Where-Object { $_ -match '^SILENT_INBOX_URL=' } | Select-Object -First 1
            if ($line) { $InboxUrl = $line -replace '^SILENT_INBOX_URL=', ''; break }
        }
        $parent = Split-Path $dir -Parent
        if ($parent -eq $dir) { break }
        $dir = $parent
    }
}
. (Join-Path $PSScriptRoot '..\..\_shared\lib-sdk-prefix.ps1')
if ($InboxUrl -and $InboxUrl.Contains('<synology-ddns>')) {
    $repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
    $InboxUrl = $InboxUrl.Replace('<synology-ddns>', (Get-LeetSdkPrefix $repoRoot))
}
$InboxUrl = $InboxUrl.Trim().Trim('"').Trim("'")
if (-not $InboxUrl) { $InboxUrl = $defaultInboxUrl }
# SILENT_INBOX_URL may point at the log endpoint; the page base is its origin.
$InboxUrl = $InboxUrl -replace '/api/log$', ''
$InboxUrl = $InboxUrl.TrimEnd('/')

if (-not $NoOpen -and -not ([Environment]::UserInteractive -and -not [Console]::IsInputRedirected)) {
    Write-LogConsole 'debug-inbox' 'SKIP (non-interactive run)'
    $global:SetupStepSkipped = $true
    return
}

try {
    if ($InboxUrl -notmatch '^https://' -and $InboxUrl -notmatch '^http://(127\.0\.0\.1|localhost)(:|/|$)') {
        throw 'inbox URL must be https'
    }
    # Write-only token lives in the sibling shipper; read it from there so
    # the value exists in exactly one file. Never print it.
    $shipper = Join-Path $PSScriptRoot 'setup-log-shipper.ps1'
    $match = Select-String -Path $shipper -Pattern "LogToken = '([^']+)'" | Select-Object -First 1
    if (-not $match) { throw 'log token not found in setup-log-shipper.ps1' }
    $logToken = $match.Matches[0].Groups[1].Value

    $bytes = New-Object byte[] 18
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $code = [Convert]::ToBase64String($bytes).Replace('+', '-').Replace('/', '_').TrimEnd('=')

    $body = @{ code = $code; host = $env:COMPUTERNAME; device = $Device } | ConvertTo-Json -Compress
    $resp = Invoke-RestMethod -Method Post -Uri "$InboxUrl/api/session" `
        -Headers @{ 'X-Log-Token' = $logToken } `
        -ContentType 'application/json' -Body $body -TimeoutSec 15
    $sessionId = [string]$resp.session
    if (-not $sessionId) { throw 'session id missing in response' }

    # Session id only (no code) so the log shipper can tag its arrival notice.
    $stateDir = Join-Path $env:LOCALAPPDATA 'silent-sdk'
    New-Item -ItemType Directory -Force $stateDir | Out-Null
    $state = [ordered]@{ session = $sessionId; created = (Get-Date).ToString('o') }
    [IO.File]::WriteAllText((Join-Path $stateDir 'debug-session.json'), ($state | ConvertTo-Json))

    $url = "$InboxUrl/s/$code"
    if ($NoOpen) {
        Write-LogConsole 'debug-inbox' "session $sessionId created (browser not opened, -NoOpen)"
    } else {
        Write-LogConsole 'debug-inbox' "session $sessionId, opening browser (no PIN needed)"
        Start-Process $url
    }
} catch {
    Write-LogConsole 'debug-inbox' 'session creation failed, continuing setup'
}
