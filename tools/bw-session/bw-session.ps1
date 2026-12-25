# Keep the Bitwarden CLI vault unlocked across terminals and reboots
# without storing the master password or a plaintext session key.
#
# Unlock-BwVault asks for the master password once (through `bw unlock`),
# encrypts the session key with Windows DPAPI (bound to this Windows user
# account, useless on another PC), and stores it under
# %LOCALAPPDATA%\silent-sdk\bw-session.dpapi. Later terminals and scripts
# call Get-BwSession to decrypt it and set BW_SESSION, so no master
# password is needed until the vault is locked or logged out.
#
# Usage:
#   . .\bw-session.ps1        # load the functions into this terminal
#   Unlock-BwVault            # once: master password, then stored
#   Get-BwSession             # set BW_SESSION in this terminal
#   Lock-BwVault              # lock the vault and delete the stored key
#
# Running this file directly does Unlock-BwVault.
# While a stored key exists, any program running as this Windows user can
# decrypt it, so the vault is effectively unlocked for this account.
# Lock Windows (Win+L) when leaving the machine.
# Docs: https://bitwarden.com/help/cli/

$script:BwSessionFile = "$env:LOCALAPPDATA\silent-sdk\bw-session.dpapi"
$script:BwSessionRepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
. (Join-Path $script:BwSessionRepoRoot 'tools\silent-log\silent-log.ps1')
# Prefer the native bw.exe from setup-bitwarden-cli.ps1; fall back to
# whatever bw is on PATH (for example an npm install)
$script:BwExe = "$env:USERPROFILE\.local\bin\bw.exe"
if (-not (Test-Path $script:BwExe)) {
    $bwCommand = Get-Command bw -ErrorAction SilentlyContinue
    if ($bwCommand) { $script:BwExe = $bwCommand.Source }
}

function Save-BwSession {
    param([Parameter(Mandatory)][string]$SessionKey)
    Add-Type -AssemblyName System.Security
    $bytes = [Text.Encoding]::UTF8.GetBytes($SessionKey)
    $protected = [Security.Cryptography.ProtectedData]::Protect(
        $bytes, $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
    New-Item -ItemType Directory -Force (Split-Path $script:BwSessionFile) | Out-Null
    [IO.File]::WriteAllBytes($script:BwSessionFile, $protected)
}

function Read-BwSession {
    if (-not (Test-Path $script:BwSessionFile)) { return $null }
    Add-Type -AssemblyName System.Security
    try {
        $protected = [IO.File]::ReadAllBytes($script:BwSessionFile)
        $bytes = [Security.Cryptography.ProtectedData]::Unprotect(
            $protected, $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
        return [Text.Encoding]::UTF8.GetString($bytes)
    } catch {
        return $null
    }
}

# True when the session key actually unlocks the vault right now
function Test-BwSession {
    param([string]$SessionKey)
    if (-not $SessionKey) { return $false }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $status = & $script:BwExe status --session $SessionKey 2>$null | ConvertFrom-Json
        return ($status.status -eq 'unlocked')
    } catch {
        return $false
    } finally {
        $ErrorActionPreference = $previous
    }
}

function Get-BwValue {
    param([string]$Key, [string]$Session)
    if (-not $Key -or -not $Session -or -not (Test-Path $script:BwExe)) { return $null }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $value = & $script:BwExe get password $Key --session $Session --raw 2>$null
        if ($LASTEXITCODE -ne 0) { return $null }
        $value = ($value | Out-String).Trim()
        if (-not $value) { return $null }
        return $value
    } catch {
        return $null
    } finally {
        $ErrorActionPreference = $previous
    }
}

function Unlock-BwVault {
    if (-not (Test-Path $script:BwExe)) {
        throw "bw not found. Run setup-bitwarden-cli.ps1 first"
    }
    $stored = Read-BwSession
    if (Test-BwSession $stored) {
        $env:BW_SESSION = $stored
        Write-LogConsole 'bw-session' 'Bitwarden vault is already unlocked (stored session key)'
        return
    }
    # Read the password with Read-Host: bw's own prompt counts backspace
    # as typed characters, so a typo cannot be corrected there.
    # Pass it through an environment variable, never on the command line.
    $sessionKey = $null
    for ($attempt = 1; $attempt -le 3 -and -not $sessionKey; $attempt++) {
        # Masked input with one * per character and working backspace;
        # Read-Host -AsSecureString shows nothing at all.
        Write-Host -NoNewline 'Master password: '
        $chars = [System.Collections.Generic.List[char]]::new()
        while ($true) {
            $key = [Console]::ReadKey($true)
            if ($key.Key -eq 'Enter') { break }
            elseif ($key.Key -eq 'Backspace') {
                if ($chars.Count -gt 0) {
                    $chars.RemoveAt($chars.Count - 1)
                    Write-Host -NoNewline "`b `b"
                }
            } elseif ($key.KeyChar -and -not [char]::IsControl($key.KeyChar)) {
                $chars.Add($key.KeyChar)
                Write-Host -NoNewline '*'
            }
        }
        Write-Host ''
        $env:BW_UNLOCK_PASSWORD = -join $chars
        $chars.Clear()
        try {
            $out = & $script:BwExe unlock --raw --passwordenv BW_UNLOCK_PASSWORD 2>$null
            if ($LASTEXITCODE -eq 0 -and $out) { $sessionKey = $out }
            else { Write-LogConsole 'bw-session' "Unlock failed (attempt $attempt of 3). Check the master password." }
        } finally {
            Remove-Item Env:BW_UNLOCK_PASSWORD -ErrorAction SilentlyContinue
        }
    }
    if (-not $sessionKey) {
        throw 'bw unlock failed. Check the master password and that bw is logged in (bw login)'
    }
    Save-BwSession $sessionKey
    $env:BW_SESSION = $sessionKey
    Write-LogConsole 'bw-session' "Bitwarden vault unlocked. Session key stored with DPAPI: $script:BwSessionFile"
}

function Get-BwSession {
    $stored = Read-BwSession
    if (-not (Test-BwSession $stored)) {
        throw 'No valid stored Bitwarden session. Run Unlock-BwVault first'
    }
    $env:BW_SESSION = $stored
    Write-LogConsole 'bw-session' 'BW_SESSION set from the stored session key'
}

function Lock-BwVault {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & $script:BwExe lock 2>$null | Out-Null } finally { $ErrorActionPreference = $previous }
    Remove-Item $script:BwSessionFile -Force -ErrorAction SilentlyContinue
    Remove-Item Env:BW_SESSION -ErrorAction SilentlyContinue
    Write-LogConsole 'bw-session' 'Bitwarden vault locked and the stored session key deleted'
}

# Run directly (not dot-sourced): unlock and store
if ($MyInvocation.InvocationName -ne '.') {
    $Host.UI.RawUI.WindowTitle = 'bw-session - Bitwarden vault unlock'
    Write-Host ''
    Write-LogConsole 'bw-session' '=== bw-session: Bitwarden vault unlock ==='
    Write-LogConsole 'bw-session' 'Why: Slack bridge tokens (DuckChat/Cline) are stored in the vault.'
    Write-LogConsole 'bw-session' 'Bridges read them through bw CLI, which needs an unlocked session.'
    Write-LogConsole 'bw-session' 'Enter the vault master password once. The session key is stored'
    Write-LogConsole 'bw-session' 'DPAPI-encrypted, so bridges keep working across terminals/reboots.'
    Write-Host ''
    Unlock-BwVault
    Write-LogConsole 'bw-session' 'Done. You can close this window.'
}
