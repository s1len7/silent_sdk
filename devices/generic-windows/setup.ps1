# silent_sdk generic-windows setup (for borrowed PCs: per-user install, no admin needed)
#   irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1 | iex
# Profiles by install time: lite (default, Zed editor), standard (adds
# Tailscale, RaiDrive, Korean language and VS Code), complete (adds
# VS Code extensions):
#   & ([scriptblock]::Create((irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1))) -Profile standard
#   & ([scriptblock]::Create((irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1))) -Profile complete
# ASCII-only so it works both via `irm | iex` and `-File` on Windows PowerShell 5.1.
# Steps adapt to the available rights (admin-only features skip without them); run it as the user who will use the tools.
# Cleanup: .\setup.ps1 -Cleanup [-DryRun] [-Force]

[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSAvoidAssignmentToAutomaticVariable', 'Profile', Justification = 'Profile is the documented lite/standard/complete switch name')]
param(
    [ValidateSet('lite', 'standard', 'complete')]
    [string]$Profile = 'lite',
    [switch]$Cleanup,
    [switch]$DryRun,
    [switch]$Force,
    [switch]$CreateAgentAccount,
    [switch]$OpenExternalPort
)

$ErrorActionPreference = 'Stop'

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
        Get-ChildItem -Path $HOME -Directory -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^silent_sdk' -and $_.FullName -ne $dir } | ForEach-Object {
            $targets += $_.FullName
        }
    } catch { Write-Warning "Could not scan the home folder for old silent_sdk folders: $($_.Exception.Message)" }

    # Bootstrap/temp logs related to this setup
    try {
        Get-ChildItem -Path $env:TEMP -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match 'silent_sdk.*generic-windows' } | ForEach-Object {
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

    # Remove the GitHub keys the openssh step imported, so access does not outlive the setup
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
        Start-Process powershell -ArgumentList "-ExecutionPolicy Bypass -File `"$wrapper`"" -WindowStyle Hidden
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
            & curl.exe -L --progress-bar -o $pgExe 'https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.2/MinGit-2.56.1.2-64-bit.zip'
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
    if (-not (Test-Path "$dir\devices\generic-windows\scripts\lib-log.ps1")) {
        Stop-Transcript | Out-Null
        Read-Host "Setup aborted. Log: $bootstrapLog. Press Enter to exit"
        exit 1
    }
    Write-Warning "Continuing with the existing files in $dir"
}

. "$dir\devices\generic-windows\scripts\lib-log.ps1"
$logDir = Start-SetupLog $dir 'generic-windows' $stamp $bootstrapLog

$d = "$dir\devices\generic-windows\scripts"
$results = @()
$createAgentAccount = $CreateAgentAccount
$openExternalPort = $OpenExternalPort
$results += Invoke-Step 'rdp'      { & "$d\setup-rdp.ps1" }
$results += Invoke-Step 'openssh' { & "$d\setup-openssh-server.ps1" -CreateAgentAccount:$createAgentAccount }
$results += Invoke-Step 'upnp-ssh' { & "$d\setup-upnp-ssh.ps1" -OpenExternalPort:$openExternalPort }
if ($Profile -eq 'lite') {
    $results += Invoke-Step 'tailscale' {
        Write-Host 'Tailscale skipped: lite profile (run with -Profile standard or complete to install)'
        $global:SetupStepSkipped = $true
    }
} else {
    $results += Invoke-Step 'tailscale' { & "$d\setup-tailscale.ps1" }
}
if ($Profile -eq 'lite') {
    $results += Invoke-Step 'raidrive' {
        Write-Host 'RaiDrive skipped: lite profile (run with -Profile standard or complete to install)'
        $global:SetupStepSkipped = $true
    }
} else {
    $results += Invoke-Step 'raidrive' { & "$d\setup-raidrive.ps1" }
}
$results += Invoke-Step 'time-sync' { & "$d\setup-time-sync.ps1" }
$results += Invoke-Step 'power'    { & "$d\setup-power.ps1" }
if ($Profile -eq 'lite') {
    $results += Invoke-Step 'korean-language' {
        Write-Host 'Korean language skipped: lite profile (run with -Profile standard or complete to install)'
        $global:SetupStepSkipped = $true
    }
} else {
    $results += Invoke-Step 'korean-language' { & "$d\setup-korean-language.ps1" }
}
$results += Invoke-Step 'desktop-icons' { & "$d\setup-desktop-icons.ps1" }
$results += Invoke-Step 'explorer-startup' { & "$d\setup-explorer-startup.ps1" }
$results += Invoke-Step 'hidden-files' { & "$d\setup-show-hidden-files.ps1" }
$results += Invoke-Step 'file-extensions' { & "$d\setup-show-file-extensions.ps1" }
$results += Invoke-Step 'git'      { & "$d\setup-git.ps1" }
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
$results += Invoke-Step 'duckchat' { & "$d\setup-duckchat.ps1" }

Write-SetupSummary $results $logDir
Stop-Transcript | Out-Null
$failedCount = @($results | Where-Object Result -eq 'FAIL').Count
if ($failedCount -gt 0) {
    # Send the setup log to the NAS receive-only endpoint so the failure can
    # be debugged without copying commands or log text by hand. The token is
    # write-only: it can submit a log, never read one back.
    try {
        $setupLog = Join-Path $logDir 'setup.log'
        # Encrypt the log itself (AES-256, key wrapped with the NAS public
        # key) so the plain HTTP hop never carries readable log text. The
        # private key stays on the NAS; this public key can only encrypt.
        $aes = [Security.Cryptography.Aes]::Create()
        $aes.KeySize = 256
        $aes.GenerateKey()
        $aes.GenerateIV()
        $plain = [IO.File]::ReadAllBytes($setupLog)
        $encryptor = $aes.CreateEncryptor()
        $cipher = $encryptor.TransformFinalBlock($plain, 0, $plain.Length)
        $rsaParams = New-Object Security.Cryptography.RSAParameters
        $rsaParams.Modulus = [Convert]::FromBase64String('1lNA+kA4BaPBX2xTDs3SJh38gVwF+bcd0G6y6j6TJqualzCVEW9954is/Wh/EysmyEIM8FGbEYf+NpDVZGPat2x1TUJkDQ+SOnaZQixmhEE45bvcCg6aQbKz07bb4VCpeDPKtjTinRRS3LMYTL0O+eOpzB82JznmqUum4+slDZWTIv77wecNQbRZMxcDzXI8CfyY+Xd80nXXIhI5s+HLtMPUQxTlcCN6MTErDdcmOCGpscvc7Rdgie8h/rB0/MG0nPeDQ30PmuJTaL5lO/cZxUqzfYO017RD8qyL1QIgQA0Z4SQ3mDQM9qFudXdI3IFiMNwX8A26ChZsnTGBYP0BoUSIWqEbXcfEPgpp8+q6fVuS212jY7kxe+rb6Igpl8Y7sjsnlj7cdR2n1ZVHc97MVe1U8nym3N20D1iJmc3gB2Fc1ZCAVKvXDg0GtR9suMuzZrXGu319yGGOycpuA033hnuHKXAaymS7ifetDumBG3blKDpbXv54AmsDimRRm1Dn')
        $rsaParams.Exponent = [Convert]::FromBase64String('AQAB')
        $rsa = New-Object Security.Cryptography.RSACng
        $rsa.ImportParameters($rsaParams)
        $wrapped = $rsa.Encrypt($aes.Key, [Security.Cryptography.RSAEncryptionPadding]::OaepSHA256)
        $payload = "SILENTSDK-LOG-1`n$([Convert]::ToBase64String($wrapped))`n$([Convert]::ToBase64String($aes.IV))`n$([Convert]::ToBase64String($cipher))"
        $payloadFile = Join-Path $env:TEMP 'silent-sdk-setup-log.enc'
        [IO.File]::WriteAllText($payloadFile, $payload)
        $logUrl = "http://s1l3n7.synology.me:6873/api/log?host=$env:COMPUTERNAME"
        $send = & curl.exe -s -m 30 -X POST -H 'X-Log-Token: zdXTcDCuZ09cDs_NmJ9pOsVRXL7NE8Wf' --data-binary "@$payloadFile" $logUrl
        Remove-Item $payloadFile -Force -ErrorAction SilentlyContinue
        if ($LASTEXITCODE -eq 0 -and $send -match 'saved') {
            Write-Host "Setup log sent for debugging: $send"
        } else {
            Write-Host "Setup log send failed (exit code $LASTEXITCODE): $send"
        }
    } catch {
        Write-Host "Setup log send failed: $($_.Exception.Message)"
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
