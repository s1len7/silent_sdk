# PhoneBox Wi-Fi 페어링 자동화
# 사용법: .\setup-phonebox-pairing.ps1 -Serial <adb serial>
# desktop에서 페어링 코드를 발급해 USB 기기에 링크를 열고,
# 화면의 확인 코드가 desktop 코드와 같을 때만 승인 버튼을 누른다.
param([Parameter(Mandatory = $true)][string]$Serial)

$ProgressPreference = 'SilentlyContinue'

if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Output $Msg }
    }
}
$adbCmd = Get-Command adb -ErrorAction SilentlyContinue
if ($adbCmd) {
    $adb = $adbCmd.Source
} else {
    $adb = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Google.PlatformTools*\platform-tools\adb.exe" -ErrorAction SilentlyContinue |
        Select-Object -First 1 -ExpandProperty FullName
}
if (-not $adb) { throw 'adb not found in PATH or winget install location' }
$base = 'http://localhost:8765'

$pair = Invoke-RestMethod -UseBasicParsing -Method Post -Uri "$base/api/pair/start" -ContentType 'application/json' -Body '{}' -TimeoutSec 10
if (-not $pair.enabled) { throw 'Wi-Fi pairing is not enabled on the agent' }
$check = ([string]$pair.check) -replace '\s', ''
Write-LogConsole 'phonebox-pairing' 'check code issued, expires in 5 minutes'

# https 링크를 기기에서 연다. 앱 링크로 PhoneBox 앱이 받는다.
& $adb -s $Serial shell am start -a android.intent.action.VIEW -d "'$($pair.link)'" -n net.oxog.phonebox.deskpanel/.MainActivity | Out-Null
Start-Sleep -Seconds 3

# 화면에서 확인 코드와 승인 버튼을 찾는다.
$deadline = (Get-Date).AddMinutes(4)
$tapped = $false
while ((Get-Date) -lt $deadline -and -not $tapped) {
    & $adb -s $Serial shell uiautomator dump /sdcard/pb-ui.xml | Out-Null
    $xml = & $adb -s $Serial shell cat /sdcard/pb-ui.xml
    $flat = ($xml -join '') -replace '\s', ''
    if ($flat -notmatch [regex]::Escape($check)) {
        Write-LogConsole 'phonebox-pairing' 'check code not on screen yet, waiting'
        Start-Sleep -Seconds 2
        continue
    }
    # Pair / 페어링 버튼의 bounds를 찾아 가운데를 누른다.
    $m = [regex]::Match(($xml -join ''), 'text="(Pair|\uD398\uC5B4\uB9C1)"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"')
    if (-not $m.Success) {
        $m = [regex]::Match(($xml -join ''), 'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"[^>]*text="(Pair|\uD398\uC5B4\uB9C1)"')
        if ($m.Success) {
            $x = ([int]$m.Groups[1].Value + [int]$m.Groups[3].Value) / 2
            $y = ([int]$m.Groups[2].Value + [int]$m.Groups[4].Value) / 2
        }
    } else {
        $x = ([int]$m.Groups[2].Value + [int]$m.Groups[4].Value) / 2
        $y = ([int]$m.Groups[3].Value + [int]$m.Groups[5].Value) / 2
    }
    if (-not $m.Success) {
        Write-LogConsole 'phonebox-pairing' 'pair button not found yet, waiting'
        Start-Sleep -Seconds 2
        continue
    }
    Write-LogConsole 'phonebox-pairing' "check code matches, tapping pair button at $x,$y"
    & $adb -s $Serial shell input tap $x $y
    $tapped = $true
}
if (-not $tapped) { throw 'pairing screen did not appear in time' }

# Wi-Fi로 붙었는지 확인한다.
$model = (& $adb -s $Serial shell getprop ro.product.model).Trim()
$connected = $false
for ($i = 0; $i -lt 15; $i++) {
    Start-Sleep -Seconds 2
    $phones = Invoke-RestMethod -UseBasicParsing -Uri "$base/api/phones" -TimeoutSec 5
    foreach ($p in @($phones)) {
        if ($p.via -eq 'Wi-Fi' -and $p.model -like "*$model*") {
            Write-LogConsole 'phonebox-pairing' ("Wi-Fi connected: " + $p.model)
            $connected = $true
        }
    }
    if ($connected) { break }
}
if (-not $connected) { throw "Wi-Fi connection not confirmed for $model" }
Write-LogConsole 'phonebox-pairing' 'done - unplug USB and confirm the panel stays connected'
