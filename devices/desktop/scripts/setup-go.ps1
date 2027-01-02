# Go 1.22 이상 설치. m11 등 Go 기반 도구를 Windows에서 빌드·테스트할 때 씀.
# 관리자 세션은 go.dev 공식 MSI로 시스템 전체 설치(C:\Program Files\Go)하고,
# 비관리자 세션은 공식 windows-amd64 zip을 %LOCALAPPDATA%\Programs\Go에 설치해
# 사용자 PATH에만 등록함.
# 어느 범위로든 이미 설치돼 있으면 중복 설치하지 않고 PATH만 점검·보완함.
# 문서: https://go.dev/dl/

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
$pathVerifyLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-path-verify.ps1' }
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-go' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$isElevated = (New-Object Security.Principal.WindowsPrincipal($identity)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$UserScope = -not $isElevated
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
Write-Host "Environment: $($os.ProductName) build $($os.CurrentBuild), admin session: $isElevated, install scope: $(if ($UserScope) { 'per-user' } else { 'machine-wide' })"
New-Item -ItemType Directory -Force $logDir | Out-Null

$machineDir = "$env:ProgramFiles\Go"
$userDir = "$env:LOCALAPPDATA\Programs\Go"
$installDir = if ($UserScope) { $userDir } else { $machineDir }
$minVersion = [version]'1.22.0'

function Get-GoVersion {
    param([string]$Dir)
    $exe = Join-Path $Dir 'bin\go.exe'
    if (-not (Test-Path -LiteralPath $exe)) { return $null }
    try {
        $text = ((& $exe version) -join '').Trim()
        if ($LASTEXITCODE -ne 0 -or $text -notmatch 'go(\d+\.\d+(?:\.\d+)?)') { return $null }
        $vText = $Matches[1]
        if ($vText -match '^\d+\.\d+$') { $vText = "$vText.0" }
        return [version]$vText
    } catch {
        Write-Verbose "go.exe exists but does not run in ${Dir}: $($_.Exception.Message)"
        return $null
    }
}

function Test-PathEntry {
    param([string]$Scope, [string]$Dir)
    $entries = @([Environment]::GetEnvironmentVariable('Path', $Scope) -split ';' |
        ForEach-Object { $_.Trim().TrimEnd('\') } | Where-Object { $_ })
    return $entries -contains $Dir.TrimEnd('\')
}

function Add-PathEntry {
    param([string]$Scope, [string]$Dir)
    if (Test-PathEntry -Scope $Scope -Dir $Dir) { return $false }
    $path = [Environment]::GetEnvironmentVariable('Path', $Scope)
    if ($path -and -not $path.EndsWith(';')) { $path = "$path;" }
    try {
        [Environment]::SetEnvironmentVariable('Path', "$path$Dir", $Scope)
        Test-FreshCommandPath 'go'
    } catch {
        throw "Could not add $Dir to the $Scope PATH: $($_.Exception.Message)"
    }
    Write-LogConsole 'setup-go' "Added $Dir to the $Scope PATH (open a new terminal to use it)"
    return $true
}

function Repair-GoPath {
    param([string]$Dir)
    $changed = $false
    $binDir = Join-Path $Dir 'bin'
    $scope = if ($Dir -eq $machineDir -and $isElevated) { 'Machine' } else { 'User' }
    if (-not (Test-PathEntry -Scope 'Machine' -Dir $binDir) -and
        -not (Test-PathEntry -Scope 'User' -Dir $binDir)) {
        if (Add-PathEntry -Scope $scope -Dir $binDir) { $changed = $true }
    }
    return $changed
}

function Add-SessionPath {
    param([string]$Dir)
    if (($env:Path -split ';') -notcontains $Dir) { $env:Path = "$Dir;$env:Path" }
}

$candidates = if ($UserScope) { @($userDir, $machineDir) } else { @($machineDir, $userDir) }
foreach ($dir in $candidates) {
    $found = Get-GoVersion -Dir $dir
    if ($found -and $found -ge $minVersion) {
        Add-SessionPath -Dir (Join-Path $dir 'bin')
        if (-not (Repair-GoPath -Dir $dir)) {
            Write-LogConsole 'setup-go' "Go $found is already installed, skipped: $dir"
            $global:SetupStepSkipped = $true
            return
        }
        Write-LogConsole 'setup-go' "Go $found is already installed; PATH repaired: $dir"
        return
    }
}

$releases = Invoke-RestMethod 'https://go.dev/dl/?mode=json' -UseBasicParsing -TimeoutSec 30
$stable = $releases | Where-Object { $_.stable } | Select-Object -First 1
if (-not $stable) { throw 'No stable Go release found from go.dev/dl/?mode=json' }

$targetKind = if ($UserScope) { 'archive' } else { 'installer' }
$file = $stable.files | Where-Object { $_.os -eq 'windows' -and $_.arch -eq 'amd64' -and $_.kind -eq $targetKind } | Select-Object -First 1
if (-not $file) { throw "No windows/amd64 $targetKind found for $($stable.version)" }

$url = "https://go.dev/dl/$($file.filename)"
$downloadPath = Join-Path $env:TEMP $file.filename
Write-LogConsole 'setup-go' "Downloading $($file.filename) from $url"
& curl.exe -fL --progress-bar -o $downloadPath $url
if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }

if ($UserScope) {
    $extract = Join-Path $env:TEMP 'go-extract'
    Remove-Item $extract -Recurse -Force -ErrorAction SilentlyContinue
    Write-LogConsole 'setup-go' "Extracting $($file.filename)..."
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $job = Start-Job -ScriptBlock { Expand-Archive -LiteralPath $using:downloadPath -DestinationPath $using:extract -Force }
    while ($job.State -eq 'Running') {
        Start-Sleep -Seconds 3
        Write-Host ("  still extracting... ({0}s elapsed)" -f [int]$sw.Elapsed.TotalSeconds)
    }
    Receive-Job $job -ErrorAction Stop | Out-Null
    Remove-Job $job -Force
    Write-LogConsole 'setup-go' ("  extracted in {0}s" -f [int]$sw.Elapsed.TotalSeconds)
    $inner = Join-Path $extract 'go'
    if (-not (Test-Path -LiteralPath (Join-Path $inner 'bin\go.exe'))) { throw "go.exe not found in $downloadPath" }
    Remove-Item $installDir -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force (Split-Path $installDir) | Out-Null
    Move-Item -LiteralPath $inner -Destination $installDir
    Remove-Item $extract, $downloadPath -Recurse -Force -ErrorAction SilentlyContinue
} else {
    $installLog = Join-Path $logDir 'go-install.log'
    Write-LogConsole 'setup-go' "Installing $($stable.version) silently with msiexec (log: $installLog)"
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $p = Start-Process msiexec.exe -ArgumentList "/i `"$downloadPath`" /qn /norestart /l*v `"$installLog`"" -PassThru
    while (-not $p.HasExited) {
        Start-Sleep -Seconds 5
        Write-Host ("  still installing... ({0}s elapsed)" -f [int]$sw.Elapsed.TotalSeconds)
    }
    Write-LogConsole 'setup-go' ("  installer exited ({0}) in {1}s" -f $p.ExitCode, [int]$sw.Elapsed.TotalSeconds)
    if ($p.ExitCode -eq 3010) {
        Write-Warning 'Go installer requested a restart (exit code 3010); continuing without restart'
    } elseif ($p.ExitCode -ne 0) {
        throw "Go MSI install failed: exit code $($p.ExitCode) (log: $installLog)"
    }
    Remove-Item $downloadPath -Force -ErrorAction SilentlyContinue
}

$installedVersion = Get-GoVersion -Dir $installDir
if (-not $installedVersion) { throw "go.exe not found or not runnable after install (expected: $installDir\bin\go.exe)" }
if ($installedVersion -lt $minVersion) { throw "Go $minVersion or newer is required, found $installedVersion" }
Add-SessionPath -Dir (Join-Path $installDir 'bin')
[void](Repair-GoPath -Dir $installDir)
Write-LogConsole 'setup-go' "Go $installedVersion setup done: $installDir (open a new terminal to use go)"
