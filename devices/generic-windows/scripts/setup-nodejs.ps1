# Node.js 22 이상 설치. Bitwarden CLI와 npm 기반 에이전트·애드온이 씀.
# Windows 공통 스크립트라 desktop, generic-windows, thinkpad-s2-2g,
# titan-s260이 npm이 필요한 단계보다 먼저 실행함.
# 관리자 세션은 nodejs.org 공식 MSI로 시스템 전체 설치하고, 비관리자
# 세션은 공식 win-x64 zip을 %LOCALAPPDATA%\Programs\nodejs에 설치해
# 사용자 PATH에만 등록함 (관리자 권한 없는 빌려쓰는 PC도 동작).
# 어느 범위로든 이미 설치돼 있으면 중복 설치하지 않음. 예를 들어
# 사용자 범위로 설치한 장비를 관리자 세션으로 다시 실행해도 건너뜀.
# 문서: https://nodejs.org/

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
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-nodejs' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# 설치 로그는 전체 셋업 로그 폴더에 남기고, 단독 실행이면 TEMP에 남김
$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$isElevated = (New-Object Security.Principal.WindowsPrincipal($identity)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$UserScope = -not $isElevated
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
Write-Host "Environment: $($os.ProductName) build $($os.CurrentBuild), admin session: $isElevated, install scope: $(if ($UserScope) { 'per-user' } else { 'machine-wide' })"
New-Item -ItemType Directory -Force $logDir | Out-Null
$machineDir = "$env:ProgramFiles\nodejs"
$userDir = "$env:LOCALAPPDATA\Programs\nodejs"
$installDir = if ($UserScope) { $userDir } else { $machineDir }
$npmBin = "$env:APPDATA\npm"
$minMajor = 22

# 설치된 Node.js 버전을 [version]으로 돌려줌. 없거나 실행이 안 되면 $null
function Get-NodeVersion {
    param([string]$Dir)
    $exe = "$Dir\node.exe"
    if (-not (Test-Path $exe)) { return $null }
    try {
        $text = ((& $exe --version) -join '').Trim().TrimStart('v')
        if ($LASTEXITCODE -ne 0) { return $null }
        return [version]$text
    } catch {
        Write-Verbose "node.exe exists but does not run in ${Dir}: $($_.Exception.Message)"
        return $null
    }
}

# 실제로 쓸 수 있는 설치인지 확인함: 버전이 충분하고 npm·npx가 실행됨.
# 쓸 수 있으면 버전을, 아니면 $null을 돌려줌
function Test-NodeReady {
    param([string]$Dir)
    $version = Get-NodeVersion -Dir $Dir
    if (-not $version -or $version.Major -lt $minMajor) { return $null }
    if (-not (Test-Path "$Dir\npm.cmd") -or -not (Test-Path "$Dir\npx.cmd")) { return $null }
    try {
        $npmVersion = ((& "$Dir\npm.cmd" --version) -join '').Trim()
    } catch {
        Write-Verbose "npm.cmd exists but does not run in ${Dir}: $($_.Exception.Message)"
        return $null
    }
    if ($LASTEXITCODE -ne 0 -or -not $npmVersion) { return $null }
    return $version
}

function Test-PathEntry {
    param([string]$Scope, [string]$Dir)
    $entries = @([Environment]::GetEnvironmentVariable('Path', $Scope) -split ';' |
        ForEach-Object { $_.Trim().TrimEnd('\') } | Where-Object { $_ })
    return $entries -contains $Dir.TrimEnd('\')
}

# 빠진 PATH 항목을 넣고, 바뀐 게 있으면 $true를 돌려줌.
# 이미 켜진 프로그램은 옛 PATH를 그대로 쓰므로 새 터미널이 필요하고,
# 이 단계보다 먼저 켜진 프로그램(예: VS Code)은 다시 켜야 함
function Add-PathEntry {
    param([string]$Scope, [string]$Dir)
    if (Test-PathEntry -Scope $Scope -Dir $Dir) { return $false }
    $path = [Environment]::GetEnvironmentVariable('Path', $Scope)
    if ($path -and -not $path.EndsWith(';')) { $path = "$path;" }
    try {
        [Environment]::SetEnvironmentVariable('Path', "$path$Dir", $Scope)
        Test-FreshCommandPath 'node'
    } catch {
        throw "Could not add $Dir to the $Scope PATH: $($_.Exception.Message)"
    }
    Write-LogConsole 'setup-nodejs' "Added $Dir to the $Scope PATH (open a new terminal to use it)"
    return $true
}

# Node.js 폴더와 npm 전역 bin이 PATH에 있게 함. 바뀐 게 있으면 $true.
# 시스템 전체 설치 폴더는 관리자 세션에서만 Machine PATH에 넣을 수 있어,
# 그 외에는 User PATH에 넣어 이 계정에서 쓰게 함
function Repair-NodePath {
    param([string]$Dir)
    $changed = $false
    $scope = if ($Dir -eq $machineDir -and $isElevated) { 'Machine' } else { 'User' }
    if (-not (Test-PathEntry -Scope 'Machine' -Dir $Dir) -and
        -not (Test-PathEntry -Scope 'User' -Dir $Dir)) {
        if (Add-PathEntry -Scope $scope -Dir $Dir) { $changed = $true }
    }
    # npm -g로 설치한 명령은 npm 전역 bin에 생기는데 기본 PATH에 없음
    if (-not (Test-PathEntry -Scope 'Machine' -Dir $npmBin) -and
        -not (Test-PathEntry -Scope 'User' -Dir $npmBin)) {
        if (Add-PathEntry -Scope 'User' -Dir $npmBin) { $changed = $true }
    }
    return $changed
}

# 이 세션에서도 node·npm을 쓰게 함 (새 설치는 새 프로세스의 PATH만 바꿈)
function Add-SessionPath {
    param([string]$Dir)
    if (($env:Path -split ';') -notcontains $Dir) { $env:Path = "$Dir;$env:Path" }
}
Add-SessionPath -Dir $npmBin
Add-SessionPath -Dir $installDir

# 어느 범위로든 쓸 수 있게 설치돼 있으면 그 설치를 그대로 씀.
# 이번 세션 범위 폴더를 먼저 보고, 다른 범위 폴더도 봄
$candidates = if ($UserScope) { @($userDir, $machineDir) } else { @($machineDir, $userDir) }
$existingDir = $null
$version = $null
foreach ($dir in $candidates) {
    $found = Test-NodeReady -Dir $dir
    if ($found) {
        $existingDir = $dir
        $version = $found
        break
    }
}
if ($existingDir) {
    Add-SessionPath -Dir $existingDir
    if (-not (Repair-NodePath -Dir $existingDir)) {
        Write-LogConsole 'setup-nodejs' "Node.js $version is already installed, skipped: $existingDir"
        $global:SetupStepSkipped = $true
        return
    }
    Write-LogConsole 'setup-nodejs' "Node.js $version is already installed; PATH repaired: $existingDir"
    return
}

# 비관리자 세션에서 시스템 전체 설치가 오래된 채 남아 있으면, 새 터미널에서는
# Machine PATH가 먼저라 그쪽 node가 사용자 범위 설치를 가릴 수 있음
if ($UserScope -and (Test-Path "$machineDir\node.exe")) {
    Write-Warning "Machine-wide Node.js at $machineDir is missing, too old, or broken and may shadow the per-user install in new terminals. Rerun as admin to upgrade it."
}

# 최신 LTS를 고름. zip과 MSI가 같은 버전을 쓰게 함
$fileKind = if ($UserScope) { 'win-x64-zip' } else { 'win-x64-msi' }
$index = Invoke-RestMethod 'https://nodejs.org/dist/index.json' -UseBasicParsing -TimeoutSec 30
$release = $index | Where-Object { $_.lts -and $_.files -contains $fileKind } | Select-Object -First 1
if (-not $release) { throw "no Node.js LTS release with $fileKind found" }

if ($UserScope) {
    # 사용자 범위 zip 설치 (MSI 설치 프로그램은 관리자 권한이 필요함)
    Write-LogConsole 'setup-nodejs' "Node.js $($release.version): user-level zip install ($installDir)"
    $url = "https://nodejs.org/dist/$($release.version)/node-$($release.version)-win-x64.zip"
    $zip = "$env:TEMP\node-$($release.version)-win-x64.zip"
    $extract = "$env:TEMP\node-extract"
    Write-LogConsole 'setup-nodejs' "Downloading $(Split-Path $zip -Leaf)"
    & curl.exe -fL --progress-bar -o $zip $url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
    Remove-Item $extract -Recurse -Force -ErrorAction SilentlyContinue
    Expand-ArchiveWithHeartbeat -LiteralPath $zip -DestinationPath $extract -Force
    $inner = "$extract\node-$($release.version)-win-x64"
    if (-not (Test-Path "$inner\node.exe")) { throw "node.exe not found in $zip" }
    Remove-Item $installDir -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force (Split-Path $installDir) | Out-Null
    Move-Item $inner $installDir
    Remove-Item $extract, $zip -Recurse -Force -ErrorAction SilentlyContinue
} else {
    # 시스템 전체 MSI 설치. 공식 배포 방식이라 winget을 거치지 않음
    $url = "https://nodejs.org/dist/$($release.version)/node-$($release.version)-x64.msi"
    $msi = "$env:TEMP\node-$($release.version)-x64.msi"
    Write-LogConsole 'setup-nodejs' "Downloading $(Split-Path $msi -Leaf) for machine-wide install ($installDir)"
    & curl.exe -fL --progress-bar -o $msi $url
    if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }
    $installLog = Join-Path $logDir 'nodejs-install.log'
    Write-LogConsole 'setup-nodejs' "Installing Node.js $($release.version) silently with msiexec (log: $installLog)"
    $p = Wait-ProcessWithHeartbeat -FilePath 'msiexec.exe' -ArgumentList "/i `"$msi`" /qn /norestart /l*v `"$installLog`"" -Label 'installing Node.js'
    # 3010: 설치는 됐고 재시작이 필요함. 재시작 없이 계속 진행함
    if ($p.ExitCode -eq 3010) {
        Write-Warning 'Node.js installer requested a restart (exit code 3010); continuing without restart'
    } elseif ($p.ExitCode -ne 0) {
        throw "Node.js MSI install failed: exit code $($p.ExitCode) (log: $installLog)"
    }
    Remove-Item $msi -Force -ErrorAction SilentlyContinue
}

$version = Get-NodeVersion -Dir $installDir
if (-not $version) { throw "node.exe not found or not runnable after install (expected: $installDir\node.exe)" }
if ($version.Major -lt $minMajor) { throw "Node.js $minMajor or newer is required, found $version" }
foreach ($name in 'npm.cmd', 'npx.cmd') {
    if (-not (Test-Path "$installDir\$name")) { throw "$name not found after install (expected: $installDir\$name)" }
}
$npmVersion = ((& "$installDir\npm.cmd" --version) -join '').Trim()
if ($LASTEXITCODE -ne 0 -or -not $npmVersion) { throw 'npm --version failed after install' }
[void](Repair-NodePath -Dir $installDir)
Write-LogConsole 'setup-nodejs' "Node.js $version setup done: $installDir (npm $npmVersion; open a new terminal to use node/npm)"
