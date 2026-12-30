# Install RaiDrive (mount cloud/NAS storage as a drive letter) from the
# official MSI. Install only: signing in and adding drives stay user steps,
# and no NAS address or credential is stored here.
# The WinFsp file system driver needs admin rights: a non-admin account ends
# as SKIP, an admin account running unelevated (UAC) relaunches this script
# elevated once. Already installed only skips when WinFsp is present too; a
# missing driver is repaired by running the MSI again.
# Prerequisite: .NET Desktop Runtime 10. Without it the shell extension
# (RaiDrive.ShellExtension.*.comhost.dll) fails to register and the MSI
# ends with exit code 1603, so this script installs the runtime first.
# Telemetry: the .NET runtime and RaiDrive installers expose no telemetry
# opt-out switch this script can set; no account sign-in is done here.
param(
    [switch]$ElevatedRetry,
    [int]$DotNetMajorVersion = 10
)

# silent-log: status lines go through Write-LogConsole; fall back to plain
# Write-Host output when the helper is not available (standalone copy).
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLog = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLog -and (Test-Path -LiteralPath $silentLog)) { . $silentLog }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
    Remove-Variable silentLog -ErrorAction SilentlyContinue
}


$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null

function Skip-Step($reason) {
    Write-LogConsole 'setup-raidrive' "RaiDrive setup skipped: $reason"
    $global:SetupStepSkipped = $true
}

function Get-Installed($namePattern) {
    $roots = @(
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'
    )
    foreach ($root in $roots) {
        $found = Get-ChildItem $root -ErrorAction SilentlyContinue |
            ForEach-Object { Get-ItemProperty $_.PsPath -ErrorAction SilentlyContinue } |
            Where-Object { $_.DisplayName -match $namePattern } |
            Select-Object -First 1
        if ($found) { return $found }
    }
    return $null
}


function Get-Arch {
    switch ($env:PROCESSOR_ARCHITECTURE) {
        'AMD64' { 'x64' }
        'ARM64' { 'arm64' }
        'x86'   { 'x86' }
        default { throw "Unsupported architecture: $env:PROCESSOR_ARCHITECTURE" }
    }
}

function Get-DotNetDesktopRuntime($arch, $majorVersion) {
    $programFiles = if ($arch -eq 'x86') { ${env:ProgramFiles(x86)} } else { $env:ProgramFiles }
    $shared = Join-Path $programFiles 'dotnet\shared\Microsoft.WindowsDesktop.App'
    if (-not (Test-Path $shared)) { return $null }
    $found = Get-ChildItem $shared -Directory -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -like "$majorVersion.*" } |
        Sort-Object Name -Descending |
        Select-Object -First 1
    if ($found) { return $found.Name }
    return $null
}

function Install-DotNetDesktopRuntime($arch, $majorVersion) {
    $url = "https://aka.ms/dotnet/$majorVersion.0/windowsdesktop-runtime-win-$arch.exe"
    $installer = Join-Path $env:TEMP "windowsdesktop-runtime-win-$arch.exe"
    Write-LogConsole 'setup-raidrive' ".NET Desktop Runtime $majorVersion not found; downloading the official Microsoft installer"
    & curl.exe -fL --progress-bar -o $installer $url
    if ($LASTEXITCODE -ne 0) { throw ".NET Desktop Runtime download failed: exit code $LASTEXITCODE" }
    try {
        $sig = Get-AuthenticodeSignature $installer
        if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'Microsoft Corporation') {
            throw ".NET Desktop Runtime installer signature is not a valid Microsoft signature: $($sig.Status)"
        }
        Write-LogConsole 'setup-raidrive' "Installing .NET Desktop Runtime $majorVersion (silent, usually under 2 minutes)"
        $p = Start-Process $installer -ArgumentList @('/install', '/quiet', '/norestart') -Wait -PassThru -WindowStyle Hidden
        if ($p.ExitCode -ne 0 -and $p.ExitCode -ne 3010) {
            throw ".NET Desktop Runtime install failed: exit code $($p.ExitCode)"
        }
    } finally {
        Remove-Item $installer -Force -ErrorAction SilentlyContinue
    }
    $installed = Get-DotNetDesktopRuntime $arch $majorVersion
    if (-not $installed) {
        throw ".NET Desktop Runtime $majorVersion not found after install"
    }
    Write-LogConsole 'setup-raidrive' ".NET Desktop Runtime $installed installed"
    return $installed
}

$arch = Get-Arch
$raidrive = Get-Installed '^RaiDrive'
$winfsp = Get-Installed '^WinFsp'
$dotnet = Get-DotNetDesktopRuntime $arch $DotNetMajorVersion
Write-LogConsole 'setup-raidrive' "RaiDrive state: app '$($raidrive.DisplayName) $($raidrive.DisplayVersion)', WinFsp '$($winfsp.DisplayVersion)', .NET Desktop Runtime '$dotnet'"

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
$isElevated = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isElevated) {
    $canElevate = [bool]($identity.Groups | Where-Object { $_.Value -eq 'S-1-5-32-544' })
    if (-not $canElevate -or $ElevatedRetry) {
        Skip-Step "no admin rights for $($identity.Name); the WinFsp driver needs an administrator install"
        return
    }
    Write-LogConsole 'setup-raidrive' 'RaiDrive setup needs admin rights, relaunching elevated (UAC prompt)'
    try {
        $proc = Start-Process powershell -Verb RunAs -Wait -PassThru -ArgumentList @(
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-ElevatedRetry')
    } catch {
        Skip-Step "elevation was declined or failed: $($_.Exception.Message)"
        return
    }
    if ($proc.ExitCode -ne 0) { throw "Elevated RaiDrive setup failed: exit code $($proc.ExitCode)" }
    Write-LogConsole 'setup-raidrive' 'RaiDrive setup done in the elevated window'
    return
}

# The shell extension needs the .NET Desktop Runtime before the MSI runs,
# and also when RaiDrive is already installed without it.
if (-not $dotnet) {
    $dotnet = Install-DotNetDesktopRuntime $arch $DotNetMajorVersion
}

if ($raidrive -and $winfsp) {
    Skip-Step "RaiDrive $($raidrive.DisplayVersion) is already installed with WinFsp $($winfsp.DisplayVersion) and .NET Desktop Runtime $dotnet"
    return
}

# Official distribution is the MSI linked from the vendor download page; the
# file name carries the version, so read the current link instead of pinning
# a version that goes stale.
$downloadPage = 'https://www.raidrive.com' + '/download'
Write-LogConsole 'setup-raidrive' 'Reading the official download page for the current RaiDrive MSI'
$page = Invoke-WebRequest -UseBasicParsing -Uri $downloadPage -TimeoutSec 60
$pattern = "https://app\.raidrive\.com/download/raidrive\.mount/release/RaiDrive\.Mount_[0-9.]+_$arch\.msi"
$match = [regex]::Match($page.Content, $pattern)
if (-not $match.Success) { throw "No $arch MSI link found on the RaiDrive download page" }
$msiUrl = $match.Value
$msi = Join-Path $env:TEMP (Split-Path $msiUrl -Leaf)
Write-LogConsole 'setup-raidrive' "Downloading $(Split-Path $msi -Leaf)"
& curl.exe -fL --progress-bar -o $msi $msiUrl
if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }

$installLog = Join-Path $logDir 'raidrive-install.log'
Remove-Item $installLog -Force -ErrorAction SilentlyContinue
Write-LogConsole 'setup-raidrive' 'Installing RaiDrive (MSI, silent; WinFsp driver included, usually 1-3 minutes)'
$p = Start-Process msiexec.exe -ArgumentList @('/i', "`"$msi`"", '/quiet', '/norestart', '/log', "`"$installLog`"") -Wait -PassThru
if ($p.ExitCode -ne 0 -and $p.ExitCode -ne 3010) {
    throw "RaiDrive MSI install failed: exit code $($p.ExitCode) (log: $installLog)"
}
if ($p.ExitCode -eq 3010) {
    Write-Warning 'RaiDrive installed; Windows needs a restart to finish the driver setup'
}

# The WinFsp uninstall entry can appear a little after the MSI returns, so
# re-check for up to 30 seconds before calling the install a failure.
foreach ($attempt in 1..7) {
    $raidrive = Get-Installed '^RaiDrive'
    $winfsp = Get-Installed '^WinFsp'
    if ($raidrive -and $winfsp) { break }
    if ($attempt -lt 7) {
        Write-LogConsole 'setup-raidrive' "Waiting for RaiDrive/WinFsp registration to appear (attempt $attempt of 7)"
        Start-Sleep -Seconds 5
    }
}
if (-not $raidrive) { throw "RaiDrive not found in installed programs after install (log: $installLog)" }
if (-not $winfsp) { throw "WinFsp not found after install; the drive mount will not work (log: $installLog)" }
Write-LogConsole 'setup-raidrive' "RaiDrive installed: $($raidrive.DisplayName) $($raidrive.DisplayVersion), WinFsp $($winfsp.DisplayVersion)"
Write-LogConsole 'setup-raidrive' 'Next step (user): start RaiDrive, sign in, and add a drive'
