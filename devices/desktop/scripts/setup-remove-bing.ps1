# Remove Microsoft Bing Search app. Run as admin.
# unattend.xml removal at first logon does not always take effect, so setup removes it again.

$ErrorActionPreference = 'Stop'

$pkgName = 'Microsoft.BingSearch'
$installed = @(Get-AppxPackage -AllUsers -Name $pkgName -ErrorAction SilentlyContinue)
$provisioned = @(Get-AppxProvisionedPackage -Online | Where-Object { $_.DisplayName -eq $pkgName })
if (-not $installed -and -not $provisioned) {
    Write-Host 'Microsoft Bing is not installed, skipped'
    $global:SetupStepSkipped = $true
    return
}

foreach ($pkg in $installed) {
    Remove-AppxPackage -Package $pkg.PackageFullName -AllUsers
}
foreach ($pkg in $provisioned) {
    Remove-AppxProvisionedPackage -Online -PackageName $pkg.PackageName | Out-Null
}
Write-Host 'Microsoft Bing removed'
