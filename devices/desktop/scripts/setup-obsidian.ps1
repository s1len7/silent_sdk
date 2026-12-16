# Setup Obsidian (desktop only): install the Obsidian app with winget, then
# install the official obsidian-skills bundle for every agent via npx skills.
# Run as admin, after the OpenCode step installs Node.js.
# No vault is created and the app is not launched; create a vault by hand on
# first run. The obsidian CLI only works while the app is running.
# Docs: https://obsidian.md, https://github.com/obsidianmd/obsidian-skills
# Telemetry: the Obsidian app collects none. The npx skills installer sends
# anonymous usage data by default, so it is turned off below.

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null

# The npx skills installer sends anonymous usage data by default; turn it off
$env:DISABLE_TELEMETRY = '1'
$env:DO_NOT_TRACK = '1'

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

# Obsidian installs per user under %LOCALAPPDATA%\Programs\Obsidian
$obsidianExe = "$env:LOCALAPPDATA\Programs\Obsidian\Obsidian.exe"
if (Test-Path $obsidianExe) {
    Write-Host "Obsidian is already installed, skipped: $obsidianExe"
} else {
    $winget = "$env:LOCALAPPDATA\Microsoft\WindowsApps\winget.exe"
    if (-not (Test-Path $winget)) { $winget = (Get-Command winget -ErrorAction SilentlyContinue).Source }
    if (-not $winget) { throw 'winget not found. Run setup-winget.ps1 first' }
    Write-Host 'Installing Obsidian (winget Obsidian.Obsidian)'
    $installLog = Join-Path $logDir 'obsidian-install.log'
    $code = Invoke-Logged $winget @('install', '--id', 'Obsidian.Obsidian', '--exact', '-s', 'winget', '--silent', '--accept-package-agreements', '--accept-source-agreements') $installLog
    if ($code -ne 0) { throw "winget install Obsidian.Obsidian failed: exit code $code (log: $installLog)" }
    if (-not (Test-Path $obsidianExe)) { throw "Obsidian not found after install (expected: $obsidianExe)" }
}
$version = (Get-Item $obsidianExe).VersionInfo.FileVersion
if (-not $version) { throw "Could not read the Obsidian version from $obsidianExe" }
Write-Host "Obsidian $version`: $obsidianExe"

# obsidian-skills: 7 skills teaching agents the Obsidian file formats and CLI.
# Rerunning is safe: npx skills overwrites its own skill files and refreshes
# the registration for every agent.
$npx = (Get-Command npx.cmd -ErrorAction SilentlyContinue).Source
if (-not $npx) {
    throw 'npx not found. Run scripts/setup-opencode.ps1 first to install Node.js'
}
Write-Host 'Installing obsidian-skills (npx skills add obsidianmd/obsidian-skills -g)'
$skillsLog = Join-Path $logDir 'obsidian-skills-install.log'
$code = Invoke-Logged $npx @('--yes', 'skills', 'add', 'obsidianmd/obsidian-skills', '-g', '-a', '*', '-y') $skillsLog
if ($code -ne 0) { throw "npx skills add obsidianmd/obsidian-skills failed: exit code $code (log: $skillsLog)" }

$skills = @('defuddle', 'json-canvas', 'knap', 'obsidian-bases', 'obsidian-cli', 'obsidian-headless', 'obsidian-markdown')
foreach ($skill in $skills) {
    $skillFile = Join-Path $HOME ".agents\skills\$skill\SKILL.md"
    if (-not (Test-Path $skillFile)) {
        throw "obsidian-skills is not fully installed after running npx skills (expected: $skillFile)"
    }
}

Write-Host "Obsidian $version setup done (skills: $($skills -join ', '))"
Write-Host 'Create a vault by hand on first run. The obsidian CLI only works while the app is running'
