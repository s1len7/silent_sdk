# Telemetry opt-out helpers shared by the agent setup steps.
# Each step sets the tool's official opt-out (config file value or user
# environment variable) so usage statistics and data sharing stay off, and
# rerunning the step repairs the setting if it was removed or turned back on.
# The helpers return $true when they changed something, so a step can tell a
# repair apart from a plain skip.

# Merge dotted keys into a JSON config file, keeping every other key.
# Creates the file when missing. Invalid JSON is never overwritten.
# Example: Set-JsonConfigValue $path @{ 'privacy.usageStatisticsEnabled' = $false }
# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

function Set-JsonConfigValue {
    param([string]$Path, [hashtable]$Values)
    $config = $null
    if (Test-Path $Path) {
        $text = [IO.File]::ReadAllText($Path)
        if ($text.Trim()) {
            try { $config = $text | ConvertFrom-Json }
            catch { throw "Invalid JSON in ${Path}, fix or remove it: $($_.Exception.Message)" }
        }
    }
    if (-not $config) { $config = [pscustomobject]@{} }
    $changed = $false
    foreach ($key in $Values.Keys) {
        $parts = $key -split '\.'
        $node = $config
        for ($i = 0; $i -lt $parts.Count - 1; $i++) {
            $child = $node.PSObject.Properties[$parts[$i]]
            if (-not $child -or $child.Value -isnot [pscustomobject]) {
                $node | Add-Member -NotePropertyName $parts[$i] -NotePropertyValue ([pscustomobject]@{}) -Force
                $changed = $true
            }
            $node = $node.($parts[$i])
        }
        $leaf = $parts[$parts.Count - 1]
        $current = $node.PSObject.Properties[$leaf]
        if (-not $current -or $current.Value -ne $Values[$key]) {
            $node | Add-Member -NotePropertyName $leaf -NotePropertyValue $Values[$key] -Force
            $changed = $true
        }
    }
    if ($changed) {
        New-Item -ItemType Directory -Force (Split-Path $Path) | Out-Null
        [IO.File]::WriteAllText($Path, ($config | ConvertTo-Json -Depth 20), (New-Object Text.UTF8Encoding($false)))
        Write-LogConsole 'lib-telemetry' "Telemetry off: $($Values.Keys -join ', ') in $Path"
    }
    return $changed
}

# Set one value in a TOML section, keeping the rest of the file as text.
# Example: Set-TomlConfigValue $path 'analytics' 'enabled' 'false'
function Set-TomlConfigValue {
    param([string]$Path, [string]$Section, [string]$Key, [string]$Value)
    $lines = @()
    if (Test-Path $Path) { $lines = @([IO.File]::ReadAllLines($Path)) }
    $sectionIndex = -1
    $keyIndex = -1
    $inSection = $false
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match '^\s*\[([^\]]+)\]\s*$') {
            $inSection = ($Matches[1].Trim() -eq $Section)
            if ($inSection) { $sectionIndex = $i }
            continue
        }
        if ($inSection -and $lines[$i] -match "^\s*$Key\s*=") { $keyIndex = $i }
    }
    $newLine = "$Key = $Value"
    if ($keyIndex -ge 0 -and $lines[$keyIndex].Trim() -eq $newLine) { return $false }
    if ($keyIndex -ge 0) {
        $lines[$keyIndex] = $newLine
    } elseif ($sectionIndex -ge 0) {
        $lines = @($lines[0..$sectionIndex]) + $newLine + @($lines[($sectionIndex + 1)..($lines.Count - 1)])
    } else {
        if ($lines.Count -gt 0 -and $lines[$lines.Count - 1].Trim()) { $lines += '' }
        $lines += "[$Section]"
        $lines += $newLine
    }
    New-Item -ItemType Directory -Force (Split-Path $Path) | Out-Null
    [IO.File]::WriteAllText($Path, (($lines -join "`n") + "`n"), (New-Object Text.UTF8Encoding($false)))
    Write-LogConsole 'lib-telemetry' "Telemetry off: [$Section] $newLine in $Path"
    return $true
}

# Set a user environment variable (new terminals only; already running
# programs keep the old value until they restart).
function Set-UserEnvValue {
    param([string]$Name, [string]$Value)
    if ([Environment]::GetEnvironmentVariable($Name, 'User') -eq $Value) { return $false }
    [Environment]::SetEnvironmentVariable($Name, $Value, 'User')
    Write-LogConsole 'lib-telemetry' "Telemetry off: user environment variable $Name=$Value (applies to new terminals)"
    return $true
}

# Broadcast a user environment change so Explorer and new terminals pick it up.
# SetEnvironmentVariable already broadcasts WM_SETTINGCHANGE, but only inside
# the session that calls it: from an SSH session (session 0) the notice never
# reaches the interactive desktop, so a PATH entry added over SSH stays
# invisible to new cmd windows until logoff. From session 0 this runs the
# same broadcast once in the interactive session through a one-time
# scheduled task (/it) and removes the task again. When nobody is logged on
# interactively the task cannot run; the change then applies at next logon.
function Send-UserEnvChange {
    $sessionId = (Get-Process -Id $PID).SessionId
    if ($sessionId -ne 0) {
        [Environment]::SetEnvironmentVariable('SILENT_SDK_ENV_NOTIFY', '1', 'User')
        [Environment]::SetEnvironmentVariable('SILENT_SDK_ENV_NOTIFY', $null, 'User')
        return $true
    }
    $explorer = Get-Process explorer -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $explorer) {
        Write-LogConsole 'lib-telemetry' 'No interactive session found; the environment change applies at next logon'
        return $false
    }
    $taskName = 'silent-sdk-env-notify'
    $script = Join-Path $env:TEMP 'silent-sdk-env-notify.ps1'
    [IO.File]::WriteAllText($script, "[Environment]::SetEnvironmentVariable('SILENT_SDK_ENV_NOTIFY', '1', 'User')`n[Environment]::SetEnvironmentVariable('SILENT_SDK_ENV_NOTIFY', `$null, 'User')`n",
        (New-Object Text.UTF8Encoding($false)))
    try {
        & schtasks /create /tn $taskName /tr "conhost.exe --headless powershell -NoProfile -ExecutionPolicy Bypass -File `"$script`"" /sc once /st 00:00 /it /f | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "schtasks /create failed: exit code $LASTEXITCODE" }
        & schtasks /run /tn $taskName | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "schtasks /run failed: exit code $LASTEXITCODE" }
        Start-Sleep -Seconds 3
        Write-LogConsole 'lib-telemetry' 'Sent the environment change notice to the interactive session'
        return $true
    } finally {
        & schtasks /delete /tn $taskName /f 2>&1 | Out-Null
        Remove-Item $script -ErrorAction SilentlyContinue
    }
}
