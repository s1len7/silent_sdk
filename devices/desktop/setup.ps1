# silent_sdk full setup: get this repo into ~\silent_sdk, then run every setup step.
#   irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/desktop/setup.ps1 | iex
# ASCII-only so it works both via `irm | iex` and `-File` on Windows PowerShell 5.1.

$ErrorActionPreference = 'Stop'
$repo = 'https://github.com/s1len7/silent_sdk'
$dir  = "$HOME\silent_sdk"

# Re-launch as admin
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $run = if ($PSCommandPath) { "-File `"$PSCommandPath`"" } else { "-Command irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/desktop/setup.ps1 | iex" }
    try {
        Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass $run"
    } catch {
        # Elevation is refused e.g. over SSH (no UAC prompt) or when the account is not an administrator.
        # return, not exit: under irm | iex, exit would close the window before the message can be read
        Write-Host "ERROR: could not restart as administrator: $($_.Exception.Message)" -ForegroundColor Red
        Write-Host 'Open PowerShell as administrator (Win+X > Terminal (Admin)) and run the same command again.'
        return
    }
    exit
}

# Allow the step .ps1 files in this session only: an admin window opened by hand skips the
# re-launch above and keeps the default policy, which blocks them (Restricted on Windows 10)
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force

# Log everything from here; the log moves into <repo>\logs once the repo is available
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$bootstrapLog = "$env:TEMP\silent_sdk-desktop-$stamp.log"
Start-Transcript -Path $bootstrapLog | Out-Null
# Basic environment info at start (all local, no repo needed); the sdk
# version is printed after the repo is downloaded, in Start-SetupLog
$sdkOs = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$sdkIdentity = [Security.Principal.WindowsIdentity]::GetCurrent()
$sdkAdminAccount = [bool]($sdkIdentity.Groups | Where-Object { $_.Value -eq 'S-1-5-32-544' })
$sdkAdminSession = ([Security.Principal.WindowsPrincipal]$sdkIdentity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$sdkSystem = Get-CimInstance Win32_ComputerSystem
$sdkBoard = Get-CimInstance Win32_BaseBoard
Write-Host "Hostname:   $env:COMPUTERNAME / User: $env:USERNAME"
Write-Host "OS:         $($sdkOs.ProductName) ($($sdkOs.EditionID), build $($sdkOs.CurrentBuild))"
Write-Host "Hardware:   $($sdkSystem.Manufacturer) $($sdkSystem.Model) / board: $($sdkBoard.Manufacturer) $($sdkBoard.Product)"
Write-Host "PowerShell: $($PSVersionTable.PSVersion)"
Write-Host "Admin account: $sdkAdminAccount / Admin session: $sdkAdminSession"
Write-Host "Log:        $bootstrapLog"


# Get repo with git: install Git first, then pull, or clone when the folder is missing or not a git clone
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
try {
    # Full path: a session opened before Git was installed does not have it on PATH
    $git = "$env:ProgramFiles\Git\cmd\git.exe"
    if (-not (Test-Path $git)) {
        # The Git step script is not on disk yet; run it from GitHub as a script block,
        # which also works when the execution policy blocks .ps1 files
        # MinGit for cloning only; the git step installs the full Git
        $pgDir = Join-Path $env:TEMP 'silent_sdk-mingit'
        $pgExe = Join-Path $env:TEMP 'silent_sdk-mingit.zip'
        Write-Host 'Downloading MinGit for cloning'
        # Version single source: tools/shared/mingit-version.txt (fetched, pinned fallback)
        $mingitVer = '2.56.1.windows.2'
        try {
            $fetched = (Invoke-WebRequest 'https://raw.githubusercontent.com/s1len7/silent_sdk/main/tools/shared/mingit-version.txt' -UseBasicParsing -TimeoutSec 10).Content.Trim()
            if ($fetched -match '^[0-9.]+\.windows\.[0-9]+$') { $mingitVer = $fetched }
        } catch { Write-Verbose "MinGit version fetch failed, using pinned $mingitVer" }
        $mingitZip = 'MinGit-' + ($mingitVer -replace '\.windows\.', '.') + '-64-bit.zip'
        & curl.exe -L --progress-bar -o $pgExe "https://github.com/git-for-windows/git/releases/download/v$mingitVer/$mingitZip"
        if ($LASTEXITCODE -ne 0) { throw "MinGit download failed: exit code $LASTEXITCODE" }
        Expand-Archive -LiteralPath $pgExe -DestinationPath $pgDir -Force
        $git = Join-Path $pgDir 'cmd\git.exe'
        if (-not (Test-Path $git)) { throw "MinGit not found after extract: $git" }
        # The installer adds Git to the system PATH, but this session still has the old one
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
    }
    if (Test-Path "$dir\.git") {
        & $git -C $dir pull --ff-only | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "git pull failed: exit code $LASTEXITCODE" }
    } else {
        # Clone next to the folder, then swap: a folder from an older zip download is replaced,
        # but what is not in git (logs, .env) is kept from the old folder
        $new = "$dir.new"
        $old = "$dir.old"
        Remove-Item $new, $old -Recurse -Force -ErrorAction SilentlyContinue
        & $git clone $repo $new | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "git clone failed: exit code $LASTEXITCODE" }
        Set-Location $env:TEMP
        # Rename first: if the folder is in use this fails and the old files stay intact
        if (Test-Path $dir) { Rename-Item $dir (Split-Path $old -Leaf) }
        try {
            Move-Item $new $dir
        } catch {
            if (Test-Path $old) { Rename-Item $old (Split-Path $dir -Leaf) }
            throw
        }
        if (Test-Path $old) {
            if (Test-Path "$old\logs") { Copy-Item "$old\logs\*" "$dir\logs" -Recurse -Force }
            Get-ChildItem $old -Recurse -Force -File -Filter '.env' | ForEach-Object {
                $target = Join-Path $dir $_.FullName.Substring($old.Length)
                New-Item -ItemType Directory -Force (Split-Path $target) | Out-Null
                Copy-Item $_.FullName $target -Force
            }
            try { Remove-Item $old -Recurse -Force } catch { Write-Warning "Could not remove $old`: $($_.Exception.Message)" }
        }
    }
} catch {
    Write-Host "ERROR: getting the repo failed: $($_.Exception.Message)" -ForegroundColor Red
    if (-not (Test-Path "$dir\tools\silent-log\silent-log.ps1")) {
        Stop-Transcript | Out-Null
        Read-Host "Setup aborted. Log: $bootstrapLog. Press Enter to exit"
        exit 1
    }
    Write-Warning "Continuing with the existing files in $dir"
}

. "$dir\tools\silent-log\silent-log.ps1"
$logDir = Start-SetupLog $dir 'desktop' $stamp $bootstrapLog
# Flush any setup log bundle queued by an earlier failed run
& "$dir\devices\generic-windows\scripts\setup-log-shipper.ps1" -RetryOnly

# Setup steps: a failed step is logged and the next one still runs
$s = "$dir\devices\desktop\scripts"
# Shared modules used by every Windows device (winget/git/vscode/nodejs/opencode) live in generic-windows
$g = "$dir\devices\generic-windows\scripts"
$results = @()
# Hostname first: it asks for the new name, so the rest runs without waiting for input
$results += Invoke-Step 'hostname'     { & "$s\setup-hostname.ps1" -Default 'silent-desktop' }
# Time sync after hostname and before updates: a correct clock is needed for TLS, updates and sign-in
$results += Invoke-Step 'time-sync'      { & "$g\setup-time-sync.ps1" }
# Windows updates early, so the following installers run on an up-to-date system
$results += Invoke-Step 'windows-update' { & "$s\setup-windows-update.ps1" }
# RDP right after: no download, so remote access is available early
$results += Invoke-Step 'rdp'          { & "$g\setup-rdp.ps1" }
$results += Invoke-Step 'korean-language' { & "$g\setup-korean-language.ps1" }
$results += Invoke-Step 'desktop-icons' { & "$g\setup-desktop-icons.ps1" }
$results += Invoke-Step 'explorer-startup' { & "$g\setup-explorer-startup.ps1" }
$results += Invoke-Step 'hidden-files' { & "$g\setup-show-hidden-files.ps1" }
$results += Invoke-Step 'file-extensions' { & "$g\setup-show-file-extensions.ps1" }
$results += Invoke-Step 'explorer-terminal-here' { & "$g\setup-explorer-terminal-here.ps1" }
$results += Invoke-Step 'tray-icons' { & "$s\setup-tray-icons.ps1" -All }
$results += Invoke-Step 'chrome'       { & "$s\setup-chrome.ps1" }
$results += Invoke-Step 'chrome-extensions' { & "$s\setup-chrome-extensions.ps1" }
# $results += Invoke-Step 'zoomit'     { & "$s\setup-zoomit.ps1" }  # PowerToys includes ZoomIt
$results += Invoke-Step 'powertoys'    { & "$s\setup-powertoys.ps1" }
$results += Invoke-Step 'winget'       { & "$g\setup-winget.ps1" }
# Firefox after WinGet, which installs it; muse-cli reads its muse.ai login
$results += Invoke-Step 'firefox'      { & "$s\setup-firefox.ps1" }
# DuckDuckGo Windows browser via WinGet (MSIX, per-user); telemetry has no documented off switch
$results += Invoke-Step 'duckduckgo'   { & "$s\setup-duckduckgo.ps1" }
$results += Invoke-Step 'pcmanager'    { & "$s\setup-pcmanager.ps1" }
$results += Invoke-Step 'remove-solitaire' { & "$s\setup-remove-solitaire.ps1" }
$results += Invoke-Step 'remove-copilot' { & "$s\setup-remove-copilot.ps1" }
$results += Invoke-Step 'remove-bing' { & "$s\setup-remove-bing.ps1" }
$results += Invoke-Step 'sysinternals' { & "$s\setup-sysinternals.ps1" }
# scrcpy + adb for mirroring/controlling Android phones (tools/silent-hub/scrcpy)
$results += Invoke-Step 'scrcpy'       { & "$g\setup-scrcpy.ps1" }
# Autologon right after Sysinternals, which provides Autologon64.exe; asks for the account password
$results += Invoke-Step 'autologon'    { & "$g\setup-autologon.ps1" }
$results += Invoke-Step 'git'          { & "$g\setup-git.ps1" -Edition Full }
$results += Invoke-Step 'github-cli'   { & "$s\setup-github-cli.ps1" }
$results += Invoke-Step 'python'       { & "$s\setup-python.ps1" }
$results += Invoke-Step 'vscode'       { & "$g\setup-vscode.ps1" }
$results += Invoke-Step 'vscode-extensions' { & "$g\setup-vscode-extensions.ps1" }
$results += Invoke-Step 'vscode-settings' { & "$g\setup-vscode-settings.ps1" }
$results += Invoke-Step 'taskbar-pins' { & "$s\setup-taskbar-pins.ps1" }
# Ads, lock screen widgets and suggestions off (common optimization module)
$results += Invoke-Step 'optimization' { & "$g\setup-optimization.ps1" }
# Cursor after VS Code, so its first-run import can pick up the VS Code settings
# $results += Invoke-Step 'cursor'       { & "$s\setup-cursor.ps1" }
# $results += Invoke-Step 'cursor-extensions' { & "$s\setup-cursor-extensions.ps1" }
# $results += Invoke-Step 'cursor-settings' { & "$s\setup-cursor-settings.ps1" }
$results += Invoke-Step 'docker'       { & "$s\setup-docker.ps1" }
# Node.js right after Docker: the npm-based agents need Node.js 22+ (the Bitwarden CLI is a native executable and does not)
$results += Invoke-Step 'nodejs'       { & "$g\setup-nodejs.ps1" }
$results += Invoke-Step 'diff2html'    { & "$g\setup-diff2html.ps1" }
# Vaultwarden and tailnet setup before AI agents and remote services
$results += Invoke-Step 'bitwarden-cli' { & "$s\setup-bitwarden-cli.ps1" }
$results += Invoke-Step 'bitwarden'     { & "$s\setup-bitwarden.ps1" }
# Tailscale uses the one-off auth key from Vaultwarden
$results += Invoke-Step 'tailscale'    { & "$s\setup-tailscale.ps1" }
$results += Invoke-Step 'tailremote'     { & "$g\setup-tailremote.ps1" }
$results += Invoke-Step 'sunshine'       { & "$s\setup-sunshine.ps1" }
$results += Invoke-Step 'sunshine-chrome-mobile' { & "$s\setup-sunshine-chrome-mobile.ps1" }
$results += Invoke-Step 'proton-vpn'     { & "$s\setup-proton-vpn.ps1" }
# Agents after Node.js, which the npm-based agents and add-ons need
$results += Invoke-Step 'opencode'     { & "$g\setup-opencode.ps1" }
$results += Invoke-Step 'kilo-cli'     { & "$g\setup-kilo-cli.ps1" }
$results += Invoke-Step 'copilot-cli'  { & "$g\setup-copilot-cli.ps1" }
# $results += Invoke-Step 'gemini-cli'   { & "$s\setup-gemini-cli.ps1" }
$results += Invoke-Step 'cline-cli'    { & "$s\setup-cline-cli.ps1" }
$results += Invoke-Step 'antigravity-cli' { & "$s\setup-antigravity-cli.ps1" }
$results += Invoke-Step 'freebuff-cli' { & "$s\setup-freebuff-cli.ps1" }
$results += Invoke-Step 'junie-cli'    { & "$s\setup-junie-cli.ps1" }
$results += Invoke-Step 'kiro-cli'     { & "$s\setup-kiro-cli.ps1" }
$results += Invoke-Step 'devin-cli'    { & "$s\setup-devin-cli.ps1" }
$results += Invoke-Step 'grok-build-cli' { & "$s\setup-grok-build-cli.ps1" }
$results += Invoke-Step 'codex-cli'    { & "$s\setup-codex-cli.ps1" }
$results += Invoke-Step 'chatgpt'      { & "$s\setup-chatgpt.ps1" }
# No local Gateway: the Companion connects to the remote Gateway on the NAS (see .env)
$results += Invoke-Step 'openclaw-remote' { & "$s\setup-openclaw-remote.ps1" }
$results += Invoke-Step 'claude-code'  { & "$s\setup-claude-code.ps1" }
$results += Invoke-Step 'claude-settings' { & "$s\setup-claude-settings.ps1" }
$results += Invoke-Step 'claude'       { & "$s\setup-claude.ps1" }
$results += Invoke-Step 'muse'         { & "$s\setup-muse.ps1" }
$results += Invoke-Step 'muse-cli'     { & "$s\setup-muse-cli.ps1" }
$results += Invoke-Step 'pickle'       { & "$s\setup-pickle.ps1" }
$results += Invoke-Step 'sandbox' { & "$s\setup-sandbox.ps1" }
$results += Invoke-Step 'hermes-agent' { & "$s\setup-hermes-agent.ps1" }
$results += Invoke-Step 'hermes-desktop' { & "$s\setup-hermes-desktop.ps1" }
$results += Invoke-Step 'hermes-mobile' { & "$s\setup-hermes-mobile.ps1" }
# Hermes provider after Hermes, Junie and Freebuff exist: registers custom:agent-bridge
$results += Invoke-Step 'hermes-agent-bridge' { & "$s\setup-hermes-agent-bridge.ps1" }
# Add-ons after every agent exists, so registration does not miss an agent
$results += Invoke-Step 'humanizer'    { & "$s\setup-humanizer.ps1" }
$results += Invoke-Step 'korean-humanizer' { & "$s\setup-korean-humanizer.ps1" }
$results += Invoke-Step 'find-skills' { & "$s\setup-find-skills.ps1" }
$results += Invoke-Step 'popular-skills' { & "$s\setup-popular-skills.ps1" }
# After the agent config folders and Claude settings, so plugin installs keep those settings
$results += Invoke-Step 'superpowers' { & "$s\setup-superpowers.ps1" }
$results += Invoke-Step 'ponytail'    { & "$s\setup-ponytail.ps1" }
$results += Invoke-Step 'anthropic-skills' { & "$s\setup-anthropic-skills.ps1" }
$results += Invoke-Step 'home-assistant-skills' { & "$s\setup-home-assistant-skills.ps1" }
$results += Invoke-Step 'mattpocock-skills' { & "$s\setup-mattpocock-skills.ps1" }
$results += Invoke-Step 'arena-skill' { & "$s\setup-arena-skill.ps1" }
$results += Invoke-Step 'claude-code-setup' { & "$s\setup-claude-code-setup.ps1" }
$results += Invoke-Step 'fluent-korean' { & "$s\setup-fluent-korean.ps1" }
$results += Invoke-Step 'context7-mcp'   { & "$s\setup-context7-mcp.ps1" }
$results += Invoke-Step 'github-mcp'     { & "$s\setup-github-mcp.ps1" }
$results += Invoke-Step 'rea'          { & "$s\setup-rea.ps1" }
$results += Invoke-Step 'chrome-devtools-mcp' { & "$s\setup-chrome-devtools-mcp.ps1" }
$results += Invoke-Step 'playwright-mcp' { & "$s\setup-playwright-mcp.ps1" }
$results += Invoke-Step 'windows-mcp'    { & "$s\setup-windows-mcp.ps1" }
# Websites and apps as commands for OpenClaw (the app installs the skills OpenClaw loads)
$results += Invoke-Step 'opencli'      { & "$s\setup-opencli.ps1" }
$results += Invoke-Step 'agent-browser' { & "$s\setup-agent-browser.ps1" }
# Reason Network after the agents and their config folders exist
$results += Invoke-Step 'reason-network' { & "$g\setup-reason-network.ps1" }
$results += Invoke-Step 'fastsh'       { & "$s\setup-fastsh.ps1" }
$results += Invoke-Step 'graphify'     { & "$s\setup-graphify.ps1" }
$results += Invoke-Step 'markitdown'   { & "$s\setup-markitdown.ps1" }
$results += Invoke-Step 'reverse-api-engineer' { & "$s\setup-reverse-api-engineer.ps1" }
$results += Invoke-Step 'headless-duckapi' { & "$PSScriptRoot\scripts\setup-headless-duckapi.ps1" }
$results += Invoke-Step 'obsidian'     { & "$s\setup-obsidian.ps1" }
$results += Invoke-Step 'discord'      { & "$s\setup-discord.ps1" }
$results += Invoke-Step 'aside'        { & "$s\setup-aside.ps1" }
$results += Invoke-Step 'phonebox-server' { & "$s\setup-phonebox-server.ps1" }
$results += Invoke-Step 'phonebox-nas-tunnel' { & "$s\setup-phonebox-nas-tunnel.ps1" }
# Win-CodexBar updates the PhoneBox quotas widget after the server setup.
$results += Invoke-Step 'win-codexbar' { & "$s\setup-win-codexbar.ps1" }
$results += Invoke-Step 'silent-hub' { & "$s\setup-silent-hub.ps1" }
$results += Invoke-Step 'pickle-remote-bridge' { & "$s\setup-pickle-remote-bridge.ps1" }
$results += Invoke-Step 'headless-duckapi' { & "$s\setup-headless-duckapi.ps1" }
$results += Invoke-Step 'happy-cli' { & "$s\setup-happy-cli.ps1" }
$results += Invoke-Step 'vaaya-cli' { & "$s\setup-vaaya-cli.ps1" }
# Model connection last
# $results += Invoke-Step 'codyssey-proxy'     { & "$s\setup-codyssey-proxy.ps1" }
# After the proxy: point Claude Code directly at the Codyssey API (overrides the proxy settings)
$results += Invoke-Step 'codyssey-claude'    { & "$s\setup-codyssey-claude.ps1" }
# $results += Invoke-Step 'freellm-api'    { & "$s\setup-freellm-api.ps1" }
# OpenUltron last: voice assistant whose brain is OmniRoute on NAS (ds218plus)
# Back up the default audio output around the OpenUltron step only,
# so it cannot leave a virtual device as the default output
$results += Invoke-Step 'audio-backup'  { & "$s\setup-audio.ps1" -Mode Backup }
$results += Invoke-Step 'openultron'     { & "$s\setup-openultron.ps1" }
$results += Invoke-Step 'audio-restore' { & "$s\setup-audio.ps1" -Mode Restore }
$results += Invoke-Step 'skydive'        { & "$s\setup-skydive.ps1" }
# HA voice satellite: GLaSSIST overlay and alarm speaker (media_player since 3.14.0)
$results += Invoke-Step 'glassist'       { & "$s\setup-glassist.ps1" }

Write-SetupSummary $results $logDir
Stop-Transcript | Out-Null
$failedCount = @($results | Where-Object Result -eq 'FAIL').Count
if ($failedCount -gt 0) {
    # Bundle, encrypt, queue and send the logs to the NAS receive-only HTTPS
    # endpoint. Queued bundles retry on the next run until the NAS receipt
    # echoes the bundle hash. The logon retry task is off by default.
    # See docs/architecture/setup-log-reporting.md
    $failedSteps = @($results | Where-Object Result -eq 'FAIL' | ForEach-Object { $_.Step }) -join ','
    & "$g\setup-log-shipper.ps1" -LogDir $logDir -FailedSteps $failedSteps -Device 'desktop'
} elseif ([Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
    # No failures: ask before sending the log bundle (default no).
    $answer = Read-Host 'Send the setup log? (y/N)'
    if ($answer -match '^[yY]') {
        & "$g\setup-log-shipper.ps1" -LogDir $logDir -FailedSteps '' -Device 'desktop'
    }
}
$exitCode = if ($failedCount) { 1 } else { 0 }
# Under irm | iex, exit would close the window, so pause with Read-Host when
# interactive and only return the exit code for non-interactive (automation) runs
if ([Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
    Read-Host 'Done. Reboot to apply the hostname, updates and Docker setup, then run the setup again if any step failed. Press Enter to exit'
} else {
    exit $exitCode
}
