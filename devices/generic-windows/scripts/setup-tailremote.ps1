# Setup TailRemote (LewisOrton/tailremote) remote desktop host. Shared Windows module:
# desktop and samsung-550xda call it directly; it is not a generic-windows profile step.
# Both access paths are enabled: Tailscale Serve HTTPS 7443 (tailnet only, set up by the
# host itself) and Direct Network LAN listener 7444 (passcode in the share URL).
# The installer creates firewall allow rules for any remote address, so this module narrows
# them to LocalSubnet plus the tailnet ranges. Remote Unlock is on: the installer
# registers the TailRemote Windows service so the lock screen and UAC prompts accept
# remote key input (without it the video streams but keys are blocked at the lock screen).
# Telemetry: none found in the host on inspection (2026-12-16); no opt-out setting to apply.
# Installing to Program Files and narrowing firewall rules need admin rights: an admin
# account running unelevated relaunches this script elevated once (UAC prompt), and an
# account without admin rights ends as SKIP instead of failing the whole setup.
param([switch]$ElevatedRetry)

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
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$exe = 'C:\Program Files\TailRemote\TailRemote.exe'
$cli = 'C:\Program Files\TailRemote\tailremote.com'
$fwScope = @('LocalSubnet', '100.64.0.0/10', 'fd7a:115c:a1e0::/48') # secret-ok: intentional, tracked in improvement item 1.1

function Get-HostStatus {
    if (-not (Test-Path $cli)) { return '' }
    # When the host is down the CLI writes to stderr and exits nonzero; under
    # ErrorActionPreference Stop that would abort the whole module, so contain it.
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { return (& $cli status 2>$null | Out-String) } catch { return '' }
    finally { $ErrorActionPreference = $prev }
}

function Test-FirewallScoped {
    foreach ($name in 'TailRemote (TCP)', 'TailRemote (UDP)') {
        $rule = Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue
        if (-not $rule) { return $false }
        $remote = @($rule | Get-NetFirewallAddressFilter | ForEach-Object { $_.RemoteAddress })
        if ($remote -contains 'Any') { return $false }
        if ($remote -notcontains 'LocalSubnet') { return $false }
        if (-not ($remote | Where-Object { $_ -like '100.64.*' })) { return $false }
    }
    return $true
}

function Test-RemoteUnlock {
    $svc = Get-Service -Name 'TailRemote' -ErrorAction SilentlyContinue
    return [bool]($svc -and $svc.Status -eq 'Running' -and $svc.StartType -eq 'Automatic')
}

function Test-Autostart {
    $run = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -ErrorAction SilentlyContinue
    return [bool]($run.TailRemote -match 'TailRemote\.exe')
}

$installed = (Test-Path $exe) -and (Test-Path $cli)
$status = if ($installed) { Get-HostStatus } else { '' }
$ready = ($status -match 'Status:\s+Ready') -and
    [bool](Get-Process TailRemote -ErrorAction SilentlyContinue | Where-Object { $_.SessionId -ne 0 })
$direct = $status -match 'Direct:\s+enabled'

if ($installed -and $ready -and $direct -and (Test-FirewallScoped) -and (Test-Autostart) -and (Test-RemoteUnlock)) {
    Write-LogConsole 'setup-tailremote' "TailRemote is already installed and ready, skipped: $exe"
    $global:SetupStepSkipped = $true
    return
}

# Anything left to do needs admin rights (Program Files install, firewall rules).
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    # Admin account or not, by token group SID: name matching breaks on
    # Microsoft-account name forms (same check as devices/desktop/setup.ps1).
    $canElevate = [bool]($identity.Groups | Where-Object { $_.Value -eq 'S-1-5-32-544' })
    if ($ElevatedRetry) {
        throw "TailRemote setup still has no admin rights after elevation for $($identity.Name)"
    }
    if (-not $canElevate) {
        Write-LogConsole 'setup-tailremote' "TailRemote setup skipped: no admin rights for $($identity.Name)"
        $global:SetupStepSkipped = $true
        return
    }
    if (-not $PSCommandPath) {
        Write-LogConsole 'setup-tailremote' 'TailRemote setup skipped: needs admin rights but was not run from a script file, so it cannot relaunch elevated'
        $global:SetupStepSkipped = $true
        return
    }
    Write-LogConsole 'setup-tailremote' 'TailRemote setup needs admin rights, relaunching elevated (UAC prompt)'
    try {
        $proc = Start-Process powershell -Verb RunAs -Wait -PassThru -ArgumentList @(
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-ElevatedRetry')
    } catch {
        Write-LogConsole 'setup-tailremote' "TailRemote setup skipped: elevation was declined or failed: $($_.Exception.Message)"
        $global:SetupStepSkipped = $true
        return
    }
    if ($proc.ExitCode -ne 0) { throw "Elevated TailRemote setup failed: exit code $($proc.ExitCode)" }
    Write-LogConsole 'setup-tailremote' 'TailRemote setup done in the elevated window'
    return
}

# The host depends on the Remote Unlock service once it is installed: stopping the
# service takes the host down with it, so bring a stopped service back first.
$svc = Get-Service -Name 'TailRemote' -ErrorAction SilentlyContinue
if ($svc -and -not (Test-RemoteUnlock)) {
    Set-Service -Name 'TailRemote' -StartupType Automatic
    if ($svc.Status -ne 'Running') { Start-Service -Name 'TailRemote' }
    Write-LogConsole 'setup-tailremote' 'TailRemote Remote Unlock service restarted.'
}

# Run the installer when TailRemote is missing, and also when it is installed but
# Remote Unlock is off: re-running the installer with --remote-unlock registers the
# service and keeps the existing settings and Direct Network passcode.
if (-not $installed -or -not (Get-Service -Name 'TailRemote' -ErrorAction SilentlyContinue)) {
    $logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
    $installLog = Join-Path $logDir 'tailremote-install.log'
    $release = Invoke-RestMethod 'https://api.github.com/repos/LewisOrton/tailremote/releases/latest' -UseBasicParsing
    $asset = $release.assets | Where-Object { $_.name -match '^TailRemote-.*-windows-x64-setup\.exe$' } | Select-Object -First 1
    $sums = $release.assets | Where-Object { $_.name -eq 'SHA256SUMS.txt' } | Select-Object -First 1
    if (-not $asset -or -not $sums) { throw "TailRemote release $($release.tag_name) has no Windows installer or SHA256SUMS.txt." }
    $setupExe = Join-Path $env:TEMP $asset.name
    Write-LogConsole 'setup-tailremote' "Downloading $(Split-Path $setupExe -Leaf)"
    & curl.exe -fL --progress-bar -o $setupExe $asset.browser_download_url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
    $sumsContent = (Invoke-WebRequest $sums.browser_download_url -UseBasicParsing).Content
    # PowerShell 5.1 returns byte[] for this asset, so decode before matching the hash text
    $sumsText = if ($sumsContent -is [byte[]]) { [Text.Encoding]::UTF8.GetString($sumsContent) } else { [string]$sumsContent }
    $hash = (Get-FileHash $setupExe -Algorithm SHA256).Hash.ToLower()
    if ($sumsText -notmatch [regex]::Escape($hash)) { throw "TailRemote installer SHA-256 does not match SHA256SUMS.txt: $hash" }
    $sig = Get-AuthenticodeSignature $setupExe
    if ($sig.Status -ne 'Valid') { throw "TailRemote installer signature is not valid: $($sig.Status)" }
    "TailRemote $($release.tag_name) installer verified: sha256=$hash signer=$($sig.SignerCertificate.Subject)" | Set-Content $installLog -Encoding ASCII

    # The installer launches the host and may not exit while the host runs, so poll for
    # the finished state instead of waiting on the installer process alone. The service
    # must be part of that state: on a repair run the exe and host already exist, and
    # breaking on those alone kills the installer before it registers the service.
    $proc = Start-Process $setupExe -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '--remote-unlock' -PassThru
    $deadline = (Get-Date).AddMinutes(3)
    while (-not $proc.HasExited -and (Get-Date) -lt $deadline) {
        if ((Test-Path $exe) -and (Get-Process TailRemote -ErrorAction SilentlyContinue) -and
            (Get-Service -Name 'TailRemote' -ErrorAction SilentlyContinue)) { break }
        Start-Sleep -Seconds 3
        $proc.Refresh()
    }
    if (-not $proc.HasExited) {
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
        Write-Warning 'TailRemote installer did not exit after installing; stopped the installer process. The host keeps running.'
    } elseif ($proc.ExitCode -notin 0, 3010) {
        throw "TailRemote installer failed with exit code $($proc.ExitCode). Log: $installLog"
    }
    if (-not (Test-Path $exe)) { throw "TailRemote installer finished but $exe is missing. Log: $installLog" }
    Write-LogConsole 'setup-tailremote' "TailRemote $($release.tag_name) installed. Log: $installLog"
}

# Narrow the installer's any-address firewall rules to LAN plus tailnet.
foreach ($proto in 'TCP', 'UDP') {
    $name = "TailRemote ($proto)"
    if (Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue) {
        Set-NetFirewallRule -DisplayName $name -RemoteAddress $fwScope
    } else {
        New-NetFirewallRule -DisplayName $name -Direction Inbound -Action Allow -Protocol $proto `
            -Program $exe -RemoteAddress $fwScope -Profile Any | Out-Null
    }
}
Write-LogConsole 'setup-tailremote' 'Firewall rules scoped to LocalSubnet and tailnet ranges.'

if (-not (Test-Autostart)) {
    Set-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'TailRemote' -Value "`"$exe`" --tray"
    Write-LogConsole 'setup-tailremote' 'Autostart registered in the user Run key.'
}

# The host must run in the interactive session to capture the screen. An instance started
# from an SSH session (session 0) cannot, so replace it through a limited scheduled task
# in the interactive session, same pattern as setup-phonebox-server.ps1. The Remote
# Unlock service also runs as TailRemote.exe in session 0; never stop that process.
$svcPid = (Get-CimInstance Win32_Service -Filter "Name='TailRemote'" -ErrorAction SilentlyContinue).ProcessId
$hostProc = @(Get-Process TailRemote -ErrorAction SilentlyContinue | Where-Object { $_.Id -ne $svcPid })
$session0 = @($hostProc | Where-Object { $_.SessionId -eq 0 })
if ($session0) {
    $session0 | Stop-Process -Force
    Start-Sleep -Seconds 2
    $hostProc = @($hostProc | Where-Object { $_.SessionId -ne 0 })
}
if (-not $hostProc) {
    $taskName = 'silent_sdk-tailremote-launch'
    $action = New-ScheduledTaskAction -Execute $exe -Argument '--tray'
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5)
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Force | Out-Null
    try {
        Start-ScheduledTask -TaskName $taskName
        $deadline = (Get-Date).AddSeconds(60)
        do {
            Start-Sleep -Seconds 3
            $status = Get-HostStatus
        } while ($status -notmatch 'Status:\s+Ready' -and (Get-Date) -lt $deadline)
    } finally {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    }
    if ($status -notmatch 'Status:\s+Ready') { throw 'TailRemote host did not become Ready in the interactive session.' }
    Write-LogConsole 'setup-tailremote' 'TailRemote host started in the interactive session.'
}

$status = Get-HostStatus
if ($status -notmatch 'Direct:\s+enabled') {
    # Output contains the passcode share URLs; keep them out of the setup log.
    & $cli direct on | Where-Object { $_ -match '^Direct:' } | Write-Host
    $status = Get-HostStatus
    if ($status -notmatch 'Direct:\s+enabled') { throw 'TailRemote Direct Network listener did not enable.' }
}

if (-not (Test-RemoteUnlock)) {
    $svc = Get-Service -Name 'TailRemote' -ErrorAction SilentlyContinue
    if ($svc) {
        Set-Service -Name 'TailRemote' -StartupType Automatic
        Start-Service -Name 'TailRemote'
    }
}
if (-not (Test-RemoteUnlock)) { throw 'TailRemote Remote Unlock service is not running after setup.' }
Write-LogConsole 'setup-tailremote' 'TailRemote Remote Unlock service is running (lock screen and UAC input enabled).'

$url = ([regex]::Match($status, 'URL:\s+(\S+)')).Groups[1].Value
Write-LogConsole 'setup-tailremote' "TailRemote setup done. Tailscale URL: $url (LAN share URL with passcode is in the TailRemote window.)"
