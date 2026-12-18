# Remove Microsoft Solitaire Collection. Run as admin.
# unattend.xml removal at first logon does not always take effect, so setup removes it again.

$ErrorActionPreference = 'Stop'

$installed = Get-AppxPackage -AllUsers -Name 'Microsoft.MicrosoftSolitaireCollection' -ErrorAction SilentlyContinue
$provisioned = Get-AppxProvisionedPackage -Online | Where-Object { $_.DisplayName -eq 'Microsoft.MicrosoftSolitaireCollection' }
if (-not $installed -and -not $provisioned) {
    Write-Host 'Solitaire is not installed, skipped'
    $global:SetupStepSkipped = $true
    return
}

foreach ($pkg in $installed) {
    Remove-AppxPackage -Package $pkg.PackageFullName -AllUsers
}
foreach ($pkg in $provisioned) {
    Remove-AppxProvisionedPackage -Online -PackageName $pkg.PackageName | Out-Null
}
Write-Host 'Solitaire removed'
