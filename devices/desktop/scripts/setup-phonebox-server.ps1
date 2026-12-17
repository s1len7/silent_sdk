# Setup the PhoneBox server (ersinkoc/phonebox) on this PC. Run as admin.
# The official installer refuses administrator rights (PhoneBox runs as the user), so it is
# downloaded and run de-elevated through a limited scheduled task in the interactive session.
# This module also keeps the LAN firewall rule and the 8765-8766 port reservation that the
# official installer does not set up. Phone pairing is not done here (-NoPhone).

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$exe = "$env:LOCALAPPDATA\PhoneBox\app\PhoneBoxAgent.exe"
$fwName = 'PhoneBox LAN'

function Test-PortReserved {
    $out = netsh interface ipv4 show excludedportrange protocol=tcp
    return [bool]($out -match '^\s*8765\s+8766\s')
}

$installed = Test-Path $exe
$fw = [bool](Get-NetFirewallRule -DisplayName $fwName -ErrorAction SilentlyContinue)
$reserved = Test-PortReserved

if ($installed -and $fw -and $reserved) {
    Write-Host "PhoneBox is already installed, skipped: $exe"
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
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$wrapper`""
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
    Write-Host "PhoneBox installed by the official installer. Log: $installLog"
}

if (-not $fw) {
    New-NetFirewallRule -DisplayName $fwName -Direction Inbound -Action Allow -Protocol TCP `
        -LocalPort 8766 -RemoteAddress LocalSubnet -Profile Private, Public | Out-Null
    Write-Host "Firewall rule added: $fwName (TCP 8766, LocalSubnet)"
}

if (-not $reserved) {
    netsh interface ipv4 add excludedportrange protocol=tcp startport=8765 numberofports=2 store=persistent | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Warning 'Could not reserve ports 8765-8766 (they may be in use). PhoneBox can still start, but Windows may hand the ports to another program after a reboot.'
    } else {
        Write-Host 'Ports 8765-8766 reserved.'
    }
}

Write-Host 'PhoneBox setup done. Pair phones from the settings page: http://localhost:8765'
