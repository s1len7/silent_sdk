# UPnP port forwarding for SSH: external 2222 -> this PC 22.
# No admin rights and no router login needed. The rule can vanish when the
# router reboots, so re-running the setup re-adds it.
param([switch]$OpenExternalPort)

# silent-log: status lines go through Write-LogConsole; fall back to plain
# Write-Host output when the helper is not available (standalone copy).
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLog = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLog -and (Test-Path -LiteralPath $silentLog)) { . $silentLog }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
    Remove-Variable silentLog -ErrorAction SilentlyContinue
}


$ErrorActionPreference = 'Stop'

# Opening an external port changes the security boundary, so it is opt-in
if (-not $OpenExternalPort) {
    Write-LogConsole 'setup-upnp-ssh' 'UPnP setup skipped: external port not opened (run with -OpenExternalPort to open external 2222)'
    $global:SetupStepSkipped = $true
    return
}

$externalPort = 2222
$internalPort = 22
$toolsDir = Join-Path $env:LOCALAPPDATA 'silent_sdk\tools'
$upnpc = Join-Path $toolsDir 'upnpc-static.exe'

if (-not (Test-Path $upnpc)) {
    New-Item -ItemType Directory -Force $toolsDir | Out-Null
    $zip = Join-Path $env:TEMP 'upnpc.zip'
    Write-LogConsole 'setup-upnp-ssh' 'Downloading miniupnpc'
    & curl.exe -L --progress-bar -o $zip 'https://github.com/miniupnp/miniupnp/releases/download/miniupnpc_2_1/win32-miniupnpc-2.1.zip'
    if ($LASTEXITCODE -ne 0) { throw "miniupnpc download failed: exit code $LASTEXITCODE" }
    Expand-Archive $zip $toolsDir -Force
    Remove-Item $zip -Force -ErrorAction SilentlyContinue
}

$localIp = (Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -like '192.168.*' -or $_.IPAddress -like '10.*' } |
    Select-Object -First 1).IPAddress
if (-not $localIp) {
    Write-LogConsole 'setup-upnp-ssh' 'UPnP setup skipped: no private IPv4 address found'
    $global:SetupStepSkipped = $true
    return
}

$list = & $upnpc -l 2>&1 | Out-String
if ($list -match "TCP\s+$externalPort->$localIp`:$internalPort") {
    Write-LogConsole 'setup-upnp-ssh' "UPnP rule already exists: external $externalPort -> $localIp`:$internalPort, skipped"
    $global:SetupStepSkipped = $true
    return
}

$output = & $upnpc -a $localIp $internalPort $externalPort TCP 2>&1 | Out-String
Write-Host $output.Trim()
if ($output -notmatch 'is redirected|ExternalIPAddress') {
    Write-LogConsole 'setup-upnp-ssh' 'UPnP setup skipped: router did not accept the rule (UPnP may be off)'
    $global:SetupStepSkipped = $true
    return
}

$externalIp = (& $upnpc -s 2>&1 | Out-String) -replace '(?s).*ExternalIPAddress = ([0-9.]+).*', '$1'
Write-LogConsole 'setup-upnp-ssh' "UPnP rule added: external $externalPort -> $localIp`:$internalPort"
if ($externalIp -match '^[0-9.]+$') {
    Write-LogConsole 'setup-upnp-ssh' "Connect with: ssh -p $externalPort $env:USERNAME@$externalIp"
}
