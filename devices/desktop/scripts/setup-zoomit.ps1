# Setup ZoomIt (Sysinternals) to Program Files and add a Start Menu shortcut. Run as admin.

$ErrorActionPreference = 'Stop'
$heartbeatLib = Join-Path $PSScriptRoot '..\..\_shared\lib-heartbeat.ps1'
if (Test-Path -LiteralPath $heartbeatLib) { . $heartbeatLib }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$dest = "$env:ProgramFiles\ZoomIt"
$lnkPath = "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\ZoomIt.lnk"

if ((Test-Path "$dest\ZoomIt64.exe") -and (Test-Path $lnkPath)) {
    Write-Host "ZoomIt is already installed, skipped: $dest"
    $global:SetupStepSkipped = $true
    return
}

$zip  = "$env:TEMP\ZoomIt.zip"
Write-Host "Downloading $(Split-Path $zip -Leaf)"
& curl.exe -fL --progress-bar -o $zip 'https://download.sysinternals.com/files/ZoomIt.zip'
if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
Expand-ArchiveWithHeartbeat -LiteralPath $zip -DestinationPath $dest -Force

$lnk = (New-Object -ComObject WScript.Shell).CreateShortcut($lnkPath)
$lnk.TargetPath = "$dest\ZoomIt64.exe"
$lnk.Save()
Write-Host "ZoomIt setup done: $dest"
