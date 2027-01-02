# Install Tailscale (Windows app) and report the login state. Shared Windows
# module: the desktop module additionally logs in with a Vaultwarden auth key,
# this one never handles secrets and leaves login to the user.
# Installing the service needs admin rights: a non-admin account ends as SKIP,
# an admin account running unelevated (UAC) relaunches this script elevated
# once. Already installed only skips when the service is running, the install
# folder is on PATH, and the backend is connected (Running); a missing piece
# is repaired instead of skipped.
param([switch]$ElevatedRetry)

$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

# silent-log: status lines go through Write-LogConsole; fall back to plain
# Write-Host output when the helper is not available (standalone copy).
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLog = if ($repoRoot) { Join-Path $repoRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLog -and (Test-Path -LiteralPath $silentLog)) { . $silentLog }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
    Remove-Variable silentLog -ErrorAction SilentlyContinue
}


$ErrorActionPreference = 'Stop'
$pathVerifyLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-path-verify.ps1' }
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-tailscale' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null

function Skip-Step($reason) {
    Write-LogConsole 'setup-tailscale' "Tailscale setup skipped: $reason"
    $global:SetupStepSkipped = $true
}

$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
$isElevated = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
Write-LogConsole 'setup-tailscale' "Environment: $($os.ProductName) build $($os.CurrentBuild), admin session: $isElevated"

$candidatePaths = @(
    "$env:ProgramFiles\Tailscale\tailscale.exe",
    "$(${env:'ProgramFiles(x86)'})\Tailscale\tailscale.exe",
    "$env:LOCALAPPDATA\Programs\Tailscale\tailscale.exe"
)
function Find-Tailscale {
    foreach ($p in $candidatePaths) { if (Test-Path $p) { return $p } }
    $cmd = Get-Command tailscale.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}
function Get-BackendState($exe) {
    if (-not $exe) { return $null }
    try {
        $raw = & $exe status --json 2>$null
        if ($LASTEXITCODE -ne 0) { return $null }
        $parsed = $raw | ConvertFrom-Json -ErrorAction SilentlyContinue
        if ($parsed) { return $parsed.BackendState }
    } catch { Write-Verbose "tailscale status failed: $($_.Exception.Message)" }
    return $null
}
function Test-OnPath($dir) {
    foreach ($scope in 'Machine', 'User') {
        $entries = [Environment]::GetEnvironmentVariable('Path', $scope) -split ';' |
            ForEach-Object { $_.Trim().TrimEnd('\') }
        if ($entries -contains $dir.TrimEnd('\')) { return $true }
    }
    return $false
}

$exe = Find-Tailscale
$service = Get-Service -Name 'Tailscale' -ErrorAction SilentlyContinue
$backend = Get-BackendState $exe
$onPath = $exe -and (Test-OnPath (Split-Path $exe))
Write-LogConsole 'setup-tailscale' "Tailscale state: exe '$exe', service '$($service.Status)', backend '$backend', on PATH: $onPath"

if ($exe -and $service -and $service.Status -eq 'Running' -and $onPath -and $backend -eq 'Running') {
    Skip-Step 'Tailscale is already installed, running, on PATH and connected'
    Test-FreshCommandPath 'tailscale'
    return
}

# Install and service repair need an elevated session
$needsAdmin = (-not $exe) -or (-not $service) -or ($service.Status -ne 'Running')
if ($needsAdmin -and -not $isElevated) {
    $canElevate = [bool]($identity.Groups | Where-Object { $_.Value -eq 'S-1-5-32-544' })
    if (-not $canElevate -or $ElevatedRetry) {
        Skip-Step "no admin rights for $($identity.Name); install Tailscale as administrator, then sign in from the Tailscale app"
        return
    }
    Write-LogConsole 'setup-tailscale' 'Tailscale setup needs admin rights, relaunching elevated (UAC prompt)'
    try {
        $proc = Start-Process powershell -Verb RunAs -Wait -PassThru -ArgumentList @(
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-ElevatedRetry')
    } catch {
        Skip-Step "elevation was declined or failed: $($_.Exception.Message)"
        return
    }
    if ($proc.ExitCode -ne 0) { throw "Elevated Tailscale setup failed: exit code $($proc.ExitCode)" }
    Write-LogConsole 'setup-tailscale' 'Tailscale setup done in the elevated window'
    return
}

$didWork = $false
if (-not $exe -or -not $service) {
    # Partial install leftovers (exe without service or the reverse) also
    # go through the MSI, which repairs the missing piece
    # Install logs stay in the repo logs folder so they are easy to find.
    # The folder is created up front and stale log files are removed first:
    # a log file held open or left by another account makes the MSI fail
    # with error 1622 (log file open error)
    New-Item -ItemType Directory -Force $logDir | Out-Null
    $installLog = Join-Path $logDir 'tailscale-install.log'
    Remove-Item $installLog -Force -ErrorAction SilentlyContinue
    function Install-TailscaleMsi {
        $msi = "$env:TEMP\tailscale-setup-latest-amd64.msi"
        Write-LogConsole 'setup-tailscale' "Downloading $(Split-Path $msi -Leaf)"
        & curl.exe -fL --progress-bar -o $msi 'https://pkgs.tailscale.com/stable/tailscale-setup-latest-amd64.msi'
        if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
        Write-LogConsole 'setup-tailscale' 'Installing Tailscale (MSI, silent)'
        $p = Start-Process msiexec.exe -ArgumentList @('/i', "`"$msi`"", '/quiet', '/norestart', '/log', "`"$installLog`"") -Wait -PassThru
        if ($p.ExitCode -ne 0 -and $p.ExitCode -ne 3010) {
            throw "Tailscale MSI install failed: exit code $($p.ExitCode) (log: $installLog)"
        }
    }
    # Official distribution is the MSI from pkgs.tailscale.com
    Install-TailscaleMsi
    $exe = Find-Tailscale
    if (-not $exe) { throw 'tailscale.exe not found after install' }
    $didWork = $true
    Write-LogConsole 'setup-tailscale' "Tailscale installed: $exe"
}

$service = Get-Service -Name 'Tailscale' -ErrorAction SilentlyContinue
if (-not $service) { throw 'Tailscale service not found after install' }
if ($service.Status -ne 'Running') {
    Write-LogConsole 'setup-tailscale' 'Starting the Tailscale service'
    Start-Service -Name 'Tailscale'
    $service.WaitForStatus('Running', [TimeSpan]::FromSeconds(30))
    $didWork = $true
}

$installDir = Split-Path $exe
if (-not (Test-OnPath $installDir)) {
    $scope = if ($isElevated) { 'Machine' } else { 'User' }
    $path = [Environment]::GetEnvironmentVariable('Path', $scope)
    if ($path -and -not $path.EndsWith(';')) { $path = "$path;" }
    [Environment]::SetEnvironmentVariable('Path', "$path$installDir", $scope)
    Test-FreshCommandPath 'tailscale'
    Write-LogConsole 'setup-tailscale' "Added $installDir to the $scope PATH (open a new terminal to use tailscale)"
    $didWork = $true
}

$backend = Get-BackendState $exe
if ($backend -eq 'Running') {
    Write-LogConsole 'setup-tailscale' 'Tailscale is connected'
    if (-not $didWork) {
        Skip-Step 'Tailscale is already installed, running, on PATH and connected'
    }
    Test-FreshCommandPath 'tailscale'
    return
}

# Login is a user step: leave the state in the log with the next action
Write-Warning "Tailscale is installed but not logged in (backend state: '$backend')"
Write-LogConsole 'setup-tailscale' 'Sign in from the Tailscale app (system tray icon), or run: tailscale up'
# Not a SKIP: backend is not Running, so the step is not fully set up.
# The result stays OK with the warning above; login is a user step
