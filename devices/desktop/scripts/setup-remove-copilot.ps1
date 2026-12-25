# Remove Microsoft Copilot app and turn off legacy Windows Copilot. Run as admin.
# Covers Windows 10 and 11: remove Microsoft.Copilot package for all users, then set taskbar button and legacy policy per user.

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

$pkgName = 'Microsoft.Copilot'
$advancedKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'
$policyKey = 'HKCU:\Software\Policies\Microsoft\Windows\WindowsCopilot'

$installed = @(Get-AppxPackage -AllUsers -Name $pkgName -ErrorAction SilentlyContinue)
$provisioned = @(Get-AppxProvisionedPackage -Online | Where-Object { $_.DisplayName -eq $pkgName })
$showButton = (Get-ItemProperty -LiteralPath $advancedKey -Name 'ShowCopilotButton' -ErrorAction SilentlyContinue).ShowCopilotButton
$turnOff = (Get-ItemProperty -LiteralPath $policyKey -Name 'TurnOffWindowsCopilot' -ErrorAction SilentlyContinue).TurnOffWindowsCopilot
$buttonHidden = ($showButton -is [int]) -and ($showButton -eq 0)
$policyOff = ($turnOff -is [int]) -and ($turnOff -eq 1)

if (-not $installed -and -not $provisioned -and $buttonHidden -and $policyOff) {
    Write-LogConsole 'setup-remove-copilot' 'Copilot is not installed and is already disabled, skipped'
    $global:SetupStepSkipped = $true
    return
}

foreach ($pkg in $installed) {
    Remove-AppxPackage -Package $pkg.PackageFullName -AllUsers
}
foreach ($pkg in $provisioned) {
    Remove-AppxProvisionedPackage -Online -PackageName $pkg.PackageName | Out-Null
}
if (-not $buttonHidden) {
    if (-not (Test-Path -LiteralPath $advancedKey)) {
        New-Item -Path $advancedKey -Force | Out-Null
    }
    New-ItemProperty -LiteralPath $advancedKey -Name 'ShowCopilotButton' -Value 0 -PropertyType DWord -Force | Out-Null
}
if (-not $policyOff) {
    if (-not (Test-Path -LiteralPath $policyKey)) {
        New-Item -Path $policyKey -Force | Out-Null
    }
    New-ItemProperty -LiteralPath $policyKey -Name 'TurnOffWindowsCopilot' -Value 1 -PropertyType DWord -Force | Out-Null
}
Write-LogConsole 'setup-remove-copilot' 'Copilot removed and disabled'
