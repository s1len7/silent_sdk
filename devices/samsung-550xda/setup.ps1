# samsung-550xda full setup: generic-windows lite profile, then Tailscale.
# OpenCode is part of the lite profile, so it is not run again here.
#   irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/samsung-550xda/setup.ps1 | iex
# ASCII-only so it works both via `irm | iex` and `-File` on Windows PowerShell 5.1.

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force

# Step 1: generic-windows lite (bootstraps ~/silent_sdk on a fresh machine,
# includes OpenCode, Zed, MinGit, DuckChat and the admin step bundle).
$genericSetup = "$HOME\silent_sdk\devices\generic-windows\setup.ps1"
if (Test-Path $genericSetup) {
    & $genericSetup -Profile lite
} else {
    $script = Invoke-RestMethod https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1
    & ([scriptblock]::Create($script)) -Profile lite
}

# Step 2: Tailscale (excluded from the lite profile). The shared module
# handles elevation itself and leaves login to the user.
$tailscaleSetup = "$HOME\silent_sdk\devices\generic-windows\scripts\setup-tailscale.ps1"
if (-not (Test-Path $tailscaleSetup)) {
    throw "setup-tailscale.ps1 not found: $tailscaleSetup"
}
& $tailscaleSetup

Write-Host 'samsung-550xda setup done: generic-windows lite + Tailscale (OpenCode included in lite).'
