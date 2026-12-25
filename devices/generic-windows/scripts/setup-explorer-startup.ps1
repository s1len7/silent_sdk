# Set the File Explorer start location to This PC for the current user.
# Shared by desktop, generic-windows, thinkpad-s2-2g and titan-s260 (Windows 10/11).
# Same setting as File Explorer Options > General > "Open File Explorer to" > "This PC".
# HKCU only, no admin needed; settings apply to the account running this script.
# Restart Explorer to apply. The previous value is logged; no backup is kept.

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
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
Write-LogConsole 'setup-explorer-startup' "Environment: $($os.ProductName) build $($os.CurrentBuild), user: $env:USERNAME"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'
$launchTo = 'LaunchTo'

$current = Get-ItemProperty $key -ErrorAction SilentlyContinue
$previous = $current.$launchTo

if ($previous -eq 1) {
    Write-LogConsole 'setup-explorer-startup' 'File Explorer already starts at This PC, skipped'
    $global:SetupStepSkipped = $true
    return
}

if (-not (Test-Path $key)) { New-Item -Path $key -Force | Out-Null }
Set-ItemProperty -Path $key -Name $launchTo -Value 1 -Type DWord
Write-LogConsole 'setup-explorer-startup' "File Explorer start location changed to This PC (previous: $previous)"

if (Get-Process explorer -ErrorAction SilentlyContinue) {
    try {
        Stop-Process -Name explorer -Force -ErrorAction Stop
        Start-Process explorer.exe
        Write-LogConsole 'setup-explorer-startup' 'Explorer restarted'
    } catch {
        Write-Warning "Could not restart Explorer: $($_.Exception.Message)"
    }
} else {
    Write-LogConsole 'setup-explorer-startup' 'Explorer is not running in this session; the setting applies at next sign-in'
}