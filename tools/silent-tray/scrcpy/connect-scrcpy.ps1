# silent-tray submodule: connect an Android phone with scrcpy.
# Discover wireless debugging over
# mDNS, pair when needed, connect with adb, and open the scrcpy window
# in the logged-on user session (also when this script itself runs in
# session 0 over SSH, where a GUI window would not be visible).
#
# The phone needs developer options > wireless debugging on, on the same
# Wi-Fi as this PC. First time only: open "Pair device with pairing
# code" on the phone and type the 6-digit code when asked; after that
# the pairing is remembered and connecting needs no code.
#
# Examples:
#   .\connect-scrcpy.ps1                  # every discovered phone
#   .\connect-scrcpy.ps1 -Serial R3KL     # substring match: every phone
#                                         # whose serial contains R3KL;
#                                         # any length, use enough to
#                                         # tell phones apart
#   .\connect-scrcpy.ps1 -Serial R3KL -Name dan-s26   # window title
# A USB-connected phone works too when no wireless phone is found.
# Mouse: right click = back, middle click = home.

param(
    [string]$Serial = '',
    [string]$Name = ''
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
if (-not $adb -or -not $scrcpy) {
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

function Test-AdbConnected([string]$Target) {
    foreach ($line in ((Invoke-Adb @('devices')) -split "`r?`n")) {
        if ($line -match '^(\S+)\s+device$' -and $Matches[1] -eq $Target) { return $true }
    }
    return $false
}

# Targets: wireless-debugging phones from mDNS, narrowed by -Serial.
# The adb target for a paired phone is its mDNS name, which survives
# address and port changes; the raw address works for connecting.
$services = Get-MdnsServiceList
$targets = @($services | Where-Object { $_.Kind -eq 'connect' })
if ($Serial) { $targets = @($targets | Where-Object { $_.Guid -like "*$Serial*" }) }

if ($targets.Count -eq 0) {
    # No wireless phone: fall back to an attached USB device
    $usb = @()
    foreach ($line in ((Invoke-Adb @('devices')) -split "`r?`n")) {
        if ($line -match '^(\S+)\s+device$' -and $Matches[1] -notmatch '[:.]') { $usb += $Matches[1] }
    }
    if ($Serial) { $usb = @($usb | Where-Object { $_ -like "*$Serial*" }) }
    if ($usb.Count -eq 1) {
        $targets = @([pscustomobject]@{ Guid = $usb[0]; Kind = 'usb'; Address = $usb[0] })
    } else {
        throw 'No phone found. Turn on wireless debugging on the phone (same Wi-Fi as this PC) or connect it by USB, then run again'
    }
}

$failures = @()
foreach ($target in $targets) {
  try {
    $adbTarget = if ($target.Kind -eq 'usb') { $target.Address } else { "$($target.Guid)._adb-tls-connect._tcp" }
    if (-not (Test-AdbConnected $adbTarget)) {
        Write-LogConsole 'connect-scrcpy' "Connecting $($target.Guid) at $($target.Address)"
        Invoke-Adb @('connect', $target.Address) | Out-Null
    }
    if (-not (Test-AdbConnected $adbTarget)) {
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
        if (-not (Test-AdbConnected $adbTarget)) {
            throw "Paired, but connecting to $($target.Address) still failed. Check the phone screen for an allow prompt and run again"
        }
    }

    $model = Invoke-Adb @('-s', $adbTarget, 'shell', 'getprop', 'ro.product.model')
    $title = if ($Name -and $targets.Count -eq 1) { $Name } elseif ($model) { $model } else { $target.Guid }

    # Hide the on-screen keyboard while the physical (uhid) keyboard
    # is attached: with it shown, every keystroke raises/lowers the
    # soft keyboard and the layout shakes. This setting only applies
    # while a hardware keyboard is connected, so the phone keyboard
    # still appears when scrcpy is disconnected.
    Invoke-Adb @('-s', $adbTarget, 'shell', 'settings', 'put', 'secure', 'show_ime_with_hard_keyboard', '0') | Out-Null

    $running = Get-CimInstance Win32_Process -Filter "Name='scrcpy.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*$adbTarget*" }
    if ($running) {
        Write-LogConsole 'connect-scrcpy' "scrcpy for $title is already running (pid $($running[0].ProcessId)), skipped"
        continue
    }

    # --stay-awake: keep the phone screen on while plugged in, so an
    # idle screen timeout does not drop the wireless connection
    # --keyboard=uhid: simulate a physical keyboard so Korean IME input
    # works; the default sdk mode drops Hangul composition. The phone
    # physical-keyboard layout must be set to Korean once (Alt+k in the
    # scrcpy window opens that settings page).
    $scrcpyArgs = "-s $adbTarget --stay-awake --keyboard=uhid --window-title `"$title`""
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
                $started = Get-CimInstance Win32_Process -Filter "Name='scrcpy.exe'" -ErrorAction SilentlyContinue |
                    Where-Object { $_.CommandLine -like "*$adbTarget*" -and $_.SessionId -ne 0 } |
                    Select-Object -First 1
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
if ($failures.Count -gt 0) { throw ($failures -join '; ') }
