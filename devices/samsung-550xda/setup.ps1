# samsung-550xda full setup: generic-windows lite profile, then Tailscale,
# Node.js + Kilo Code CLI, Wake-on-LAN, optimization, autologon,
# Reason Network (Kilo joins the team) and the TailRemote remote
# desktop host.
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
    $script = Invoke-RestMethod https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/generic-windows/setup.ps1 -TimeoutSec 60
    & ([scriptblock]::Create($script)) -Profile lite
}

# Step 2: Tailscale (excluded from the lite profile). The shared module
# handles elevation itself and leaves login to the user.
$tailscaleSetup = "$HOME\silent_sdk\devices\generic-windows\scripts\setup-tailscale.ps1"
if (-not (Test-Path $tailscaleSetup)) {
    throw "setup-tailscale.ps1 not found: $tailscaleSetup"
}
& $tailscaleSetup

# Step 3: Node.js, then Kilo Code CLI (npm). Neither is in the lite
# profile; this device runs Kilo on the anonymous free models, no login.
foreach ($step in 'setup-nodejs.ps1', 'setup-kilo-cli.ps1') {
    $stepPath = "$HOME\silent_sdk\devices\generic-windows\scripts\$step"
    if (-not (Test-Path $stepPath)) {
        throw "$step not found: $stepPath"
    }
    & $stepPath
}

# Step 4: Wake-on-LAN for the wired and wireless adapters (wireless wake
# works from sleep only). Needs an administrator session to change settings.
$wolSetup = "$HOME\silent_sdk\devices\generic-windows\scripts\setup-wake-on-lan.ps1"
if (-not (Test-Path $wolSetup)) {
    throw "setup-wake-on-lan.ps1 not found: $wolSetup"
}
& $wolSetup

# Step 5: optimization for this low-spec device: high performance power
# plan first (switching plans resets the standby timeout), then sleep off
# (shared setup-power module), ads/widgets off, visual effects.
foreach ($step in 'setup-high-performance.ps1', 'setup-power.ps1', 'setup-optimization.ps1', 'setup-visual-effects.ps1') {
    $stepPath = "$HOME\silent_sdk\devices\generic-windows\scripts\$step"
    if (-not (Test-Path $stepPath)) {
        throw "$step not found: $stepPath"
    }
    & $stepPath
}

# Step 6: autologon after reboot (Microsoft account works). The module
# opens the Autologon window; the password is typed there by the user.
$autologonSetup = "$HOME\silent_sdk\devices\generic-windows\scripts\setup-autologon.ps1"
if (-not (Test-Path $autologonSetup)) {
    throw "setup-autologon.ps1 not found: $autologonSetup"
}
& $autologonSetup

# Step 7: Reason Network, so this device's Kilo joins the team.
# First run opens the browser to sign in and join the network.
$reasonSetup = "$HOME\silent_sdk\devices\generic-windows\scripts\setup-reason-network.ps1"
if (-not (Test-Path $reasonSetup)) {
    throw "setup-reason-network.ps1 not found: $reasonSetup"
}
& $reasonSetup

# Step 8: TailRemote remote desktop host (browser access over Tailscale
# Serve 7443 and the LAN Direct Network listener 7444). Needs admin
# rights; the shared module elevates once or skips without them.
$tailremoteSetup = "$HOME\silent_sdk\devices\generic-windows\scripts\setup-tailremote.ps1"
if (-not (Test-Path $tailremoteSetup)) {
    throw "setup-tailremote.ps1 not found: $tailremoteSetup"
}
& $tailremoteSetup

Write-Host 'samsung-550xda setup done: generic-windows lite + Tailscale + Node.js + Kilo + Wake-on-LAN + optimization + autologon + Reason Network + TailRemote (OpenCode included in lite).'
