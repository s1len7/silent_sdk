# Standalone layout-fix entry point (manual/CLI debugging).
# The tray runs the same steps in-process through layout-fix-lib.ps1 without
# spawning a child PowerShell; this script stays for manual runs.
param([string]$Workspace = 'work-set')
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
. (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'layout-fix-lib.ps1')

$cli = Get-LayoutFixCliPath
if (-not $cli) {
    Write-Output 'PowerToys WorkspacesCLI not found.'
    exit 6
}
& $cli launch --name $Workspace --timeout 60 | Out-Null
$exitCode = if ($null -ne $LASTEXITCODE) { [int]$LASTEXITCODE } else { -1 }
try {
    $adjust = Sync-LayoutFixWindow -Workspace $Workspace
    if ($null -ne $adjust -and $adjust.Errors.Count -gt 0) {
        Write-Warning ($adjust.Errors -join '; ')
    }
} catch {
    Write-Warning $_.Exception.Message
}
$outcome = Get-LayoutFixOutcome -ExitCode $exitCode
Write-Output $outcome.Text
exit $exitCode
