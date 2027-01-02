# Setup the Claude Code CLI with the official native installer (irm https://claude.ai/install.ps1 | iex).
# No Node.js or npm is needed. No account or API key is configured here; sign in on first run.
# Docs: https://docs.anthropic.com/en/docs/claude-code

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
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-claude-code' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
$binDir = "$env:USERPROFILE\.local\bin"
$claudeExe = Join-Path $binDir 'claude.exe'
$npmDir = "$env:APPDATA\npm"

function Test-NativeClaude {
    if (-not (Test-Path $claudeExe)) { return $false }
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $dirs = @($userPath -split ';' | Where-Object { $_ })
    if ($dirs -notcontains $binDir) { return $false }
    # An older npm install must not shadow the native one in new terminals.
    if (($dirs -contains $npmDir) -and ($dirs.IndexOf($binDir) -gt $dirs.IndexOf($npmDir))) { return $false }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $claudeExe --version 2>&1 | Out-Null
        return ($LASTEXITCODE -eq 0)
    } finally { $ErrorActionPreference = $previous }
}

# Repair only the PATH order when the native binary is already there.
if ((Test-Path $claudeExe) -and -not (Test-NativeClaude)) {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $dirs = @($userPath -split ';' | Where-Object { $_ -and $_ -ne $binDir })
    [Environment]::SetEnvironmentVariable('Path', (@($binDir) + $dirs) -join ';', 'User')
    Test-FreshCommandPath 'claude'
    Write-LogConsole 'setup-claude-code' "Moved $binDir to the front of the user PATH (open a new terminal to use it)"
}

if (Test-NativeClaude) {
    Write-LogConsole 'setup-claude-code' "Claude Code (native) is already installed, skipped: $claudeExe"
    $global:SetupStepSkipped = $true
    Test-FreshCommandPath 'claude'
    return
}

$installLog = Join-Path $logDir 'claude-code-install.log'
$installer = Join-Path $logDir 'claude-code-install.ps1'
$stopwatch = [Diagnostics.Stopwatch]::StartNew()
Write-LogConsole 'setup-claude-code' 'Downloading the official Claude Code installer (https://claude.ai/install.ps1)'
& curl.exe -fL --progress-bar -o $installer 'https://claude.ai/install.ps1'
if ($LASTEXITCODE -ne 0) { throw "Downloading the Claude Code installer failed: exit code $LASTEXITCODE" }

Write-LogConsole 'setup-claude-code' 'Installing Claude Code (official native installer; no progress is shown while it downloads)'
# Child process: the installer calls exit on failure, which must not end the whole setup.
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $installer 2>&1 | Tee-Object -FilePath $installLog
    $exitCode = $LASTEXITCODE
} finally { $ErrorActionPreference = $previous }
$stopwatch.Stop()
if ($exitCode -ne 0) { throw "Claude Code installer failed: exit code $exitCode (log: $installLog)" }

if (-not (Test-Path $claudeExe)) { throw "claude.exe not found after install: $claudeExe (log: $installLog)" }
# The installer adds the bin dir to the user PATH; make sure it also wins over an old npm install.
if (-not (Test-NativeClaude)) {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $dirs = @($userPath -split ';' | Where-Object { $_ -and $_ -ne $binDir })
    [Environment]::SetEnvironmentVariable('Path', (@($binDir) + $dirs) -join ';', 'User')
    Test-FreshCommandPath 'claude'
    Write-LogConsole 'setup-claude-code' "Moved $binDir to the front of the user PATH (open a new terminal to use it)"
}
if (-not (Test-NativeClaude)) { throw "claude.exe does not run after install: $claudeExe (log: $installLog)" }
Write-LogConsole 'setup-claude-code' ("Claude Code setup done in {0:n1}s: {1} (log: {2})" -f $stopwatch.Elapsed.TotalSeconds, $claudeExe, $installLog)
