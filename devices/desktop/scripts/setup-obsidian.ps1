# Setup Obsidian (desktop only): install the Obsidian app from the official
# per-user EXE in the obsidianmd/obsidian-releases GitHub releases, then
# install the official obsidian-skills bundle for every agent via npx skills.
# Run as admin, after the Node.js step (setup-nodejs.ps1).
# No vault is created and the app is not launched; create a vault by hand on
# first run. The obsidian CLI only works while the app is running.
# Docs: https://obsidian.md, https://github.com/obsidianmd/obsidian-skills
# Telemetry: the Obsidian app collects none. The npx skills installer sends
# anonymous usage data by default, so it is turned off below.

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
. (Join-Path $PSScriptRoot 'lib-addon.ps1')

# The npx skills installer sends anonymous usage data by default; turn it off
$env:DISABLE_TELEMETRY = '1'
$env:DO_NOT_TRACK = '1'

# Obsidian installs per user under %LOCALAPPDATA%\Programs\Obsidian
$obsidianExe = "$env:LOCALAPPDATA\Programs\Obsidian\Obsidian.exe"
$skills = @('defuddle', 'json-canvas', 'knap', 'obsidian-bases', 'obsidian-cli', 'obsidian-headless', 'obsidian-markdown')
$skillsInstalled = -not ($skills | Where-Object { -not (Test-Path (Join-Path $repoRoot ".agents\skills\$_\SKILL.md")) })
if ((Test-Path $obsidianExe) -and $skillsInstalled) {
    Write-LogConsole 'setup-obsidian' "Obsidian and obsidian-skills are already installed, skipped: $obsidianExe"
    $global:SetupStepSkipped = $true
    return
}

if (Test-Path $obsidianExe) {
    Write-LogConsole 'setup-obsidian' "Obsidian is already installed, skipped: $obsidianExe"
} else {
    # Per-user installer asset of the latest release (not the -allusers one);
    # the plain Obsidian-<version>.exe is x64, ARM64 has an -arm64 suffix
    $release = Invoke-RestMethod https://api.github.com/repos/obsidianmd/obsidian-releases/releases/latest -UseBasicParsing -TimeoutSec 30
    $pattern = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { '^Obsidian-[\d.]+-arm64\.exe$' } else { '^Obsidian-[\d.]+\.exe$' }
    $asset = $release.assets | Where-Object name -match $pattern | Select-Object -First 1
    if (-not $asset) { throw "No per-user Windows installer in Obsidian release $($release.tag_name) (pattern: $pattern)" }
    $exe = "$env:TEMP\$($asset.name)"
    Write-LogConsole 'setup-obsidian' "Downloading $($asset.name) (Obsidian $($release.tag_name))"
    & curl.exe -fL --progress-bar -o $exe $asset.browser_download_url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
    # NSIS installer: /S is the silent switch and it has no log option, so
    # the install log only records what was run and how it ended
    $installLog = Join-Path $logDir 'obsidian-install.log'
    Write-LogConsole 'setup-obsidian' "Installing Obsidian $($release.tag_name) (per-user, silent)"
    $proc = Wait-ProcessWithHeartbeat -FilePath $exe -ArgumentList '/S' -Label 'installing Obsidian'
    "installer=$exe url=$($asset.browser_download_url) exit_code=$($proc.ExitCode)" |
        Out-File -FilePath $installLog -Encoding utf8
    if ($proc.ExitCode -notin 0, 3010) { throw "Obsidian installer failed: exit code $($proc.ExitCode) (log: $installLog)" }
    if (-not (Test-Path $obsidianExe)) { throw "Obsidian not found after install (expected: $obsidianExe, log: $installLog)" }
}
$version = (Get-Item $obsidianExe).VersionInfo.FileVersion
if (-not $version) { throw "Could not read the Obsidian version from $obsidianExe" }
Write-LogConsole 'setup-obsidian' "Obsidian $version`: $obsidianExe"

# obsidian-skills: 7 skills teaching agents the Obsidian file formats and CLI.
# Installed only when a skill is missing; delete one skill folder under
# the repo .agents/skills and rerun this step to refresh them all.
if ($skillsInstalled) {
    Write-LogConsole 'setup-obsidian' "Obsidian $version setup done (skills already installed: $($skills -join ', '))"
    Write-Host 'Create a vault by hand on first run. The obsidian CLI only works while the app is running'
    return
}
$npx = (Get-Command npx.cmd -ErrorAction SilentlyContinue).Source
if (-not $npx) {
    throw 'npx not found. Run setup-nodejs.ps1 first to install Node.js'
}
Write-LogConsole 'setup-obsidian' 'Installing obsidian-skills (npx skills add obsidianmd/obsidian-skills, project scope)'
$skillsLog = Join-Path $logDir 'obsidian-skills-install.log'
$code = Invoke-Logged $npx @('--yes', 'skills', 'add', 'obsidianmd/obsidian-skills', '-a', '*', '-y') $skillsLog -WorkingDirectory $repoRoot
if ($code -ne 0) { throw "npx skills add obsidianmd/obsidian-skills failed: exit code $code (log: $skillsLog)" }

foreach ($skill in $skills) {
    $skillFile = Join-Path $repoRoot ".agents\skills\$skill\SKILL.md"
    if (-not (Test-Path $skillFile)) {
        throw "obsidian-skills is not fully installed after running npx skills (expected: $skillFile)"
    }
}

Write-LogConsole 'setup-obsidian' "Obsidian $version setup done (skills: $($skills -join ', '))"
Write-Host 'Create a vault by hand on first run. The obsidian CLI only works while the app is running'
