# Shared fresh-terminal PATH verification for setup modules.
# Dot-source this file, then call Test-FreshCommandPath '<command>' after
# changing the user PATH and on the skip path.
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
    Write-Host "Verified with fresh-terminal PATH: $($found.Source)"
}
