# Setup the latest Visual Studio Code (x64). Shared by desktop, generic-windows and
# thinkpad-s2-2g. Elevated sessions get the machine-wide install (Program Files, all
# users); unelevated sessions get the per-user install (%LOCALAPPDATA%, no admin
# needed), so borrowed PCs without admin rights still work.

$ErrorActionPreference = 'Stop'
$pathVerifyLib = Join-Path $PSScriptRoot '..\..\_shared\lib-path-verify.ps1'
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-Host "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# Installer logs go to the setup log folder (TEMP when run alone)
$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
Write-Host 'Checking VS Code installation...'


# Remove Explorer context menu entries (Open with Code). -LiteralPath is required:
# the * key is a real registry key name, and wildcard expansion hangs for minutes.
foreach ($k in 'Registry::HKEY_CLASSES_ROOT\*\shell\VSCode','Registry::HKEY_CLASSES_ROOT\Directory\shell\VSCode','Registry::HKEY_CLASSES_ROOT\Directory\Background\shell\VSCode') {
    if (Test-Path -LiteralPath $k) { Remove-Item -LiteralPath $k -Recurse -Force -ErrorAction SilentlyContinue; Write-Host "Removed Explorer menu: $k" }
}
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
        Test-FreshCommandPath 'code'
        Write-Host "VS Code is installed; added $binDir to the $scope PATH (open a new terminal to use code)"
        return
    } catch {
        Write-Warning "VS Code is installed but $binDir could not be added to the $scope PATH: $($_.Exception.Message)"
        $global:SetupStepSkipped = $true
        return
    }
}


# win32-x64-user is the per-user installer, win32-x64 the machine-wide one
$url = 'https://update.code.visualstudio.com/latest/win32-x64-user/stable'  # always per-user
$exe = "$env:TEMP\VSCodeSetup-x64.exe"
$expected = "$env:LOCALAPPDATA\Programs\Microsoft VS Code\Code.exe"  # always per-user
$scope = 'per-user'
Write-Host "Downloading $(Split-Path $exe -Leaf) for $scope install"
& curl.exe -fL --progress-bar --connect-timeout 30 --max-time 600 -o $exe $url
if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }

# Tasks: no launch after install, add to PATH, Explorer "Open with Code", file associations
$tasks = '!runcode,addtopath,!addcontextmenufiles,!addcontextmenufolders,associatewithfiles'
Write-Host 'Installing VS Code (per-user, usually under 2 minutes)...'
$p = Start-Process $exe -ArgumentList "/VERYSILENT /NORESTART /SUPPRESSMSGBOXES /MERGETASKS=$tasks /LOG=`"$logDir\vscode-install.log`"" -PassThru
$waited = 0
while (-not $p.WaitForExit(15000)) {
    $waited += 15
    Write-Host "  VS Code installer running... ${waited}s elapsed"
    if ($waited -ge 600) {
        $p.Kill()
        throw "VS Code installer timed out after 10 minutes (log: $logDir\vscode-install.log)"
    }
}
if ($p.ExitCode -ne 0) { throw "VS Code installer failed: exit code $($p.ExitCode)" }
if (-not (Test-Path $expected)) { throw "Code.exe not found after install: $expected" }
foreach ($k in 'Registry::HKEY_CLASSES_ROOT\*\shell\VSCode','Registry::HKEY_CLASSES_ROOT\Directory\shell\VSCode','Registry::HKEY_CLASSES_ROOT\Directory\Background\shell\VSCode') {
    if (Test-Path -LiteralPath $k) { Remove-Item -LiteralPath $k -Recurse -Force -ErrorAction SilentlyContinue }
}
Write-Host "VS Code setup done ($scope): $expected"
