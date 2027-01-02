# Setup the OpenClaw Companion tray app (official EXE from the openclaw-windows-node GitHub releases)
# and connect it to a remote Gateway (the NAS). Run as admin.
# No Gateway or OpenClaw CLI runs on this PC. The app's pairing requests are approved by running openclaw on the
# Gateway host over ssh: a CLI connecting from here with --url/--token is itself a new device that needs pairing.
# Required values come from Vaultwarden items named for each key (skipped when any is unavailable):
#   OPENCLAW_GATEWAY_URL   (ws:// or wss:// URL the app connects to; on the desktop this is the NAS on the
#                           local network, ws://silent-nas.local:18789)
#   OPENCLAW_GATEWAY_TOKEN (gateway.auth.token of the Gateway)
#   OPENCLAW_GATEWAY_SSH   (user@host of the Gateway host; key-based ssh login must work, used only during setup)
#   OPENCLAW_GATEWAY_SSH_COMMAND (optional; command prefix that runs the openclaw CLI on the Gateway host,
#                                 default "openclaw"; on the NAS the CLI is in a container, so use
#                                 "docker exec openclaw openclaw". Pairing approval runs through this)
# Like setup-openclaw-companion.ps1, this writes the connection into the app's gateways.json, restarts the app,
# and approves only the requests whose device ID matches the key the app created for that connection.
# Other connections already in gateways.json are kept; the remote one becomes the active connection.

[Diagnostics.CodeAnalysis.SuppressMessageAttribute('PSAvoidUsingPositionalParameters', '', Justification = 'OpenClaw CLI arguments are passed through as remaining arguments')]
param()

$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($repoRoot) { Join-Path $repoRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
$heartbeatLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-heartbeat.ps1' }
if (Test-Path -LiteralPath $heartbeatLib) { . $heartbeatLib }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# Installer logs go to the setup log folder (TEMP when run alone)
$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null

$trayExe = "$env:LOCALAPPDATA\OpenClawTray\OpenClaw.Tray.WinUI.exe"
$trayProcess = 'OpenClaw.Tray.WinUI'
$trayData = "$env:APPDATA\OpenClawTray"
$gatewaysFile = "$trayData\gateways.json"
$settingsFile = "$trayData\settings.json"
# Windows built-in OpenSSH client
$ssh = "$env:WINDIR\System32\OpenSSH\ssh.exe"
$waitSeconds = 90

. (Join-Path $repoRoot 'tools\bw-session\bw-session.ps1')

$session = $env:BW_SESSION
if (-not $session) { $session = Read-BwSession }
if (-not $session -or -not (Test-BwSession $session)) {
    Write-Warning 'Bitwarden CLI is unavailable or the vault is locked; OpenClaw remote connection skipped.'
    $global:SetupStepSkipped = $true
    return
}

$url = Get-BwValue 'OPENCLAW_GATEWAY_URL' $session
$token = Get-BwValue 'OPENCLAW_GATEWAY_TOKEN' $session
$sshTarget = Get-BwValue 'OPENCLAW_GATEWAY_SSH' $session
$sshCommand = Get-BwValue 'OPENCLAW_GATEWAY_SSH_COMMAND' $session
if (-not $sshCommand) { $sshCommand = 'openclaw' }
$missingKeys = @()
if (-not $url) { $missingKeys += 'OPENCLAW_GATEWAY_URL' }
if (-not $token) { $missingKeys += 'OPENCLAW_GATEWAY_TOKEN' }
if (-not $sshTarget) { $missingKeys += 'OPENCLAW_GATEWAY_SSH' }
if ($missingKeys.Count -gt 0) {
    Write-Warning "Vaultwarden item(s) $($missingKeys -join ', ') are missing or empty; OpenClaw remote connection skipped."
    $global:SetupStepSkipped = $true
    return
}
$url = $url.TrimEnd('/')
if ($url -notmatch '^wss?://') { throw 'OPENCLAW_GATEWAY_URL must start with ws:// or wss://.' }
if ($sshTarget -notmatch '^[A-Za-z0-9._-]+@[A-Za-z0-9.-]+$') { throw 'OPENCLAW_GATEWAY_SSH must look like user@host.' }
if ($sshCommand -notmatch '^[A-Za-z0-9._/ -]+$') { throw 'OPENCLAW_GATEWAY_SSH_COMMAND has unsupported characters.' }
if (-not (Test-Path $ssh)) { throw "OpenSSH client not found: $ssh (Settings > Apps > Optional features > OpenSSH Client)" }

# Run openclaw on the Gateway host and return its output; throws on a non-zero exit code.
# BatchMode makes ssh fail instead of asking for a password; a new host key is accepted on first connect.
function Invoke-RemoteOpenClaw {
    param([Parameter(ValueFromRemainingArguments)][string[]]$Arguments)
    $out = (& $ssh -o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new $sshTarget "$sshCommand $($Arguments -join ' ')" 2>$null) -join "`n"
    if ($LASTEXITCODE -ne 0) { throw "ssh to the configured Gateway host failed: exit code $LASTEXITCODE (check key-based login and OPENCLAW_GATEWAY_SSH_COMMAND; pairing approval needs the remote Gateway CLI)" }
    $out
}

# Parsed JSON output of a remote openclaw list command (log lines before the JSON are ignored)
function Get-RemoteJson {
    $out = Invoke-RemoteOpenClaw @args --json
    if ($out.IndexOf('{') -lt 0) { throw "No JSON from 'openclaw $($args -join ' ')'." }
    $out.Substring($out.IndexOf('{')) | ConvertFrom-Json
}

# The connection to $url in gateways.json, or $null
function Get-RemoteGateway($data) {
    @($data.gateways | Where-Object { "$($_.url)".TrimEnd('/') -eq $url })[0]
}

# Device ID the tray app created for a connection, or $null before its first connect
function Get-TrayDeviceId($gateway) {
    $keyFile = "$trayData\gateways\$($gateway.identityDirName)\device-key-ed25519.json"
    if (Test-Path $keyFile) { (Get-Content $keyFile -Raw | ConvertFrom-Json).DeviceId }
}

# True when the device is paired with the operator and node roles and its node is approved
function Test-Paired($deviceId) {
    if (-not $deviceId) { return $false }
    $device = @((Get-RemoteJson devices list).paired | Where-Object deviceId -eq $deviceId)[0]
    $node = @((Get-RemoteJson nodes list).paired | Where-Object nodeId -eq $deviceId)[0]
    $device -and $device.roles -contains 'operator' -and $device.roles -contains 'node' -and $node
}

$installed = Test-Path $trayExe
$settings = if (Test-Path $settingsFile) { Get-Content $settingsFile -Raw | ConvertFrom-Json } else { $null }
$settingsOk = $settings -and $settings.GatewayUrl -eq $url -and $settings.EnableManagedLocalGatewayAutoRepair -eq $false
$data = if (Test-Path $gatewaysFile) { Get-Content $gatewaysFile -Raw | ConvertFrom-Json } else { $null }
$gateway = if ($data) { Get-RemoteGateway $data } else { $null }
if ($installed -and $settingsOk -and $gateway -and $data.activeId -eq $gateway.id -and $gateway.sharedGatewayToken -eq $token -and
    (Test-Paired (Get-TrayDeviceId $gateway))) {
    Write-LogConsole 'setup-openclaw-remote' 'OpenClaw Companion is already installed and paired with the configured Gateway, skipped'
    $global:SetupStepSkipped = $true
    return
}

# 1. Check ssh access to the Gateway host first, so the app is not changed when approval cannot work
Write-LogConsole 'setup-openclaw-remote' '[1/4] Checking ssh access to the configured Gateway host'
Get-RemoteJson devices list | Out-Null

# 2. Install the tray app
if (-not $installed) {
    Write-LogConsole 'setup-openclaw-remote' "[2/4] Installing OpenClaw Companion"
    # Official per-user Inno Setup installer from the openclaw-windows-node
    # GitHub releases (latest stable); no admin rights needed for the app
    $arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'x64' }
    $installer = "OpenClawCompanion-Setup-$arch.exe"
    $exe = "$env:TEMP\$installer"
    $downloadUrl = "https://github.com/openclaw/openclaw-windows-node/releases/latest/download/$installer"
    Write-LogConsole 'setup-openclaw-remote' "Downloading $installer"
    & curl.exe -fL --progress-bar -o $exe $downloadUrl
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
    $installLog = Join-Path $logDir 'openclaw-companion-install.log'
    $proc = Wait-ProcessWithHeartbeat -FilePath $exe -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG=`"$installLog`"" -Label 'installing OpenClaw Remote'
    if ($proc.ExitCode -notin 0, 3010) { throw "OpenClaw Companion installer failed: exit code $($proc.ExitCode) (log: $installLog)" }
    if (-not (Test-Path $trayExe)) { throw "OpenClaw Companion not found after install: $trayExe (log: $installLog)" }
}

# 3. Write the remote connection (the app rewrites gateways.json, so it is stopped first)
Write-LogConsole 'setup-openclaw-remote' '[3/4] Connecting OpenClaw Companion to the configured Gateway'
Get-Process $trayProcess -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 2
if (-not $data) {
    New-Item -ItemType Directory -Force $trayData | Out-Null
    $data = [pscustomobject]@{ gateways = @(); activeId = $null }
}
if (-not $gateway) {
    # Same fields the app writes when a gateway is added in its UI
    $id = [guid]::NewGuid().ToString()
    $gateway = [pscustomobject][ordered]@{
        id = $id; url = $url; friendlyName = $null; sharedGatewayToken = $token; bootstrapToken = $null
        lastConnected = $null; isLocal = $false; requiresV2Signature = $false; setupManagedDistroName = $null
        nativePackageFamilyName = $null; nativeRuntimeContract = $null; sshTunnel = $null
        browserControlPort = $null; identityDirName = $id
    }
    $data.gateways = @($data.gateways) + $gateway
} else {
    $gateway.sharedGatewayToken = $token
}
$data.activeId = $gateway.id
[IO.File]::WriteAllText($gatewaysFile, ($data | ConvertTo-Json -Depth 10), (New-Object Text.UTF8Encoding($false)))
# Point the app at the remote Gateway and stop it from reviving a local Gateway
if (-not $settings) { $settings = [pscustomobject]@{} }
$settings | Add-Member -NotePropertyName GatewayUrl -NotePropertyValue $url -Force
$settings | Add-Member -NotePropertyName EnableManagedLocalGatewayAutoRepair -NotePropertyValue $false -Force
[IO.File]::WriteAllText($settingsFile, ($settings | ConvertTo-Json -Depth 10), (New-Object Text.UTF8Encoding($false)))

# Start the app as the signed-in user, not elevated like this script (explorer.exe launches it unelevated)
Start-Process explorer.exe $trayExe

# 4. Approve the app's own pairing requests on the Gateway host: operator (device) first, then node
Write-LogConsole 'setup-openclaw-remote' "[4/4] Approving the pairing requests of OpenClaw Companion on the configured Gateway (waiting up to $waitSeconds s)"
$deadline = (Get-Date).AddSeconds($waitSeconds)
$deviceId = $null
while (-not ($deviceId = Get-TrayDeviceId $gateway) -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 2 }
if (-not $deviceId) { throw 'OpenClaw Companion did not create a device key. Open the app and check the connection.' }

$approved = @()
while (-not (Test-Paired $deviceId) -and (Get-Date) -lt $deadline) {
    foreach ($request in @((Get-RemoteJson devices list).pending | Where-Object deviceId -eq $deviceId)) {
        Invoke-RemoteOpenClaw -Arguments devices approve $request.requestId | Out-Null
        $approved += "device $($request.requestId)"
    }
    foreach ($request in @((Get-RemoteJson nodes list).pending | Where-Object nodeId -eq $deviceId)) {
        Invoke-RemoteOpenClaw -Arguments nodes approve $request.requestId | Out-Null
        $approved += "node $($request.requestId)"
    }
    Start-Sleep -Seconds 3
}
if (-not (Test-Paired $deviceId)) {
    throw "OpenClaw Companion was not paired within $waitSeconds s (approved: $($approved -join ', ')). Run this step again"
}
Write-LogConsole 'setup-openclaw-remote' "OpenClaw Companion paired with the configured Gateway (device $deviceId)"
