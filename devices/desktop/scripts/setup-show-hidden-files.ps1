# Show hidden files and folders for the current user. Run as admin.
# Same setting as File Explorer Options > View > "Show hidden files, folders, and drives".
# Changes HKCU only, so the change itself does not need elevation; the full Setup runs as admin.
# Restart Explorer to apply. The previous value is logged; no backup is kept.

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'
$hideFileEx = 'HideFileEx'

$current = Get-ItemProperty $key -ErrorAction SilentlyContinue
$previous = $current.$hideFileEx

if ($previous -eq 0) {
    Write-Host 'Hidden files and folders are already shown, skipped'
    $global:SetupStepSkipped = $true
    return
}

if (-not (Test-Path $key)) { New-Item -Path $key -Force | Out-Null }
Set-ItemProperty -Path $key -Name $hideFileEx -Value 0 -Type DWord
Write-Host "Hidden files and folders shown (previous: $previous)"

try {
    Stop-Process -Name explorer -Force -ErrorAction Stop
    Start-Process explorer.exe
    Write-Host 'Explorer restarted'
} catch {
    Write-Warning "Could not restart Explorer: $($_.Exception.Message)"
}