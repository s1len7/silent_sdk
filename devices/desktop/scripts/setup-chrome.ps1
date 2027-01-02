# Setup the latest Google Chrome (enterprise 64-bit MSI, machine-wide). Run as admin.
# Telemetry: Chrome usage statistics are per-profile settings with no machine-wide off switch in this module; not changed here.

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

# Installer logs go to the setup log folder (TEMP when run alone)
$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }

# Already installed: Chrome keeps itself up to date
$chrome = "$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe" |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if ($chrome) {
    Write-LogConsole 'setup-chrome' "Chrome is already installed, skipped: $chrome"
    $global:SetupStepSkipped = $true
    return
}

$msi = "$env:TEMP\googlechromestandaloneenterprise64.msi"
Write-LogConsole 'setup-chrome' "Downloading $(Split-Path $msi -Leaf)"
& curl.exe -fL --progress-bar -o $msi 'https://dl.google.com/dl/chrome/install/googlechromestandaloneenterprise64.msi'
if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }

$p = Wait-ProcessWithHeartbeat -FilePath 'msiexec.exe' -ArgumentList "/i `"$msi`" /qn /norestart /l*v `"$logDir\chrome-msi.log`"" -Label 'installing Chrome'
if ($p.ExitCode -notin 0, 3010) { throw "Chrome installer failed: exit code $($p.ExitCode)" }
Write-LogConsole 'setup-chrome' 'Chrome setup done'
