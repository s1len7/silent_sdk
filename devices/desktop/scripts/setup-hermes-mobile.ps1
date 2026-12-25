# Setup Hermes Mobile access to the Hermes gateway on this PC. Run as admin.
# The iPhone/Android app connects to the gateway Webapp listener (TCP 9120) over the
# LAN only: webapp.host is bound to this PC's LAN address (never 0.0.0.0, so the
# Tailscale interface stays closed) and webapp.public_url carries the
# <computer>.local hostname, without which the gateway rejects hostname requests
# with "Invalid Host header". Sign-in is the dashboard username/password; the
# password is only prompted for when none is set and is never stored here.
# Plain HTTP on the LAN is a fallback (official guidance prefers HTTPS through
# Tailscale Serve or a tunnel); the firewall rule only allows the local subnet.
# Hermes-named firewall rules for TCP 9120 that allow any remote address are
# removed so the local-subnet rule is the only Hermes opening for the port.
# The gateway itself must run in the interactive logon session as the regular
# user: started from session 0 (SSH) or elevated, the desktop app cannot reach
# it. Plugin install, gateway install and gateway restart therefore run
# de-elevated through a limited scheduled task, like setup-phonebox-server.ps1.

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

$hermesExe = Join-Path $env:LOCALAPPDATA 'hermes\bin\hermes.exe'
$configPath = Join-Path $env:LOCALAPPDATA 'hermes\config.yaml'
$fwName = 'Hermes Mobile LAN'
$port = 9120

if ([Diagnostics.Process]::GetCurrentProcess().SessionId -eq 0) {
    Write-Warning 'Hermes Mobile setup skipped: session 0 (SSH) cannot install or start the gateway in the interactive logon session. Run the setup from the desktop session.'
    $global:SetupStepSkipped = $true
    return
}
if (-not (Test-Path $hermesExe)) {
    throw "Hermes Agent is not installed ($hermesExe missing). Run the hermes-agent step first."
}

function Get-LanIp {
    $route = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue |
        Sort-Object RouteMetric, InterfaceMetric | Select-Object -First 1
    if (-not $route) { throw 'No default route found; cannot detect the LAN address for Hermes Mobile.' }
    $ip = Get-NetIPAddress -InterfaceIndex $route.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -match '^(192\.168\.|10\.|172\.(1[6-9]|2[0-9]|3[01])\.)' } |
        Select-Object -First 1
    if (-not $ip) { throw "No private IPv4 address on the default-route interface (index $($route.InterfaceIndex))." }
    return $ip.IPAddress
}

# Reads only the keys this module manages; secret values are reported as present/absent
function Get-HermesConfigState {
    $state = @{ Host = $null; Enabled = $null; PublicUrl = $null; Username = $null; HasPassword = $false }
    if (-not (Test-Path $configPath)) { return $state }
    $section = ''
    $subSection = ''
    foreach ($line in [IO.File]::ReadAllLines($configPath)) {
        if ($line -match '^(\S[^:]*):\s*$') { $section = $Matches[1]; $subSection = ''; continue }
        if ($line -match '^  (\S[^:]*):\s*$') { $subSection = $Matches[1]; continue }
        if ($section -eq 'webapp' -and $line -match '^  (host|enabled|public_url):\s*(.+?)\s*$') {
            $value = $Matches[2].Trim('''', '"')
            if ($Matches[1] -eq 'host') { $state.Host = $value }
            if ($Matches[1] -eq 'enabled') { $state.Enabled = $value }
            if ($Matches[1] -eq 'public_url') { $state.PublicUrl = $value }
        }
        if ($section -eq 'dashboard' -and $subSection -eq 'basic_auth') {
            if ($line -match '^    username:\s*(.+?)\s*$') { $state.Username = $Matches[1].Trim('''', '"') }
            if ($line -match '^    password_hash:\s*\S') { $state.HasPassword = $true }
        }
    }
    return $state
}

function Test-LoginPage([string]$Ip, [string]$HostHeader) {
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    if (-not (Test-Path $curl)) { return $false }
    $curlArgs = @('-s', '-o', 'NUL', '-w', '%{http_code}', '--max-time', '5')
    if ($HostHeader) { $curlArgs += @('-H', "Host: $HostHeader") }
    $curlArgs += "http://${Ip}:${port}/login"
    $code = & $curl @curlArgs 2>$null
    return ($code -eq '200')
}

function Get-GatewayState([string]$Ip) {
    $conn = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
        Where-Object { $_.LocalAddress -eq $Ip } | Select-Object -First 1
    if (-not $conn) { return @{ Listening = $false; SessionId = $null } }
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$($conn.OwningProcess)" -ErrorAction SilentlyContinue
    return @{ Listening = $true; SessionId = if ($proc) { $proc.SessionId } else { $null } }
}

function Test-MobilePlugin {
    $out = & $hermesExe plugins list --plain --no-bundled 2>&1 | Out-String
    return [bool]($out -match '(?m)^enabled\s+.*hermes-mobile-app-connector\s*$')
}

function Get-FirewallState {
    $ours = $false
    $broad = @()
    # Only Hermes-named rules: enumerating every firewall rule takes minutes
    $rules = Get-NetFirewallRule -DisplayName 'Hermes*' -ErrorAction SilentlyContinue |
        Where-Object { $_.Enabled -eq 'True' -and $_.Direction -eq 'Inbound' -and $_.Action -eq 'Allow' }
    foreach ($rule in $rules) {
        $portFilter = Get-NetFirewallPortFilter -AssociatedNetFirewallRule $rule -ErrorAction SilentlyContinue
        if (-not $portFilter -or $portFilter.LocalPort -ne "$port") { continue }
        $addrFilter = Get-NetFirewallAddressFilter -AssociatedNetFirewallRule $rule -ErrorAction SilentlyContinue
        if ($rule.DisplayName -eq $fwName -and $addrFilter.RemoteAddress -eq 'LocalSubnet') { $ours = $true }
        elseif ($addrFilter.RemoteAddress -eq 'Any') { $broad += $rule }
    }
    return @{ Ours = $ours; Broad = $broad }
}

$lanIp = Get-LanIp
$hostName = "$($env:COMPUTERNAME.ToLower()).local"
$publicUrl = "http://${hostName}:${port}"
$config = Get-HermesConfigState
$gateway = Get-GatewayState $lanIp
$firewall = Get-FirewallState
$pluginOk = Test-MobilePlugin
# The Slack Hermes task also starts the gateway on login (headless), so it
# counts as autostart; installing the Startup item on top would race it.
$autostartOk = (Test-Path (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Startup\Hermes_Gateway.vbs')) -or
    [bool](Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskName -match '^Hermes[ _-]?Gateway$' -or $_.TaskName -eq 'Slack Hermes' })
$configOk = ($config.Enabled -eq 'true' -and $config.Host -eq $lanIp -and $config.PublicUrl -eq $publicUrl)
$gatewayOk = ($gateway.Listening -and $gateway.SessionId -ne 0)
$loginOk = $gatewayOk -and (Test-LoginPage $lanIp $null) -and (Test-LoginPage $lanIp "${hostName}:${port}")

if ($gateway.Listening -and $gateway.SessionId -eq 0) {
    throw 'The Hermes gateway is running in session 0, so the desktop app cannot reach it. Stop it from an administrator prompt (hermes gateway stop), then run this step again.'
}

if ($configOk -and $config.HasPassword -and $firewall.Ours -and $firewall.Broad.Count -eq 0 -and
    $pluginOk -and $autostartOk -and $gatewayOk -and $loginOk) {
    Write-LogConsole 'setup-hermes-mobile' "Hermes Mobile is already set up, skipped: $publicUrl"
    $global:SetupStepSkipped = $true
    return
}

$restartNeeded = $false

if (-not $configOk) {
    foreach ($pair in @(@('webapp.enabled', 'true'), @('webapp.host', $lanIp), @('webapp.public_url', $publicUrl))) {
        & $hermesExe config set $pair[0] $pair[1] | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "hermes config set $($pair[0]) failed: exit code $LASTEXITCODE" }
    }
    Write-LogConsole 'setup-hermes-mobile' "Hermes Webapp bound to the LAN: host=$lanIp public_url=$publicUrl"
    $restartNeeded = $true
}

$passwordIncomplete = $false
if (-not $config.HasPassword) {
    if ([Environment]::UserInteractive -and -not [Console]::IsInputRedirected) {
        Write-Host "Set the Hermes Webapp sign-in password for user '$env:USERNAME' (used by the mobile app)."
        $first = Read-Host 'Password' -AsSecureString
        $second = Read-Host 'Password again' -AsSecureString
        $bstrFirst = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($first)
        $bstrSecond = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($second)
        try {
            $plainFirst = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstrFirst)
            $plainSecond = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstrSecond)
        } finally {
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstrFirst)
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstrSecond)
        }
        try {
            if (-not $plainFirst) { throw 'Empty password; Hermes Mobile sign-in was not configured.' }
            if ($plainFirst -ne $plainSecond) { throw 'Passwords do not match; Hermes Mobile sign-in was not configured.' }
            $plainFirst | & $hermesExe webapp password --username $env:USERNAME --password-stdin | Out-Null
            if ($LASTEXITCODE -ne 0) { throw "hermes webapp password failed: exit code $LASTEXITCODE" }
        } finally {
            $plainFirst = $null
            $plainSecond = $null
        }
        Write-LogConsole 'setup-hermes-mobile' 'Hermes Webapp password set. Store it in Vaultwarden.'
        $restartNeeded = $true
    } else {
        Write-Warning "No Hermes Webapp password is set and there is no terminal to prompt on. Run 'hermes webapp password --username $env:USERNAME' in a desktop terminal, then run this step again."
        $passwordIncomplete = $true
    }
}

if (-not $firewall.Ours) {
    New-NetFirewallRule -DisplayName $fwName -Direction Inbound -Action Allow -Protocol TCP `
        -LocalPort $port -RemoteAddress LocalSubnet -Profile Private, Public | Out-Null
    Write-LogConsole 'setup-hermes-mobile' "Firewall rule added: $fwName (TCP $port, LocalSubnet)"
}
foreach ($rule in $firewall.Broad) {
    Remove-NetFirewallRule -Name $rule.Name
    Write-LogConsole 'setup-hermes-mobile' "Removed broad firewall rule for TCP ${port}: $($rule.DisplayName) (any remote address)"
}

if (-not $pluginOk -or -not $autostartOk -or -not $gatewayOk -or $restartNeeded) {
    $logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
    $installLog = Join-Path $logDir 'hermes-mobile-install.log'
    $wrapper = Join-Path $env:TEMP 'hermes-mobile-wrapper.ps1'
    $pluginMissing = if ($pluginOk) { '$false' } else { '$true' }
    $installGateway = if (-not $autostartOk -or -not $gatewayOk) { '$true' } else { '$false' }
    $restartGateway = if ($restartNeeded) { '$true' } else { '$false' }
    @"
try {
    if ($pluginMissing) {
        & '$hermesExe' plugins install hermes-mobile-app-connector *> '$installLog'
        if (`$LASTEXITCODE -ne 0) { throw "hermes plugins install failed: exit code `$LASTEXITCODE" }
        & '$hermesExe' plugins enable hermes-mobile-app-connector *>> '$installLog'
        if (`$LASTEXITCODE -ne 0) { throw "hermes plugins enable failed: exit code `$LASTEXITCODE" }
    }
    if ($installGateway) {
        & '$hermesExe' gateway install --start-on-login --start-now *>> '$installLog'
        if (`$LASTEXITCODE -ne 0) { throw "hermes gateway install failed: exit code `$LASTEXITCODE" }
    } elseif ($restartGateway) {
        & '$hermesExe' gateway restart --detach *>> '$installLog'
        if (`$LASTEXITCODE -ne 0) { throw "hermes gateway restart failed: exit code `$LASTEXITCODE" }
    }
    exit 0
} catch {
    `$_ | Out-String | Add-Content '$installLog'
    exit 1
}
"@ | Set-Content $wrapper -Encoding ASCII

    $taskName = 'silent_sdk-hermes-mobile'
    $action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$wrapper`""
    $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5)
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Force | Out-Null
    try {
        Start-ScheduledTask -TaskName $taskName
        $deadline = (Get-Date).AddMinutes(5)
        do {
            Start-Sleep -Seconds 5
            $task = Get-ScheduledTask -TaskName $taskName
        } while ($task.State -eq 'Running' -and (Get-Date) -lt $deadline)
        if ($task.State -eq 'Running') { throw "Hermes Mobile gateway setup timed out after 5 minutes. Log: $installLog" }
        $result = (Get-ScheduledTaskInfo -TaskName $taskName).LastTaskResult
        if ($result -ne 0) { throw "Hermes Mobile gateway setup failed with exit code $result. Log: $installLog" }
    } finally {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
        Remove-Item $wrapper -ErrorAction SilentlyContinue
    }
    Write-LogConsole 'setup-hermes-mobile' "Hermes gateway set up in the interactive session. Log: $installLog"
}

$deadline = (Get-Date).AddSeconds(60)
do {
    $gateway = Get-GatewayState $lanIp
    $gatewayOk = ($gateway.Listening -and $gateway.SessionId -ne 0)
    $loginOk = $gatewayOk -and (Test-LoginPage $lanIp $null) -and (Test-LoginPage $lanIp "${hostName}:${port}")
    if (-not $loginOk) { Start-Sleep -Seconds 3 }
} while (-not $loginOk -and (Get-Date) -lt $deadline)
if (-not $loginOk) {
    throw "Hermes Mobile verification failed: gateway listening=$($gateway.Listening) session=$($gateway.SessionId), login page did not answer for both $lanIp and $hostName."
}

Write-LogConsole 'setup-hermes-mobile' "Hermes Mobile setup done. In the app choose 'Connect to a Self-Hosted Server' and enter $publicUrl"
if ($passwordIncomplete) {
    Write-Warning 'Hermes Mobile sign-in password is still not set; the app cannot sign in until it is.'
}
