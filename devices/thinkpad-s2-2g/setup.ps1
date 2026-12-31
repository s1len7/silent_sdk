# thinkpad-s2-2g full setup: get silent_sdk into ~\silent_sdk, then run every thinkpad-s2-2g setup step.
#   irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/thinkpad-s2-2g/setup.ps1 | iex
# ASCII-only so it works both via `irm | iex` and `-File` on Windows PowerShell 5.1.

$ErrorActionPreference = 'Stop'
$repo = 'https://github.com/s1len7/silent_sdk'
$dir  = "$HOME\silent_sdk"

# Re-launch as admin
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $run = if ($PSCommandPath) { "-File `"$PSCommandPath`"" } else { "-Command irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/thinkpad-s2-2g/setup.ps1 | iex" }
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
$bootstrapLog = "$env:TEMP\silent_sdk-thinkpad-s2-2g-$stamp.log"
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
        # MinGit for cloning only; the git step installs MinGit per-user
        $pgDir = Join-Path $env:TEMP 'silent_sdk-mingit'
        $pgExe = Join-Path $env:TEMP 'silent_sdk-mingit.zip'
        Write-Host 'Downloading MinGit for cloning'
        # Version single source: devices/_shared/mingit-version.txt (fetched, pinned fallback)
        $mingitVer = '2.56.1.windows.2'
        try {
            $fetched = (Invoke-WebRequest 'https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/_shared/mingit-version.txt' -UseBasicParsing -TimeoutSec 10).Content.Trim()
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
$logDir = Start-SetupLog $dir 'thinkpad-s2-2g' $stamp $bootstrapLog
# Flush any setup log bundle queued by an earlier failed run
& "$dir\devices\generic-windows\scripts\setup-log-shipper.ps1" -RetryOnly

# Setup steps (shared Windows scripts from devices\desktop\scripts and devices\generic-windows\scripts):
# a failed step is logged and the next one still runs
$t = "$dir\devices\thinkpad-s2-2g\scripts"
$w = "$dir\devices\desktop\scripts"
# Shared modules used by every Windows device (winget/git/vscode/opencode) live in generic-windows
$g = "$dir\devices\generic-windows\scripts"
$results = @()
# Hostname first: it asks for the new name, so the rest runs without waiting for input
$results += Invoke-Step 'hostname'       { & "$w\setup-hostname.ps1" -Default '20J3A002CD' }
# Time sync after hostname and before updates: a correct clock is needed for TLS, updates and sign-in
$results += Invoke-Step 'time-sync'      { & "$g\setup-time-sync.ps1" }
# Windows updates early, so the following installers run on an up-to-date system
$results += Invoke-Step 'windows-update' { & "$w\setup-windows-update.ps1" }
# RDP and power settings right after: no download, so remote access works early and the lid can be closed
$results += Invoke-Step 'rdp'            { & "$g\setup-rdp.ps1" }
$results += Invoke-Step 'power'          { & "$t\setup-power.ps1" }
$results += Invoke-Step 'high-performance' { & "$g\setup-high-performance.ps1" }
$results += Invoke-Step 'chrome'         { & "$w\setup-chrome.ps1" }
$results += Invoke-Step 'explorer-startup' { & "$g\setup-explorer-startup.ps1" }
$results += Invoke-Step 'hidden-files'   { & "$g\setup-show-hidden-files.ps1" }
$results += Invoke-Step 'file-extensions' { & "$g\setup-show-file-extensions.ps1" }
$results += Invoke-Step 'visual-effects'  { & "$g\setup-visual-effects.ps1" }
$results += Invoke-Step 'powertoys'      { & "$w\setup-powertoys.ps1" }
$results += Invoke-Step 'winget'         { & "$g\setup-winget.ps1" }
# After winget, which installs it
$results += Invoke-Step 'tailscale'      { & "$w\setup-tailscale.ps1" }
$results += Invoke-Step 'sysinternals'   { & "$w\setup-sysinternals.ps1" }
# Autologon right after Sysinternals, which provides Autologon64.exe; asks for the account password
$results += Invoke-Step 'autologon'      { & "$w\setup-autologon.ps1" }
$results += Invoke-Step 'git'            { & "$g\setup-git.ps1" }
$results += Invoke-Step 'python'         { & "$w\setup-python.ps1" }
$results += Invoke-Step 'vscode'         { & "$g\setup-vscode.ps1" }
$results += Invoke-Step 'vscode-extensions' { & "$g\setup-vscode-extensions.ps1" }
$results += Invoke-Step 'vscode-settings' { & "$g\setup-vscode-settings.ps1" }
$results += Invoke-Step 'opencode'       { & "$g\setup-opencode.ps1" }
# Tray app connected to the always-on Gateway on the b150m-am2 VM instead of a Gateway on this laptop
$results += Invoke-Step 'openclaw-remote' { & "$w\setup-openclaw-remote.ps1" }

Write-SetupSummary $results $logDir
Stop-Transcript | Out-Null
$failedCount = @($results | Where-Object Result -eq 'FAIL').Count
if ($failedCount -gt 0) {
    # Bundle, encrypt, queue and send the logs to the NAS receive-only HTTPS
    # endpoint. Queued bundles retry on the next run until the NAS receipt
    # echoes the bundle hash. The logon retry task is off by default.
    # See .agents/architecture/setup-log-reporting.md
    $failedSteps = @($results | Where-Object Result -eq 'FAIL' | ForEach-Object { $_.Step }) -join ','
    & "$g\setup-log-shipper.ps1" -LogDir $logDir -FailedSteps $failedSteps -Device 'thinkpad-s2-2g'
} elseif ([Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
    # No failures: ask before sending the log bundle (default no).
    $answer = Read-Host 'Send the setup log? (y/N)'
    if ($answer -match '^[yY]') {
        & "$g\setup-log-shipper.ps1" -LogDir $logDir -FailedSteps '' -Device 'thinkpad-s2-2g'
    }
}
$exitCode = if ($failedCount) { 1 } else { 0 }
# Under irm | iex, exit would close the window, so pause with Read-Host when
# interactive and only return the exit code for non-interactive (automation) runs
if ([Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
    Read-Host 'Done. Reboot to apply the updates, hostname and settings, then run the setup again if any step failed. Press Enter to exit'
} else {
    exit $exitCode
}
