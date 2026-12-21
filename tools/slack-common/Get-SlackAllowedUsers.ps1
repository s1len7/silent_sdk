# Returns Slack user IDs allowed to call the Hermes gateway.
# .env HERMES_SLACK_ALLOWED_USERS overrides dynamic lookup.
# If empty, channel members are fetched via Slack API and filtered by A-rule:
# bots and workspace owner/admin only. API failure throws (fail closed).
# Stdout: comma-separated user IDs only. Logs: Write-Host only (no stdout pollution).
# Required scopes: channels:read, groups:read, users:read
# Channel: .env HERMES_SLACK_ALLOWED_CHANNEL_NAME is resolved by name at startup,
# so a recreated channel (new ID, same name) needs no config change.
# Fallback: -ChannelId or .env HERMES_SLACK_ALLOWED_CHANNEL.

[CmdletBinding()]
param([string]$ChannelId, [string]$EnvPath = (Join-Path (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path '.env'))
$ErrorActionPreference = 'Stop'
$script:EnvPath = $EnvPath
$script:SlackApiBase = 'https://slack.com/api'

function Get-DotEnvMap {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { throw "Get-SlackAllowedUsers: .env not found: $Path" }
    $map = @{}
    foreach ($raw in Get-Content -LiteralPath $Path) {
        $line = $raw.Trim()
        if ($line -eq '' -or $line.StartsWith('#')) { continue }
        if ($line -match '^export\s+') { $line = $line -replace '^export\s+', '' }
        $ix = $line.IndexOf('=')
        if ($ix -lt 1) { continue }
        $key = $line.Substring(0, $ix).Trim()
        $val = $line.Substring($ix + 1).Trim()
        if ($val.Length -ge 2) {
            $first = $val[0]; $last = $val[$val.Length - 1]
            if (($first -eq '"' -and $last -eq '"') -or ($first -eq "'" -and $last -eq "'")) { $val = $val.Substring(1, $val.Length - 2) }
        }
        $map[$key] = $val
    }
    return $map
}

function Get-HermesBotToken {
    $map = Get-DotEnvMap -Path $script:EnvPath
    if (-not $map.ContainsKey('HERMES_SLACK_BOT_TOKEN')) { throw "Get-SlackAllowedUsers: HERMES_SLACK_BOT_TOKEN not found in .env" }
    return $map['HERMES_SLACK_BOT_TOKEN']
}

function Get-EnvAllowedUser {
    $map = Get-DotEnvMap -Path $script:EnvPath
    if (-not $map.ContainsKey('HERMES_SLACK_ALLOWED_USERS')) { return $null }
    $val = $map['HERMES_SLACK_ALLOWED_USERS']
    if ([string]::IsNullOrWhiteSpace($val)) { return $null }
    $ids = @()
    foreach ($id in $val.Split(',')) { $id = $id.Trim(); if ($id -and $ids -notcontains $id) { $ids += $id } }
    if ($ids.Count -eq 0) { return $null }
    return ($ids -join ',')
}

function Get-EnvChannelId {
    $map = Get-DotEnvMap -Path $script:EnvPath
    if (-not $map.ContainsKey('HERMES_SLACK_ALLOWED_CHANNEL')) { return $null }
    $val = $map['HERMES_SLACK_ALLOWED_CHANNEL']
    if ([string]::IsNullOrWhiteSpace($val)) { return $null }
    return $val.Trim()
}

function Invoke-SlackApiGet {
    param([string]$Path, [string]$Token)
    $url = "$script:SlackApiBase/$Path"
    $headers = @{ Authorization = "Bearer $Token" }
    try { $resp = Invoke-RestMethod -Method Get -Uri $url -Headers $headers -ErrorAction Stop }
    catch { throw "Get-SlackAllowedUsers: Slack API call failed ($Path): $($_.Exception.Message)" }
    if (-not $resp.ok) { throw "Get-SlackAllowedUsers: Slack API returned error ($Path): $($resp.error)" }
    return $resp
}

function Test-AllowedByARule {
    param([pscustomobject]$User, [string]$SelfId)
    if ($User.deleted -eq $true) { return $false }
    if ($User.id -eq 'USLACKBOT') { return $false }
    if ($User.id -eq $SelfId) { return $false }
    if ($User.is_bot -eq $true) { return $true }
    if ($User.is_owner -eq $true) { return $true }
    if ($User.is_admin -eq $true) { return $true }
    return $false
}

function Get-SelfId {
    param([string]$Token)
    $resp = Invoke-SlackApiGet -Path 'auth.test' -Token $token
    return $resp.user_id
}

# ---- main ----
$envOverride = Get-EnvAllowedUser
if ($envOverride) {
    Write-Host ("Get-SlackAllowedUsers: using .env override (" + ($envOverride.Split(',').Count) + " users)")
    $envOverride
    exit 0
}

function Get-EnvChannelName {
    $map = Get-DotEnvMap -Path $script:EnvPath
    if (-not $map.ContainsKey('HERMES_SLACK_ALLOWED_CHANNEL_NAME')) { return $null }
    $val = $map['HERMES_SLACK_ALLOWED_CHANNEL_NAME']
    if ([string]::IsNullOrWhiteSpace($val)) { return $null }
    return $val.Trim().TrimStart('#')
}

function Resolve-ChannelIdByName {
    param([string]$Name, [string]$Token)
    $cursor = ''
    do {
        $path = 'conversations.list?types=public_channel,private_channel&limit=200'
        if ($cursor) { $path += "&cursor=$cursor" }
        $resp = Invoke-SlackApiGet -Path $path -Token $Token
        foreach ($channel in @($resp.channels)) {
            if ($channel.name -eq $Name -and -not $channel.is_archived) { return $channel.id }
        }
        $cursor = $resp.response_metadata.next_cursor
    } while ($cursor)
    throw "Get-SlackAllowedUsers: channel not found by name: $Name"
}

$token = Get-HermesBotToken
$channelName = Get-EnvChannelName
if ($channelName) {
    $channelId = Resolve-ChannelIdByName -Name $channelName -Token $token
    Write-Host "Get-SlackAllowedUsers: resolved channel name $channelName to current ID"
} else {
    $channelId = $ChannelId
    if (-not $channelId) { $channelId = Get-EnvChannelId }
}
if (-not $channelId) { throw "Get-SlackAllowedUsers: no channel configured (set .env HERMES_SLACK_ALLOWED_CHANNEL_NAME)" }

Write-Host ("Get-SlackAllowedUsers: looking up channel members via Slack API (channel=$channelId)")
$selfId = Get-SelfId -Token $token

$membersResp = Invoke-SlackApiGet -Path ("conversations.members?channel=" + $channelId) -Token $token
$memberIds = @($membersResp.members)

$allowed = @()
foreach ($id in $memberIds) {
    $userResp = Invoke-SlackApiGet -Path ("users.info?user=" + $id) -Token $token
    $user = $userResp.user
    if (Test-AllowedByARule -User $user -SelfId $selfId) { $allowed += $id }
}

if ($allowed.Count -eq 0) { throw "Get-SlackAllowedUsers: no allowed users found for channel $channelId (A-rule: bots + owner/admin only)" }

$result = ($allowed -join ',')
Write-Host ("Get-SlackAllowedUsers: " + $allowed.Count + " allowed user(s)")
$result
