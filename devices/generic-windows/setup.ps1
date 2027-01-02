# silent_sdk generic-windows setup (for borrowed PCs: per-user install; admin steps
# elevate once for an admin account and skip automatically for a standard account)
#   irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1 | iex
# Profiles by install time: lite (default, Zed editor), standard (adds
# Tailscale, RaiDrive, Korean language and VS Code), complete (adds
# VS Code extensions):
#   & ([scriptblock]::Create((irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1))) -Profile standard
#   & ([scriptblock]::Create((irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1))) -Profile complete
# ASCII-only so it works both via `irm | iex` and `-File` on Windows PowerShell 5.1.
# Steps adapt to the account rights: an admin account gets one UAC prompt for all
# admin steps together, a standard account skips them without a prompt (auto
# -NoElevate). Run it as the user who will use the tools.
# Cleanup: .\setup.ps1 -Cleanup [-DryRun] [-Force]
# Not profile steps: scripts/setup-nodejs.ps1, scripts/setup-kilo-cli.ps1,
# scripts/setup-hermes-agent.ps1,
# scripts/setup-copilot-cli.ps1, scripts/setup-diff2html.ps1,
# scripts/setup-scrcpy.ps1,
# scripts/setup-wake-on-lan.ps1, scripts/setup-optimization.ps1,
# scripts/setup-autologon.ps1, scripts/setup-reason-network.ps1 and
# scripts/setup-tailremote.ps1 are common modules that devices call
# directly when they need npm/Kilo/Hermes/Copilot/diff2html, Wake-on-LAN, optimization, autologon,
# Reason Network or the TailRemote remote desktop host (desktop and
# 550xda do); no profile installs them by default.
# scripts/setup-debug-inbox.ps1 is not a profile step either: setup.ps1
# calls it only after a FAIL in an interactive run.

[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSAvoidAssignmentToAutomaticVariable', 'Profile', Justification = 'Profile is the documented lite/standard/complete switch name')]
param(
    [ValidateSet('lite', 'standard', 'complete')]
    [string]$Profile = 'lite',
    [switch]$Cleanup,
    [switch]$DryRun,
    [switch]$Force,
    [switch]$CreateAgentAccount,
    [switch]$OpenExternalPort,
    # Internal: run only the admin steps (the elevated bundle) and write the
    # per-step results as JSON to -AdminResultFile for the parent setup.
    [switch]$AdminStepsOnly,
    [string]$AdminResultFile
)

$ErrorActionPreference = 'Stop'

# The steps that need admin rights, in setup order. They run together in one
# elevated window so an admin account sees a single UAC prompt, while the rest
# of the setup stays unelevated and per-user.
function Invoke-AdminStepBundle([string]$ScriptsDir, [string]$SetupProfile, [bool]$CreateAgent) {
    $d = $ScriptsDir
    $createAgentAccount = $CreateAgent
    $adminResults = @()
    $adminResults += Invoke-Step 'rdp'      { & "$d\setup-rdp.ps1" }
    $adminResults += Invoke-Step 'openssh' { & "$d\setup-openssh-server.ps1" -CreateAgentAccount:$createAgentAccount }
    if ($SetupProfile -eq 'lite') {
        $adminResults += Invoke-Step 'tailscale' {
            Write-Host 'Tailscale skipped: lite profile (run with -Profile standard or complete to install)'
            $global:SetupStepSkipped = $true
        }
        $adminResults += Invoke-Step 'raidrive' {
            Write-Host 'RaiDrive skipped: lite profile (run with -Profile standard or complete to install)'
            $global:SetupStepSkipped = $true
        }
    } else {
        $adminResults += Invoke-Step 'tailscale' { & "$d\setup-tailscale.ps1" }
        $adminResults += Invoke-Step 'raidrive' { & "$d\setup-raidrive.ps1" }
    }
    $adminResults += Invoke-Step 'time-sync' { & "$d\setup-time-sync.ps1" }
    $adminResults += Invoke-Step 'power'    { & "$d\setup-power.ps1" }
    if ($SetupProfile -eq 'lite') {
        $adminResults += Invoke-Step 'korean-language' {
            Write-Host 'Korean language skipped: lite profile (run with -Profile standard or complete to install)'
            $global:SetupStepSkipped = $true
        }
    } else {
        $adminResults += Invoke-Step 'korean-language' { & "$d\setup-korean-language.ps1" }
    }
    $adminResults
}

# Result rows for admin steps that never ran (standard account, declined UAC,
# or a broken elevated run), in the same shape Invoke-Step returns.
function Get-AdminStepResult([string]$SetupProfile, [string]$Result, [string]$Reason) {
    foreach ($step in 'rdp', 'openssh', 'tailscale', 'raidrive', 'time-sync', 'power', 'korean-language') {
        $rowReason = $Reason
        if ($SetupProfile -eq 'lite' -and $step -in @('tailscale', 'raidrive', 'korean-language')) {
            $rowReason = 'lite profile'
        }
        [pscustomobject]@{ Step = $step; Result = $Result; Time = '00:00'; Error = $rowReason }
    }
}

# Disable console QuickEdit: clicking/selecting text in the console pauses it,
# and any process writing output (curl progress bar, installers) then blocks
# until Enter is pressed, which looks like an infinite wait at 100%.
try {
    $sig = '[DllImport("kernel32.dll")] public static extern bool GetConsoleMode(IntPtr h, out uint m);' +
           '[DllImport("kernel32.dll")] public static extern bool SetConsoleMode(IntPtr h, uint m);' +
           '[DllImport("kernel32.dll")] public static extern IntPtr GetStdHandle(int n);'
    $k = Add-Type -MemberDefinition $sig -Name ConsoleMode -Namespace SilentSdk -PassThru
    $handle = $k::GetStdHandle(-10)
    $mode = 0
    if ($k::GetConsoleMode($handle, [ref]$mode)) {
        # Clear ENABLE_QUICK_EDIT_MODE (0x40), keep ENABLE_EXTENDED_FLAGS (0x80)
        [void]$k::SetConsoleMode($handle, ($mode -band -bnot 0x40) -bor 0x80)
    }
} catch { Write-Warning "Could not disable console QuickEdit: $($_.Exception.Message)" }
$repo = 'https://github.com/s1len7/silent_sdk'
$dir  = "$HOME\silent_sdk"

Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force

if ($AdminStepsOnly) {
    $repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
    # The result file sits in the parent setup log folder; keep this window's
    # output and the installer logs beside it, since the parent transcript
    # cannot see inside the elevated window.
    if ($AdminResultFile) {
        $env:SILENT_SDK_LOG_DIR = Split-Path -Parent $AdminResultFile
        Start-Transcript -Path (Join-Path $env:SILENT_SDK_LOG_DIR 'admin-steps.log') | Out-Null
    }
    . "$repoRoot\tools\silent-log\silent-log.ps1"
    $adminResults = @(Invoke-AdminStepBundle -ScriptsDir "$repoRoot\devices\generic-windows\scripts" -SetupProfile $Profile -CreateAgent ([bool]$CreateAgentAccount))
    if ($AdminResultFile) {
        ConvertTo-Json -InputObject $adminResults | Set-Content -LiteralPath $AdminResultFile -Encoding UTF8
        Stop-Transcript | Out-Null
    }
    exit 0
}

if ($Cleanup) {
    Write-Host "Cleanup mode: removing silent_sdk repository and related personal info" -ForegroundColor Yellow
    Write-Host "Installed programs will NOT be removed." -ForegroundColor Yellow
    Write-Host ""

    $targets = @()
    if (Test-Path $dir) {
        $targets += $dir
    }

    # Check for other silent_sdk copies in HOME
    try {
        Get-ChildItem -Path $HOME -Directory -Force -ErrorAction SilentlyContinue | Where-Object { $_.Step -match '^silent_sdk' -and $_.FullName -ne $dir } | ForEach-Object {
            $targets += $_.FullName
        }
    } catch { Write-Warning "Could not scan the home folder for old silent_sdk folders: $($_.Exception.Message)" }

    # Bootstrap/temp logs related to this setup
    try {
        Get-ChildItem -Path $env:TEMP -Force -ErrorAction SilentlyContinue | Where-Object { $_.Step -match 'silent_sdk.*generic-windows' } | ForEach-Object {
            $targets += $_.FullName
        }
    } catch { Write-Warning "Could not scan the temp folder for setup logs: $($_.Exception.Message)" }

    # Browser logout: remove only login data (cookies, sessions, saved passwords, account tokens,
    # site storage) from each profile; bookmarks, history and extensions are the PC owner's data and are kept
    $chromiumDirs = @(
        "$env:LOCALAPPDATA\Google\Chrome\User Data",
        "$env:LOCALAPPDATA\Microsoft\Edge\User Data",
        "$env:LOCALAPPDATA\Chromium\User Data"
    )
    $chromiumLoginFiles = @(
        'Cookies', 'Network\Cookies', 'Extension Cookies',
        'Login Data', 'Login Data For Account', 'Web Data', 'Account Web Data',
        'Sessions', 'Current Session', 'Current Tabs', 'Last Session', 'Last Tabs',
        'Local Storage', 'Session Storage', 'IndexedDB'
    )
    $firefoxDirs = @("$env:APPDATA\Mozilla\Firefox\Profiles")
    $firefoxLoginFiles = @(
        'cookies.sqlite', 'logins.json', 'logins-backup.json', 'signedInUser.json',
        'sessionstore.jsonlz4', 'sessionstore-backups', 'storage\default', 'webappsstore.sqlite'
    )
    $browserProcesses = @('chrome', 'msedge', 'firefox')

    # Login data paths in every profile folder (a subfolder that has the marker file)
    function Get-BrowserLoginFile {
        $sets = @(
            @{ Bases = $chromiumDirs; Marker = 'Preferences'; Names = $chromiumLoginFiles },
            @{ Bases = $firefoxDirs; Marker = 'prefs.js'; Names = $firefoxLoginFiles }
        )
        foreach ($set in $sets) {
            foreach ($base in $set.Bases) {
                $profileDirs = Get-ChildItem -Path $base -Directory -Force -ErrorAction SilentlyContinue |
                    Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName $set.Marker) }
                foreach ($profileDir in $profileDirs) {
                    foreach ($name in $set.Names) {
                        # SQLite side files (-journal, -wal, -shm) are removed too
                        foreach ($suffix in @('', '-journal', '-wal', '-shm')) {
                            $path = Join-Path $profileDir.FullName "$name$suffix"
                            if (Test-Path -LiteralPath $path) { $path }
                        }
                    }
                }
            }
        }
    }

    $browserTargets = @(Get-BrowserLoginFile)
    $runningBrowsers = @(Get-Process -Name $browserProcesses -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty Name -Unique)

    if ($targets.Count -eq 0 -and $browserTargets.Count -eq 0) {
        Write-Host "No silent_sdk related files or browser login data found to clean up." -ForegroundColor Green
        exit 0
    }

    Write-Host "Targets to remove:" -ForegroundColor Cyan
    $targets + $browserTargets | ForEach-Object { Write-Host "  $_" }
    Write-Host ""
    if ($runningBrowsers.Count -gt 0) {
        Write-Host "Browsers to close (running): $($runningBrowsers -join ' ')" -ForegroundColor Cyan
        Write-Host ""
    }

    if ($DryRun) {
        Write-Host "DryRun: no changes made." -ForegroundColor Green
        exit 0
    }

    if (-not $Force) {
        $resp = Read-Host "Are you sure you want to delete these? This cannot be undone. (y/N)"
        if ($resp -ne 'y' -and $resp -ne 'Y') {
            Write-Host "Cancelled." -ForegroundColor Yellow
            exit 0
        }
    }

    # A running browser locks its files and writes cookies/sessions back on exit, so close it first
    $running = @(Get-Process -Name $browserProcesses -ErrorAction SilentlyContinue)
    if ($running.Count -gt 0) {
        Write-Host "Closing browsers: $(($running | Select-Object -ExpandProperty Name -Unique) -join ' ')" -ForegroundColor Yellow
        $running | Stop-Process -Force -ErrorAction SilentlyContinue
        Wait-Process -Name $browserProcesses -Timeout 10 -ErrorAction SilentlyContinue
    }

    # Browser files are outside the repo, so remove them now (search again for files written on exit)
    foreach ($t in @(Get-BrowserLoginFile)) {
        try {
            Remove-Item -LiteralPath $t -Recurse -Force
            Write-Host "Removed: $t" -ForegroundColor Green
        } catch {
            Write-Host "Failed to remove: $t - $($_.Exception.Message)" -ForegroundColor Red
        }
    }

    # Remove the managed SSH keys the openssh step imported, so access does not outlive the setup
    $openssh = "$dir\devices\generic-windows\scripts\setup-openssh-server.ps1"
    if (Test-Path $openssh) {
        try { & $openssh -Cleanup | Out-Host }
        catch { Write-Warning "Could not remove imported GitHub keys: $($_.Exception.Message)" }
    }

    # If we are running from inside the repo, use wrapper to self-delete
    $scriptPath = $MyInvocation.MyCommand.Definition
    if ($scriptPath -and $scriptPath -like "$dir\*") {
        $wrapper = Join-Path $env:TEMP "silent_sdk_cleanup_wrapper_$(Get-Date -Format 'yyyyMMddHHmmss').ps1"
        $targetsList = ($targets | ForEach-Object { "'" + $_.Replace("'", "''") + "'" }) -join ','
        $wrapperContent = @"
# Cleanup wrapper
`$ErrorActionPreference = 'SilentlyContinue'
Start-Sleep -Seconds 2
$targetsList | ForEach-Object {
    `$p = [ScriptBlock]::Create(`$_).Invoke()
    if (Test-Path `$p) {
        try {
            if ((Get-Item `$p) -is [System.IO.DirectoryInfo]) {
                Remove-Item `$p -Recurse -Force -ErrorAction SilentlyContinue
            } else {
                Remove-Item `$p -Force -ErrorAction SilentlyContinue
            }
        } catch {}
    }
}
"@
        Set-Content -Path $wrapper -Value $wrapperContent -Encoding ASCII
        Start-Process conhost.exe -ArgumentList "--headless powershell.exe -ExecutionPolicy Bypass -File `"$wrapper`""
        Write-Host "Cleanup initiated. This window may close." -ForegroundColor Green
        exit 0
    }

    foreach ($t in $targets) {
        try {
            if (Test-Path $t) {
                if ((Get-Item $t) -is [System.IO.DirectoryInfo]) {
                    Remove-Item $t -Recurse -Force -ErrorAction SilentlyContinue
                } else {
                    Remove-Item $t -Force -ErrorAction SilentlyContinue
                }
                Write-Host "Removed: $t" -ForegroundColor Green
            }
        } catch {
            Write-Host "Failed to remove: $t - $($_.Exception.Message)" -ForegroundColor Red
        }
    }
    Write-Host "Cleanup complete." -ForegroundColor Green
    exit 0
}

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$bootstrapLog = "$env:TEMP\silent_sdk-generic-windows-$stamp.log"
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
Write-Host "Profile:    $Profile"
Write-Host "Log:        $bootstrapLog"


[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
try {
    # Per-user Git (the installer adds it to the user PATH); an existing Git of any kind is reused
    $git = @("$env:LOCALAPPDATA\Programs\Git\cmd\git.exe", "$env:ProgramFiles\Git\cmd\git.exe") |
        Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $git) {
        $gitCmd = Get-Command git -ErrorAction SilentlyContinue
        if (-not $gitCmd) {
            # MinGit for cloning only; the git step installs MinGit per-user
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
        } else {
            $git = $gitCmd.Source
        }
    }
    if (Test-Path "$dir\.git") {
        & $git -C $dir pull --ff-only | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "git pull failed: exit code $LASTEXITCODE" }
    } else {
        $new = "$dir.new"
        $old = "$dir.old"
        Remove-Item $new, $old -Recurse -Force -ErrorAction SilentlyContinue
        & $git clone $repo $new | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "git clone failed: exit code $LASTEXITCODE" }
        Set-Location $env:TEMP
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
$logDir = Start-SetupLog $dir 'generic-windows' $stamp $bootstrapLog
# Flush any setup log bundle queued by an earlier failed run
& "$dir\devices\generic-windows\scripts\setup-log-shipper.ps1" -RetryOnly

$d = "$dir\devices\generic-windows\scripts"
$results = @()
$createAgentAccount = $CreateAgentAccount
$openExternalPort = $OpenExternalPort
# Admin steps: one decision for the whole bundle. An elevated session runs
# them here, an admin account elevates once (one UAC prompt), and a standard
# account skips them without a prompt (auto -NoElevate).
$canElevate = $sdkAdminAccount
if (-not $canElevate -and -not $sdkAdminSession) {
    try {
        $canElevate = [bool](Get-LocalGroupMember -SID 'S-1-5-32-544' -ErrorAction Stop |
            Where-Object { $_.Name -eq $sdkIdentity.Name })
    } catch { Write-Warning "Could not list Administrators group: $($_.Exception.Message)" }
}
if ($sdkAdminSession) {
    Write-Host 'Admin session: running the admin steps in this window'
    $results += Invoke-AdminStepBundle -ScriptsDir $d -SetupProfile $Profile -CreateAgent ([bool]$createAgentAccount)
} elseif ($canElevate -and -not (Select-String -LiteralPath "$dir\devices\generic-windows\setup.ps1" -Pattern 'AdminStepsOnly' -Quiet)) {
    # An older clone kept after a failed pull has no bundle entry point; run
    # the steps here so each module elevates on its own, as before.
    Write-Warning 'The cloned setup.ps1 predates the admin bundle; running the admin steps in this window'
    $results += Invoke-AdminStepBundle -ScriptsDir $d -SetupProfile $Profile -CreateAgent ([bool]$createAgentAccount)
} elseif ($canElevate) {
    Write-Host 'Admin account: elevating once for the admin steps (one UAC prompt)'
    $adminResultFile = Join-Path $logDir 'admin-steps-result.json'
    Remove-Item -LiteralPath $adminResultFile -Force -ErrorAction SilentlyContinue
    $adminArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
        "`"$dir\devices\generic-windows\setup.ps1`"", '-AdminStepsOnly',
        '-Profile', $Profile, '-AdminResultFile', "`"$adminResultFile`"")
    if ($createAgentAccount) { $adminArgs += '-CreateAgentAccount' }
    $powershellExe = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
    $adminProc = $null
    try {
        $adminProc = Start-Process $powershellExe -Verb RunAs -Wait -PassThru -ArgumentList $adminArgs
    } catch {
        Write-Host "Elevation declined or failed: $($_.Exception.Message). Skipping the admin steps."
        $results += Get-AdminStepResult -SetupProfile $Profile -Result 'SKIP' -Reason 'elevation declined'
    }
    if ($adminProc) {
        try {
            if (-not (Test-Path -LiteralPath $adminResultFile)) {
                throw "no result file (exit code $($adminProc.ExitCode))"
            }
            # ConvertFrom-Json returns the array as one object; += appends its rows
            $adminRows = Get-Content -LiteralPath $adminResultFile -Raw | ConvertFrom-Json
            if (@($adminRows).Count -ne 7) {
                throw "expected 7 result rows, got $(@($adminRows).Count) (exit code $($adminProc.ExitCode))"
            }
            $results += $adminRows
        } catch {
            Write-Host "Elevated admin steps failed: $($_.Exception.Message)" -ForegroundColor Red
            $results += Get-AdminStepResult -SetupProfile $Profile -Result 'FAIL' -Reason "elevated admin steps failed: $($_.Exception.Message)"
        }
    }
} else {
    Write-Host 'Standard account: skipping the admin steps without a prompt (auto -NoElevate)'
    $results += Get-AdminStepResult -SetupProfile $Profile -Result 'SKIP' -Reason 'no admin rights'
}
$results += Invoke-Step 'upnp-ssh' { & "$d\setup-upnp-ssh.ps1" -OpenExternalPort:$openExternalPort }
$results += Invoke-Step 'desktop-icons' { & "$d\setup-desktop-icons.ps1" }
$results += Invoke-Step 'explorer-startup' { & "$d\setup-explorer-startup.ps1" }
$results += Invoke-Step 'hidden-files' { & "$d\setup-show-hidden-files.ps1" }
$results += Invoke-Step 'file-extensions' { & "$d\setup-show-file-extensions.ps1" }
$results += Invoke-Step 'explorer-terminal-here' { & "$d\setup-explorer-terminal-here.ps1" }
$results += Invoke-Step 'git'      { & "$d\setup-git.ps1" -Edition $(if ($Profile -eq 'lite') { 'MinGit' } else { 'Full' }) }
$results += Invoke-Step 'zed'      { & "$d\setup-zed.ps1" }
if ($Profile -eq 'lite') {
    $results += Invoke-Step 'vscode' {
        Write-Host 'VS Code skipped: lite profile (Zed is the lite editor; run with -Profile standard or complete to install VS Code)'
        $global:SetupStepSkipped = $true
    }
    $results += Invoke-Step 'vscode-settings' {
        Write-Host 'VS Code settings skipped: lite profile'
        $global:SetupStepSkipped = $true
    }
} else {
    $results += Invoke-Step 'vscode'   { & "$d\setup-vscode.ps1" }
    $results += Invoke-Step 'vscode-settings' { & "$d\setup-vscode-settings.ps1" }
}
if ($Profile -eq 'complete') {
    $results += Invoke-Step 'vscode-extensions' { & "$d\setup-vscode-extensions.ps1" }
} else {
    $results += Invoke-Step 'vscode-extensions' {
        Write-Host "VS Code extensions skipped: $Profile profile (run with -Profile complete to install)"
        $global:SetupStepSkipped = $true
    }
}
$results += Invoke-Step 'opencode' { & "$d\setup-opencode.ps1" }

Write-SetupSummary $results $logDir
Stop-Transcript | Out-Null
$failedCount = @($results | Where-Object Result -eq 'FAIL').Count
$shipper = "$d\setup-log-shipper.ps1"
$shippingConfigured = $false
if (Test-Path $shipper) {
    try { $probe = @(& $shipper -TestConfigured) } catch { $probe = @() }
    $shippingConfigured = $probe -contains 'configured'
}
if ($failedCount -gt 0) {
    # Bundle, encrypt, queue and send the logs only when opt-in log shipping is
    # configured (SILENT_INBOX_URL, SILENT_INBOX_TOKEN, SILENT_SDK_LOG_PUBKEY in
    # the environment or .env). Without that configuration the local log stays
    # on this machine. Queued bundles retry on the next run until the receipt
    # echoes the bundle hash. The logon retry task is off by default.
    # See docs/architecture/setup-log-reporting.md
    $failedSteps = @($results | Where-Object Result -eq 'FAIL' | ForEach-Object { $_.Step }) -join ','
    # Open the debug inbox with a one-time session (no PIN typing) so debug
    # commands can be copied on this not-logged-in device. Interactive runs
    # only; the script itself also skips non-interactive runs.
    if ([Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
        try { & "$d\setup-debug-inbox.ps1" } catch { Write-Host 'Debug inbox: skipped (error)' }
    }
    if ($shippingConfigured) {
        & $shipper -LogDir $logDir -FailedSteps $failedSteps
    }
} elseif ($shippingConfigured -and [Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
    # No failures: ask before sending the log bundle (default no).
    $answer = Read-Host 'Send the setup log? (y/N)'
    if ($answer -match '^[yY]') {
        & $shipper -LogDir $logDir -FailedSteps ''
    }
}
$exitCode = if ($failedCount) { 1 } else { 0 }
# Under irm | iex, exit would close the window, so pause with Read-Host when
# interactive and only return the exit code for non-interactive (automation) runs
if ([Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
    Read-Host 'Done. Press Enter to exit'
} else {
    exit $exitCode
}
