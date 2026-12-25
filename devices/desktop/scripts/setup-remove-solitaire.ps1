# Remove Microsoft Solitaire Collection. Run as admin.
# unattend.xml removal at first logon does not always take effect, so setup removes it again.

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

$installed = Get-AppxPackage -AllUsers -Name 'Microsoft.MicrosoftSolitaireCollection' -ErrorAction SilentlyContinue
$provisioned = Get-AppxProvisionedPackage -Online | Where-Object { $_.DisplayName -eq 'Microsoft.MicrosoftSolitaireCollection' }
if (-not $installed -and -not $provisioned) {
    Write-LogConsole 'setup-remove-solitaire' 'Solitaire is not installed, skipped'
    $global:SetupStepSkipped = $true
    return
}

foreach ($pkg in $installed) {
    Remove-AppxPackage -Package $pkg.PackageFullName -AllUsers
}
foreach ($pkg in $provisioned) {
    Remove-AppxProvisionedPackage -Online -PackageName $pkg.PackageName | Out-Null
}
Write-LogConsole 'setup-remove-solitaire' 'Solitaire removed'
