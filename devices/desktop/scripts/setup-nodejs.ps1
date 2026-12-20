# Setup Node.js 22 or newer for the Bitwarden CLI and the npm-based agents and
# add-ons. Windows common script: desktop, generic-windows, thinkpad-s2-2g and
# titan-s260 all run this step before anything that needs npm.
# Elevated sessions get the winget OpenJS.NodeJS machine-wide install
# (setup-winget.ps1 runs before this step and installs winget when missing).
# Unelevated sessions get the official win-x64 zip into
# %LOCALAPPDATA%\Programs\nodejs and the user PATH only, so borrowed PCs
# without admin rights still work (Windows 10/11).
# Docs: https://nodejs.org/

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$isElevated = (New-Object Security.Principal.WindowsPrincipal($identity)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$UserScope = -not $isElevated
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
Write-Host "Environment: $($os.ProductName) build $($os.CurrentBuild), admin session: $isElevated, install scope: $(if ($UserScope) { 'per-user' } else { 'machine-wide' })"
New-Item -ItemType Directory -Force $logDir | Out-Null
$nodeDir = if ($UserScope) { "$env:LOCALAPPDATA\Programs\nodejs" } else { "$env:ProgramFiles\nodejs" }
$nodeExe = "$nodeDir\node.exe"
$npmBin = "$env:APPDATA\npm"
$minMajor = 22

# Node.js and the npm global bin in this session too (a fresh install only updates PATH for new processes)
foreach ($dir in $nodeDir, $npmBin) {
    if (($env:Path -split ';') -notcontains $dir) { $env:Path = "$dir;$env:Path" }
}

function Invoke-Logged {
    param([string]$File, [string[]]$Arguments, [string]$LogFile)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $File @Arguments 2>&1 | ForEach-Object {
            Write-Host $_
            $_ | Out-File -FilePath $LogFile -Append -Encoding utf8
        }
        return $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previous
    }
}

# Installed Node.js version as [version], or $null when missing or not runnable
function Get-NodeVersion {
    if (-not (Test-Path $nodeExe)) { return $null }
    try {
        $text = ((& $nodeExe --version) -join '').Trim().TrimStart('v')
        if ($LASTEXITCODE -ne 0) { return $null }
        return [version]$text
    } catch {
        Write-Verbose "node.exe exists but does not run: $($_.Exception.Message)"
        return $null
    }
}

function Test-PathEntry([string]$Scope, [string]$Dir) {
    $entries = @([Environment]::GetEnvironmentVariable('Path', $Scope) -split ';' |
        ForEach-Object { $_.Trim().TrimEnd('\') } | Where-Object { $_ })
    return $entries -contains $Dir.TrimEnd('\')
}

# Add a missing PATH entry; returns $true when something changed.
# Already-open programs keep the old PATH, so a new terminal is needed afterwards
# (and a program started before this step, such as VS Code, must be restarted).
function Add-PathEntry([string]$Scope, [string]$Dir) {
    if (Test-PathEntry $Scope $Dir) { return $false }
    $path = [Environment]::GetEnvironmentVariable('Path', $Scope)
    if ($path -and -not $path.EndsWith(';')) { $path = "$path;" }
    try {
        [Environment]::SetEnvironmentVariable('Path', "$path$Dir", $Scope)
    } catch {
        throw "Could not add $Dir to the $Scope PATH. Rerun this step as admin: $($_.Exception.Message)"
    }
    Write-Host "Added $Dir to the $Scope PATH (open a new terminal to use it)"
    return $true
}

function Repair-NodePath {
    $changed = $false
    $scope = if ($UserScope) { 'User' } else { 'Machine' }
    if (Add-PathEntry $scope $nodeDir) { $changed = $true }
    # npm -g shims land in the npm global bin, which is not on PATH by default
    if (Add-PathEntry 'User' $npmBin) { $changed = $true }
    return $changed
}

# Already installed, new enough, runnable, and on PATH: nothing to do
$version = Get-NodeVersion
$ready = $version -and $version.Major -ge $minMajor -and
    (Test-Path "$nodeDir\npm.cmd") -and (Test-Path "$nodeDir\npx.cmd")
if ($ready) {
    $npmVersion = ((& "$nodeDir\npm.cmd" --version) -join '').Trim()
    if ($LASTEXITCODE -ne 0 -or -not $npmVersion) { $ready = $false }
}
if ($ready) {
    if (-not (Repair-NodePath)) {
        Write-Host "Node.js $version is already installed, skipped: $nodeDir"
        $global:SetupStepSkipped = $true
        return
    }
    Write-Host "Node.js $version is already installed; PATH repaired"
    return
}

# Install, or upgrade to the newest release
if ($UserScope) {
    # User-level zip install (the MSI installers need admin); latest LTS
    Write-Host "Node.js: user-level zip install ($nodeDir)"
    $index = Invoke-RestMethod 'https://nodejs.org/dist/index.json' -UseBasicParsing
    $release = $index | Where-Object { $_.lts -and $_.files -contains 'win-x64-zip' } | Select-Object -First 1
    if (-not $release) { throw 'no Node.js LTS release with win-x64-zip found' }
    $url = "https://nodejs.org/dist/$($release.version)/node-$($release.version)-win-x64.zip"
    $zip = "$env:TEMP\node-$($release.version)-win-x64.zip"
    $extract = "$env:TEMP\node-extract"
    Write-Host "Downloading $(Split-Path $zip -Leaf)"
    & curl.exe -fL --progress-bar -o $zip $url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
    Remove-Item $extract -Recurse -Force -ErrorAction SilentlyContinue
    Expand-Archive $zip $extract -Force
    $inner = "$extract\node-$($release.version)-win-x64"
    if (-not (Test-Path "$inner\node.exe")) { throw "node.exe not found in $zip" }
    Remove-Item $nodeDir -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force (Split-Path $nodeDir) | Out-Null
    Move-Item $inner $nodeDir
    Remove-Item $extract, $zip -Recurse -Force -ErrorAction SilentlyContinue
} else {
$winget = "$env:LOCALAPPDATA\Microsoft\WindowsApps\winget.exe"
if (-not (Test-Path $winget)) { $winget = (Get-Command winget -ErrorAction SilentlyContinue).Source }
if (-not $winget) { throw 'winget not found. Run setup-winget.ps1 first' }
& $winget list --id OpenJS.NodeJS --exact --accept-source-agreements | Out-Null
$verb = if ($LASTEXITCODE -eq 0) { 'upgrade' } else { 'install' }
Write-Host "Node.js: winget $verb (OpenJS.NodeJS)"
$installLog = Join-Path $logDir 'nodejs-install.log'
$code = Invoke-Logged $winget @($verb, '--id', 'OpenJS.NodeJS', '--exact', '-s', 'winget', '--silent', '--accept-package-agreements', '--accept-source-agreements') $installLog
# -1978335189 (0x8A15002B): no newer version, -1978335135 (0x8A150061): already installed
if ($code -notin 0, -1978335189, -1978335135) { throw "Node.js $verb failed: exit code $code (log: $installLog)" }
}

$version = Get-NodeVersion
if (-not $version) { throw "node.exe not found or not runnable after install (expected: $nodeExe)" }
if ($version.Major -lt $minMajor) { throw "Node.js $minMajor or newer is required, found $version" }
foreach ($name in 'npm.cmd', 'npx.cmd') {
    if (-not (Test-Path "$nodeDir\$name")) { throw "$name not found after install (expected: $nodeDir\$name)" }
}
$npmVersion = ((& "$nodeDir\npm.cmd" --version) -join '').Trim()
if ($LASTEXITCODE -ne 0 -or -not $npmVersion) { throw 'npm --version failed after install' }
[void](Repair-NodePath)
Write-Host "Node.js $version setup done: $nodeDir (npm $npmVersion; open a new terminal to use node/npm)"
