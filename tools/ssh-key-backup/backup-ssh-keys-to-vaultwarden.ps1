<#
.SYNOPSIS
  Back up SSH private keys from ~/.ssh to a Bitwarden/Vaultwarden vault
  as SSH key items, using the bw CLI.
.DESCRIPTION
  Discovers private keys in the SSH directory, derives each public key and
  fingerprint, skips keys already in the vault (matched by fingerprint),
  and creates SSH key items for the rest. Key values are never printed.
  The vault is locked again when done.
.EXAMPLE
  .\backup-ssh-keys-to-vaultwarden.ps1 -CheckOnly
  .\backup-ssh-keys-to-vaultwarden.ps1
  .\backup-ssh-keys-to-vaultwarden.ps1 -SshDir D:\keys -Exclude 'old_*'
#>
[CmdletBinding()]
param(
  [string]$SshDir = (Join-Path $env:USERPROFILE '.ssh'),
  [string[]]$Exclude = @(),
  [string]$NamePrefix = 'SSH - ',
  [switch]$CheckOnly
)
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$ErrorActionPreference = 'Continue'
. (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'tools\silent-log\silent-log.ps1')

# --- key discovery -----------------------------------------------------------
function Find-PrivateKey {
  param([string]$Dir, [string[]]$Exclude)
  Get-ChildItem -LiteralPath $Dir -File | Where-Object {
    $name = $_.Name
    if ($name -match '\.(pub|ppk)$') { return $false }
    if ($name -in @('config', 'known_hosts', 'known_hosts.old', 'authorized_keys')) { return $false }
    foreach ($pattern in $Exclude) { if ($name -like $pattern) { return $false } }
    ($name -match '^id_[^.]+$') -or ($_.Extension -in @('.key', '.pem')) -or (Test-Path ($_.FullName + '.pub'))
  } | Sort-Object Name
}

# --- public key / fingerprint ------------------------------------------------
function Get-PublicKey {
  param([string]$PrivateKeyPath)
  # stdin from NUL: ssh-keygen must not prompt (passphrase keys fail instead)
  $pub = cmd /c "ssh-keygen -y -P `"`" -f `"$PrivateKeyPath`" < NUL 2> NUL"
  if ($LASTEXITCODE -ne 0 -or -not $pub) { return $null }
  return $pub
}
function Get-KeyFingerprint {
  param([string]$PublicKeyLine)
  $parts = $PublicKeyLine -split '\s+'
  if ($parts.Count -lt 2) { return $null }
  $bytes = [Convert]::FromBase64String($parts[1])
  $sha = [System.Security.Cryptography.SHA256]::Create()
  return 'SHA256:' + ([Convert]::ToBase64String($sha.ComputeHash($bytes))).TrimEnd('=')
}

# --- usage from ~/.ssh/config --------------------------------------------------
function Get-KeyUsage {
  param([string]$Dir)
  $usage = @{}
  $config = Join-Path $Dir 'config'
  if (-not (Test-Path $config)) { return $usage }
  $hostName = $null
  foreach ($line in (Get-Content -LiteralPath $config)) {
    if ($line -match '^\s*Host\s+(.+)$') { $hostName = $matches[1].Trim() }
    elseif ($line -match '^\s*IdentityFile\s+(.+)$' -and $hostName) {
      $file = Split-Path ($matches[1].Trim() -replace '^~[/\\]', '') -Leaf
      if (-not $usage.ContainsKey($file)) { $usage[$file] = @() }
      $usage[$file] += $hostName
    }
  }
  return $usage
}

# --- vault ---------------------------------------------------------------------
function Get-VaultFingerprintMap {
  $map = @{}
  foreach ($item in (bw list items | ConvertFrom-Json)) {
    if ($item.type -eq 5 -and $item.sshKey -and $item.sshKey.keyFingerprint) {
      $map[$item.sshKey.keyFingerprint] = $item.name
    }
  }
  return $map
}
function New-VaultSshKeyItem {
  [CmdletBinding(SupportsShouldProcess)]
  [OutputType([bool])]
  param([string]$Name, [string]$Notes, [string]$PrivateKey, [string]$PublicKey, [string]$Fingerprint)
  if (-not $PSCmdlet.ShouldProcess($Name, 'Create SSH key item in vault')) { return $false }
  $obj = [ordered]@{
    type = 5; name = $Name; notes = $Notes; favorite = $false
    sshKey = [ordered]@{ privateKey = $PrivateKey.Trim(); publicKey = $PublicKey; keyFingerprint = $Fingerprint }
  }
  $result = ($obj | ConvertTo-Json -Depth 5) | bw encode | bw create item | ConvertFrom-Json
  return ($LASTEXITCODE -eq 0 -and $result.id)
}

# --- main ------------------------------------------------------------------------
function Invoke-Backup {
  param([string]$SshDir, [string[]]$Exclude, [string]$NamePrefix, [switch]$CheckOnly)
  $usage = Get-KeyUsage -Dir $SshDir
  $keys = @()
  foreach ($file in (Find-PrivateKey -Dir $SshDir -Exclude $Exclude)) {
    $pub = Get-PublicKey -PrivateKeyPath $file.FullName
    if (-not $pub) {
      Write-LogConsole 'ssh-key-backup' ("FAIL  {0} : cannot read key (passphrase?)" -f $file.Name)
      continue
    }
    $hosts = @($usage[$file.Name])
    $keys += [pscustomobject]@{
      File = $file; PublicKey = $pub; Fingerprint = Get-KeyFingerprint $pub; Hosts = $hosts
    }
    Write-LogConsole 'ssh-key-backup' ("KEY   {0}  {1}  hosts: {2}" -f $file.Name, (Get-KeyFingerprint $pub), ($hosts -join ', '))
  }
  if ($CheckOnly) { Write-LogConsole 'ssh-key-backup' 'CheckOnly: no vault access.'; return }
  if (-not $keys) { Write-LogConsole 'ssh-key-backup' 'No keys found.'; return }

  Write-Host ''
  Write-Host 'Unlock vault (master password input):'
  $session = bw unlock --raw
  if ($LASTEXITCODE -ne 0 -or -not $session) { Write-LogConsole 'ssh-key-backup' 'Unlock failed.'; return }
  $env:BW_SESSION = $session
  try {
    bw sync | Out-Null
    $existing = Get-VaultFingerprintMap
    foreach ($key in $keys) {
      if ($existing.ContainsKey($key.Fingerprint)) {
        Write-LogConsole 'ssh-key-backup' ("SKIP  {0} : already in vault as '{1}'" -f $key.File.Name, $existing[$key.Fingerprint])
        continue
      }
      $name = $NamePrefix + $key.File.Name
      if ($key.Hosts) { $name += ' (' + ($key.Hosts -join ', ') + ')' }
      $notes = "Backed up from $SshDir\$($key.File.Name)."
      if ($key.Hosts) { $notes += ' Used for: ' + ($key.Hosts -join ', ') + '.' }
      $privateKey = Get-Content -LiteralPath $key.File.FullName -Raw
      $ok = New-VaultSshKeyItem -Name $name -Notes $notes -PrivateKey $privateKey `
              -PublicKey $key.PublicKey -Fingerprint $key.Fingerprint
      Write-LogConsole 'ssh-key-backup' ("{0}  {1} -> '{2}'" -f $(if ($ok) { 'OK  ' } else { 'FAIL' }), $key.File.Name, $name)
      $privateKey = $null
    }
  } finally {
    bw lock | Out-Null
    $env:BW_SESSION = $null
    $session = $null
  }
  Write-Host ''
  Write-LogConsole 'ssh-key-backup' 'Done. Vault locked.'
}

Invoke-Backup -SshDir $SshDir -Exclude $Exclude -NamePrefix $NamePrefix -CheckOnly:$CheckOnly
if (-not $CheckOnly) { Read-Host 'Press Enter to close' }
