# Setup diff2html (official diff2html-cli, npm, MIT). Windows common script:
# run setup-nodejs.ps1 first so Node.js/npm exist. Turns `git diff` into a
# GitHub-style colored HTML file for phone review; see tools/diff-html.
# Docs: https://github.com/rtfpessoa/diff2html
# Telemetry: none. diff2html-cli has no telemetry, analytics, ads, or account;
# it only reads diff text and writes a local HTML file (checked 2026-12-29).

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

# Node.js and the npm global bin in this session too (a fresh install only
# updates PATH for new processes). Node.js is machine-wide when installed
# from an admin session and per-user otherwise; cover both locations.
foreach ($dir in "$env:ProgramFiles\nodejs", "$env:LOCALAPPDATA\Programs\nodejs", "$env:APPDATA\npm") {
    if (($env:Path -split ';') -notcontains $dir) { $env:Path = "$dir;$env:Path" }
}

# Prefer the .cmd shim: PowerShell may pick diff2html.ps1 first, which the
# default execution policy can block in a new terminal
function Get-Diff2HtmlPath {
    foreach ($name in 'diff2html.cmd', 'diff2html.exe', 'diff2html') {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { return $command.Source }
    }
    return $null
}

# Skip only when the command exists and actually runs
$diff2htmlPath = Get-Diff2HtmlPath
if ($diff2htmlPath) {
    $version = ((& $diff2htmlPath --version) -join '').Trim()
    if ($LASTEXITCODE -eq 0 -and $version) {
        Write-LogConsole 'setup-diff2html' "diff2html $version is already installed, skipped: $diff2htmlPath"
        $global:SetupStepSkipped = $true
        return
    }
    Write-LogConsole 'setup-diff2html' "diff2html exists but does not run, reinstalling: $diff2htmlPath"
}

$npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
if (-not $npm) {
    throw 'npm not found. Run setup-nodejs.ps1 first to install Node.js'
}

Write-LogConsole 'setup-diff2html' 'Installing diff2html (npm diff2html-cli)'
$installLog = Join-Path $logDir 'diff2html-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $npm install -g diff2html-cli@latest --loglevel error --logs-dir $logDir 2>&1 | Tee-Object -FilePath $installLog
} finally {
    $ErrorActionPreference = $previous
}
if ($LASTEXITCODE -ne 0) { throw "npm install diff2html-cli failed: exit code $LASTEXITCODE (log: $installLog)" }

$diff2htmlPath = Get-Diff2HtmlPath
if (-not $diff2htmlPath) { throw "diff2html not found after install (npm global bin: $env:APPDATA\npm)" }
$version = ((& $diff2htmlPath --version) -join '').Trim()
if ($LASTEXITCODE -ne 0) { throw "diff2html --version failed: exit code $LASTEXITCODE" }
if (-not $version) { throw 'diff2html --version returned no version. Reinstall diff2html-cli' }

Write-LogConsole 'setup-diff2html' "diff2html $version setup done: $diff2htmlPath"
Write-Host 'Update: npm i -g diff2html-cli@latest'
Write-Host 'Use: py -3 tools/diff-html/diff_html.py (colored diff HTML for phone review)'
