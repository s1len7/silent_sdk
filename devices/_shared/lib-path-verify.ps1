# Shared fresh-terminal PATH verification for setup modules.
# Dot-source this file, then call Test-FreshCommandPath '<command>' after
# changing the user PATH and on the skip path.

# silent-log: status lines go through Write-LogConsole; fall back to plain
# Write-Host output when the helper is not available (standalone copy).
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLog = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLog -and (Test-Path -LiteralPath $silentLog)) { . $silentLog }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
    Remove-Variable silentLog -ErrorAction SilentlyContinue
}

function Test-FreshCommandPath([string]$Command) {
    # Verify the command resolves with the registry Machine+User PATH, the
    # PATH a newly opened terminal gets. The current process PATH is not
    # proof: an SSH install does not reach the interactive session.
    $freshPath = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
        [Environment]::GetEnvironmentVariable('Path', 'User')
    $savedPath = $env:Path
    try {
        $env:Path = $freshPath
        $found = Get-Command $Command -ErrorAction SilentlyContinue
    } finally {
        $env:Path = $savedPath
    }
    if (-not $found) {
        throw "$Command does not resolve with the registry PATH; PATH registration is broken"
    }
    Write-LogConsole 'lib-path-verify' "Verified with fresh-terminal PATH: $($found.Source)"
}
