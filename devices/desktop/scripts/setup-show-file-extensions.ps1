# Show file extensions for known file types for the current user. Run as admin.
# Same setting as File Explorer Options > View > "Hide extensions for known file types" unchecked.
# Changes HKCU only, so the change itself does not need elevation; the full Setup runs as admin.
# Restart Explorer to apply. The previous value is logged; no backup is kept.

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'
$hideFileExt = 'HideFileExt'

$current = Get-ItemProperty $key -ErrorAction SilentlyContinue
$previous = $current.$hideFileExt

if ($previous -eq 0) {
    Write-Host 'File extensions are already shown, skipped'
    $global:SetupStepSkipped = $true
    return
}

if (-not (Test-Path $key)) { New-Item -Path $key -Force | Out-Null }
Set-ItemProperty -Path $key -Name $hideFileExt -Value 0 -Type DWord
Write-Host "File extensions shown (previous: $previous)"

try {
    Stop-Process -Name explorer -Force -ErrorAction Stop
    Start-Process explorer.exe
    Write-Host 'Explorer restarted'
} catch {
    Write-Warning "Could not restart Explorer: $($_.Exception.Message)"
}