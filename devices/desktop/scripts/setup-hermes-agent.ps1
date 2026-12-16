# Setup Hermes Agent (official installer, hermesagent.com).
# Installs to %LOCALAPPDATA%\hermes and puts the hermes command on the user PATH.
# -NonInteractive skips the setup wizard; -NoGatewayService skips the login
# background service. No model or account is configured here; run
# 'hermes setup' on first use to connect a model.
# Docs: https://hermesagent.com

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-agent-rules.ps1')

# The installer's target folder, in this session too (a fresh install only updates PATH for new processes)
$hermesBin = Join-Path $env:LOCALAPPDATA 'hermes\bin'
if (($env:Path -split ';') -notcontains $hermesBin) { $env:Path = "$hermesBin;$env:Path" }

function Get-HermesPath {
    $command = Get-Command hermes -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    foreach ($name in 'hermes.exe', 'hermes.cmd', 'hermes.bat') {
        $candidate = Join-Path $hermesBin $name
        if (Test-Path $candidate) { return $candidate }
    }
    return $null
}

function Add-HermesBinToUserPath {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (($userPath -split ';') -notcontains $hermesBin) {
        if ($userPath -and -not $userPath.EndsWith(';')) { $userPath = "$userPath;" }
        [Environment]::SetEnvironmentVariable('Path', "$userPath$hermesBin", 'User')
        Write-Host "Added $hermesBin to the user PATH"
    }
}

# Installed with admin rights, the binaries can end up owned by Administrators with
# no access for the regular user, who then gets "Access is denied" in a normal terminal
function Grant-HermesUserAccess {
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().User.Translate([Security.Principal.NTAccount]).Value
    $changed = $false
    foreach ($file in Get-ChildItem $hermesBin -Filter '*.exe' -ErrorAction SilentlyContinue) {
        $acl = Get-Acl $file.FullName
        $hasAccess = $acl.Access | Where-Object { $_.IdentityReference.ToString() -eq $user }
        if (-not $hasAccess) {
            & icacls $file.FullName /grant "$env:USERNAME`:F" /Q | Out-Null
            if ($LASTEXITCODE -ne 0) { throw "Failed to grant $env:USERNAME access to $($file.FullName). Rerun this step as admin" }
            Write-Host "Granted $env:USERNAME access to $($file.FullName)"
            $changed = $true
        }
    }
    return $changed
}

function Test-HermesVersion([string]$hermesPath) {
    $version = ((& $hermesPath --version) -join ' ').Trim()
    if ($LASTEXITCODE -ne 0) { throw "hermes --version failed: exit code $LASTEXITCODE" }
    if (-not $version) { throw 'hermes --version returned no version. Reinstall Hermes Agent' }
    return $version
}

$hermesPath = Get-HermesPath
$userPathHasBin = (([Environment]::GetEnvironmentVariable('Path', 'User') -split ';') -contains $hermesBin)
$accessChanged = if ($hermesPath) { Grant-HermesUserAccess } else { $false }

# Already installed, the user PATH has the folder and the user can run it
if ($hermesPath -and $userPathHasBin -and -not $accessChanged) {
    Write-Host "Hermes Agent is already installed, skipped: $hermesPath"
    if (-not (Invoke-AgentRules 'Hermes Agent')) { $global:SetupStepSkipped = $true }
    return
}

# Binary exists but the user PATH or the access grant was missing: fix only that part
if ($hermesPath -and (-not $userPathHasBin -or $accessChanged)) {
    Add-HermesBinToUserPath
    $version = Test-HermesVersion $hermesPath
    Write-Host "Hermes Agent setup done: $version ($hermesPath)"
    Write-Host "Run 'hermes' in a new terminal"
    [void](Invoke-AgentRules 'Hermes Agent')
    return
}

Write-Host 'Installing Hermes Agent (official installer, non-interactive)'
$installer = Join-Path $env:TEMP 'hermes-install.ps1'
Invoke-WebRequest 'https://hermesagent.com/install.ps1' -OutFile $installer -UseBasicParsing
$installLog = Join-Path $logDir 'hermes-agent-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & powershell -NoProfile -ExecutionPolicy Bypass -File $installer -NonInteractive -NoGatewayService 2>&1 |
        Tee-Object -FilePath $installLog
    $installExit = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $previous
}
if ($installExit -ne 0) { throw "Hermes Agent installer failed: exit code $installExit (log: $installLog)" }

$hermesPath = Get-HermesPath
if (-not $hermesPath) { throw "hermes not found after install (expected in $hermesBin)" }

# The installer adds the folder to the user PATH itself; add it here when that step was skipped or failed
Add-HermesBinToUserPath
[void](Grant-HermesUserAccess)
$version = Test-HermesVersion $hermesPath

Write-Host "Hermes Agent setup done: $version ($hermesPath)"
Write-Host "Run 'hermes setup' once to connect a model, then 'hermes' in a new terminal in a project folder"
Write-Host 'Update: hermes update'
[void](Invoke-AgentRules 'Hermes Agent')
