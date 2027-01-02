# Connect Tailscale (Windows app) to the tailnet using a one-off auth key from Vaultwarden.
# Run as admin, after the Bitwarden CLI step (setup-bitwarden-cli.ps1) configures bw.
# The auth key is read from the "Tailscale Auth Key" Vaultwarden item and never stored.
# Installs Tailscale from the official MSI when it is missing.
# Docs: https://tailscale.com/kb/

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

# Possible locations of the Tailscale CLI on Windows
$candidatePaths = @(
    "$env:ProgramFiles\Tailscale\tailscale.exe",
    "$(${env:'ProgramFiles(x86)'})\Tailscale\tailscale.exe",
    "$env:LOCALAPPDATA\Programs\Tailscale\tailscale.exe"
)
$tailscaleExe = $null
foreach ($p in $candidatePaths) { if (Test-Path $p) { $tailscaleExe = $p; break } }

# Install Tailscale from the official MSI when it is missing, and repair
# a partial install (exe without the service) the same way
$tailscaleService = Get-Service -Name 'Tailscale' -ErrorAction SilentlyContinue
if (-not $tailscaleExe -or -not $tailscaleService) {
    Write-LogConsole 'setup-tailscale' 'Tailscale is not installed. Installing the official MSI'
    $installLog = Join-Path $logDir 'tailscale-install.log'
    Remove-Item $installLog -Force -ErrorAction SilentlyContinue
    $msi = "$env:TEMP\tailscale-setup-latest-amd64.msi"
    Write-LogConsole 'setup-tailscale' "Downloading $(Split-Path $msi -Leaf)"
    & curl.exe -fL --progress-bar -o $msi 'https://pkgs.tailscale.com/stable/tailscale-setup-latest-amd64.msi'
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
    Write-LogConsole 'setup-tailscale' 'Installing Tailscale (MSI, silent)'
    $proc = Wait-ProcessWithHeartbeat -FilePath 'msiexec.exe' -ArgumentList @('/i', "`"$msi`"", '/quiet', '/norestart', '/log', "`"$installLog`"") -Label 'installing Tailscale'
    if ($proc.ExitCode -ne 0 -and $proc.ExitCode -ne 3010) {
        throw "Tailscale MSI install failed: exit code $($proc.ExitCode) (log: $installLog)"
    }
    foreach ($p in $candidatePaths) { if (Test-Path $p) { $tailscaleExe = $p; break } }
}
if (-not $tailscaleExe) { throw 'tailscale.exe not found after install' }

# Already connected?
$statusRaw = & $tailscaleExe status --json 2>$null
if ($LASTEXITCODE -eq 0) {
    $parsed = $statusRaw | ConvertFrom-Json -ErrorAction SilentlyContinue
    if ($parsed -and $parsed.BackendState -eq 'Running') {
        Write-LogConsole 'setup-tailscale' 'Tailscale is already connected, skipped'
        $global:SetupStepSkipped = $true
        return
    }
}

# Login requires an interactive terminal (the user may need to confirm in the Tailscale app)
if ([Console]::IsInputRedirected -or [Console]::IsOutputRedirected) {
    Write-LogConsole 'setup-tailscale' 'Tailscale login requires an interactive terminal.'
    $global:SetupStepSkipped = $true
    return
}

# Bitwarden CLI required to fetch the one-off auth key
function Get-BwPath {
    foreach ($name in 'bw.cmd', 'bw.exe', 'bw') {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    return $null
}
$bwPath = Get-BwPath
if (-not $bwPath) {
    Write-LogConsole 'setup-tailscale' 'Bitwarden CLI is not installed. Run setup-bitwarden-cli.ps1 first.'
    $global:SetupStepSkipped = $true
    return
}

function Get-LastLine([string]$Text) {
    $lines = @($Text -split "`n" | Where-Object { $_.Trim() })
    if ($lines.Count) { return $lines[-1].Trim() }
    return ''
}

# Read VAULTWARDEN_URL from .env (create it from the example on first run)
if (Initialize-EnvFile -EnvFile $envFile -EnvExample $envExample) {
    Write-LogConsole 'setup-tailscale' "Created $envFile. Replace the example VAULTWARDEN_URL, then run this step again."
    $global:SetupStepSkipped = $true
    return
}
$values = @{}
foreach ($line in Get-Content $envFile) {
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$') {
        $values[$Matches[1]] = $Matches[2].Trim('"', "'")
    }
}
$serverUrl = $values['VAULTWARDEN_URL']
if (-not $serverUrl) {
    Write-LogConsole 'setup-tailscale' "VAULTWARDEN_URL is empty in $envFile. Add the Vaultwarden URL and run this step again."
    $global:SetupStepSkipped = $true
    return
}
if ($serverUrl -eq $placeholder) {
    Write-LogConsole 'setup-tailscale' "Replace the example VAULTWARDEN_URL in $envFile before connecting Tailscale."
    $global:SetupStepSkipped = $true
    return
}
if ($serverUrl -notmatch '^https://') { throw 'VAULTWARDEN_URL must use HTTPS' }
$serverUrl = $serverUrl.TrimEnd('/')

# Configure the Bitwarden CLI server when needed
$current = & $bwPath config server 2>$null
if ((Get-LastLine $current) -ne $serverUrl) {
    Write-LogConsole 'setup-tailscale' 'Configuring the Bitwarden CLI server'
    $null = & $bwPath config server $serverUrl 2>$null
    if ($LASTEXITCODE -ne 0) { throw "bw config server failed: exit code $LASTEXITCODE" }
    $current = & $bwPath config server 2>$null
    if ((Get-LastLine $current) -ne $serverUrl) {
        throw 'Bitwarden CLI server configuration did not match VAULTWARDEN_URL'
    }
}

# Unlock Vaultwarden interactively (master password is never stored)
$bwSession = $null
$statusRaw = & $bwPath status 2>$null
$bwState = ''
if ($statusRaw -match '"status"\s*:\s*"([^"]+)"') { $bwState = $Matches[1] }

if ($bwState -eq 'locked') {
    $password = Read-Host -AsSecureString 'Bitwarden master password'
    if (-not $password) {
        Write-LogConsole 'setup-tailscale' 'Bitwarden master password was not entered.'
        $global:SetupStepSkipped = $true
        return
    }
    $passwordText = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($password))
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($password))
    $env:BW_PASSWORD = $passwordText
    try {
        $bwSession = & $bwPath unlock --passwordenv BW_PASSWORD --raw 2>$null
    } finally {
        $env:BW_PASSWORD = ''
    }
    if ($LASTEXITCODE -ne 0 -or -not $bwSession) {
        Write-LogConsole 'setup-tailscale' 'Failed to unlock the Vaultwarden account.'
        $global:SetupStepSkipped = $true
        return
    }
} elseif ($bwState -eq 'unauthenticated') {
    Write-LogConsole 'setup-tailscale' 'Bitwarden is not authenticated. Run "bw login" first, then run this step again.'
    $global:SetupStepSkipped = $true
    return
}

# Read the one-off Tailscale Auth Key from Vaultwarden (session key is in-memory only)
if ($bwSession) { $env:BW_SESSION = $bwSession }
try {
    $authKey = & $bwPath get password 'Tailscale Auth Key' --raw 2>$null
} finally {
    $env:BW_SESSION = ''
}
if ($LASTEXITCODE -ne 0 -or -not $authKey) {
    Write-LogConsole 'setup-tailscale' 'Could not read the Tailscale Auth Key item from Vaultwarden.'
    $global:SetupStepSkipped = $true
    return
}
$authKey = $authKey.Trim()
if (-not $authKey) {
    Write-LogConsole 'setup-tailscale' 'The Tailscale Auth Key item is empty in Vaultwarden.'
    $global:SetupStepSkipped = $true
    return
}

# Write the key to a temp file readable only by the current user, then log in with file:
# so the key never appears on the command line
$authKeyFile = Join-Path $env:TEMP ("tailscale-auth-key-" + [guid]::NewGuid().ToString('N') + '.txt')
try {
    [System.IO.File]::WriteAllBytes($authKeyFile, [System.Text.Encoding]::UTF8.GetBytes($authKey))
    $acl = New-Object System.Security.AccessControl.FileSecurity
    $acl.SetAccessRuleProtection($true, $false)
    $user = [Security.Principal.WindowsIdentity]::GetCurrent()
    $acl.AddAccessRule((New-Object System.Security.AccessControl.FileSystemAccessRule($user, 'Read,Write', 'Allow')))
    (Get-Item $authKeyFile).SetAccessControl($acl)

    Write-LogConsole 'setup-tailscale' 'Connecting Tailscale with the one-off key from Vaultwarden'
    & $tailscaleExe "up" "--authkey=file:$authKeyFile" >$null 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-LogConsole 'setup-tailscale' 'Tailscale login failed. Check the Tailscale app and one-off key.'
        throw 'Tailscale login failed'
    }
    $statusRaw = & $tailscaleExe status --json 2>$null
    $parsed = $statusRaw | ConvertFrom-Json -ErrorAction SilentlyContinue
    if (-not $parsed -or $parsed.BackendState -ne 'Running') {
        Write-LogConsole 'setup-tailscale' 'Tailscale is not connected after login.'
        throw 'Tailscale is not connected after login'
    }
    Write-LogConsole 'setup-tailscale' 'Tailscale is connected. The temporary auth key file will be removed.'
} finally {
    $authKey = ''
    if ($authKeyFile -and (Test-Path $authKeyFile)) { Remove-Item $authKeyFile -Force }
}
