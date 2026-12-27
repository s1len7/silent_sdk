# Turn off Windows ads, suggestions and background extras that cost CPU,
# memory and attention on a low-spec device: lock screen widgets and
# rotating spotlight tips, Start and Settings suggestions, silently
# installed suggested apps, news/interests taskbar feed, web search in the
# search box, Copilot, advertising ID, tailored experiences, Game DVR
# capture and window transparency. Current user (HKCU) only, no admin
# rights needed. Sign out and back in for every surface to pick it up.
# Telemetry: advertising ID and tailored experiences are turned off here;
# no program is installed, so there is no other telemetry to turn off.
# Ads: this module exists to turn Windows ads and suggestions off.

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

# Registry values to guarantee: path, name, value, what it turns off
$settings = @(
    # Lock screen: rotating spotlight picture tips and widgets
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'RotatingLockScreenEnabled', 0, 'lock screen rotating spotlight'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'RotatingLockScreenOverlayEnabled', 0, 'lock screen tips and widgets'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'SubscribedContent-338387Enabled', 0, 'lock screen suggestions'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'SubscribedContent-338393Enabled', 0, 'lock screen status widgets'),
    # Empty detailed-status app = lock screen status set to None; absent
    # value falls back to the default weather widget (Windows 10 22H2)
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Lock Screen', 'DetailedStatusApp', '', 'lock screen status widget'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'ContentDeliveryAllowed', 0, 'content delivery'),
    # Start, Settings and Explorer suggestions and ads
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'SubscribedContent-338388Enabled', 0, 'Start suggestions'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'SubscribedContent-338389Enabled', 0, 'tips and suggestions'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'SubscribedContent-353694Enabled', 0, 'Settings suggestions'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'SubscribedContent-353696Enabled', 0, 'Settings suggestions'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'SubscribedContent-353698Enabled', 0, 'timeline suggestions'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'SystemPaneSuggestionsEnabled', 0, 'Start pane suggestions'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'SilentInstalledAppsEnabled', 0, 'silently installed suggested apps'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'PreInstalledAppsEnabled', 0, 'preinstalled suggested apps'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'OemPreInstalledAppsEnabled', 0, 'OEM suggested apps'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced', 'Start_IrisRecommendations', 0, 'Start recommendations'),
    # News/interests taskbar feed (2 = off) and web search in the search box
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Feeds', 'ShellFeedsTaskbarViewMode', 2, 'news and interests feed'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Search', 'BingSearchEnabled', 0, 'web search in search box'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Search', 'CortanaConsent', 0, 'Cortana'),
    @('HKCU:\Software\Policies\Microsoft\Windows\WindowsCopilot', 'TurnOffWindowsCopilot', 1, 'Copilot'),
    # Advertising ID and tailored experiences
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo', 'Enabled', 0, 'advertising ID'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Privacy', 'TailoredExperiencesWithDiagnosticsDataEnabled', 0, 'tailored experiences'),
    # Game DVR background capture and window transparency (GPU/CPU cost)
    @('HKCU:\System\GameConfigStore', 'GameDVR_Enabled', 0, 'Game DVR'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\GameDVR', 'AppCaptureEnabled', 0, 'game capture'),
    @('HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize', 'EnableTransparency', 0, 'window transparency')
)

$changed = $false
$failed = @()
foreach ($setting in $settings) {
    $path, $name, $value, $label = $setting
    $current = (Get-ItemProperty $path -Name $name -ErrorAction SilentlyContinue).$name
    if ($current -eq $value) { continue }
    try {
        if (-not (Test-Path $path)) { New-Item $path -Force | Out-Null }
        $type = if ($value -is [string]) { 'String' } else { 'DWord' }
        Set-ItemProperty $path -Name $name -Value $value -Type $type -ErrorAction Stop
        Write-LogConsole 'setup-optimization' "Turned off: $label ($name)"
        $changed = $true
    } catch {
        # Some keys are ACL-locked on some builds (Feeds on Windows 11);
        # report and keep applying the rest instead of failing the step
        Write-Warning "Could not turn off $label ($name): $($_.Exception.Message)"
        $failed += $label
    }
}

if (-not $changed -and -not $failed) {
    Write-LogConsole 'setup-optimization' 'Optimization settings already applied, skipped'
    $global:SetupStepSkipped = $true
} elseif (-not $changed) {
    Write-LogConsole 'setup-optimization' "Nothing changed; could not apply: $($failed -join ', ')"
} else {
    Write-LogConsole 'setup-optimization' 'Optimization settings applied; sign out and back in to apply everywhere'
}
