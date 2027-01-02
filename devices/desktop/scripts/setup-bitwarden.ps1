# Setup the Bitwarden desktop app (desktop only): install the official
# per-user NSIS installer so the app can act as the SSH agent for the SSH
# key items stored in Vaultwarden, disable the Windows OpenSSH
# Authentication Agent service that would claim the same agent pipe
# (\\.\pipe\openssh-ssh-agent), and point the app at the Vaultwarden
# server in devices/desktop/.env (VAULTWARDEN_URL), the same .env the
# Bitwarden CLI step reads. The URL is never written to this repo or logs.
# Run as admin (disabling the service needs it).
# The app is not launched and no login is done here: on first run, log in,
# then turn on Settings > App settings > Enable SSH agent by hand. The
# agent only serves keys while the vault is unlocked.
# Docs: https://bitwarden.com/help/ssh-agent/
#       https://bitwarden.com/help/configure-clients-selfhost/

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

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
$deviceDir = Split-Path $PSScriptRoot
$envFile = Join-Path $deviceDir '.env'
$envExample = Join-Path $deviceDir '.env.example'
. (Join-Path $repoRoot 'tools\shared\lib-env-file.ps1')
$placeholder = 'https://vaultwarden.<synology-ddns>.synology.me'

# Per-user install lands in %LOCALAPPDATA%\Programs\Bitwarden; an earlier
# all-users install lands in %ProgramFiles%\Bitwarden. Either one counts.
$appPaths = @(
    "$env:LOCALAPPDATA\Programs\Bitwarden\Bitwarden.exe",
    "$env:ProgramFiles\Bitwarden\Bitwarden.exe"
)
$appExe = $appPaths | Where-Object { Test-Path $_ } | Select-Object -First 1

# The Windows OpenSSH agent service must not claim the agent pipe.
# It may not exist when the OpenSSH client capability is not installed.
$agentService = Get-Service -Name 'ssh-agent' -ErrorAction SilentlyContinue
$serviceDisabled = (-not $agentService) -or ($agentService.StartType -eq 'Disabled' -and $agentService.Status -ne 'Running')

# Read VAULTWARDEN_URL from .env, same handling as setup-bitwarden-cli.ps1:
# create .env from the example on first run, and report why the server
# step must be skipped instead of guessing a URL.
function Get-VaultwardenUrl {
    if (Initialize-EnvFile -EnvFile $envFile -EnvExample $envExample) {
        return [pscustomobject]@{ Url = $null; Reason = "Created $envFile. Replace the example VAULTWARDEN_URL, then run this step again." }
    }
    $values = @{}
    foreach ($line in Get-Content $envFile) {
        if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$') {
            $values[$Matches[1]] = $Matches[2].Trim('"', "'")
        }
    }
    $serverUrl = $values['VAULTWARDEN_URL']
    if (-not $serverUrl) {
        return [pscustomobject]@{ Url = $null; Reason = "VAULTWARDEN_URL is empty in $envFile. Add the Vaultwarden URL and run this step again." }
    }
    if ($serverUrl -eq $placeholder) {
        return [pscustomobject]@{ Url = $null; Reason = "Replace the example VAULTWARDEN_URL in $envFile, then run this step again." }
    }
    if ($serverUrl -notmatch '^https://') { throw 'VAULTWARDEN_URL must use HTTPS' }
    return [pscustomobject]@{ Url = $serverUrl.TrimEnd('/'); Reason = $null }
}

# The desktop app keeps its settings in %APPDATA%\Bitwarden\data.json.
# The self-hosted server lives under global_environment_environment.
$dataFile = "$env:APPDATA\Bitwarden\data.json"
function Get-ConfiguredServer {
    if (-not (Test-Path $dataFile)) { return $null }
    $data = Get-Content -LiteralPath $dataFile -Raw -Encoding UTF8 | ConvertFrom-Json
    $environment = $data.global_environment_environment
    if ($environment -and $environment.region -eq 'Self-hosted' -and $environment.urls) {
        return ([string]$environment.urls.base).TrimEnd('/')
    }
    return $null
}

$server = Get-VaultwardenUrl
$serverConfigured = $server.Url -and ((Get-ConfiguredServer) -eq $server.Url)

if ($appExe -and $serviceDisabled -and $serverConfigured) {
    Write-LogConsole 'setup-bitwarden' "Bitwarden desktop app is already installed, connected to Vaultwarden, and the OpenSSH agent service is disabled, skipped: $appExe"
    $global:SetupStepSkipped = $true
    return
}

$installedNow = $false
if ($appExe) {
    Write-LogConsole 'setup-bitwarden' "Bitwarden desktop app is already installed, skipped: $appExe"
} else {
    # Official web installer: a small exe that downloads the app package
    # during setup, so the machine needs internet while it runs.
    $installer = Join-Path $env:TEMP 'Bitwarden-Installer.exe'
    $downloadUrl = 'https://bitwarden.com/download/?app=desktop&platform=windows'
    Write-LogConsole 'setup-bitwarden' 'Downloading the Bitwarden desktop installer'
    & curl.exe -fL --progress-bar -o $installer $downloadUrl
    if ($LASTEXITCODE -ne 0) { throw "Downloading the Bitwarden installer failed: exit code $LASTEXITCODE" }
    # NSIS installer: /S is the silent switch, /currentuser keeps it per-user
    $installLog = Join-Path $logDir 'bitwarden-install.log'
    Write-LogConsole 'setup-bitwarden' 'Installing the Bitwarden desktop app (per-user, silent)'
    $proc = Wait-ProcessWithHeartbeat -FilePath $installer -ArgumentList @('/currentuser', '/S') -Label 'installing Bitwarden'
    "installer=$installer url=$downloadUrl exit_code=$($proc.ExitCode)" |
        Out-File -FilePath $installLog -Encoding utf8
    Remove-Item $installer -Force -ErrorAction SilentlyContinue
    if ($proc.ExitCode -notin 0, 3010) { throw "Bitwarden installer failed: exit code $($proc.ExitCode) (log: $installLog)" }
    $appExe = $appPaths | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $appExe) { throw "Bitwarden desktop app not found after install (expected one of: $($appPaths -join ', '), log: $installLog)" }
    $installedNow = $true
}
$version = (Get-Item $appExe).VersionInfo.FileVersion
if (-not $version) { throw "Could not read the Bitwarden version from $appExe" }
Write-LogConsole 'setup-bitwarden' "Bitwarden desktop app $version`: $appExe"

if (-not $serviceDisabled) {
    Write-LogConsole 'setup-bitwarden' 'Disabling the Windows OpenSSH Authentication Agent service (Bitwarden serves the agent pipe)'
    if ($agentService.Status -eq 'Running') { Stop-Service -Name 'ssh-agent' -Force }
    Set-Service -Name 'ssh-agent' -StartupType Disabled
    $agentService = Get-Service -Name 'ssh-agent'
    if ($agentService.StartType -ne 'Disabled' -or $agentService.Status -eq 'Running') {
        throw "OpenSSH Authentication Agent service is not disabled (start type: $($agentService.StartType), status: $($agentService.Status))"
    }
}

# Point the app at Vaultwarden. The app rewrites data.json when it exits,
# so do not edit it while the app is running.
if (-not $server.Url) {
    Write-Host $server.Reason
    if (-not $installedNow) { $global:SetupStepSkipped = $true }
    return
}
if ($serverConfigured) {
    Write-LogConsole 'setup-bitwarden' 'Bitwarden desktop app is already connected to Vaultwarden'
} elseif (Get-Process -Name 'Bitwarden' -ErrorAction SilentlyContinue) {
    Write-LogConsole 'setup-bitwarden' 'Bitwarden desktop app is running. Close it and run this step again to set the Vaultwarden server.'
    if (-not $installedNow) { $global:SetupStepSkipped = $true }
    return
} else {
    Write-LogConsole 'setup-bitwarden' 'Configuring the Bitwarden desktop app server'
    New-Item -ItemType Directory -Force (Split-Path $dataFile) | Out-Null
    if (Test-Path $dataFile) {
        $data = Get-Content -LiteralPath $dataFile -Raw -Encoding UTF8 | ConvertFrom-Json
    } else {
        $data = [pscustomobject]@{}
    }
    $environment = [pscustomobject]@{
        region = 'Self-hosted'
        urls   = [pscustomobject]@{ base = $server.Url }
    }
    $data | Add-Member -NotePropertyName 'global_environment_environment' -NotePropertyValue $environment -Force
    $json = $data | ConvertTo-Json -Depth 10
    [IO.File]::WriteAllText($dataFile, $json, (New-Object Text.UTF8Encoding($false)))
    if ((Get-ConfiguredServer) -ne $server.Url) {
        throw 'Bitwarden desktop app server configuration did not match VAULTWARDEN_URL'
    }
    Write-LogConsole 'setup-bitwarden' 'Bitwarden desktop app is connected to Vaultwarden'
}

Write-LogConsole 'setup-bitwarden' "Bitwarden desktop app $version setup done"
Write-Host 'On first run: log in, then turn on Settings > App settings > Enable SSH agent'
