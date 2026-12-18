# Setup the Claude Code CLI (official @anthropic-ai/claude-code, npm). Run as admin, after
# the Node.js step. No account or API key is configured here; sign in on first run.
# Docs: https://docs.anthropic.com/en/docs/claude-code

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null

foreach ($dir in "$env:ProgramFiles\nodejs", "$env:APPDATA\npm", "$env:USERPROFILE\.local\bin") {
    if (($env:Path -split ';') -notcontains $dir) { $env:Path = "$dir;$env:Path" }
}

function Get-ClaudePath {
    foreach ($name in 'claude.cmd', 'claude.exe', 'claude') {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    return $null
}

$claudePath = Get-ClaudePath
if ($claudePath) {
    Write-Host "Claude Code is already installed, skipped: $claudePath"
    $global:SetupStepSkipped = $true
    return
}

$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $npm) {
    throw 'npm not found. Run the Node.js setup step first'
}

Write-Host 'Installing the Claude Code CLI (npm @anthropic-ai/claude-code)'
$installLog = Join-Path $logDir 'claude-code-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $npm install -g @anthropic-ai/claude-code@latest --loglevel error 2>&1 | Tee-Object -FilePath $installLog
} finally {
    $ErrorActionPreference = $previous
}
if ($LASTEXITCODE -ne 0) { throw "npm install @anthropic-ai/claude-code failed: exit code $LASTEXITCODE (log: $installLog)" }

$claudePath = Get-ClaudePath
if (-not $claudePath) { throw "claude command not found after install (log: $installLog)" }
Write-Host "Claude Code setup done: $claudePath"
