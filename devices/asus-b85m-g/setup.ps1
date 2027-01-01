# asus-b85m-g full setup: generic-windows standard profile, then the
# TailRemote remote desktop host. Device-specific steps go after the
# generic call below, instead of copying the generic setup here.
#   irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/asus-b85m-g/setup.ps1 | iex
# ASCII-only so it works both via `irm | iex` and `-File` on Windows PowerShell 5.1.

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force

# generic-windows standard (bootstraps ~/silent_sdk on a fresh machine,
# includes OpenSSH, Tailscale, RaiDrive and VS Code).
$genericSetup = "$HOME\silent_sdk\devices\generic-windows\setup.ps1"
if (Test-Path $genericSetup) {
    & $genericSetup -Profile standard
} else {
    $script = Invoke-RestMethod https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1 -TimeoutSec 60
    & ([scriptblock]::Create($script)) -Profile standard
}

# TailRemote remote desktop host (browser access over Tailscale
# Serve 7443 and the LAN Direct Network listener 7444). Needs admin
# rights; the shared module elevates once or skips without them.
$tailremoteSetup = "$HOME\silent_sdk\devices\generic-windows\scripts\setup-tailremote.ps1"
if (-not (Test-Path $tailremoteSetup)) {
    throw "setup-tailremote.ps1 not found: $tailremoteSetup"
}
& $tailremoteSetup

Write-Host 'asus-b85m-g setup done: generic-windows standard + TailRemote.'
