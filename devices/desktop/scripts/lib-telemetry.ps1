# Telemetry opt-out helpers shared by the agent setup steps.
# Each step sets the tool's official opt-out (config file value or user
# environment variable) so usage statistics and data sharing stay off, and
# rerunning the step repairs the setting if it was removed or turned back on.
# The helpers return $true when they changed something, so a step can tell a
# repair apart from a plain skip.

# Merge dotted keys into a JSON config file, keeping every other key.
# Creates the file when missing. Invalid JSON is never overwritten.
# Example: Set-JsonConfigValue $path @{ 'privacy.usageStatisticsEnabled' = $false }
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
        Write-Host "Telemetry off: $($Values.Keys -join ', ') in $Path"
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
    Write-Host "Telemetry off: [$Section] $newLine in $Path"
    return $true
}

# Set a user environment variable (new terminals only; already running
# programs keep the old value until they restart).
function Set-UserEnvValue {
    param([string]$Name, [string]$Value)
    if ([Environment]::GetEnvironmentVariable($Name, 'User') -eq $Value) { return $false }
    [Environment]::SetEnvironmentVariable($Name, $Value, 'User')
    Write-Host "Telemetry off: user environment variable $Name=$Value (applies to new terminals)"
    return $true
}
