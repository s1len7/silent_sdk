# Set the File Explorer start location to This PC for the current user. Run as admin.
# Same setting as File Explorer Options > General > "Open File Explorer to" > "This PC".
# Changes HKCU only, so the change itself does not need elevation; the full Setup runs as admin.
# Restart Explorer to apply. The previous value is logged; no backup is kept.

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'
$launchTo = 'LaunchTo'

$current = Get-ItemProperty $key -ErrorAction SilentlyContinue
$previous = $current.$launchTo

if ($previous -eq 1) {
    Write-Host 'File Explorer already starts at This PC, skipped'
    $global:SetupStepSkipped = $true
    return
}

if (-not (Test-Path $key)) { New-Item -Path $key -Force | Out-Null }
Set-ItemProperty -Path $key -Name $launchTo -Value 1 -Type DWord
Write-Host "File Explorer start location changed to This PC (previous: $previous)"

try {
    Stop-Process -Name explorer -Force -ErrorAction Stop
    Start-Process explorer.exe
    Write-Host 'Explorer restarted'
} catch {
    Write-Warning "Could not restart Explorer: $($_.Exception.Message)"
}