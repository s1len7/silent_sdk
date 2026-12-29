# Send a Telegram notification through the unified bot config (send-only).
# Credential order: Bitwarden (Vaultwarden) first via tools/bw-session, then .env fallback.
# Unified keys: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID.
# Never call getUpdates from desktop (only the single poller on silent-oracle-1 polls).
# Usage: .\notify-telegram.ps1 -Text "setup finished" [-Agent opencode] [-HostName <host>]
#   .\notify-telegram.ps1 "setup finished" opencode
# Message format: [<host>][<agent>] <text>, truncated to 4096 characters.
# A failed notification only prints a warning and exits 0, so callers keep their own result.

[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0)][string]$Text,
    [Parameter(Position = 1)][string]$Agent = 'manual',
    [Parameter(Position = 2)][string]$HostName = $env:COMPUTERNAME
)

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# Load Read-BwSession and the bw path resolution from tools/bw-session
$repoRoot = Split-Path (Split-Path (Split-Path $PSScriptRoot))
. (Join-Path $repoRoot 'tools\bw-session\bw-session.ps1')

$message = "[$HostName][$Agent] $Text"
if ($message.Length -gt 4096) { $message = $message.Substring(0, 4093) + '...' }

$session = $env:BW_SESSION
if (-not $session) { $session = Read-BwSession }

$bridgeScript = Join-Path $repoRoot 'tools\silent-tray\agent-bridge\telegram\telegram_bridge.py'
$envFile = Join-Path (Split-Path $PSScriptRoot) '.env'
# Prefer the py launcher: bare 'python' often resolves to the Microsoft
# Store stub (WindowsApps) which cannot run scripts.
$pythonCmd = Get-Command py -ErrorAction SilentlyContinue
$pythonArgs = @('-3')
if (-not $pythonCmd) {
    $pythonCmd = Get-Command python -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -notlike '*\WindowsApps\*' }
    $pythonArgs = @()
}
if ((Test-Path -LiteralPath $bridgeScript) -and $pythonCmd) {
    if ($session) { $env:BW_SESSION = $session }
    & $pythonCmd.Source @pythonArgs $bridgeScript --send $message --env-file $envFile
    if ($LASTEXITCODE -eq 0) {
        Write-LogConsole 'notify-telegram' 'Notification sent via telegram_bridge.py'
    } else {
        Write-Warning 'Notification failed via telegram_bridge.py'
    }
    return
}

$token = ''
$chatId = ''
if ($session -and (Test-BwSession $session)) {
    $token = Get-BwValue 'TELEGRAM_BOT_TOKEN' $session
    $chatId = Get-BwValue 'TELEGRAM_CHAT_ID' $session
}
if ((-not $token -or -not $chatId) -and (Test-Path -LiteralPath $envFile)) {
    foreach ($line in Get-Content -LiteralPath $envFile -Encoding UTF8) {
        if ($line -match '^\s*TELEGRAM_BOT_TOKEN\s*=\s*(.+?)\s*$' -and -not $token) { $token = $Matches[1].Trim('"').Trim("'") }
        if ($line -match '^\s*TELEGRAM_CHAT_ID\s*=\s*(.+?)\s*$' -and -not $chatId) { $chatId = $Matches[1].Trim('"').Trim("'") }
    }
}

if (-not $token -or -not $chatId) {
    Write-Warning 'TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is missing in Bitwarden and .env, notification skipped'
    return
}
if ($chatId -notmatch '^-?\d+$') {
    Write-Warning 'TELEGRAM_CHAT_ID must be a number, notification skipped'
    return
}

# Send UTF-8 JSON bytes: passing a hashtable to -Body form-encodes it and breaks non-ASCII
# text on Windows PowerShell 5.1, while UTF-8 JSON bytes arrive intact.
$body = @{ chat_id = $chatId; text = $message } | ConvertTo-Json -Compress
$bytes = [Text.Encoding]::UTF8.GetBytes($body)
try {
    $response = Invoke-RestMethod -Uri "https://api.telegram.org/bot$token/sendMessage" -Method Post `
        -ContentType 'application/json; charset=utf-8' -Body $bytes -TimeoutSec 30
    if (-not $response.ok) { throw 'Telegram returned ok=false' }
    Write-LogConsole 'notify-telegram' "Notification sent (message_id $($response.result.message_id))"
} catch {
    Write-Warning "Notification failed: $($_.Exception.Message)"
}
