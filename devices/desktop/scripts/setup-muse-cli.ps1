# Setup muse-cli (unofficial community client, MIT): terminal client for the
# personal muse.ai agent. Installed with the upstream Windows installer,
# which installs uv, the muse-cli command from PyPI (with voice support
# where available), the bundled agent skill, and Bun for the full-screen
# app. MUSE_CLI_NO_LAUNCH keeps setup from opening the app.
# No login is done here: muse-cli borrows the browser login, so run
# 'muse-cli auth export' by hand once (see the upstream README).
# Docs: https://github.com/nikships/muse-cli
# Telemetry/data: muse-cli checks PyPI once a day for a newer release and
# shows a notice. MUSE_NO_UPDATE_CHECK=1 silences that check, so the user
# environment variable is set here and checked on reruns.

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
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-telemetry.ps1')
$envChanged = Set-UserEnvValue 'MUSE_NO_UPDATE_CHECK' '1'
$env:MUSE_NO_UPDATE_CHECK = '1'

# uv tool installs commands into ~/.local/bin; a fresh install only updates
# PATH for new processes
foreach ($dir in "$env:USERPROFILE\.local\bin", "$env:USERPROFILE\.bun\bin") {
    if ((Test-Path $dir) -and (($env:Path -split ';') -notcontains $dir)) { $env:Path = "$dir;$env:Path" }
}

function Get-MuseCliPath {
    $command = Get-Command muse-cli.exe -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $candidate = Join-Path $env:USERPROFILE '.local\bin\muse-cli.exe'
    if (Test-Path $candidate) { return $candidate }
    return $null
}

$skillFile = Join-Path $HOME '.agents\skills\muse-cli\SKILL.md'
$museCliPath = Get-MuseCliPath
if ($museCliPath -and (Test-Path $skillFile) -and -not $envChanged) {
    $version = ((& $museCliPath --version) -join '').Trim()
    if ($LASTEXITCODE -eq 0 -and $version) {
        Write-LogConsole 'setup-muse-cli' "muse-cli is already installed, skipped: $version ($museCliPath)"
        $global:SetupStepSkipped = $true
        return
    }
}

Write-LogConsole 'setup-muse-cli' 'Installing muse-cli (upstream installer, no launch)'
$installer = Join-Path $env:TEMP 'muse-cli-install.ps1'
& curl.exe -fL --progress-bar -o $installer 'https://raw.githubusercontent.com/nikships/muse-cli/main/install.ps1'
if ($LASTEXITCODE -ne 0) { throw "Downloading the muse-cli installer failed: exit code $LASTEXITCODE" }
$installLog = Join-Path $logDir 'muse-cli-install.log'
$env:MUSE_CLI_NO_LAUNCH = '1'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    # Child process: the installer may call exit, which would end this step early
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $installer 2>&1 |
        Tee-Object -FilePath $installLog
} finally {
    $ErrorActionPreference = $previous
    Remove-Item Env:MUSE_CLI_NO_LAUNCH -ErrorAction SilentlyContinue
}
if ($LASTEXITCODE -ne 0) { throw "muse-cli installer failed: exit code $LASTEXITCODE (log: $installLog)" }

$museCliPath = Get-MuseCliPath
if (-not $museCliPath) { throw "muse-cli not found after install (expected: $env:USERPROFILE\.local\bin\muse-cli.exe, log: $installLog)" }
$version = ((& $museCliPath --version) -join '').Trim()
if ($LASTEXITCODE -ne 0 -or -not $version) { throw "muse-cli --version failed (log: $installLog)" }
if (-not (Test-Path $skillFile)) { throw "muse-cli skill not found after install (expected: $skillFile, log: $installLog)" }

Write-LogConsole 'setup-muse-cli' "muse-cli setup done: $version ($museCliPath)"
Write-Host "Log in once by hand: muse-cli auth export, then muse-cli status"
Write-Host 'Update: muse-cli update'
