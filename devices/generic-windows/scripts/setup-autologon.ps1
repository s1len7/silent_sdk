# Set up automatic logon for the currently signed-in account with Sysinternals Autologon. Run as admin.
# Local accounts: the password is asked in the console and verified before
# Autologon runs. Microsoft accounts: the Autologon window is opened in the
# interactive session and the user types the password there (verified on
# 550xda, 2026-12-27). This module never stores the password.
# Autologon stores the password encrypted as an LSA secret, not as plain text in the registry.
# Uses Sysinternals Suite when installed; otherwise downloads the official
# Autologon zip and checks its signature.
# Telemetry: Autologon is a single-purpose Microsoft tool with no
# telemetry or data-sharing setting to turn off.
# Ads: Autologon shows no ads, so there are no ads to turn off.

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
. (Join-Path $repoRoot 'tools\shared\lib-autostart.ps1')

$winlogon = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon'

# Quote one command-line argument by the Windows rules, so quotes and backslashes in the password survive
function ConvertTo-Argument([string]$value) {
    '"' + (($value -replace '(\\*)"', '$1$1\"') -replace '(\\+)$', '$1$1') + '"'
}

# Console user (DOMAIN\user); falls back to the account running this script
$account = (Get-CimInstance Win32_ComputerSystem).UserName
if (-not $account) { $account = "$env:USERDOMAIN\$env:USERNAME" }
$domain, $user = $account -split '\\', 2

$localUser = Get-LocalUser -Name $user -ErrorAction SilentlyContinue
$isLocal = ($domain -eq $env:COMPUTERNAME -and $localUser -and $localUser.PrincipalSource -eq 'Local')

# Already enabled for this account (Microsoft accounts store a different
# DefaultUserName form, so any enabled state counts for them)
$current = Get-ItemProperty $winlogon -ErrorAction SilentlyContinue
if ($current.AutoAdminLogon -eq '1' -and (-not $isLocal -or ($current.DefaultUserName -eq $user -and $current.DefaultDomainName -eq $domain))) {
    Write-LogConsole 'setup-autologon' "Autologon is already enabled for $account, skipped"
    $global:SetupStepSkipped = $true
    return
}

# Local accounts take the console path below. Anything else (Microsoft
# account) takes the Autologon window path: the password is typed there.
$exeName = if ([Environment]::Is64BitOperatingSystem) { 'Autologon64.exe' } else { 'Autologon.exe' }
$exe = Join-Path "$env:ProgramFiles\Sysinternals" $exeName
if (-not (Test-Path $exe)) {
    $exe = Join-Path $HOME "Desktop\$exeName"
    if (-not (Test-Path $exe)) {
        $zip = Join-Path $env:TEMP 'AutoLogon.zip'
        Invoke-WebRequest 'https://download.sysinternals.com/files/AutoLogon.zip' -OutFile $zip -TimeoutSec 300
        $dir = Join-Path $env:TEMP 'AutoLogon'
        Expand-Archive $zip -DestinationPath $dir -Force
        Copy-Item (Join-Path $dir $exeName) $exe -Force
    }
    $signature = (Get-AuthenticodeSignature $exe).Status
    if ($signature -ne 'Valid') { throw "Autologon signature is not valid: $signature" }
}

if (-not $isLocal) {
    # Open the window in the interactive session; over SSH there is none,
    # so a one-off scheduled task in the logon session does the launch.
    Register-AutostartTask -TaskName 'silent-run-autologon' -Execute $exe `
        -Trigger None -LogonType Interactive -RunLevel Highest
    Start-ScheduledTask -TaskName 'silent-run-autologon'
    Write-LogConsole 'setup-autologon' 'Autologon window opened; enter the password and click Enable'
    return
}

# Empty-password account logs on without autologon; do not prompt on reruns
if (-not $localUser.PasswordRequired) {
    Write-LogConsole 'setup-autologon' "Account has no password, autologon skipped"
    $global:SetupStepSkipped = $true
    return
}

if (-not [Environment]::UserInteractive) {
    Write-Warning "No console to ask for the password, autologon skipped"
    $global:SetupStepSkipped = $true
    return
}

# Autologon does not verify the password, so check it here to avoid a failing logon at boot
Add-Type -AssemblyName System.DirectoryServices.AccountManagement
$context = New-Object System.DirectoryServices.AccountManagement.PrincipalContext('Machine')
$password = $null
for ($i = 1; $i -le 3; $i++) {
    $secure = Read-Host "Password for $account (Enter to skip autologon)" -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }

    if (-not $plain) {
        Write-LogConsole 'setup-autologon' "No password entered, autologon skipped"
        $context.Dispose()
        $global:SetupStepSkipped = $true
        return
    }
    if ($context.ValidateCredentials($user, $plain)) { $password = $plain; break }
    Write-LogConsole 'setup-autologon' "Wrong password ($i/3)"
}
$context.Dispose()
if (-not $password) { throw "Wrong password 3 times, autologon not set" }

# Autologon is a GUI tool: if it waits on a dialog, stop it after 30 seconds and check the registry instead
$arguments = '/accepteula', (ConvertTo-Argument $user), (ConvertTo-Argument $domain), (ConvertTo-Argument $password)
$process = Start-Process $exe -ArgumentList $arguments -PassThru
$arguments = $null
$password = $null
if (-not $process.WaitForExit(30000)) {
    $process.Kill()
    Write-Warning "Autologon did not exit within 30 seconds and was stopped"
}

$result = Get-ItemProperty $winlogon
if ($result.AutoAdminLogon -ne '1' -or $result.DefaultUserName -ne $user) {
    throw "Autologon was not enabled (AutoAdminLogon=$($result.AutoAdminLogon), DefaultUserName=$($result.DefaultUserName))"
}
Write-LogConsole 'setup-autologon' "Autologon enabled for $account (applies from the next boot; hold Shift at boot to bypass)"
