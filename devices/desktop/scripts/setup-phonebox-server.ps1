# Setup the PhoneBox server (ersinkoc/phonebox) on this PC. Run as admin.
# The official installer refuses administrator rights (PhoneBox runs as the user), so it is
# downloaded and run de-elevated through a limited scheduled task in the interactive session.
# This module also keeps the LAN firewall rule and the 8765-8766 port reservation that the
# official installer does not set up. Phone pairing is not done here (-NoPhone).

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

$exe = "$env:LOCALAPPDATA\PhoneBox\app\PhoneBoxAgent.exe"
$fwName = 'PhoneBox LAN'
$config = Join-Path $env:APPDATA 'PhoneBox\config.json'
$backupConfig = Join-Path (Split-Path $PSScriptRoot -Parent) 'phonebox\config.json'

function Test-LanEnabled {
    if (-not (Test-Path -LiteralPath $config -PathType Leaf)) { return $false }
    $content = [IO.File]::ReadAllText($config)
    $lanMatches = [regex]::Matches($content, '(?s)"lan"\s*:\s*\{.*?"enabled"\s*:\s*true(?=\s*[,}])')
    return $lanMatches.Count -eq 1
}

function Enable-Lan {
    if (-not (Test-Path -LiteralPath $config -PathType Leaf)) { throw "PhoneBox config is missing: $config" }
    $content = [IO.File]::ReadAllText($config)
    $pattern = '(?s)(?<prefix>"lan"\s*:\s*\{.*?"enabled"\s*:\s*)false(?=\s*[,}])'
    $lanMatches = [regex]::Matches($content, $pattern)
    if ($lanMatches.Count -ne 1) { throw 'PhoneBox lan.enabled was not found or was not false' }
    $updated = [regex]::Replace($content, $pattern, '${prefix}true', 1)
    [IO.File]::WriteAllText($config, $updated, (New-Object Text.UTF8Encoding($false)))
    if (-not (Test-LanEnabled)) { throw 'PhoneBox lan.enabled could not be enabled' }
    Write-LogConsole 'setup-phonebox-server' 'PhoneBox LAN enabled in config.json'
}


function Get-ConfigObject {
    if (-not (Test-Path -LiteralPath $config -PathType Leaf)) { return $null }
    return ([IO.File]::ReadAllText($config) | ConvertFrom-Json)
}

function Test-ConfigGuaranteed {
    $c = Get-ConfigObject
    if (-not $c) { return $false }
    if ($c.weather.city -ne [char]0xC704 + [char]0xB840) { return $false }
    if ([double]$c.weather.lat -ne 37.41043 -or [double]$c.weather.lon -ne 127.13716) { return $false }
    if ($c.ping.host -ne '') { return $false }
    if (@($c.codexBar.providers) -notcontains 'nous') { return $false }
    $quotaWidgets = @($c.pages | ForEach-Object { $_.widgets } | Where-Object { $_.type -eq 'quotas' })
    if ($quotaWidgets.Count -eq 0) { return $false }
    foreach ($w in $quotaWidgets) {
        if (@($w.options.providers) -notcontains 'nous') { return $false }
    }
    return $true
}

function Repair-Config {
    $content = [IO.File]::ReadAllText($config)
    # weather: city (unicode-escaped), lat, lon inside the weather block
    $content = [regex]::Replace($content, '(?s)("weather"\s*:\s*\{.*?"city"\s*:\s*")[^"]*(")', '${1}\uC704\uB840${2}', 1)
    $content = [regex]::Replace($content, '(?s)("weather"\s*:\s*\{.*?"lat"\s*:\s*)[0-9.]+', '${1}37.41043', 1)
    $content = [regex]::Replace($content, '(?s)("weather"\s*:\s*\{.*?"lon"\s*:\s*)[0-9.]+', '${1}127.13716', 1)
    # ping host empty
    $content = [regex]::Replace($content, '(?s)("ping"\s*:\s*\{.*?"host"\s*:\s*")[^"]*(")', '${1}${2}', 1)
    # nous in every providers array that lacks it
    $content = [regex]::Replace($content, '"providers"\s*:\s*\[([^\]]*)\]', {
        param($m)
        if ($m.Groups[1].Value -match '"nous"') { return $m.Value }
        $inner = $m.Groups[1].Value.Trim()
        if ($inner) { return '"providers": [' + $inner + ', "nous"]' }
        return '"providers": ["nous"]'
    })
    [IO.File]::WriteAllText($config, $content, (New-Object Text.UTF8Encoding($false)))
    if (-not (Test-ConfigGuaranteed)) { throw 'PhoneBox config guarantee could not be applied' }
    Write-LogConsole 'setup-phonebox-server' 'PhoneBox config guaranteed: weather, ping, nous provider'
}


function Get-BackupObject {
    if (-not (Test-Path -LiteralPath $backupConfig -PathType Leaf)) { return $null }
    return ([IO.File]::ReadAllText($backupConfig, [Text.Encoding]::UTF8) | ConvertFrom-Json)
}

function Test-BackupApplied {
    $c = Get-ConfigObject
    $b = Get-BackupObject
    if (-not $c -or -not $b) { return $false }
    foreach ($key in @('pages', 'display', 'weather', 'ping', 'codexBar')) {
        $cur = ($c.$key | ConvertTo-Json -Depth 20 -Compress) -replace ',"nous"','' -replace '"nous",',''
        $bak = ($b.$key | ConvertTo-Json -Depth 20 -Compress) -replace ',"nous"','' -replace '"nous",',''
        if ($cur -ne $bak) { return $false }
    }
    return $true
}

function Import-BackupConfig {
    $b = Get-BackupObject
    if (-not $b) { throw "PhoneBox backup config is missing: $backupConfig" }
    if (-not (Test-Path -LiteralPath $config -PathType Leaf)) {
        $dir = Split-Path $config -Parent
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
        Copy-Item -LiteralPath $backupConfig -Destination $config
    } else {
        $c = Get-ConfigObject
        foreach ($key in @('pages', 'display', 'weather', 'ping', 'codexBar')) {
            $c | Add-Member -NotePropertyName $key -NotePropertyValue $b.$key -Force
        }
        $json = $c | ConvertTo-Json -Depth 20
        [IO.File]::WriteAllText($config, $json, (New-Object Text.UTF8Encoding($false)))
    }
    if (-not (Test-BackupApplied)) { throw 'PhoneBox backup config could not be applied' }
    Write-LogConsole 'setup-phonebox-server' 'PhoneBox config applied from silent_sdk backup'
}

function Stop-Agent {
    [CmdletBinding(SupportsShouldProcess)]
    param()
    $proc = Get-Process PhoneBoxAgent -ErrorAction SilentlyContinue
    if ($proc -and $PSCmdlet.ShouldProcess('PhoneBoxAgent', 'Stop process')) {
        $proc | Stop-Process -Force
        $proc | Wait-Process -Timeout 15 -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 2
    }
}

function Start-Agent {
    [CmdletBinding(SupportsShouldProcess)]
    param()
    if (Get-Process PhoneBoxAgent -ErrorAction SilentlyContinue) { return }
    if (-not $PSCmdlet.ShouldProcess('PhoneBoxAgent', 'Start process')) { return }
    $taskName = 'silent_sdk-phonebox-start'
    $action = New-ScheduledTaskAction -Execute $exe
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5)
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Force | Out-Null
    try {
        Start-ScheduledTask -TaskName $taskName
        $deadline = (Get-Date).AddSeconds(60)
        do {
            Start-Sleep -Seconds 2
            $listening = [bool](Get-NetTCPConnection -State Listen -LocalPort 8765 -ErrorAction SilentlyContinue)
        } while (-not $listening -and (Get-Date) -lt $deadline)
        if (-not $listening) { Write-Warning 'PhoneBoxAgent did not open port 8765 within 60 seconds.' }
    } finally {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    }
}

function Test-PortReserved {
    $out = netsh interface ipv4 show excludedportrange protocol=tcp
    return [bool]($out -match '^\s*8765\s+8766\s')
}

$installed = Test-Path $exe
$fw = [bool](Get-NetFirewallRule -DisplayName $fwName -ErrorAction SilentlyContinue)
$reserved = Test-PortReserved
$lanEnabled = Test-LanEnabled
$configGuaranteed = Test-ConfigGuaranteed
$backupApplied = Test-BackupApplied

if ($installed -and $fw -and $reserved -and $lanEnabled -and $configGuaranteed -and $backupApplied) {
    Write-LogConsole 'setup-phonebox-server' "PhoneBox is already installed, skipped: $exe"
    $global:SetupStepSkipped = $true
    return
}

if (-not $installed) {
    $logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
    $installLog = Join-Path $logDir 'phonebox-install.log'
    $setupScript = "$env:TEMP\phonebox-official-setup.ps1"
    Invoke-WebRequest 'https://raw.githubusercontent.com/ersinkoc/phonebox/main/setup.ps1' -OutFile $setupScript -UseBasicParsing

    $wrapper = "$env:TEMP\phonebox-install-wrapper.ps1"
    @"
try {
    & '$setupScript' -Yes -NoPhone *> '$installLog'
    exit 0
} catch {
    `$_ | Out-String | Add-Content '$installLog'
    exit 1
}
"@ | Set-Content $wrapper -Encoding ASCII

    $taskName = 'silent_sdk-phonebox-install'
    $action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$wrapper`""
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5)
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Force | Out-Null
    try {
        Start-ScheduledTask -TaskName $taskName
        $deadline = (Get-Date).AddMinutes(10)
        do {
            Start-Sleep -Seconds 5
            $task = Get-ScheduledTask -TaskName $taskName
        } while ($task.State -eq 'Running' -and (Get-Date) -lt $deadline)
        if ($task.State -eq 'Running') { throw "PhoneBox official installer timed out after 10 minutes. Log: $installLog" }
        $result = (Get-ScheduledTaskInfo -TaskName $taskName).LastTaskResult
        if ($result -ne 0) { throw "PhoneBox official installer failed with exit code $result. Log: $installLog" }
    } finally {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    }
    if (-not (Test-Path $exe)) { throw "PhoneBox installer finished but $exe is missing. Log: $installLog" }
    Write-LogConsole 'setup-phonebox-server' "PhoneBox installed by the official installer. Log: $installLog"
}

$needsRestart = (-not (Test-LanEnabled)) -or (-not (Test-ConfigGuaranteed)) -or (-not (Test-BackupApplied)) -or (-not $reserved)
if ($needsRestart) { Stop-Agent }

if (-not (Test-BackupApplied)) { Import-BackupConfig }
if (-not (Test-LanEnabled)) { Enable-Lan }
if (-not (Test-ConfigGuaranteed)) { Repair-Config }

if (-not $fw) {
    New-NetFirewallRule -DisplayName $fwName -Direction Inbound -Action Allow -Protocol TCP `
        -LocalPort 8766 -RemoteAddress LocalSubnet -Profile Private, Public | Out-Null
    Write-LogConsole 'setup-phonebox-server' "Firewall rule added: $fwName (TCP 8766, LocalSubnet)"
}

if (-not $reserved) {
    netsh interface ipv4 add excludedportrange protocol=tcp startport=8765 numberofports=2 store=persistent | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Warning 'Could not reserve ports 8765-8766. PhoneBox can still start, but Windows may hand the ports to another program after a reboot.'
    } else {
        Write-LogConsole 'setup-phonebox-server' 'Ports 8765-8766 reserved.'
    }
}

if ($needsRestart) { Start-Agent }

Write-LogConsole 'setup-phonebox-server' 'PhoneBox setup done. Pair phones from the settings page: http://localhost:8765'
