# Setup ZoomIt (Sysinternals) to Program Files and add a Start Menu shortcut. Run as admin.

$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($repoRoot) { Join-Path $repoRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
$heartbeatLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-heartbeat.ps1' }
if (Test-Path -LiteralPath $heartbeatLib) { . $heartbeatLib }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$dest = "$env:ProgramFiles\ZoomIt"
$lnkPath = "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\ZoomIt.lnk"

if ((Test-Path "$dest\ZoomIt64.exe") -and (Test-Path $lnkPath)) {
    Write-LogConsole 'setup-zoomit' "ZoomIt is already installed, skipped: $dest"
    $global:SetupStepSkipped = $true
    return
}

$zip  = "$env:TEMP\ZoomIt.zip"
Write-LogConsole 'setup-zoomit' "Downloading $(Split-Path $zip -Leaf)"
& curl.exe -fL --progress-bar -o $zip 'https://download.sysinternals.com/files/ZoomIt.zip'
if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
Expand-ArchiveWithHeartbeat -LiteralPath $zip -DestinationPath $dest -Force

$lnk = (New-Object -ComObject WScript.Shell).CreateShortcut($lnkPath)
$lnk.TargetPath = "$dest\ZoomIt64.exe"
$lnk.Save()
Write-LogConsole 'setup-zoomit' "ZoomIt setup done: $dest"
