# Send a Telegram notification through the notify-only bot.
# Secrets live in Vaultwarden, one item per key: the item name and username
# are the key (TELEGRAM_NOTIFY_BOT_TOKEN, TELEGRAM_NOTIFY_CHAT_ID) and the
# password field holds the value. Read with the bw CLI; the session key
# comes from BW_SESSION or the DPAPI store in tools/bw-session, so no
# master password prompt happens here. A locked vault only skips the
# notification with a warning. A missing bw CLI has the same effect.
# The bot only sends: never call getUpdates with this token (a poller causes 409 conflicts).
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

$session = $env:BW_SESSION
if (-not $session) { $session = Read-BwSession }
if (-not $session -or -not (Test-BwSession $session)) {
    Write-Warning 'Bitwarden CLI is unavailable or the vault is locked, notification skipped. Run Unlock-BwVault from tools/bw-session first'
    return
}

$token = Get-BwValue 'TELEGRAM_NOTIFY_BOT_TOKEN' $session
$chatId = Get-BwValue 'TELEGRAM_NOTIFY_CHAT_ID' $session
if (-not $chatId) { $chatId = Get-BwValue 'TELEGRAM_ALLOW_FROM' $session }

if (-not $token -or -not $chatId) {
    Write-Warning 'TELEGRAM_NOTIFY_BOT_TOKEN or TELEGRAM_NOTIFY_CHAT_ID item is missing or empty in Vaultwarden, notification skipped'
    return
}
if ($chatId -notmatch '^-?\d+$') {
    Write-Warning 'TELEGRAM_NOTIFY_CHAT_ID must be a number, notification skipped'
    return
}

$message = "[$HostName][$Agent] $Text"
if ($message.Length -gt 4096) { $message = $message.Substring(0, 4093) + '...' }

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
