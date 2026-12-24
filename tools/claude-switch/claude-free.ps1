param([Parameter(Mandatory = $true, Position = 0)][string]$Prompt)
. (Join-Path $PSScriptRoot 'claude-profiles.ps1')
Invoke-ClaudeFree --print $Prompt
exit $LASTEXITCODE
