# Setup the latest Visual Studio Code (x64). Shared by desktop, generic-windows and
# thinkpad-s2-2g. Elevated sessions get the machine-wide install (Program Files, all
# users); unelevated sessions get the per-user install (%LOCALAPPDATA%, no admin
# needed), so borrowed PCs without admin rights still work.

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# Installer logs go to the setup log folder (TEMP when run alone)
$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }

# Already installed (system or per-user install): VS Code keeps itself up to date.
# The file alone is not enough to skip; the bin folder must be on PATH as well,
# otherwise the code command does not work in a new terminal.
$code = "$env:ProgramFiles\Microsoft VS Code\Code.exe", "$env:LOCALAPPDATA\Programs\Microsoft VS Code\Code.exe" |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if ($code) {
    $binDir = Join-Path (Split-Path $code) 'bin'
    $onPath = @('Machine', 'User') | Where-Object {
        ([Environment]::GetEnvironmentVariable('Path', $_) -split ';' |
            ForEach-Object { $_.Trim().TrimEnd('\') }) -contains $binDir.TrimEnd('\')
    }
    if ($onPath) {
        Write-Host "VS Code is already installed and on PATH, skipped: $code"
        $global:SetupStepSkipped = $true
        return
    }
    $scope = if ($code -like "$env:ProgramFiles*") { 'Machine' } else { 'User' }
    try {
        $path = [Environment]::GetEnvironmentVariable('Path', $scope)
        if ($path -and -not $path.EndsWith(';')) { $path = "$path;" }
        [Environment]::SetEnvironmentVariable('Path', "$path$binDir", $scope)
        Write-Host "VS Code is installed; added $binDir to the $scope PATH (open a new terminal to use code)"
        return
    } catch {
        Write-Warning "VS Code is installed but $binDir could not be added to the $scope PATH: $($_.Exception.Message)"
        $global:SetupStepSkipped = $true
        return
    }
}

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
$isElevated = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

# win32-x64-user is the per-user installer, win32-x64 the machine-wide one
$url = if ($isElevated) { 'https://update.code.visualstudio.com/latest/win32-x64/stable' } else { 'https://update.code.visualstudio.com/latest/win32-x64-user/stable' }
$exe = "$env:TEMP\VSCodeSetup-x64.exe"
$expected = if ($isElevated) { "$env:ProgramFiles\Microsoft VS Code\Code.exe" } else { "$env:LOCALAPPDATA\Programs\Microsoft VS Code\Code.exe" }
$scope = if ($isElevated) { 'machine-wide' } else { 'per-user (no admin rights)' }
Write-Host "Downloading $(Split-Path $exe -Leaf) for $scope install"
& curl.exe -fL --progress-bar -o $exe $url
if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }

# Tasks: no launch after install, add to PATH, Explorer "Open with Code", file associations
$tasks = '!runcode,addtopath,addcontextmenufiles,addcontextmenufolders,associatewithfiles'
$p = Start-Process $exe -ArgumentList "/VERYSILENT /NORESTART /SUPPRESSMSGBOXES /MERGETASKS=$tasks /LOG=`"$logDir\vscode-install.log`"" -PassThru
if (-not $p.WaitForExit(600000)) {
    $p.Kill()
    throw "VS Code installer timed out after 10 minutes (log: $logDir\vscode-install.log)"
}
if ($p.ExitCode -ne 0) { throw "VS Code installer failed: exit code $($p.ExitCode)" }
if (-not (Test-Path $expected)) { throw "Code.exe not found after install: $expected" }
Write-Host "VS Code setup done ($scope): $expected"
