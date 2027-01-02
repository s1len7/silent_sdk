# Setup Docker Desktop (includes Docker Engine/CLI/Compose) with the WSL 2 backend. Run as admin.
# Reboot afterwards so the WSL features take effect.
# Settings: do not start Docker Desktop at sign-in, and do not open the dashboard on start.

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

# Apply the two startup settings in the current user's Docker settings file,
# keeping every other setting as it is. Returns $true when a change was made.
function Set-DockerStartupSetting {
    [CmdletBinding(SupportsShouldProcess)]
    param()
    $settingsPath = "$env:APPDATA\Docker\settings-store.json"
    $settings = [ordered]@{}
    if (Test-Path $settingsPath) {
        $existing = Get-Content $settingsPath -Raw | ConvertFrom-Json
        foreach ($property in $existing.PSObject.Properties) { $settings[$property.Name] = $property.Value }
    }
    $changed = $false
    if ($settings['AutoStart'] -ne $false) { $settings['AutoStart'] = $false; $changed = $true }
    if ($settings['OpenUIOnStartupDisabled'] -ne $true) { $settings['OpenUIOnStartupDisabled'] = $true; $changed = $true }
    if ($changed -and $PSCmdlet.ShouldProcess($settingsPath, 'Apply Docker Desktop startup settings')) {
        New-Item -ItemType Directory -Force (Split-Path $settingsPath) | Out-Null
        $settings | ConvertTo-Json | Set-Content $settingsPath -Encoding UTF8
        Write-LogConsole 'setup-docker' 'Docker Desktop startup settings applied: no auto-start at sign-in, no dashboard on start'
    }
    return ($changed -and -not $WhatIfPreference)
}

# Already installed and the current user can use it: Docker Desktop keeps itself up to date
$installed = Test-Path "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe"
$member = Get-LocalGroupMember docker-users -ErrorAction SilentlyContinue | Where-Object Name -like "*\$env:USERNAME"
if ($installed -and $member) {
    if (-not (Set-DockerStartupSetting)) {
        Write-LogConsole 'setup-docker' 'Docker Desktop is already installed, skipped'
        $global:SetupStepSkipped = $true
    }
    return
}
if ($installed) {
    Add-LocalGroupMember docker-users -Member $env:USERNAME
    Set-DockerStartupSetting | Out-Null
    Write-LogConsole 'setup-docker' "Docker Desktop is already installed, added $env:USERNAME to docker-users"
    return
}

# WSL 2 prerequisites
foreach ($f in 'Microsoft-Windows-Subsystem-Linux', 'VirtualMachinePlatform') {
    dism.exe /online /enable-feature /featurename:$f /all /norestart | Out-Null
    if ($LASTEXITCODE -notin 0, 3010) { throw "Enabling $f failed: exit code $LASTEXITCODE" }
}
# wsl.exe writes UTF-16; without this the console shows garbled Korean
$previousEncoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [Text.Encoding]::Unicode
    wsl.exe --update
} finally {
    [Console]::OutputEncoding = $previousEncoding
}
if ($LASTEXITCODE -ne 0) { Write-Warning 'wsl --update failed, run it again after reboot' }

$exe = "$env:TEMP\DockerDesktopInstaller.exe"
Write-LogConsole 'setup-docker' 'Downloading the Docker Desktop installer'
& curl.exe -fL --progress-bar -o $exe 'https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe'
if ($LASTEXITCODE -ne 0) { throw "Docker Desktop installer download failed: exit code $LASTEXITCODE" }

$p = Wait-ProcessWithHeartbeat -FilePath $exe -ArgumentList 'install --quiet --accept-license --backend=wsl-2' -Label 'installing Docker Desktop'
if ($p.ExitCode -notin 0, 3010) { throw "Docker Desktop installer failed: exit code $($p.ExitCode)" }

# Let the current user use Docker without admin
Add-LocalGroupMember docker-users -Member $env:USERNAME -ErrorAction SilentlyContinue
Set-DockerStartupSetting | Out-Null
Write-LogConsole 'setup-docker' 'Docker Desktop setup done (reboot required)'
