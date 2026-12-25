# Setup Microsoft PC Manager (Store app 9PM860492SZD) via winget. Run as admin.
# Needs winget: setup-winget.ps1 runs before this step and installs it when missing (e.g. LTSC).

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'

# Windows 11 has the same cleanup and startup tools built in, so PC Manager is only installed on Windows 10
$build = [int](Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').CurrentBuildNumber
if ($build -ge 22000) {
    Write-LogConsole 'setup-pcmanager' 'PC Manager is not installed on Windows 11, skipped'
    $global:SetupStepSkipped = $true
    return
}

# LTSC and IoT editions have no Microsoft Store, so the msstore source cannot
# install PC Manager there. Check the edition directly, like setup-rdp.ps1.
$edition = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion').EditionID
if ($edition -like 'IoT*' -or $edition -like '*EnterpriseS*') {
    Write-LogConsole 'setup-pcmanager' "PC Manager needs the Microsoft Store, not available on $edition, skipped"
    $global:SetupStepSkipped = $true
    return
}

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# winget.exe: the per-user app alias, or whatever is on PATH
$winget = "$env:LOCALAPPDATA\Microsoft\WindowsApps\winget.exe"
if (-not (Test-Path $winget)) { $winget = (Get-Command winget -ErrorAction SilentlyContinue).Source }
if (-not $winget) { throw 'winget not found. Run setup-winget.ps1 first' }

# The msstore source can also be missing or disabled on other editions
& $winget source list --name msstore | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-LogConsole 'setup-pcmanager' 'winget msstore source is not available, PC Manager skipped'
    $global:SetupStepSkipped = $true
    return
}

# Already installed (winget list exits 0 when the package is found)
& $winget list --id 9PM860492SZD --exact --accept-source-agreements | Out-Null
if ($LASTEXITCODE -eq 0) {
    Write-LogConsole 'setup-pcmanager' 'PC Manager is already installed, skipped'
    $global:SetupStepSkipped = $true
    return
}

& $winget install --id 9PM860492SZD -s msstore --accept-package-agreements --accept-source-agreements
# -1978335189 (0x8A15002B): already installed / no newer version, treated as success
if ($LASTEXITCODE -notin 0, -1978335189) { throw "PC Manager setup failed: exit code $LASTEXITCODE" }
Write-LogConsole 'setup-pcmanager' 'PC Manager setup done'
