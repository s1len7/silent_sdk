# silent-hub submodule: connect an Android phone with scrcpy.
# Discover wireless debugging over
# mDNS, plus USB-attached phones, pair when needed, connect with adb, and
# open the scrcpy window in the logged-on user session (also when this
# script itself runs in session 0 over SSH, where a GUI window would not
# be visible).
#
# The phone needs developer options > wireless debugging on, on the same
# Wi-Fi as this PC. First time only: open "Pair device with pairing
# code" on the phone and type the 6-digit code when asked; after that
# the pairing is remembered and connecting needs no code.
#
# Examples:
#   .\connect-scrcpy.ps1                           # every phone (wireless + USB)
#   .\connect-scrcpy.ps1 -Serial R3KL              # every phone whose serial
#                                                  # contains R3KL (any length,
#                                                  # use enough to tell phones apart)
#   .\connect-scrcpy.ps1 -Serial R3KL,R5CM         # any listed substring matches
#   .\connect-scrcpy.ps1 -Serial @('R3KL','R5CM')  # same, as a string array
#   .\connect-scrcpy.ps1 -Serial R3KL -Name dan-s26   # one phone, window title
#   .\connect-scrcpy.ps1 -ListOnly                 # detected phones as JSON, no window
# Mouse: right click = back, middle click = home.

param(
    [string[]]$Serial = @(),
    [string]$Name = '',
    [switch]$ListOnly
)

if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'

function Get-ToolPath([string]$ToolName, [string]$PackageGlob, [string]$RelativeExe) {
    # Winget package location first, so the adb.exe bundled inside the
    # scrcpy package is not mistaken for platform-tools adb
    $found = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\$PackageGlob\$RelativeExe" `
        -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($found) { return $found.FullName }
    $command = Get-Command $ToolName -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command -and $command.Source -notlike '*\Genymobile.scrcpy_*\*') { return $command.Source }
    return $null
}

$adb = Get-ToolPath -ToolName 'adb' -PackageGlob 'Google.PlatformTools_*' -RelativeExe 'platform-tools\adb.exe'
$scrcpy = Get-ToolPath -ToolName 'scrcpy' -PackageGlob 'Genymobile.scrcpy_*' -RelativeExe 'scrcpy-win64-*\scrcpy.exe'
if (-not $adb -or (-not $ListOnly -and -not $scrcpy)) {
    throw 'adb or scrcpy not found. Run devices\generic-windows\scripts\setup-scrcpy.ps1 first'
}

function Invoke-Adb([string[]]$AdbArgs) {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { $out = (& $adb @AdbArgs 2>&1 | Out-String) } finally { $ErrorActionPreference = $previous }
    return $out.Trim()
}

function Get-MdnsServiceList {
    $services = @()
    foreach ($line in ((Invoke-Adb @('mdns', 'services')) -split "`r?`n")) {
        if ($line -match '^(\S+)\s+(_adb-tls-(connect|pairing)\._tcp)\s+(\d+\.\d+\.\d+\.\d+:\d+)') {
            $services += [pscustomobject]@{ Guid = $Matches[1]; Kind = $Matches[3]; Address = $Matches[4] }
        }
    }
    return $services
}

function Get-AdbDeviceList {
    $devices = @()
    foreach ($line in ((Invoke-Adb @('devices')) -split "`r?`n")) {
        if ($line -match '^List of devices') { continue }
        # Skip daemon chatter such as "* daemon started successfully"
        if ($line -match '^([^\s*]\S*)\s+(\S+)') {
            $devices += [pscustomobject]@{ Serial = $Matches[1]; State = $Matches[2] }
        }
    }
    return $devices
}

function Find-AdbDeviceSerial([string]$Target, [string]$Alternate = '') {
    # Wireless debugging can be listed by adb under either its mDNS name
    # (auto-connect) or its ip:port address ("adb connect ip:port"). Return
    # the serial that is actually attached so callers drive that exact entry.
    foreach ($device in @(Get-AdbDeviceList)) {
        if ($device.State -ne 'device') { continue }
        if ($device.Serial -eq $Target) { return $device.Serial }
        if ($Alternate -and $device.Serial -eq $Alternate) { return $device.Serial }
    }
    return $null
}

function Test-AdbConnected([string]$Target, [string]$Alternate = '') {
    return [bool](Find-AdbDeviceSerial -Target $Target -Alternate $Alternate)
}

function Get-AdbTarget([pscustomobject]$Target) {
    # The adb target for a paired wireless phone is its mDNS name, which
    # survives address and port changes; a USB phone uses its serial.
    if ($Target.Kind -eq 'usb') { return $Target.Address }
    return "$($Target.Guid)._adb-tls-connect._tcp"
}

function Get-ScrcpyProcess([string[]]$Targets) {
    # Win32_Process exists only on Windows; the -ListOnly path also runs
    # under Linux pwsh, where no scrcpy.exe process can be running.
    if (-not (Get-Command Get-CimInstance -ErrorAction SilentlyContinue)) { return @() }
    try {
        $processes = @(Get-CimInstance Win32_Process -Filter "Name='scrcpy.exe'" -ErrorAction SilentlyContinue)
    } catch {
        return @()
    }
    return @($processes | Where-Object {
        $cmd = $_.CommandLine
        if (-not $cmd) { return $false }
        foreach ($candidate in $Targets) {
            if ($candidate -and $cmd -like "*$candidate*") { return $true }
        }
        return $false
    })
}

# Discover every phone: wireless-debugging services from mDNS and
# USB-attached adb devices. Wireless phones never hide USB phones.
$services = @(Get-MdnsServiceList)

$wirelessTargets = @()
$seenWireless = @{}
foreach ($service in @($services | Where-Object { $_.Kind -eq 'connect' })) {
    if ($seenWireless.ContainsKey($service.Guid)) { continue }
    $seenWireless[$service.Guid] = $true
    $wirelessTargets += [pscustomobject]@{ Guid = $service.Guid; Kind = 'wireless'; Address = $service.Address }
}

$usbTargets = @()
$seenUsb = @{}
foreach ($device in @(Get-AdbDeviceList)) {
    if ($device.State -ne 'device') { continue }
    # ip:port and mDNS names (already covered above) contain ':' or '.'
    if ($device.Serial -match '[:.]') { continue }
    if ($seenUsb.ContainsKey($device.Serial)) { continue }
    $seenUsb[$device.Serial] = $true
    $alreadyWireless = $false
    foreach ($wireless in $wirelessTargets) {
        if ($wireless.Guid -like "*$($device.Serial)*") { $alreadyWireless = $true; break }
    }
    if ($alreadyWireless) { continue }
    $usbTargets += [pscustomobject]@{ Guid = $device.Serial; Kind = 'usb'; Address = $device.Serial }
}

$discovered = @($wirelessTargets + $usbTargets)

# -Serial takes substrings: comma-separated in one string or a string
# array. A phone matches when any substring is part of its serial (mDNS
# name for wireless, serial number for USB).
$patterns = @()
foreach ($item in @($Serial)) {
    foreach ($part in ("$item" -split ',')) {
        $trimmed = $part.Trim()
        if ($trimmed) { $patterns += $trimmed }
    }
}

$targets = $discovered
if ($patterns.Count -gt 0) {
    $matched = @()
    foreach ($candidate in $discovered) {
        foreach ($pattern in $patterns) {
            if ($candidate.Guid -like "*$pattern*") { $matched += $candidate; break }
        }
    }
    $targets = @($matched)
}

# -ListOnly prints the detected phones (after -Serial filtering) as JSON
# and exits without connecting or opening a window, so callers can
# inspect what is there before choosing.
if ($ListOnly) {
    $listed = @()
    foreach ($target in $targets) {
        $adbTarget = Get-AdbTarget -Target $target
        $alternate = if ($target.Kind -eq 'usb') { '' } else { $target.Address }
        $isConnected = ($target.Kind -eq 'usb') -or (Test-AdbConnected -Target $adbTarget -Alternate $alternate)
        $running = @(Get-ScrcpyProcess -Targets @($adbTarget, $target.Address))
        $listed += [pscustomobject]@{
            serial = $target.Guid
            kind = $target.Kind
            address = $target.Address
            adbTarget = $adbTarget
            connected = $isConnected
            scrcpyRunning = ($running.Count -gt 0)
        }
    }
    if ($listed.Count -eq 0) {
        Write-Output '[]'
    } else {
        Write-Output (ConvertTo-Json -InputObject @($listed) -Depth 4)
    }
    return
}

if ($targets.Count -eq 0) {
    if ($discovered.Count -eq 0) {
        throw 'No phone found. Turn on wireless debugging on the phone (same Wi-Fi as this PC) or connect it by USB, then run again'
    }
    throw "No phone matched -Serial $($patterns -join ', '). Detected: $($discovered.Guid -join ', ')"
}

$failures = @()
foreach ($target in $targets) {
  try {
    $adbTarget = Get-AdbTarget -Target $target
    $alternate = if ($target.Kind -eq 'usb') { '' } else { $target.Address }
    if (-not (Test-AdbConnected -Target $adbTarget -Alternate $alternate)) {
        if ($target.Kind -eq 'usb') {
            throw "USB phone $($target.Guid) is not available over adb"
        }
        Write-LogConsole 'connect-scrcpy' "Connecting $($target.Guid) at $($target.Address)"
        Invoke-Adb @('connect', $target.Address) | Out-Null
    }
    $connectedSerial = Find-AdbDeviceSerial -Target $adbTarget -Alternate $alternate
    if (-not $connectedSerial) {
        # Not paired with this PC yet: the phone must show the pairing
        # dialog, which broadcasts a pairing service with the same guid
        $pairing = $services | Where-Object { $_.Kind -eq 'pairing' -and $_.Guid -eq $target.Guid } | Select-Object -First 1
        if (-not $pairing) {
            throw "Phone $($target.Guid) is not paired with this PC. On the phone open wireless debugging > Pair device with pairing code, keep that screen open, and run this script again"
        }
        if (-not [Environment]::UserInteractive) {
            throw "Phone $($target.Guid) needs pairing, but there is no terminal to type the code in. Run this script in an interactive terminal once"
        }
        $code = Read-Host "Pairing code shown on the phone for $($target.Guid)"
        $pairOut = Invoke-Adb @('pair', $pairing.Address, $code.Trim())
        if ($pairOut -notmatch 'Successfully paired') { throw "Pairing failed: $pairOut" }
        Write-LogConsole 'connect-scrcpy' "Paired $($target.Guid)"
        Invoke-Adb @('connect', $target.Address) | Out-Null
        $connectedSerial = Find-AdbDeviceSerial -Target $adbTarget -Alternate $alternate
        if (-not $connectedSerial) {
            throw "Paired, but connecting to $($target.Address) still failed. Check the phone screen for an allow prompt and run again"
        }
    }
    # Drive the exact adb entry that is attached (mDNS name or ip:port).
    $adbTarget = $connectedSerial

    $model = Invoke-Adb @('-s', $adbTarget, 'shell', 'getprop', 'ro.product.model')
    $title = if ($Name -and $targets.Count -eq 1) { $Name } elseif ($model) { $model } else { $target.Guid }

    # Hide the on-screen keyboard while the physical (uhid) keyboard
    # is attached: with it shown, every keystroke raises/lowers the
    # soft keyboard and the layout shakes. This setting only applies
    # while a hardware keyboard is connected, so the phone keyboard
    # still appears when scrcpy is disconnected.
    Invoke-Adb @('-s', $adbTarget, 'shell', 'settings', 'put', 'secure', 'show_ime_with_hard_keyboard', '0') | Out-Null

    $running = @(Get-ScrcpyProcess -Targets @($adbTarget))
    if ($running.Count -gt 0) {
        Write-LogConsole 'connect-scrcpy' "scrcpy for $title is already running (pid $($running[0].ProcessId)), skipped"
        continue
    }

    # --stay-awake: keep the phone screen on while plugged in, so an
    # idle screen timeout does not drop the wireless connection
    # --keyboard=uhid: simulate a physical keyboard so Korean IME input
    # works; the default sdk mode drops Hangul composition. The phone
    # physical-keyboard layout must be set to Korean once (Alt+k in the
    # scrcpy window opens that settings page).
    # Android 9 and older deny shell access to /dev/uhid (scrcpy stops
    # with UhidManager.open EACCES), so those phones use SDK input; audio
    # forwarding needs Android 11 (API 30). Unknown version keeps the
    # existing UHID default.
    $sdkText = (Invoke-Adb @('-s', $adbTarget, 'shell', 'getprop', 'ro.build.version.sdk')).Trim()
    $sdk = 0
    $hasSdk = [int]::TryParse($sdkText, [ref]$sdk)
    $inputArgs = ' --keyboard=uhid'
    if ($hasSdk -and $sdk -lt 29) {
        Write-LogConsole 'connect-scrcpy' "Android API ${sdk}: using --keyboard=sdk --mouse=sdk (UHID needs API 29+)"
        $inputArgs = ' --keyboard=sdk --mouse=sdk'
    }
    if ($hasSdk -and $sdk -lt 30) {
        $inputArgs += ' --no-audio'
    }
    $scrcpyArgs = "-s $adbTarget --stay-awake$inputArgs --window-title `"$title`""
    if ([Diagnostics.Process]::GetCurrentProcess().SessionId -ne 0) {
        Start-Process -FilePath $scrcpy -ArgumentList $scrcpyArgs
    } else {
        # Session 0 (SSH): a window opened here is invisible. Start
        # scrcpy through a one-shot interactive task in the logged-on
        # user session instead, then delete the task; scrcpy keeps
        # running after the task is gone. Fixed task name, reused.
        $taskName = 'scrcpy-connect'
        $action = New-ScheduledTaskAction -Execute $scrcpy -Argument $scrcpyArgs
        $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
        Register-ScheduledTask -TaskName $taskName -Action $action -Principal $principal -Force | Out-Null
        $started = $null
        try {
            Start-ScheduledTask -TaskName $taskName
            $deadline = (Get-Date).AddSeconds(15)
            while (-not $started -and (Get-Date) -lt $deadline) {
                Start-Sleep -Milliseconds 500
                $started = Get-ScrcpyProcess -Targets @($adbTarget) |
                    Where-Object { $_.SessionId -ne 0 } | Select-Object -First 1
            }
        } finally {
            Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
        }
        if (-not $started) { throw "scrcpy for $title did not start in the user session. Is a user logged on at the console?" }
    }
    Write-LogConsole 'connect-scrcpy' "scrcpy window opened for $title ($adbTarget)"
  } catch {
    # One phone failing (e.g. not paired yet) must not block the others
    $failures += "$($target.Guid): $($_.Exception.Message)"
    Write-LogConsole 'connect-scrcpy' "Failed for $($target.Guid): $($_.Exception.Message)"
  }
}
if ($failures.Count -gt 0) {
    $summary = $failures -join '; '
    # Write the reason plainly before throwing so callers (TUI/웹) see the
    # actual failure message instead of only the throw location line.
    [Console]::Error.WriteLine($summary)
    throw $summary
}
