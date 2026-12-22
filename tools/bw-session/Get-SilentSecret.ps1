# Shared secret loader for silent_sdk PowerShell scripts.
# Lookup order:
#   1. Process environment variable ($env:<Name>)
#   2. Bitwarden CLI via stored DPAPI session (tools/bw-session/bw-session.ps1)
#   3. Fallback .env file (default: <repoRoot>/.env)
# Secret values are never printed to stdout or logs.

function Get-SilentDotEnvMap {
    param([string]$Path)
    $map = @{}
    if (-not $Path -or -not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        return $map
    }
    foreach ($raw in Get-Content -LiteralPath $Path -Encoding UTF8) {
        $line = $raw.Trim()
        if ($line -eq '' -or $line.StartsWith('#')) { continue }
        if ($line -match '^export\s+') { $line = $line -replace '^export\s+', '' }
        $ix = $line.IndexOf('=')
        if ($ix -lt 1) { continue }
        $key = $line.Substring(0, $ix).Trim()
        $val = $line.Substring($ix + 1).Trim()
        if ($val.Length -ge 2) {
            $first = $val[0]
            $last = $val[$val.Length - 1]
            if (($first -eq '"' -and $last -eq '"') -or ($first -eq "'" -and $last -eq "'")) {
                $val = $val.Substring(1, $val.Length - 2)
            }
        }
        $map[$key] = $val
    }
    return $map
}

function Get-SilentBwSecret {
    param([Parameter(Mandatory = $true)][string]$Name)
    $bwSessionScript = Join-Path $PSScriptRoot 'bw-session.ps1'
    if (-not (Test-Path -LiteralPath $bwSessionScript -PathType Leaf)) {
        return $null
    }
    try {
        . $bwSessionScript
    } catch {
        return $null
    }
    if (-not $script:BwExe -or -not (Test-Path -LiteralPath $script:BwExe)) {
        return $null
    }
    $sessionKey = $env:BW_SESSION
    if (-not (Test-BwSession $sessionKey)) {
        $sessionKey = Read-BwSession
        if (-not (Test-BwSession $sessionKey)) {
            return $null
        }
    }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $val = & $script:BwExe get password $Name --session $sessionKey --raw 2>$null
        if ($LASTEXITCODE -eq 0 -and -not [string]::IsNullOrWhiteSpace($val)) {
            return ($val | Out-String).Trim()
        }
    } catch {
        return $null
    } finally {
        $ErrorActionPreference = $previous
    }
    return $null
}

function Get-SilentSecret {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [string]$EnvPath
    )
    if (-not $EnvPath) {
        $repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
        $EnvPath = Join-Path $repoRoot '.env'
    }

    $fromEnv = [Environment]::GetEnvironmentVariable($Name)
    if (-not [string]::IsNullOrWhiteSpace($fromEnv)) {
        return $fromEnv.Trim()
    }

    $fromBw = Get-SilentBwSecret -Name $Name
    if (-not [string]::IsNullOrWhiteSpace($fromBw)) {
        return $fromBw
    }

    $map = Get-SilentDotEnvMap -Path $EnvPath
    if ($map.ContainsKey($Name) -and -not [string]::IsNullOrWhiteSpace($map[$Name])) {
        return $map[$Name]
    }

    return $null
}
