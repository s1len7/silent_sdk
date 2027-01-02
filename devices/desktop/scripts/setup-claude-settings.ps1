# Put the silent_sdk Claude Code settings into the user-level settings (~\.claude\settings.json) of the current user.
# settings.json cannot include another file, so the repo keeps the source (.claude\settings.template.json)
# and this step copies its top-level keys over; every other key in the user settings is kept.
# The repo root is also added to permissions.additionalDirectories so its rules and skills can be read from any project.
# An invalid settings.json is never overwritten. Claude Code must be installed (~\.claude exists).
# Telemetry: usage metrics and error reporting are on by default; the source
# env DISABLE_TELEMETRY/DISABLE_ERROR_REPORTING turns them off. The env block
# is merged key by key so existing user env values (API keys etc.) are kept.
# Dangerous-command guard: permissions deny/ask rules from the source are
# union-merged with the user's rules, and the PreToolUse hook script
# (tools\claude-hooks\claude-guard.py) is copied to ~\.claude\hooks so
# the registered command path does not depend on the repo location. The
# __CLAUDE_GUARD_COMMAND__ placeholder in the source is replaced with the
# installed path. Other user hooks are kept.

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

$claudeHome = "$HOME\.claude"
$settingsPath = "$claudeHome\settings.json"
$sourcePath = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\.claude\settings.template.json')).Path
# Repo root with forward slashes, the form Claude Code documents for paths
$repoPath = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path.Replace('\', '/')
# Claude Code has no installer step here; its shared rules are applied by this step
. (Join-Path $PSScriptRoot 'lib-agent-rules.ps1')
. (Join-Path $PSScriptRoot 'lib-addon.ps1')
. (Join-Path $PSScriptRoot '..\..\..\tools\shared\lib-python.ps1')

# Global settings check first: empty home gets a CLAUDE.md import of the
# repo copy; an existing home is zipped to silent-inbox for manual import
$repoClaudeMd = Join-Path (Split-Path $repoPath -Parent) 'silent_sdk/.claude/CLAUDE.md'
$repoClaudeMd = ($repoPath + '/.claude/CLAUDE.md')
$claudeItems = if (Test-Path $claudeHome) { @(Get-ChildItem $claudeHome -Force) } else { @() }
if (-not $claudeItems) {
    New-Item -ItemType Directory -Force $claudeHome | Out-Null
    [IO.File]::WriteAllText((Join-Path $claudeHome 'CLAUDE.md'), "@$repoClaudeMd`n", (New-Object Text.UTF8Encoding($false)))
    Write-LogConsole 'setup-claude-settings' "Claude Code: created $claudeHome\CLAUDE.md importing $repoClaudeMd"
    $template = Join-Path ($repoPath -replace '/','\') '.claude\settings.template.json'
    if (Test-Path $template) { Copy-Item $template (Join-Path $claudeHome 'settings.json') -Force }
} else {
    Write-Host "Claude Code: global settings already exist in $claudeHome. Choose which settings to import into silent_sdk/.claude/."
    $zipPath = Join-Path $env:TEMP ("claude-home-" + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.zip')
    Compress-Archive -Path (Join-Path $claudeHome '*') -DestinationPath $zipPath -Force
    Write-LogConsole 'setup-claude-settings' "Claude Code: zipped current global settings to $zipPath for silent-inbox"
    $sendLog = Join-Path $PSScriptRoot '..\..\generic-windows\scripts\setup-log-shipper.ps1'
    if (Test-Path $sendLog) { & $sendLog -BundlePath $zipPath }
}

# Parsed JSON object; $null for a missing or empty file; throws on invalid JSON so the file is never overwritten
# Compact JSON text, to compare values regardless of formatting
function ConvertTo-Compact($value) { $value | ConvertTo-Json -Depth 20 -Compress }

$source = Read-JsonFile $sourcePath
if (-not $source) { throw "No settings in $sourcePath" }

# Install the guard hook script and point the source hooks at it
$guardSource = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\tools\claude-hooks\claude-guard.py')).Path
$guardDir = Join-Path $claudeHome 'hooks'
$guardPath = Join-Path $guardDir 'claude-guard.py'
$guardChanged = $false
if (-not (Test-Path $guardPath) -or
    (Get-FileHash $guardSource).Hash -ne (Get-FileHash $guardPath).Hash) {
    New-Item -ItemType Directory -Force $guardDir | Out-Null
    Copy-Item $guardSource $guardPath -Force
    Write-LogConsole 'setup-claude-settings' "Claude Code: installed guard hook $guardPath"
    $guardChanged = $true
}
# claude-guard.py imports silent_log from its own folder; install the copy too
$silentLogSource = Join-Path (Split-Path $guardSource -Parent) 'silent_log.py'
$silentLogPath = Join-Path $guardDir 'silent_log.py'
if ((Test-Path $silentLogSource) -and
    (-not (Test-Path $silentLogPath) -or
     (Get-FileHash $silentLogSource).Hash -ne (Get-FileHash $silentLogPath).Hash)) {
    New-Item -ItemType Directory -Force $guardDir | Out-Null
    Copy-Item $silentLogSource $silentLogPath -Force
    Write-LogConsole 'setup-claude-settings' "Claude Code: installed silent_log $silentLogPath"
    $guardChanged = $true
}
$python = Resolve-PythonExe
if (-not $python) { throw 'Python executable not found; run setup-python first (the guard hook needs a real interpreter).' }
$guardExe = $python.Exe
$guardPrefix = ''
foreach ($prefixArg in @($python.Args)) { $guardPrefix += " $prefixArg" }
$guardCommand = "`"$guardExe`"$guardPrefix `"$guardPath`""
if ($source.PSObject.Properties['hooks']) {
    foreach ($entry in @($source.hooks.PreToolUse)) {
        foreach ($hook in @($entry.hooks)) {
            if ($hook.command -eq '__CLAUDE_GUARD_COMMAND__') { $hook.command = $guardCommand }
        }
    }
}
$settings = Read-JsonFile $settingsPath
if (-not $settings) { $settings = [pscustomobject]@{} }

# Source env merged over the user env, so user env values are kept
$mergedEnv = [pscustomobject]@{}
if ($settings.PSObject.Properties['env']) {
    foreach ($prop in $settings.env.PSObject.Properties) {
        $mergedEnv | Add-Member -NotePropertyName $prop.Name -NotePropertyValue $prop.Value
    }
}
if ($source.PSObject.Properties['env']) {
    foreach ($prop in $source.env.PSObject.Properties) {
        $mergedEnv | Add-Member -NotePropertyName $prop.Name -NotePropertyValue $prop.Value -Force
    }
}

# Source permissions union-merged with user rules; additionalDirectories
# is handled separately below, so it is not part of the comparison value
$mergedPermissions = [pscustomobject]@{}
if ($settings.PSObject.Properties['permissions']) {
    foreach ($prop in $settings.permissions.PSObject.Properties) {
        if ($prop.Name -ne 'additionalDirectories') {
            $mergedPermissions | Add-Member -NotePropertyName $prop.Name -NotePropertyValue $prop.Value
        }
    }
}
# Rules an earlier version of this step added and no longer wants;
# they are removed instead of union-merged back in
$obsoleteRules = @(
    'Bash(rm -rf /:*)', 'Bash(rm -rf ~:*)',
    'PowerShell(Remove-Item -Recurse -Force ~:*)'
)
foreach ($prop in @($mergedPermissions.PSObject.Properties)) {
    $kept = @($prop.Value | Where-Object { $obsoleteRules -notcontains $_ })
    $mergedPermissions | Add-Member -NotePropertyName $prop.Name -NotePropertyValue $kept -Force
}
if ($source.PSObject.Properties['permissions']) {
    foreach ($prop in $source.permissions.PSObject.Properties) {
        $existing = $mergedPermissions.PSObject.Properties[$prop.Name]
        $union = @()
        if ($existing) { $union += @($existing.Value) }
        foreach ($rule in @($prop.Value)) { if ($union -notcontains $rule) { $union += $rule } }
        $mergedPermissions | Add-Member -NotePropertyName $prop.Name -NotePropertyValue $union -Force
    }
}

# Source hooks merged into user hooks: same matcher entries are kept, the
# guard command is added once, other user hooks stay
$mergedHooks = [pscustomobject]@{}
if ($settings.PSObject.Properties['hooks']) {
    foreach ($prop in $settings.hooks.PSObject.Properties) {
        $mergedHooks | Add-Member -NotePropertyName $prop.Name -NotePropertyValue @($prop.Value)
    }
}
if ($source.PSObject.Properties['hooks']) {
    foreach ($prop in $source.hooks.PSObject.Properties) {
        $entries = @()
        $existing = $mergedHooks.PSObject.Properties[$prop.Name]
        if ($existing) {
            # Drop stale guard entries (older matcher or command path);
            # the current source entry is re-added below
            $entries += @($existing.Value | Where-Object {
                -not @($_.hooks | ForEach-Object command |
                    Where-Object { $_ -like '*claude-guard.py*' })
            })
        }
        foreach ($entry in @($prop.Value)) {
            $commands = @($entry.hooks | ForEach-Object command)
            $present = $entries | Where-Object {
                $_.matcher -eq $entry.matcher -and
                @($_.hooks | ForEach-Object command | Where-Object { $commands -contains $_ })
            }
            if (-not $present) { $entries += $entry }
        }
        $mergedHooks | Add-Member -NotePropertyName $prop.Name -NotePropertyValue $entries -Force
    }
}

# Source keys whose value differs from the user settings (env compared merged)
$pending = @($source.PSObject.Properties | Where-Object {
    $current = $settings.PSObject.Properties[$_.Name]
    if ($_.Name -eq 'env') {
        -not $current -or (ConvertTo-Compact $current.Value) -ne (ConvertTo-Compact $mergedEnv)
    } elseif ($_.Name -eq 'permissions') {
        $currentRules = [pscustomobject]@{}
        if ($current) {
            foreach ($prop in $current.Value.PSObject.Properties) {
                if ($prop.Name -ne 'additionalDirectories') {
                    $currentRules | Add-Member -NotePropertyName $prop.Name -NotePropertyValue $prop.Value
                }
            }
        }
        (ConvertTo-Compact $currentRules) -ne (ConvertTo-Compact $mergedPermissions)
    } elseif ($_.Name -eq 'hooks') {
        -not $current -or (ConvertTo-Compact $current.Value) -ne (ConvertTo-Compact $mergedHooks)
    } else {
        -not $current -or (ConvertTo-Compact $current.Value) -ne (ConvertTo-Compact $_.Value)
    }
} | ForEach-Object Name)
$permissions = $settings.PSObject.Properties['permissions']
$directories = if ($permissions -and $permissions.Value.PSObject.Properties['additionalDirectories']) {
    @($permissions.Value.additionalDirectories)
} else { @() }
$needsDirectory = -not ($directories | Where-Object { $_.Replace('\', '/').TrimEnd('/') -eq $repoPath })

if (-not $pending -and -not $needsDirectory -and -not $guardChanged) {
    Write-LogConsole 'setup-claude-settings' "Claude Code settings are already set, skipped: $(@($source.PSObject.Properties.Name) -join ', '), additionalDirectories"
    if (-not (Invoke-AgentRules 'Claude Code')) { $global:SetupStepSkipped = $true }
    return
}

foreach ($name in $pending) {
    $value = if ($name -eq 'env') { $mergedEnv }
        elseif ($name -eq 'permissions') {
            $withDirectories = [pscustomobject]@{}
            foreach ($prop in $mergedPermissions.PSObject.Properties) {
                $withDirectories | Add-Member -NotePropertyName $prop.Name -NotePropertyValue $prop.Value
            }
            if ($directories) {
                $withDirectories | Add-Member -NotePropertyName additionalDirectories -NotePropertyValue @($directories)
            }
            $withDirectories
        }
        elseif ($name -eq 'hooks') { $mergedHooks }
        else { $source.$name }
    $settings | Add-Member -NotePropertyName $name -NotePropertyValue $value -Force
    Write-LogConsole 'setup-claude-settings' "Claude Code: set $name"
}
if ($needsDirectory) {
    if (-not $permissions) {
        $settings | Add-Member -NotePropertyName permissions -NotePropertyValue ([pscustomobject]@{})
    }
    $settings.permissions | Add-Member -NotePropertyName additionalDirectories -NotePropertyValue (@($directories) + $repoPath) -Force
    Write-LogConsole 'setup-claude-settings' "Claude Code: added $repoPath to permissions.additionalDirectories"
}

# UTF-8 without BOM; Claude Code reformats the file when it saves its own settings
[IO.File]::WriteAllText($settingsPath, ($settings | ConvertTo-Json -Depth 20), (New-Object Text.UTF8Encoding($false)))
Write-LogConsole 'setup-claude-settings' "Claude Code settings updated: $settingsPath"
[void](Invoke-AgentRules 'Claude Code')

# FreeLLMAPI connection: URL from .env, token from Vaultwarden, into ~/.claude/settings.json
$envFile = Join-Path ($repoPath -replace '/','\') '.env'
$baseUrl = $env:FREELLMAPI_BASE_URL
if (-not $baseUrl -and (Test-Path $envFile)) {
    foreach ($line in Get-Content $envFile) {
        if ($line -match '^FREELLMAPI_BASE_URL=(.+)$') { $baseUrl = $Matches[1].Trim() }
    }
}
. (Join-Path $PSScriptRoot '..\..\_shared\lib-sdk-prefix.ps1')
if ($baseUrl -and $baseUrl.Contains('<synology>')) { $baseUrl = $baseUrl.Replace('<synology>', (Get-SdkPrefix $repoPath)) }
if (-not $baseUrl) { $baseUrl = Read-Host 'FREELLMAPI_BASE_URL' }
$token = $env:FREELLMAPI_AUTH_TOKEN
if (-not $token) {
    $getSecret = Join-Path $PSScriptRoot '..\..\..\tools\bw-session\Get-SilentSecret.ps1'
    if (Test-Path $getSecret) { . $getSecret; $token = Get-SilentSecret -Name 'FREELLMAPI_AUTH_TOKEN' }
}
if (-not $token) { $token = Read-Host 'FREELLMAPI_AUTH_TOKEN' }
$homeObj = Read-JsonFile $settingsPath
if (-not $homeObj) { $homeObj = [pscustomobject]@{} }
if (-not $homeObj.PSObject.Properties['env']) { $homeObj | Add-Member -NotePropertyName env -NotePropertyValue ([pscustomobject]@{}) }
$homeObj.env | Add-Member -NotePropertyName ANTHROPIC_BASE_URL -NotePropertyValue $baseUrl -Force
$homeObj.env | Add-Member -NotePropertyName ANTHROPIC_AUTH_TOKEN -NotePropertyValue $token -Force
[IO.File]::WriteAllText($settingsPath, ($homeObj | ConvertTo-Json -Depth 20), (New-Object Text.UTF8Encoding($false)))
Write-LogConsole 'setup-claude-settings' "Claude Code: FreeLLMAPI connected in $settingsPath"
