# Setup the Hermes -> agent-bridge provider connection.
#
# Dependency chain this step guarantees, in setup order after Python,
# Freebuff CLI, Kilo CLI, Hermes Agent and Junie CLI exist. The three CLI
# commands must exist; their logins are not configured or checked here:
#   Hermes /model custom:agent-bridge:junie|kilo|freebuff
#     -> providers.agent-bridge in %LOCALAPPDATA%\hermes\config.yaml
#        (key_env AGENT_BRIDGE_API_KEY in %LOCALAPPDATA%\hermes\.env)
#     -> agent-bridge middleware on 127.0.0.1 (agent-bridge logon task,
#        tools/silent-tray/agent-bridge/config.json token and enabled models)
#     -> junie / kilo adapters, freebuff adapter -> freebuff-bridge (7799)
# The old provider name custom:agent-relay is migrated to
# custom:agent-bridge: the agent-relay block and its .env keys are removed.
# Token values are never printed. Changed config files are backed up
# first; a file inside this repository is backed up outside it under
# %LOCALAPPDATA%\silent-sdk\backups so a token-bearing backup can never be
# committed. The providers.agent-bridge block is rewritten in canonical
# form, as is the model_overrides.custom:agent-bridge block, so extra
# keys or comments inside those blocks move to the backup.
# After a provider change, restart the Hermes gateway/Desktop app to apply
# it, and reselect /model custom:agent-bridge:... in existing rooms.
# Telemetry: none added. The middleware binds 127.0.0.1 only and its
# usage.log records no conversation body or token. Hermes telemetry is
# turned off by setup-hermes-agent.ps1. Ads: none.
#
# -CheckOnly reports what would change without writing files, registering
# or starting the task.

param([switch]$CheckOnly)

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
$module = 'setup-hermes-agent-bridge'
$repoRoot = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
$bridgeDir = Join-Path $repoRoot 'tools\silent-tray\agent-bridge'
$bridgeConfigPath = Join-Path $bridgeDir 'config.json'
$bridgeExamplePath = Join-Path $bridgeDir 'config.example.json'
$hermesHome = if ($env:HERMES_HOME) { $env:HERMES_HOME } else { Join-Path $env:LOCALAPPDATA 'hermes' }
$hermesYamlPath = Join-Path $hermesHome 'config.yaml'
$hermesEnvPath = Join-Path $hermesHome '.env'
$taskName = 'agent-bridge'
$envKey = 'AGENT_BRIDGE_API_KEY'
$defaultPort = 14674
$modelNames = @('junie', 'kilo', 'freebuff')
$script:backedUp = @{}

function Backup-FileOnce([string]$Path) {
    if ($CheckOnly -or $script:backedUp[$Path] -or -not (Test-Path -LiteralPath $Path)) { return }
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    if ($Path.StartsWith($repoRoot, [StringComparison]::OrdinalIgnoreCase)) {
        $backupDir = Join-Path $env:LOCALAPPDATA 'silent-sdk\backups'
        New-Item -ItemType Directory -Force $backupDir | Out-Null
        $backup = Join-Path $backupDir "$(Split-Path -Leaf (Split-Path -Parent $Path))-$(Split-Path -Leaf $Path).bak-$stamp"
    } else {
        $backup = "$Path.bak-$stamp"
    }
    Copy-Item -LiteralPath $Path -Destination $backup
    $script:backedUp[$Path] = $backup
    Write-LogConsole $module "Backed up $Path to $backup"
}

function Write-Utf8NoBom([string]$Path, [string]$Text) {
    # A repository file may carry a token; keep its temp copy outside the
    # repository too, so an interrupted write leaves nothing committable.
    if ($Path.StartsWith($repoRoot, [StringComparison]::OrdinalIgnoreCase)) {
        $tempDir = Join-Path $env:LOCALAPPDATA 'silent-sdk\backups'
        New-Item -ItemType Directory -Force $tempDir | Out-Null
        $temp = Join-Path $tempDir "$(Split-Path -Leaf $Path).tmp-$PID"
    } else {
        $temp = "$Path.tmp-$PID"
    }
    [IO.File]::WriteAllText($temp, $Text, (New-Object Text.UTF8Encoding($false)))
    Move-Item -LiteralPath $temp -Destination $Path -Force
}

function Get-Newline([string]$Text) {
    if ($Text -match "`r`n") { return "`r`n" }
    return "`n"
}

function Merge-ObjectValue($Object, [string]$Name, $Value) {
    $current = $Object.PSObject.Properties[$Name]
    if ($current -and $current.Value -eq $Value) { return $false }
    $Object | Add-Member -NotePropertyName $Name -NotePropertyValue $Value -Force
    return $true
}

# agent-bridge config.json: localhost host, a fixed port, a token, and the
# three models Hermes exposes enabled. Everything else is kept as is.
function Sync-BridgeConfig {
    if (-not (Test-Path -LiteralPath $bridgeExamplePath)) {
        throw "agent-bridge example config not found: $bridgeExamplePath"
    }
    $example = [IO.File]::ReadAllText($bridgeExamplePath) | ConvertFrom-Json
    $config = $null
    if (Test-Path -LiteralPath $bridgeConfigPath) {
        try { $config = [IO.File]::ReadAllText($bridgeConfigPath) | ConvertFrom-Json }
        catch { throw "Invalid JSON in ${bridgeConfigPath}, fix or remove it: $($_.Exception.Message)" }
    }
    if ($config -and $config -isnot [pscustomobject]) {
        throw "agent-bridge config root must be a JSON object: $bridgeConfigPath"
    }
    $changed = $false
    $isNewConfig = -not $config
    if ($isNewConfig) {
        $config = $example
        $changed = $true
        # A fresh Hermes connection must not open the other example model
        # routes; only the three Hermes models start enabled.
        foreach ($prop in $config.models.PSObject.Properties) {
            if ($prop.Name -notin $modelNames) {
                [void](Merge-ObjectValue -Object $prop.Value -Name 'enabled' -Value $false)
            }
        }
    }
    if (Merge-ObjectValue -Object $config -Name 'host' -Value '127.0.0.1') { $changed = $true }
    $port = 0
    if ($config.PSObject.Properties['port']) { [void][int]::TryParse([string]$config.port, [ref]$port) }
    if ($port -le 0 -or $port -gt 65535) {
        [void](Merge-ObjectValue -Object $config -Name 'port' -Value $defaultPort)
        $port = $defaultPort
        $changed = $true
    } elseif ($config.port -isnot [int]) {
        [void](Merge-ObjectValue -Object $config -Name 'port' -Value $port)
        $changed = $true
    }
    $token = if ($config.PSObject.Properties['token']) { [string]$config.token } else { '' }
    if ($token -and $config.token -isnot [string]) {
        [void](Merge-ObjectValue -Object $config -Name 'token' -Value $token)
        $changed = $true
    }
    if ($token -and $token -notmatch '^[A-Za-z0-9_\-\.]{16,}$') {
        throw "agent-bridge token in $bridgeConfigPath is too short or contains characters that Hermes .env cannot carry unquoted. Rotate it in config.json and every client, then rerun this step"
    }
    if (-not $token) {
        $bytes = New-Object byte[] 32
        [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
        $token = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
        [void](Merge-ObjectValue -Object $config -Name 'token' -Value $token)
        $changed = $true
    }
    if ($config.PSObject.Properties['models'] -and $config.models -isnot [pscustomobject]) {
        throw "agent-bridge config models must be a JSON object: $bridgeConfigPath"
    }
    if (-not $config.PSObject.Properties['models']) {
        [void](Merge-ObjectValue -Object $config -Name 'models' -Value ([pscustomobject]@{}))
        $changed = $true
    }
    foreach ($name in $modelNames) {
        if (-not $config.models.PSObject.Properties[$name]) {
            $seed = $example.models.$name
            if (-not $seed) { throw "Model $name missing in $bridgeExamplePath" }
            $config.models | Add-Member -NotePropertyName $name -NotePropertyValue $seed
            $changed = $true
        }
        if ($config.models.$name -isnot [pscustomobject]) {
            throw "agent-bridge config models.$name must be a JSON object: $bridgeConfigPath"
        }
        $route = $config.models.$name
        if ($route.enabled -isnot [bool] -or -not $route.enabled) {
            [void](Merge-ObjectValue -Object $route -Name 'enabled' -Value $true); $changed = $true
        }
        if ($route.adapter -cne $name) {
            [void](Merge-ObjectValue -Object $route -Name 'adapter' -Value $name); $changed = $true
        }
        # Keys from another adapter make the middleware refuse to start.
        $foreignKeys = @('command', 'prompt_mode', 'output_format', 'acp_command')
        if ($name -ne 'freebuff') { $foreignKeys += 'bridge_url', 'bridge_api_key' }
        if ($name -ne 'junie') { $foreignKeys += 'allowed_tools' }
        foreach ($key in $foreignKeys) {
            if ($route.PSObject.Properties[$key]) {
                $route.PSObject.Properties.Remove($key); $changed = $true
            }
        }
        if ($name -eq 'junie') {
            $rawTools = if ($route.allowed_tools -is [array]) { @($route.allowed_tools) }
                        elseif ($route.allowed_tools) { @([string]$route.allowed_tools) }
                        else { @() }
            $tools = @($rawTools | Where-Object { $_ -in 'Read', 'Glob', 'Grep' } | Select-Object -Unique)
            if ($tools.Count -eq 0) { $tools = @('Read', 'Glob', 'Grep') }
            if ($route.allowed_tools -isnot [array] -or ($tools -join ',') -cne (@($route.allowed_tools) -join ',')) {
                [void](Merge-ObjectValue -Object $route -Name 'allowed_tools' -Value $tools); $changed = $true
            }
        }
        foreach ($key in 'model', 'bridge_api_key') {
            $prop = $route.PSObject.Properties[$key]
            if ($prop -and $null -ne $prop.Value -and ($prop.Value -isnot [string] -or -not $prop.Value)) {
                throw "agent-bridge config models.$name.$key must be a non-empty string: $bridgeConfigPath"
            }
        }
        $timeoutProp = $route.PSObject.Properties['timeout_seconds']
        if ($timeoutProp -and $null -ne $timeoutProp.Value -and
            (($timeoutProp.Value -isnot [int] -and $timeoutProp.Value -isnot [long]) -or $timeoutProp.Value -lt 1)) {
            throw "agent-bridge config models.$name.timeout_seconds must be a positive integer: $bridgeConfigPath"
        }
        $fallbackProp = $route.PSObject.Properties['fallback_models']
        if ($fallbackProp -and $null -ne $fallbackProp.Value) {
            $fallbacks = @($fallbackProp.Value)
            if ($fallbackProp.Value -isnot [array] -or
                @($fallbacks | Where-Object { $_ -isnot [string] -or $_ -notmatch '^[A-Za-z0-9_\-]+$' }).Count -gt 0 -or
                @($fallbacks | Select-Object -Unique).Count -ne $fallbacks.Count) {
                throw "agent-bridge config models.$name.fallback_models must be a list of unique model names: $bridgeConfigPath"
            }
        }
        $workDir = $route.PSObject.Properties['working_directory']
        if (-not $workDir -or -not [string]$workDir.Value) {
            [void](Merge-ObjectValue -Object $route -Name 'working_directory' -Value $example.models.$name.working_directory)
            $changed = $true
            $workDir = $route.PSObject.Properties['working_directory']
        }
        $workPath = [Environment]::ExpandEnvironmentVariables([string]$workDir.Value)
        $workPath = [regex]::Replace($workPath, '\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?', {
            param($match)
            $value = [Environment]::GetEnvironmentVariable($match.Groups[1].Value)
            if ($null -eq $value) { $match.Value } else { $value }
        })
        if ($workPath -eq '~') { $workPath = $env:USERPROFILE }
        elseif ($workPath.StartsWith('~/') -or $workPath.StartsWith('~\')) {
            $workPath = Join-Path $env:USERPROFILE $workPath.Substring(2)
        }
        if (-not [IO.Path]::IsPathRooted($workPath)) { $workPath = Join-Path $bridgeDir $workPath }
        if (-not (Test-Path -LiteralPath $workPath -PathType Container)) {
            throw "agent-bridge config models.$name.working_directory does not exist: $($workDir.Value) ($bridgeConfigPath)"
        }
    }
    $freebuffUrlProp = $config.models.freebuff.PSObject.Properties['bridge_url']
    if ($freebuffUrlProp -and $freebuffUrlProp.Value) {
        $normalizedUrl = ([string]$freebuffUrlProp.Value).TrimEnd('/')
        if ($normalizedUrl -notmatch '^http://127\.0\.0\.1(:\d+)?$') {
            throw "agent-bridge config models.freebuff.bridge_url must be http://127.0.0.1 with an optional port: $bridgeConfigPath"
        }
        if (Merge-ObjectValue -Object $config.models.freebuff -Name 'bridge_url' -Value $normalizedUrl) { $changed = $true }
    }
    if ($changed -and -not $CheckOnly) {
        Backup-FileOnce $bridgeConfigPath
        Write-Utf8NoBom $bridgeConfigPath (($config | ConvertTo-Json -Depth 20) + "`n")
    }
    if ($changed) {
        Write-LogConsole $module "agent-bridge config $(if ($CheckOnly) { 'would be repaired' } else { 'repaired' }): $bridgeConfigPath (port $port, models $($modelNames -join '/') enabled)"
    }
    $bridgeUrl = 'http://127.0.0.1:7799'
    if ($config.models.freebuff.PSObject.Properties['bridge_url'] -and $config.models.freebuff.bridge_url) {
        $bridgeUrl = ([string]$config.models.freebuff.bridge_url).TrimEnd('/')
    }
    return @{ Changed = $changed; Port = $port; Token = $token; FreebuffUrl = $bridgeUrl }
}

function Get-PythonwPath {
    # Installed Python first: PATH can hold a Store stub or a stale venv.
    $candidate = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\pythonw.exe" -ErrorAction SilentlyContinue |
        Sort-Object { try { [version]$_.VersionInfo.FileVersion } catch { [version]'0.0' } } -Descending |
        Select-Object -First 1
    if ($candidate) { return $candidate.FullName }
    $command = Get-Command pythonw.exe -ErrorAction SilentlyContinue
    if ($command -and $command.Source -notlike '*\WindowsApps\*') { return $command.Source }
    return $null
}

# The middleware logon task. A disabled task means the user turned the
# bridge off on purpose; setup does not resurrect it.
function Sync-BridgeTask {
    $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if ($task -and -not $task.Settings.Enabled) {
        Write-LogConsole $module "Task $taskName is disabled by the user; the Hermes provider will not answer until it is enabled"
        $script:dependencyWarning = $true
        return @{ Changed = $false; Disabled = $true }
    }
    $pythonw = Get-PythonwPath
    if (-not $pythonw) { throw 'pythonw.exe not found. Run the Python setup step first' }
    $arguments = "`"$(Join-Path $bridgeDir 'middleware.py')`" --config `"$bridgeConfigPath`""
    $actionOk = $false
    if ($task -and @($task.Actions).Count -eq 1) {
        $action = $task.Actions[0]
        $actionOk = $action.Execute -eq $pythonw -and $action.Arguments -eq $arguments -and
            $action.WorkingDirectory -eq $bridgeDir
    }
    $triggerOk = $false
    $settingsOk = $false
    if ($task) {
        if (@($task.Triggers).Count -eq 1) {
            $trigger = $task.Triggers[0]
            $triggerOk = $trigger.CimClass.CimClassName -eq 'MSFT_TaskLogonTrigger' -and $trigger.Enabled -and
                (-not $trigger.UserId -or $trigger.UserId -eq $env:USERNAME -or $trigger.UserId -like "*\$env:USERNAME")
        }
        $principalOk = ($task.Principal.UserId -eq $env:USERNAME -or $task.Principal.UserId -like "*\$env:USERNAME") -and
            [string]$task.Principal.LogonType -eq 'S4U' -and
            [string]$task.Principal.RunLevel -eq 'Limited'
        $settingsOk = $principalOk -and
            [string]$task.Settings.ExecutionTimeLimit -in 'PT0S', '' -and
            [int]$task.Settings.RestartCount -ge 3 -and
            [string]$task.Settings.RestartInterval -eq 'PT1M' -and
            [string]$task.Settings.MultipleInstances -eq 'IgnoreNew' -and
            -not $task.Settings.DisallowStartIfOnBatteries -and
            -not $task.Settings.StopIfGoingOnBatteries
    }
    $changed = $false
    if (-not $actionOk -or -not $triggerOk -or -not $settingsOk) {
        $changed = $true
        if (-not $CheckOnly) {
            $action = New-ScheduledTaskAction -Execute $pythonw -Argument $arguments -WorkingDirectory $bridgeDir
            $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
            $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited
            $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
                -ExecutionTimeLimit (New-TimeSpan -Hours 0) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
                -MultipleInstances IgnoreNew
            Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger `
                -Principal $principal -Settings $settings -Force | Out-Null
        }
        Write-LogConsole $module "Task $taskName $(if ($CheckOnly) { 'would be registered' } else { 'registered' }): logon, pythonw middleware.py"
    }
    return @{ Changed = $changed; Disabled = $false }
}

function Invoke-BridgeTaskRestart {
    if ($CheckOnly) { return }
    $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if ($task -and $task.State -eq 'Running') {
        Stop-ScheduledTask -TaskName $taskName
        $deadline = (Get-Date).AddSeconds(15)
        while ((Get-Date) -lt $deadline -and
               (Get-ScheduledTask -TaskName $taskName).State -eq 'Running') {
            Start-Sleep -Seconds 1
        }
        if ((Get-ScheduledTask -TaskName $taskName).State -eq 'Running') {
            throw "Task $taskName did not stop within 15 seconds; not starting a second instance"
        }
    }
    Start-ScheduledTask -TaskName $taskName
}

function Test-BridgeModelSet([int]$Port, [string]$Token) {
    try {
        $health = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/health" -UseBasicParsing -TimeoutSec 5
        if ($health.StatusCode -ne 200) { return @('health') }
    } catch { return @('health') }
    try {
        $result = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/v1/models" `
            -Headers @{ Authorization = "Bearer $Token" } -TimeoutSec 10
        $ids = @($result.data | ForEach-Object { $_.id })
        return @($modelNames | Where-Object { $ids -notcontains $_ })
    } catch { return @('models') }
}

function Wait-BridgeModelSet([int]$Port, [string]$Token) {
    $deadline = (Get-Date).AddSeconds(30)
    $missing = Test-BridgeModelSet $Port $Token
    while ($missing.Count -gt 0 -and (Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 2
        $missing = Test-BridgeModelSet $Port $Token
    }
    return $missing
}

# Replace one entry inside a top-level YAML section, keeping every other
# entry and the rest of the file. RemoveNames lists the old and new entry
# names; Block is the canonical new entry. Returns the new lines and
# whether anything changed.
function Merge-YamlSectionEntry($Lines, [string]$Section, $RemoveNames, $Block) {
    $sectionStart = -1
    $sectionEnd = $Lines.Count
    for ($i = 0; $i -lt $Lines.Count; $i++) {
        if ($sectionStart -lt 0 -and $Lines[$i] -match "^${Section}:\s*$") { $sectionStart = $i; continue }
        if ($sectionStart -ge 0 -and $Lines[$i] -match '^[A-Za-z_][A-Za-z0-9_-]*:') { $sectionEnd = $i; break }
    }
    $removeRanges = @()
    $insertAt = $null
    $currentBlockOk = $false
    if ($sectionStart -ge 0) {
        $entryStarts = @()
        for ($i = $sectionStart + 1; $i -lt $sectionEnd; $i++) {
            if ($Lines[$i] -match '^  ([A-Za-z0-9_:\-]+):\s*$') {
                $entryStarts += @{ Index = $i; Name = $Matches[1] }
            }
        }
        for ($e = 0; $e -lt $entryStarts.Count; $e++) {
            $start = $entryStarts[$e].Index
            $end = if ($e + 1 -lt $entryStarts.Count) { $entryStarts[$e + 1].Index } else { $sectionEnd }
            # Trailing blank lines belong to the section, not the block.
            while ($end -gt $start -and $Lines[$end - 1].Trim() -eq '') { $end-- }
            if ($entryStarts[$e].Name -in $RemoveNames) {
                if ($null -eq $insertAt) { $insertAt = $start }
                $existing = @($Lines[$start..($end - 1)])
                if (($existing -join "`n") -eq ($Block -join "`n")) { $currentBlockOk = $true }
                $removeRanges += @{ Start = $start; End = $end }
            }
        }
        if ($null -eq $insertAt) { $insertAt = $sectionEnd }
    }
    if ($currentBlockOk -and $removeRanges.Count -eq 1) {
        return @{ Lines = $Lines; Changed = $false }
    }
    $kept = @()
    for ($i = 0; $i -lt $Lines.Count; $i++) {
        $removed = $false
        foreach ($range in $removeRanges) {
            if ($i -ge $range.Start -and $i -lt $range.End) { $removed = $true; break }
        }
        if (-not $removed) { $kept += $Lines[$i] }
    }
    if ($sectionStart -lt 0) {
        if ($kept.Count -gt 0 -and $kept[$kept.Count - 1].Trim()) { $kept += '' }
        $kept += "${Section}:"
        $kept += $Block
    } else {
        # Lines removed before the insert point shift it up.
        $shift = 0
        foreach ($range in $removeRanges) {
            if ($range.Start -lt $insertAt) { $shift += $range.End - $range.Start }
        }
        $at = $insertAt - $shift
        $before = if ($at -gt 0) { @($kept[0..($at - 1)]) } else { @() }
        $after = if ($at -lt $kept.Count) { @($kept[$at..($kept.Count - 1)]) } else { @() }
        $kept = @($before) + @($Block) + @($after)
    }
    return @{ Lines = $kept; Changed = $true }
}

# Refuse YAML shapes the section replacement cannot read safely (quoted or
# inline entries, section headers with trailing values, duplicate
# sections), instead of adding a duplicate entry next to the old one.
function Test-YamlSectionFormat($Lines) {
    foreach ($section in 'providers', 'model_overrides') {
        $headerPattern = '^["'']?' + $section + '["'']?\s*:'
        $headers = @($Lines | Where-Object { $_ -match $headerPattern })
        if ($headers.Count -gt 1) {
            throw "Duplicate $section section in ${hermesYamlPath}; merge it by hand, then rerun this step"
        }
        if ($headers.Count -eq 1 -and $headers[0] -notmatch "^${section}:\s*$") {
            throw "Unsupported $section header in ${hermesYamlPath}: '$($headers[0])'. Use a plain '${section}:' line, then rerun this step"
        }
    }
    $inSection = $false
    foreach ($line in $Lines) {
        if ($line -match '^(providers|model_overrides):\s*$') { $inSection = $true; continue }
        if ($line -match '^\S') { $inSection = $false }
        if ($inSection -and $line -match '^  \S' -and ($line[2] -eq '"' -or $line[2] -eq "'" -or $line -notmatch '^  [A-Za-z0-9_\-\.]+(:[A-Za-z0-9_\-\.]+)*:\s*$')) {
            throw "Unsupported entry format in ${hermesYamlPath}: '$line'. Use a plain two-space entry name with the value on following lines, then rerun this step"
        }
    }
    foreach ($line in $Lines) {
        if ($line -match '^\s+["'']?(custom:)?agent-(relay|bridge)["'']?\s*:\s*\S' -or
            $line -match '^(\s+)["''](custom:)?agent-(relay|bridge)["'']\s*:\s*$' -or
            ($line -match '^(\s+)(custom:)?agent-(relay|bridge)\s+:\s*$') -or
            ($line -match '^(\s+)(custom:)?agent-(relay|bridge):\s*$' -and $Matches[1].Length -ne 2)) {
            throw "Unsupported provider entry format in ${hermesYamlPath}: '$line'. Use a plain two-space entry name, then rerun this step"
        }
    }
}

# The three model CLIs must exist for the provider to answer. Logins are
# not checked here.
function Test-ModelCli {
    $known = @{
        junie = @("$env:USERPROFILE\.local\bin\junie.bat")
        kilo = @("$env:APPDATA\npm\kilo.cmd")
        freebuff = @("$env:APPDATA\npm\freebuff.cmd")
    }
    foreach ($name in $modelNames) {
        if (Get-Command $name -ErrorAction SilentlyContinue) { continue }
        $found = $false
        foreach ($path in $known[$name]) {
            if (Test-Path -LiteralPath $path) { $found = $true }
        }
        if (-not $found) {
            throw "$name CLI not found. Run the $name setup step first, then rerun this step"
        }
    }
}

# providers.agent-bridge in Hermes config.yaml, replacing the old
# agent-relay block, plus the top-level model_overrides entry that marks
# the three models as not supporting Hermes tool calls. A model_overrides
# key nested under the provider is unknown to Hermes and ignored, so the
# override lives at the top level as model_overrides.custom:agent-bridge.
# Other providers, overrides and the rest of the file are kept.
function Sync-HermesProvider([int]$Port) {
    $hermesExe = Join-Path $hermesHome 'bin\hermes.exe'
    if (-not (Test-Path -LiteralPath $hermesExe)) {
        throw "Hermes not found: $hermesExe. Run setup-hermes-agent.ps1 first"
    }
    if (-not (Test-Path -LiteralPath $hermesYamlPath)) {
        throw "Hermes config not found: $hermesYamlPath. Run setup-hermes-agent.ps1 first"
    }
    $providerBlock = @(
        '  agent-bridge:'
        "    api: http://127.0.0.1:$Port/v1"
        '    transport: chat_completions'
        "    key_env: $envKey"
    )
    $overrideBlock = @('  custom:agent-bridge:')
    foreach ($name in $modelNames) {
        $overrideBlock += "    ${name}:"
        $overrideBlock += '      supports_tools: false'
    }
    $raw = [IO.File]::ReadAllText($hermesYamlPath)
    $newline = Get-Newline $raw
    $lines = @($raw -split "`r`n|`n")
    # A trailing newline makes the last split element empty; drop it and
    # re-add exactly one newline when writing.
    if ($lines.Count -gt 0 -and $lines[$lines.Count - 1] -eq '') {
        $lines = @($lines[0..($lines.Count - 2)])
    }
    Test-YamlSectionFormat $lines
    $provider = Merge-YamlSectionEntry -Lines $lines -Section 'providers' -RemoveNames @('agent-relay', 'agent-bridge') -Block $providerBlock
    $lines = $provider.Lines
    $override = Merge-YamlSectionEntry -Lines $lines -Section 'model_overrides' -RemoveNames @(
        'custom:agent-relay', 'custom:agent-bridge') -Block $overrideBlock
    $lines = $override.Lines
    if (-not $provider.Changed -and -not $override.Changed) {
        return $false
    }
    if (-not $CheckOnly) {
        Backup-FileOnce $hermesYamlPath
        Write-Utf8NoBom $hermesYamlPath (($lines -join $newline) + $newline)
    }
    Write-LogConsole $module "Hermes provider custom:agent-bridge $(if ($CheckOnly) { 'would be registered' } else { 'registered' }) in $hermesYamlPath (old custom:agent-relay removed)"
    return $true
}

# The bridge token in Hermes .env under the new key name; old relay keys go.
function Sync-HermesEnvToken([string]$Token) {
    $raw = ''
    if (Test-Path -LiteralPath $hermesEnvPath) { $raw = [IO.File]::ReadAllText($hermesEnvPath) }
    $newline = Get-Newline $raw
    $lines = @()
    if ($raw) {
        $lines = @($raw -split "`r`n|`n")
        if ($lines.Count -gt 0 -and $lines[$lines.Count - 1] -eq '') {
            $lines = @($lines[0..($lines.Count - 2)])
        }
    }
    $kept = @()
    $found = $false
    $changed = $false
    foreach ($line in $lines) {
        if ($line -match '^\s*(export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$') {
            $key = $Matches[2]
            if ($key -eq $envKey) {
                if ($found) { $changed = $true; continue }
                $found = $true
                if ($Matches[1] -or $Matches[3] -ne $Token) { $changed = $true }
                $kept += "$envKey=$Token"
                continue
            }
            if ($key -eq 'AGENT_RELAY_API_KEY' -or $key -like 'HERMES_PROVIDER_AGENT_RELAY_*' -or
                $key -like 'HERMES_PROVIDER_AGENT_MIDDLEWARE_*') {
                $changed = $true
                continue
            }
        }
        $kept += $line
    }
    if (-not $found) { $kept += "$envKey=$Token"; $changed = $true }
    if ($changed -and -not $CheckOnly) {
        Backup-FileOnce $hermesEnvPath
        Write-Utf8NoBom $hermesEnvPath (($kept -join $newline) + $newline)
    }
    if ($changed) {
        Write-LogConsole $module "Hermes .env $envKey $(if ($CheckOnly) { 'would be synced' } else { 'synced' }) with the agent-bridge token (value not printed)"
    }
    return $changed
}

# The freebuff model answers only while the separate freebuff-bridge task
# serves its endpoint. Installing that bridge stays optional
# (tools/silent-tray/agent-bridge/setup-freebuff-bridge.ps1); when its task exists and
# is enabled, this step starts it if it stopped. A disabled task is the
# user's intentional off and is left alone.
function Sync-FreebuffBridge([string]$BridgeUrl) {
    $task = Get-ScheduledTask -TaskName 'freebuff-bridge' -ErrorAction SilentlyContinue
    if (-not $task) {
        Write-LogConsole $module 'freebuff-bridge task not found; the freebuff model will not answer until tools/silent-tray/agent-bridge/setup-freebuff-bridge.ps1 is run'
        $script:dependencyWarning = $true
        return $false
    }
    if (-not $task.Settings.Enabled) {
        Write-LogConsole $module 'freebuff-bridge task is disabled by the user; the freebuff model will not answer until it is enabled'
        $script:dependencyWarning = $true
        return $false
    }
    $healthy = $false
    try {
        $healthy = (Invoke-WebRequest -Uri "$BridgeUrl/health" -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200
    } catch { $healthy = $false }
    if ($healthy -and $task.State -eq 'Running') { return $false }
    if (-not $CheckOnly) {
        if ($task.State -eq 'Running') {
            Stop-ScheduledTask -TaskName 'freebuff-bridge'
            Start-Sleep -Seconds 3
        }
        Start-ScheduledTask -TaskName 'freebuff-bridge'
        $deadline = (Get-Date).AddSeconds(30)
        while (-not $healthy -and (Get-Date) -lt $deadline) {
            Start-Sleep -Seconds 2
            try {
                $healthy = (Invoke-WebRequest -Uri "$BridgeUrl/health" -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200
            } catch { $healthy = $false }
        }
        if (-not $healthy) {
            throw "freebuff-bridge did not answer $BridgeUrl/health after start. Check task freebuff-bridge"
        }
        if ((Get-ScheduledTask -TaskName 'freebuff-bridge').State -ne 'Running') {
            throw 'freebuff-bridge answers but its task is not running; an orphan process holds the port. Check task freebuff-bridge'
        }
    }
    Write-LogConsole $module "freebuff-bridge $(if ($CheckOnly) { 'would be started' } else { 'started' }): $BridgeUrl/health"
    return $true
}

$script:dependencyWarning = $false
Test-ModelCli
$bridge = Sync-BridgeConfig
$task = Sync-BridgeTask
$providerChanged = Sync-HermesProvider $bridge.Port
$envChanged = Sync-HermesEnvToken $bridge.Token
$changed = $bridge.Changed -or $task.Changed -or $providerChanged -or $envChanged

if ($providerChanged -or $envChanged) {
    Write-LogConsole $module 'Restart the Hermes gateway/Desktop app to apply the provider change, and reselect /model custom:agent-bridge:... in existing rooms'
}
if ($task.Disabled) {
    Write-LogConsole $module "Hermes provider custom:agent-bridge $(if ($CheckOnly) { 'would be registered' } else { 'registered' }), but the middleware task is disabled so it will not answer"
    return
}

$missing = Test-BridgeModelSet $bridge.Port $bridge.Token
if ($CheckOnly) {
    if ($bridge.Changed -or $task.Changed -or $missing.Count -gt 0) {
        Write-LogConsole $module 'CheckOnly: the middleware task would be restarted and models rechecked'
        $changed = $true
    }
} elseif ($bridge.Changed -or $task.Changed -or $missing.Count -gt 0 -or
          (Get-ScheduledTask -TaskName $taskName).State -ne 'Running') {
    # A config repair only reaches the running middleware after a restart;
    # the same restart covers a hand-edited config the task never reloaded.
    Invoke-BridgeTaskRestart
    $missing = Wait-BridgeModelSet $bridge.Port $bridge.Token
    if ((Get-ScheduledTask -TaskName $taskName).State -ne 'Running') {
        throw "Task $taskName is not running after restart; an orphan process may hold port $($bridge.Port). Check task $taskName"
    }
    $changed = $true
}
$freebuffChanged = Sync-FreebuffBridge $bridge.FreebuffUrl
$changed = $changed -or $freebuffChanged
if ($missing.Count -gt 0 -and -not $CheckOnly) {
    throw "agent-bridge did not answer with models $($modelNames -join '/') on 127.0.0.1:$($bridge.Port) (missing: $($missing -join ', ')). Check task $taskName and $bridgeConfigPath"
}

if (-not $changed -and -not $script:dependencyWarning) {
    Write-LogConsole $module "Hermes provider custom:agent-bridge already registered and answering, skipped"
    $global:SetupStepSkipped = $true
    return
}
if ($script:dependencyWarning) {
    Write-LogConsole $module "Hermes provider custom:agent-bridge $(if ($CheckOnly) { 'would be registered' } else { 'registered' }), but a dependency above is off so part of it will not answer"
    return
}
Write-LogConsole $module "Hermes provider custom:agent-bridge $(if ($CheckOnly) { 'would be ready' } else { 'ready' }): /model custom:agent-bridge:junie, custom:agent-bridge:kilo, custom:agent-bridge:freebuff"
