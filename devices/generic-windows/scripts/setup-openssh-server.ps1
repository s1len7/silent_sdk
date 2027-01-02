# Enable the OpenSSH server (sshd, TCP 22) and optionally register admin SSH
# public keys so a remote machine can log in without a password. No key is
# stored in this repo; key registration is opt-in and off by default:
#   -GithubUser / OPENSSH_GITHUB_USER (parameter, environment or .env):
#     fetch https://github.com/<user>.keys and accept Ed25519 keys only.
#     Imported lines carry a "github:<user>" tag so a rerun can sync them
#     (rotated or revoked keys follow GitHub) and -Cleanup can remove exactly
#     those lines without touching manually added keys.
#   -AuthorizedKey / OPENSSH_AUTHORIZED_KEY (parameter, environment or .env):
#     one or more OpenSSH public key lines separated by newlines or ';'.
#     Each line is tagged "silent-sdk-authorized".
# With neither value set, no key is registered (safe default) and a message
# explains how to opt in. -Cleanup removes keys managed by this script
# (including the legacy "silent-sdk-agent" tag) without touching manually
# added keys. Only public keys are handled; never store a private key here.
# Installing the server needs admin rights: a non-admin account ends as SKIP,
# an admin account running unelevated (UAC) relaunches this script elevated once.
param(
    [switch]$ElevatedRetry,
    [switch]$Cleanup,
    [switch]$CreateAgentAccount,
    [string]$GithubUser = '',
    [string]$AuthorizedKey = ''
)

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

# Read one key from the nearest .env walking up from this script (the repo
# root .env is the usual place). Never creates or edits the file.
function Get-DotEnvValue {
    param([Parameter(Mandatory)][string]$Name)
    $dir = $PSScriptRoot
    while ($dir) {
        $envFile = Join-Path $dir '.env'
        if (Test-Path -LiteralPath $envFile) {
            $pattern = "^\s*$([regex]::Escape($Name))\s*="
            $line = Get-Content -LiteralPath $envFile -ErrorAction SilentlyContinue |
                Where-Object { $_ -match $pattern } | Select-Object -First 1
            if ($line) {
                $value = ($line -replace $pattern, '').Trim()
                if (($value.StartsWith('"') -and $value.EndsWith('"')) -or
                    ($value.StartsWith("'") -and $value.EndsWith("'"))) {
                    $value = $value.Substring(1, $value.Length - 2)
                }
                if ($value) { return $value }
            }
        }
        $parent = Split-Path $dir -Parent
        if (-not $parent -or $parent -eq $dir) { break }
        $dir = $parent
    }
    return ''
}

# Opt-in key configuration: parameter > environment variable > nearest .env.
if (-not $GithubUser) { $GithubUser = $env:OPENSSH_GITHUB_USER }
if (-not $GithubUser) { $GithubUser = Get-DotEnvValue 'OPENSSH_GITHUB_USER' }
if (-not $AuthorizedKey) { $AuthorizedKey = $env:OPENSSH_AUTHORIZED_KEY }
if (-not $AuthorizedKey) { $AuthorizedKey = Get-DotEnvValue 'OPENSSH_AUTHORIZED_KEY' }
$githubUser = if ($GithubUser) { $GithubUser.Trim() } else { '' }
$authorizedRaw = if ($AuthorizedKey) { $AuthorizedKey.Trim() } else { '' }
$hasKeyConfig = [bool]($githubUser -or $authorizedRaw)
$keyTag = if ($githubUser) { "github:$githubUser" } else { '' }
$authorizedKeyTag = 'silent-sdk-authorized'
# Managed lines end with one of these tags, so reruns and -Cleanup only touch
# keys registered by this script. The legacy agent tag is kept for cleanup.
$managedTagPattern = '\s(github:[A-Za-z0-9_.-]+|silent-sdk-authorized|silent-sdk-agent)\s*$'
$keysFile = "$env:ProgramData\ssh\administrators_authorized_keys"
$noKeyNotice = 'No admin SSH keys configured; no keys were registered. Set -GithubUser/OPENSSH_GITHUB_USER or -AuthorizedKey/OPENSSH_AUTHORIZED_KEY to register keys.'

function Skip-Step($reason) {
    Write-LogConsole 'setup-openssh-server' "OpenSSH server setup skipped: $reason"
    $global:SetupStepSkipped = $true
}

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $canElevate = $false
    try {
        $admins = Get-LocalGroupMember -SID 'S-1-5-32-544' -ErrorAction Stop
        $canElevate = [bool]($admins | Where-Object { $_.Name -eq $identity.Name })
    } catch {
        Write-LogConsole 'setup-openssh-server' "Could not list Administrators group: $($_.Exception.Message)"
    }
    if (-not $canElevate -or $ElevatedRetry) {
        Skip-Step "no admin rights for $($identity.Name)"
        return
    }
    Write-LogConsole 'setup-openssh-server' 'OpenSSH server setup needs admin rights, relaunching elevated (UAC prompt)'
    $argList = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-ElevatedRetry')
    if ($Cleanup) { $argList += '-Cleanup' }
    if ($CreateAgentAccount) { $argList += '-CreateAgentAccount' }
    if ($githubUser) { $argList += @('-GithubUser', "`"$githubUser`"") }
    if ($authorizedRaw) {
        $relaunchKeys = $authorizedRaw -replace '\s*[\r\n;]+\s*', ';'
        $argList += @('-AuthorizedKey', "`"$relaunchKeys`"")
    }
    try {
        $proc = Start-Process powershell -Verb RunAs -Wait -PassThru -ArgumentList $argList
    } catch {
        Skip-Step "elevation was declined or failed: $($_.Exception.Message)"
        return
    }
    if ($proc.ExitCode -ne 0) { throw "Elevated OpenSSH server setup failed: exit code $($proc.ExitCode)" }
    Write-LogConsole 'setup-openssh-server' 'OpenSSH server setup done in the elevated window'
    return
}

function Read-KeyFile {
    if (Test-Path $keysFile) { @(Get-Content $keysFile | Where-Object { $_ -match '\S' }) } else { @() }
}

function Write-KeyFile($lines) {
    New-Item -ItemType Directory -Force (Split-Path $keysFile) | Out-Null
    if ($lines.Count -gt 0) {
        Set-Content -Path $keysFile -Value $lines -Encoding ASCII
    } elseif (Test-Path $keysFile) {
        Remove-Item $keysFile -Force
        return
    }
    # sshd refuses the file unless only Administrators and SYSTEM can read it
    & icacls.exe $keysFile /inheritance:r /grant 'Administrators:F' /grant 'SYSTEM:F' | Out-Null
    # sshd must actually read this file for administrator accounts
    $sshdConfig = "$env:ProgramData\ssh\sshd_config"
    if (Test-Path $sshdConfig) {
        $cfg = Get-Content $sshdConfig -Raw
        if ($cfg -notmatch 'administrators_authorized_keys') {
            Add-Content $sshdConfig "`nMatch Group administrators`n       AuthorizedKeysFile __PROGRAMDATA__/ssh/administrators_authorized_keys"
        }
        Restart-Service sshd -ErrorAction SilentlyContinue
    }
    if ($LASTEXITCODE -ne 0) { throw "icacls failed on $keysFile`: exit code $LASTEXITCODE" }
}

if ($Cleanup) {
    $existingCleanup = Read-KeyFile
    $kept = @($existingCleanup | Where-Object { $_ -notmatch $managedTagPattern })
    if ($kept.Count -eq $existingCleanup.Count) {
        Write-LogConsole 'setup-openssh-server' "No managed keys to remove from $keysFile"
    } else {
        Write-KeyFile $kept
        Write-LogConsole 'setup-openssh-server' "Removed managed keys from $keysFile"
    }
    if (Get-LocalUser -Name 'agent' -ErrorAction SilentlyContinue) {
        Remove-LocalUser -Name 'agent'
        Write-LogConsole 'setup-openssh-server' "Removed temporary local account agent"
    }
    return
}

# Fetch keys first so the already-done check below can include them
$existing = Read-KeyFile
$fetched = @()
$githubFetchFailed = $false
if ($githubUser) {
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Write-LogConsole 'setup-openssh-server' "Fetching public keys from https://github.com/$githubUser.keys"
        $raw = Invoke-RestMethod "https://github.com/$githubUser.keys" -UseBasicParsing -TimeoutSec 15
        $fetched = @($raw -split "`r?`n" | Where-Object { $_ -match '^ssh-ed25519\s+\S+' } |
            ForEach-Object { (($_ -split '\s+')[0..1] -join ' ') + " $keyTag" })
        if ($fetched.Count -eq 0) { throw "no Ed25519 keys at https://github.com/$githubUser.keys" }
    } catch {
        Write-Warning "Could not fetch GitHub keys: $($_.Exception.Message)"
        $fetched = @()
        $githubFetchFailed = $true
    }
}
if ($githubFetchFailed) {
    # Keep previously registered GitHub keys when GitHub cannot be reached.
    $fetched += @($existing | Where-Object { $_ -match "\s$([regex]::Escape($keyTag))\s*$" })
}
if ($authorizedRaw) {
    foreach ($entry in ($authorizedRaw -split '[\r\n;]+')) {
        $line = $entry.Trim()
        if (-not $line) { continue }
        if ($line -notmatch '^(ssh-[A-Za-z0-9.-]+|ecdsa-sha2-\S+|sk-\S+)\s+[A-Za-z0-9+/=]+') {
            Write-Warning 'Ignoring AuthorizedKey entry that is not an OpenSSH public key line'
            continue
        }
        $keyBody = (($line -split '\s+')[0..1] -join ' ')
        $fetched += "$keyBody $authorizedKeyTag"
    }
}
$fetched = @($fetched | Select-Object -Unique)

# The server can come from the Windows capability (System32) or from the
# official Win32-OpenSSH zip (Program Files); either one counts as installed
$sshdExe = @("$env:SystemRoot\System32\OpenSSH\sshd.exe",
    "$env:ProgramFiles\OpenSSH\sshd.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
$service = Get-Service sshd -ErrorAction SilentlyContinue
$rule = Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue
$shellKey = 'HKLM:\SOFTWARE\OpenSSH'
$powerShell = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$shellOk = (Test-Path $shellKey) -and
    ((Get-ItemProperty $shellKey -ErrorAction SilentlyContinue).DefaultShell -eq $powerShell)
$managed = @($existing | Where-Object { $_ -match $managedTagPattern })
$keysOk = $true
if ($hasKeyConfig -and $fetched.Count -gt 0) {
    $keysOk = @(Compare-Object $managed $fetched).Count -eq 0
}
$aclOk = $true
if (Test-Path $keysFile) {
    $allowed = @('S-1-5-32-544', 'S-1-5-18')  # Administrators, SYSTEM
    $aclOk = -not @((Get-Acl $keysFile).Access | Where-Object {
        $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value -notin $allowed
    })
} elseif ($hasKeyConfig -and $fetched.Count -gt 0) {
    $aclOk = $false
}

# Temporary local admin account for key login; domain accounts can be
# refused by sshd even with a registered key
$agentUser = Get-LocalUser -Name 'agent' -ErrorAction SilentlyContinue
# Only required when -CreateAgentAccount is given; by default no account is made
$agentOk = -not $CreateAgentAccount -or ($null -ne $agentUser -and
    @(Get-LocalGroupMember -SID 'S-1-5-32-544' -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '\\agent$' }).Count -gt 0)

$done = $sshdExe -and $service -and
    $service.Status -eq 'Running' -and $service.StartType -eq 'Automatic' -and
    $rule -and $rule.Enabled -eq 'True' -and $shellOk -and $keysOk -and $aclOk -and $agentOk
if ($done) {
    if (-not $hasKeyConfig) { Write-LogConsole 'setup-openssh-server' $noKeyNotice }
    $doneReason = if ($hasKeyConfig) { 'OpenSSH server is already enabled and keys are registered' } else { 'OpenSSH server is already enabled' }
    Skip-Step $doneReason
    return
}

if ($CreateAgentAccount -and -not $agentOk) {
    if (-not $agentUser) {
        # Random password, never stored; login is by key only
        $bytes = New-Object byte[] 32
        [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
        $password = New-Object Security.SecureString
        foreach ($c in [Convert]::ToBase64String($bytes).ToCharArray()) { $password.AppendChar($c) }
        New-LocalUser -Name 'agent' -Password $password -PasswordNeverExpires `
            -Description 'Temporary silent_sdk setup account' | Out-Null
        Write-LogConsole 'setup-openssh-server' 'Created temporary local account agent'
    }
    Add-LocalGroupMember -SID 'S-1-5-32-544' -Member 'agent' -ErrorAction SilentlyContinue
    Write-LogConsole 'setup-openssh-server' 'Local account agent is in Administrators'
}

if (-not $sshdExe -or -not $service) {
    # Official Win32-OpenSSH zip: a few MB by curl, instead of the Windows
    # capability download from Windows Update which took several minutes
    $arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'ARM64' } else { 'Win64' }
    $installDir = "$env:ProgramFiles\OpenSSH"
    New-Item -ItemType Directory -Force $installDir | Out-Null
    # The zip wraps everything in an OpenSSH-<arch> folder. An earlier
    # version of this script extracted straight into the install dir, so a
    # failed run leaves that nested folder behind; reuse it instead of
    # downloading again.
    $nestedDir = Join-Path $installDir "OpenSSH-$arch"
    if (-not (Test-Path (Join-Path $installDir 'sshd.exe')) -and
        (Test-Path (Join-Path $nestedDir 'sshd.exe'))) {
        Write-LogConsole 'setup-openssh-server' "Reusing leftover $nestedDir from a previous failed run"
        Get-ChildItem -Force $nestedDir | Move-Item -Destination $installDir -Force
        Remove-Item $nestedDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $release = Invoke-RestMethod 'https://api.github.com/repos/PowerShell/Win32-OpenSSH/releases/latest' -UseBasicParsing -TimeoutSec 30
    $asset = $release.assets | Where-Object { $_.name -eq "OpenSSH-$arch.zip" } | Select-Object -First 1
    if (-not $asset) { throw "OpenSSH-$arch.zip not found in Win32-OpenSSH release $($release.tag_name)" }
    if (-not (Test-Path (Join-Path $installDir 'sshd.exe'))) {
        $zip = Join-Path $env:TEMP $asset.name
        Write-LogConsole 'setup-openssh-server' "Downloading $($asset.name) ($($release.tag_name)) from $($asset.browser_download_url)"
        & curl.exe --progress-bar -L -o $zip $asset.browser_download_url
        if ($LASTEXITCODE -ne 0) { throw "curl failed downloading $($asset.name): exit code $LASTEXITCODE" }
        # Extract to staging first: the payload sits in the nested
        # OpenSSH-<arch> folder, and only its contents belong in the
        # install dir. A flat zip (no nested folder) uses staging itself.
        $stagingDir = Join-Path $env:TEMP "OpenSSH-$arch-staging"
        Remove-Item $stagingDir -Recurse -Force -ErrorAction SilentlyContinue
        Expand-Archive -Path $zip -DestinationPath $stagingDir -Force
        Remove-Item $zip -Force -ErrorAction SilentlyContinue
        $sourceDir = Join-Path $stagingDir "OpenSSH-$arch"
        if (-not (Test-Path $sourceDir)) { $sourceDir = $stagingDir }
        foreach ($required in 'install-sshd.ps1', 'sshd.exe') {
            if (-not (Test-Path (Join-Path $sourceDir $required))) {
                $listing = (Get-ChildItem -Recurse -Force $stagingDir |
                    Select-Object -ExpandProperty FullName) -join ', '
                throw "$required not found after extracting $($asset.name) to $stagingDir`: $listing"
            }
        }
        Get-ChildItem -Force $sourceDir | Move-Item -Destination $installDir -Force
        Remove-Item $stagingDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    # A leftover nested folder next to a working install is dead weight
    if ((Test-Path (Join-Path $installDir 'sshd.exe')) -and (Test-Path $nestedDir)) {
        Remove-Item $nestedDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    foreach ($required in 'install-sshd.ps1', 'sshd.exe') {
        if (-not (Test-Path (Join-Path $installDir $required))) {
            $listing = (Get-ChildItem -Force $installDir |
                Select-Object -ExpandProperty Name) -join ', '
            throw "$required not found in $installDir`: $listing"
        }
    }
    # The zip ships its own service registration script
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $installDir 'install-sshd.ps1')
    if ($LASTEXITCODE -ne 0) { throw "install-sshd.ps1 failed: exit code $LASTEXITCODE" }
    $sshdExe = Join-Path $installDir 'sshd.exe'
    Write-LogConsole 'setup-openssh-server' "OpenSSH server installed from official zip: $sshdExe"
}

if ($false) {
    # Kept for reference, not entered: the previous Windows capability
    # install. It works but downloads from Windows Update and took 332s on
    # a real machine, so the official zip above replaced it. Delete this
    # block once the zip path is proven on a fresh machine.
    if ($capability.State -ne 'Installed') {
        Write-LogConsole 'setup-openssh-server' "Installing OpenSSH server capability $($capability.Name) (downloads from Windows Update, can take several minutes)"
        $installStart = Get-Date
        # No Out-Null: Add-WindowsCapability shows its own progress bar, like the
        # curl --progress-bar downloads in the other setup modules
        Add-WindowsCapability -Online -Name $capability.Name | Out-Host
        Write-LogConsole 'setup-openssh-server' "OpenSSH server capability installed in $([int]((Get-Date) - $installStart).TotalSeconds)s"
    }
}

Set-Service sshd -StartupType Automatic
if ((Get-Service sshd).Status -ne 'Running') { Start-Service sshd }

# Re-query: installing the server above may create this rule, so the
# pre-install lookup is stale on a first install
$rule = Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue
if (-not $rule) {
    New-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -DisplayName 'OpenSSH Server (sshd)' `
        -Enabled True -Direction Inbound -Protocol TCP -Action Allow -LocalPort 22 | Out-Null
} elseif ($rule.Enabled -ne 'True') {
    Enable-NetFirewallRule -Name 'OpenSSH-Server-In-TCP'
}

if (-not $shellOk) {
    New-Item $shellKey -Force | Out-Null
    Set-ItemProperty -Path $shellKey -Name DefaultShell -Value $powerShell -Type String
}

if ($hasKeyConfig -and $fetched.Count -gt 0) {
    if (-not $keysOk -or -not $aclOk) {
        $kept = @($existing | Where-Object { $_ -notmatch $managedTagPattern })
        Write-KeyFile @($kept + $fetched)
        Write-LogConsole 'setup-openssh-server' "Registered $($fetched.Count) managed key(s)"
    }
} elseif ($hasKeyConfig) {
    Write-LogConsole 'setup-openssh-server' 'No keys available to register; existing managed keys left unchanged'
} else {
    Write-LogConsole 'setup-openssh-server' $noKeyNotice
}

$addresses = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
    Select-Object -ExpandProperty IPAddress)
Write-LogConsole 'setup-openssh-server' "OpenSSH server enabled (port 22): host=$env:COMPUTERNAME user=$($identity.Name) address=$($addresses -join ',')"
