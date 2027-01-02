# Setup the latest Cursor IDE (official per-user installer). Run as admin is not required.
# Telemetry: Cursor telemetry is an in-app account setting with no installer switch; not changed here.
# Flow: read the newest Windows x64 user build from the download page -> silent Inno Setup install -> verify Cursor.exe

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
$pathVerifyLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-path-verify.ps1' }
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-cursor' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# Installer log goes to the setup log folder (TEMP when run alone); Inno Setup writes it with /LOG
$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }

# Already installed per-user: Cursor updates itself. The file alone is not
# enough to skip; the bin folder must be on the user PATH for the cursor command.
$cursor = "$env:LOCALAPPDATA\Programs\cursor\Cursor.exe"
if (Test-Path $cursor) {
    $binDir = "$env:LOCALAPPDATA\Programs\cursor\resources\app\bin"
    $onPath = ([Environment]::GetEnvironmentVariable('Path', 'User') -split ';' |
        ForEach-Object { $_.Trim().TrimEnd('\') }) -contains $binDir.TrimEnd('\')
    if ($onPath -or -not (Test-Path $binDir)) {
        Write-LogConsole 'setup-cursor' "Cursor is already installed, skipped: $cursor"
        $global:SetupStepSkipped = $true
        return
    }
    $path = [Environment]::GetEnvironmentVariable('Path', 'User')
    if ($path -and -not $path.EndsWith(';')) { $path = "$path;" }
    [Environment]::SetEnvironmentVariable('Path', "$path$binDir", 'User')
    Test-FreshCommandPath 'cursor'
    Write-LogConsole 'setup-cursor' "Cursor is installed; added $binDir to the User PATH (open a new terminal to use cursor)"
    return
}

# The download page lists the newest release first and its links carry a major.minor version,
# which the update endpoint maps to the newest patch (3.27 -> 3.27.22)
$page = Invoke-WebRequest -Uri 'https://cursor.com/download' -UseBasicParsing -TimeoutSec 60
$version = ([regex]::Match($page.Content, 'win32-x64-user/cursor/([0-9.]+)')).Groups[1].Value
if (-not $version) { throw 'Could not find the Cursor download link on https://cursor.com/download' }
$url = "https://api2.cursor.sh/updates/download/golden/win32-x64-user/cursor/$version"
$exe = "$env:TEMP\CursorUserSetup-x64.exe"
Write-LogConsole 'setup-cursor' "Downloading $(Split-Path $exe -Leaf)"
& curl.exe -fL --progress-bar -o $exe $url
if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }

# Inno Setup: silent, no restart. No /TASKS: the installer task names are not documented
$p = Wait-ProcessWithHeartbeat -FilePath $exe -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG=`"$logDir\cursor-install.log`"" -Label 'installing Cursor'
if ($p.ExitCode -notin 0, 3010) { throw "Cursor installer failed: exit code $($p.ExitCode)" }
if (-not (Test-Path $cursor)) { throw "Cursor.exe not found after install: $cursor" }
Write-LogConsole 'setup-cursor' "Cursor $version setup done: $cursor"
