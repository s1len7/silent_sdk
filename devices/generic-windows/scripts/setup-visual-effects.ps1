# Set visual effects to best performance for the current user. Run as admin.
# Sets VisualFXSetting to 2 and writes the best-performance UserPreferencesMask.
# Sign out, sign back in, or reboot to apply all effects.
# Changes HKCU only, so elevation is not strictly required; the full Setup runs as admin.
# The previous values are logged; no backup is kept.
# Windows 10 only (all editions/builds, incl. IoT LTSC); Windows 11 skips.

# silent-log: status lines go through Write-LogConsole; fall back to plain
# Write-Host output when the helper is not available (standalone copy).
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLog = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLog -and (Test-Path -LiteralPath $silentLog)) { . $silentLog }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
    Remove-Variable silentLog -ErrorAction SilentlyContinue
}

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Test-Windows10 {
    param()
    $osPath = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
    if (-not (Test-Path $osPath)) { return $false }
    $os = Get-ItemProperty -Path $osPath -Name 'ProductName' -ErrorAction SilentlyContinue
    if ($null -eq $os -or [string]::IsNullOrWhiteSpace($os.ProductName)) { return $false }
    return ($os.ProductName -like 'Windows 10*')
}

if (-not (Test-Windows10)) {
    $os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -Name 'ProductName' -ErrorAction SilentlyContinue
    Write-LogConsole 'setup-visual-effects' "Skipping: Windows 10 only ($($os.ProductName)); Windows 11 is not configured by this step"
    $global:SetupStepSkipped = $true
    return
}

$visualEffectsKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects'
$desktopKey = 'HKCU:\Control Panel\Desktop'
$maskValueName = 'UserPreferencesMask'
$bestPerformanceMask = [byte[]](0x9E, 0x12, 0x03, 0x80, 0x10, 0x00, 0x00, 0x00)

function Test-Mask {
    param($Actual, [byte[]]$Expected)
    if ($null -eq $Actual) { return $false }
    $actual = @($Actual)
    if ($actual.Count -ne $Expected.Count) { return $false }
    for ($i = 0; $i -lt $Expected.Count; $i++) {
        if ($actual[$i] -ne $Expected[$i]) { return $false }
    }
    return $true
}

function Format-Mask {
    param($Actual)
    if ($null -eq $Actual) { return '(none)' }
    return (@($Actual) | ForEach-Object { $_.ToString('X2') }) -join ' '
}

$current = Get-ItemProperty $visualEffectsKey -ErrorAction SilentlyContinue
$previousSetting = $current.VisualFXSetting
$desktop = Get-ItemProperty $desktopKey -ErrorAction SilentlyContinue
$previousMask = $desktop.$maskValueName

if ($previousSetting -eq 2 -and (Test-Mask $previousMask $bestPerformanceMask)) {
    Write-LogConsole 'setup-visual-effects' 'Visual effects are already set to best performance, skipped'
    $global:SetupStepSkipped = $true
    return
}

if (-not (Test-Path $visualEffectsKey)) { New-Item -Path $visualEffectsKey -Force | Out-Null }
if (-not (Test-Path $desktopKey)) { New-Item -Path $desktopKey -Force | Out-Null }
Set-ItemProperty -Path $visualEffectsKey -Name 'VisualFXSetting' -Value 2 -Type DWord
Set-ItemProperty -Path $desktopKey -Name $maskValueName -Value $bestPerformanceMask -Type Binary
Write-LogConsole 'setup-visual-effects' "Visual effects set to best performance (previous VisualFXSetting: $previousSetting, previous mask: $(Format-Mask $previousMask))"
Write-LogConsole 'setup-visual-effects' 'Sign out, sign back in, or reboot for all effects to apply'
