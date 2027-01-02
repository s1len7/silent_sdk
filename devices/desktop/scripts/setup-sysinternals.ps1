# Setup Sysinternals Suite to Program Files and add it to the machine PATH. Run as admin.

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
$pathVerifyLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-path-verify.ps1' }
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-sysinternals' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$dest = "$env:ProgramFiles\Sysinternals"

# Already installed, in the machine PATH and with the EULA accepted
$done = (Test-Path "$dest\procexp.exe") -and
    ([Environment]::GetEnvironmentVariable('Path', 'Machine') -split ';') -contains $dest -and
    (Get-ItemProperty HKCU:\Software\Sysinternals -ErrorAction SilentlyContinue).EulaAccepted -eq 1
if ($done) {
    Write-LogConsole 'setup-sysinternals' "Sysinternals Suite is already installed, skipped: $dest"
    $global:SetupStepSkipped = $true
    Test-FreshCommandPath 'procexp'
    return
}

$zip  = "$env:TEMP\SysinternalsSuite.zip"
Write-LogConsole 'setup-sysinternals' "Downloading $(Split-Path $zip -Leaf)"
& curl.exe -fL --progress-bar -o $zip 'https://download.sysinternals.com/files/SysinternalsSuite.zip'
if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
Expand-ArchiveWithHeartbeat -LiteralPath $zip -DestinationPath $dest -Force

$path = [Environment]::GetEnvironmentVariable('Path', 'Machine')
if (($path -split ';') -notcontains $dest) {
    [Environment]::SetEnvironmentVariable('Path', "$path;$dest", 'Machine')
    Test-FreshCommandPath 'procexp'
}
$env:Path += ";$dest"

# Skip the EULA dialog on first run of each tool (current user)
New-Item HKCU:\Software\Sysinternals -Force | Out-Null
Set-ItemProperty -Path HKCU:\Software\Sysinternals -Name EulaAccepted -Value 1 -Type DWord
Write-LogConsole 'setup-sysinternals' "Sysinternals Suite setup done: $dest"
