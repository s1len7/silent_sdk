# Setup Kiro CLI (official installer, kiro.dev).
# Installs the kiro-cli command to %LOCALAPPDATA%\Kiro-Cli and adds the folder
# to the user PATH. No account is configured here; sign in on first use with
# 'kiro-cli login'. Free tier includes 50 credits per month.
# Docs: https://kiro.dev/docs/cli/setup/
# Telemetry: telemetry and content sharing are on by default for free and
# individual accounts; both are turned off here with the official
# kiro-cli settings commands.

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
$pathVerifyLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-path-verify.ps1' }
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-kiro-cli' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-agent-rules.ps1')

# The installer's target folder (per-user), in this session too
$kiroBin = Join-Path $env:LOCALAPPDATA 'Kiro-Cli'
if (($env:Path -split ';') -notcontains $kiroBin) { $env:Path = "$kiroBin;$env:Path" }

function Get-KiroPath {
    $command = Get-Command kiro-cli -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $candidate = Join-Path $kiroBin 'kiro-cli.exe'
    if (Test-Path $candidate) { return $candidate }
    return $null
}

function Add-KiroBinToUserPath {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (($userPath -split ';') -notcontains $kiroBin) {
        if ($userPath -and -not $userPath.EndsWith(';')) { $userPath = "$userPath;" }
        [Environment]::SetEnvironmentVariable('Path', "$userPath$kiroBin", 'User')
        Test-FreshCommandPath 'kiro-cli'
        Write-LogConsole 'setup-kiro-cli' "Added $kiroBin to the user PATH"
    }
}

function Set-KiroTelemetryOff([string]$kiroPath) {
    $changed = $false
    foreach ($key in 'telemetry.enabled', 'codeWhisperer.shareCodeWhispererContentWithAWS') {
        $previous = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            # An unset key exits non-zero with an error; only the value matters
            $current = ((& $kiroPath settings $key 2>$null) -join '').Trim()
            if ($current -notmatch '^false') {
                & $kiroPath settings $key false | Out-Null
                if ($LASTEXITCODE -ne 0) { throw "kiro-cli settings $key false failed: exit code $LASTEXITCODE" }
                Write-LogConsole 'setup-kiro-cli' "Telemetry off: kiro-cli settings $key = false"
                $changed = $true
            }
        } finally {
            $ErrorActionPreference = $previous
        }
    }
    return $changed
}

function Test-KiroVersion([string]$kiroPath) {
    $version = ((& $kiroPath --version) -join ' ').Trim()
    if ($LASTEXITCODE -ne 0) { throw "kiro-cli --version failed: exit code $LASTEXITCODE" }
    if (-not $version) { throw 'kiro-cli --version returned no version. Reinstall Kiro CLI' }
    return $version
}

$kiroPath = Get-KiroPath
$telemetryChanged = if ($kiroPath) { Set-KiroTelemetryOff $kiroPath } else { $false }
$userPathHasBin = (([Environment]::GetEnvironmentVariable('Path', 'User') -split ';') -contains $kiroBin)

# Already installed and the user PATH has the folder
if ($kiroPath -and $userPathHasBin) {
    Write-LogConsole 'setup-kiro-cli' "Kiro CLI is already installed, skipped: $kiroPath"
    $rulesChanged = Invoke-AgentRules 'Kiro CLI'
    if (-not $telemetryChanged -and -not $rulesChanged) { $global:SetupStepSkipped = $true }
    Test-FreshCommandPath 'kiro-cli'
    return
}

# Binary exists but the user PATH entry was missing: fix only that part
if ($kiroPath -and -not $userPathHasBin) {
    Add-KiroBinToUserPath
    $version = Test-KiroVersion $kiroPath
    Write-LogConsole 'setup-kiro-cli' "Kiro CLI setup done: $version ($kiroPath)"
    Write-Host "Run 'kiro-cli' in a new terminal"
    [void](Invoke-AgentRules 'Kiro CLI')
    return
}

Write-LogConsole 'setup-kiro-cli' 'Installing Kiro CLI (official installer)'
$installer = Join-Path $env:TEMP 'kiro-cli-install.ps1'
Invoke-WebRequest 'https://cli.kiro.dev/install.ps1' -OutFile $installer -UseBasicParsing -TimeoutSec 60
$installLog = Join-Path $logDir 'kiro-cli-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $installer 2>&1 |
        Tee-Object -FilePath $installLog
    $installExit = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $previous
}
if ($installExit -ne 0) { throw "Kiro CLI installer failed: exit code $installExit (log: $installLog)" }

$kiroPath = Get-KiroPath
if (-not $kiroPath) { throw "kiro-cli not found after install (expected in $kiroBin)" }

# The installer adds the folder to the user PATH itself; add it here when that step was skipped or failed
Add-KiroBinToUserPath
[void](Set-KiroTelemetryOff $kiroPath)
$version = Test-KiroVersion $kiroPath

Write-LogConsole 'setup-kiro-cli' "Kiro CLI setup done: $version ($kiroPath)"
Write-Host "Sign in with 'kiro-cli login' on first use, then run 'kiro-cli' in a new terminal in a project folder"
Write-Host 'Free tier: 50 credits per month'
Write-Host 'Update: re-run this step'
[void](Invoke-AgentRules 'Kiro CLI')