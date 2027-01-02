# reverse-api-engineer(rae) 설치: API 없는 웹사이트를 탐색해 타입 있는
# API 클라이언트 코드를 만드는 도구. uv tool로 설치하고, 설정 템플릿
# (tools/reverse-api-engineer/config.example.json)의 보장값을 데이터 폴더 설정에
# 반영한다. 데이터 폴더는 저장소 밖 기본 위치(~/.reverse-api)만 쓴다.
# 기록(HAR)과 생성 클라이언트 .env에 쿠키·토큰이 평문으로 남으므로
# 공개 저장소인 silent_sdk 안에 데이터 폴더를 만들지 않는다.
# 문서: https://github.com/kalil0321/reverse-api-engineer
# Telemetry: 자체 코드에 텔레메트리·분석 전송이 없음을 2026-12-29 격리
# 실측으로 확인했다(외부 주소는 문서·예시 수준). 끌 설정이 없어 확인
# 사유만 남긴다. 모델 호출은 설정한 에이전트(OpenCode 무료 경로)가 한다.

# 상태 줄은 silent-log로 출력한다(진입점이 불러 두며, 단독 실행 시 여기서
# 불러오고, 없으면 Write-Host로 대체한다)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
$pathVerifyLib = Join-Path $PSScriptRoot '..\..\..\tools\shared\lib-path-verify.ps1'
if (Test-Path -LiteralPath $pathVerifyLib) { . $pathVerifyLib }
else { function Test-FreshCommandPath([string]$Command) { Write-LogConsole 'setup-reverse-api-engineer' "PATH verification skipped: $pathVerifyLib not found" } }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# 버전 고정: 0.x라 동작이 바뀔 수 있어 실측한 버전만 보장한다
$raeVersion = '0.20.0'
$raePackage = "reverse-api-engineer==$raeVersion"
$templatePath = Join-Path $PSScriptRoot '..\..\..\tools\reverse-api-engineer\config.example.json'
$dataDir = Join-Path $env:USERPROFILE '.reverse-api'
$configPath = Join-Path $dataDir 'config.json'

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null
. (Join-Path $PSScriptRoot 'lib-addon.ps1')

# uv tool 명령과 uv 자체는 ~/.local/bin에 들어간다. WinGet Links도 세션
# PATH에 남겨 winget으로 깐 uv를 찾을 수 있게 한다
foreach ($dir in "$env:USERPROFILE\.local\bin", "$env:LOCALAPPDATA\Microsoft\WinGet\Links") {
    if ((Test-Path $dir) -and (($env:Path -split ';') -notcontains $dir)) { $env:Path = "$dir;$env:Path" }
}

function Get-RaeVersion {
    param([string]$Path)
    if (-not $Path) { return $null }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { $output = (& $Path --version 2>$null) -join ' ' } catch { return $null }
    finally { $ErrorActionPreference = $previous }
    if ($output -match '(\d+\.\d+\.\d+)') { return $Matches[1] }
    return $null
}

# 보장값: 템플릿의 키가 실제 설정에 같은 값으로 있어야 한다. 다른 키는
# 사용자가 바꾼 값을 그대로 둔다
function Get-GuaranteedConfig {
    if (-not (Test-Path -LiteralPath $templatePath)) { throw "config template not found: $templatePath" }
    return ([IO.File]::ReadAllText($templatePath, [Text.Encoding]::UTF8) | ConvertFrom-Json)
}

function Test-ConfigGuaranteed {
    param($Guaranteed)
    if (-not (Test-Path -LiteralPath $configPath)) { return $false }
    try {
        $current = [IO.File]::ReadAllText($configPath, [Text.Encoding]::UTF8) | ConvertFrom-Json
    } catch { return $false }
    foreach ($prop in $Guaranteed.PSObject.Properties) {
        $actual = $current.PSObject.Properties[$prop.Name]
        if (-not $actual -or $actual.Value.GetType() -ne $prop.Value.GetType() -or $actual.Value -cne $prop.Value) { return $false }
    }
    return $true
}

function Set-ConfigGuaranteed {
    [CmdletBinding(SupportsShouldProcess)]
    param($Guaranteed)
    New-Item -ItemType Directory -Force $dataDir | Out-Null
    $current = $null
    if (Test-Path -LiteralPath $configPath) {
        try { $current = [IO.File]::ReadAllText($configPath, [Text.Encoding]::UTF8) | ConvertFrom-Json } catch { $current = $null }
        if (-not ($current -is [PSCustomObject])) {
            # 깨진 설정은 사용자 키가 들어 있을 수 있어 지우지 않고 백업한다
            $backupPath = "$configPath.bak-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
            Copy-Item -LiteralPath $configPath -Destination $backupPath
            Write-LogConsole 'setup-reverse-api-engineer' "WARN: existing config is not a JSON object; backed up to $backupPath and regenerated"
            $current = New-Object PSObject
        }
    } else {
        $current = New-Object PSObject
    }
    foreach ($prop in $Guaranteed.PSObject.Properties) {
        $current | Add-Member -NotePropertyName $prop.Name -NotePropertyValue $prop.Value -Force
    }
    $json = $current | ConvertTo-Json -Depth 10
    [IO.File]::WriteAllText($configPath, $json + "`n", (New-Object Text.UTF8Encoding($false)))
    Write-LogConsole 'setup-reverse-api-engineer' "Guaranteed config written: $configPath (sdk=opencode, hide_credentials=true)"
}


# 에이전트 스킬도 함께 설치한다: npx skills add kalil0321/reverse-api-engineer
# 프로젝트 범위(저장소 .agents/skills, 커밋 대상)에 넣으면 OpenCode·Kilo 등이 읽는다.
# Telemetry: npx skills 설치기는 익명 사용 데이터를 보내므로 DISABLE_TELEMETRY와
# DO_NOT_TRACK으로 끈다(find-skills 모듈과 같은 방식).
function Install-RaeSkill {
    $repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..\')).Path
    $skillFile = Join-Path $repoRoot '.agents\skills\reverse-api-engineer\SKILL.md'
    if (Test-Path -LiteralPath $skillFile) {
        Write-LogConsole 'setup-reverse-api-engineer' "reverse-api-engineer skill is already installed, skipped: $skillFile"
        return $true
    }
    $npx = (Get-Command npx.cmd -ErrorAction SilentlyContinue).Source
    if (-not $npx) {
        Write-LogConsole 'setup-reverse-api-engineer' 'WARN: npx not found; skill install skipped (nodejs step)'
        return $false
    }
    $env:DISABLE_TELEMETRY = '1'
    $env:DO_NOT_TRACK = '1'
    Write-LogConsole 'setup-reverse-api-engineer' 'Installing reverse-api-engineer skill (npx skills add kalil0321/reverse-api-engineer, project scope)'
    $skillLog = Join-Path $logDir 'reverse-api-engineer-skill-install.log'
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        Push-Location $repoRoot
        & $npx --yes skills add kalil0321/reverse-api-engineer -a '*' -y 2>&1 | Tee-Object -FilePath $skillLog
    } finally { Pop-Location; $ErrorActionPreference = $previous }
    if ($LASTEXITCODE -ne 0) {
        Write-LogConsole 'setup-reverse-api-engineer' "WARN: skill install failed: exit code $LASTEXITCODE (log: $skillLog)"
        return $false
    }
    if (-not (Test-Path -LiteralPath $skillFile)) {
        Write-LogConsole 'setup-reverse-api-engineer' "WARN: skill not found after install: $skillFile (log: $skillLog)"
        return $false
    }
    Write-LogConsole 'setup-reverse-api-engineer' "reverse-api-engineer skill installed: $skillFile"
    return $true
}

# 실제 탐색에는 Node.js/npx와 Chrome이 필요하다. 앞 단계(nodejs, chrome)가
# 설치하므로 여기서는 없을 때 경고만 남기고 설치 자체는 막지 않는다
function Write-PrereqWarning {
    if (-not (Get-Command npx.cmd -ErrorAction SilentlyContinue)) {
        Write-LogConsole 'setup-reverse-api-engineer' 'WARN: npx not found; agent mode needs Node.js/npx (nodejs step)'
    }
    $chromePaths = @(
        "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
        "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
        "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
    )
    if (-not ($chromePaths | Where-Object { Test-Path -LiteralPath $_ })) {
        Write-LogConsole 'setup-reverse-api-engineer' 'WARN: Chrome not found; browsing modes need Chrome (chrome step)'
    }
}

# 사용자 PATH에 uv tool bin이 없으면 새 터미널에서 명령을 못 찾는다
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
$toolBin = "$env:USERPROFILE\.local\bin"
$pathChanged = $false
if (($userPath -split ';') -notcontains $toolBin) {
    [Environment]::SetEnvironmentVariable('Path', "$toolBin;$userPath", 'User')
    Write-LogConsole 'setup-reverse-api-engineer' "Added $toolBin to the user PATH (applies to new terminals)"
    $pathChanged = $true
}

# RAE_HOME이 저장소 안을 가리키면 직접 실행 시 기록·.env가 저장소에 쌓인다
$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..'))
foreach ($scope in 'User', 'Process') {
    $raeHome = [Environment]::GetEnvironmentVariable('RAE_HOME', $scope)
    if ($raeHome -and [IO.Path]::GetFullPath($raeHome).StartsWith($repoRoot, [StringComparison]::OrdinalIgnoreCase)) {
        Write-LogConsole 'setup-reverse-api-engineer' "WARN: RAE_HOME ($scope) points inside the repository: $raeHome (recordings and .env would land in the public repo; use tools\reverse-api-engineer\rae.ps1 or unset it)"
    }
}

$guaranteed = Get-GuaranteedConfig
$raePath = (Get-Command reverse-api-engineer.exe -ErrorAction SilentlyContinue).Source
$installedVersion = Get-RaeVersion $raePath
$configOk = Test-ConfigGuaranteed $guaranteed
if ($raePath -and $installedVersion -eq $raeVersion -and $configOk -and -not $pathChanged) {
    Write-LogConsole 'setup-reverse-api-engineer' "reverse-api-engineer $raeVersion is already installed and configured, skipped: $raePath"
    $global:SetupStepSkipped = $true
    Test-FreshCommandPath 'reverse-api-engineer'
    Write-PrereqWarning
    $null = Install-RaeSkill
    return
}

if (-not $raePath -or $installedVersion -ne $raeVersion) {
    $uv = (Get-Command uv.exe -ErrorAction SilentlyContinue).Source
    if (-not $uv) {
        # uv가 아직 없으면 공식 standalone installer로 ~/.local/bin에 깐다.
        # 사용자 PATH도 installer가 추가한다(새 터미널부터 적용)
        Write-LogConsole 'setup-reverse-api-engineer' 'Installing uv (official standalone installer, ~/.local/bin)'
        $uvLog = Join-Path $logDir 'uv-install.log'
        $installer = Join-Path $env:TEMP 'uv-install.ps1'
        & curl.exe -fL --progress-bar -o $installer 'https://astral.sh/uv/install.ps1'
        if ($LASTEXITCODE -ne 0) { throw "Downloading the uv installer failed: exit code $LASTEXITCODE" }
        $previous = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $installer 2>&1 | Tee-Object -FilePath $uvLog
        } finally {
            $ErrorActionPreference = $previous
        }
        if ($LASTEXITCODE -ne 0) { throw "uv standalone installer failed: exit code $LASTEXITCODE (log: $uvLog)" }
        if (($env:Path -split ';') -notcontains $toolBin) { $env:Path = "$toolBin;$env:Path" }
        $uv = (Get-Command uv.exe -ErrorAction SilentlyContinue).Source
        if (-not $uv) { throw "uv not found after install: $toolBin\uv.exe" }
        $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
        if (($userPath -split ';') -notcontains $toolBin) {
            [Environment]::SetEnvironmentVariable('Path', "$toolBin;$userPath", 'User')
            Write-LogConsole 'setup-reverse-api-engineer' "Added $toolBin to the user PATH (applies to new terminals)"
        }
    }
    Write-LogConsole 'setup-reverse-api-engineer' "Installing reverse-api-engineer $raeVersion (uv tool, $raePackage)"
    $installLog = Join-Path $logDir 'reverse-api-engineer-install.log'
    $code = Invoke-Logged $uv @('tool', 'install', '--force', $raePackage) $installLog
    if ($code -ne 0) { throw "uv tool install $raePackage failed: exit code $code (log: $installLog)" }
    $raePath = (Get-Command reverse-api-engineer.exe -ErrorAction SilentlyContinue).Source
    if (-not $raePath) { throw "reverse-api-engineer not found after install (uv tool bin: $toolBin)" }
    $installedVersion = Get-RaeVersion $raePath
    if ($installedVersion -ne $raeVersion) {
        throw "reverse-api-engineer version is '$installedVersion', expected $raeVersion"
    }
}

if (-not (Test-ConfigGuaranteed $guaranteed)) {
    Set-ConfigGuaranteed $guaranteed
}
if ($pathChanged) { Test-FreshCommandPath 'reverse-api-engineer' }

Write-PrereqWarning
$null = Install-RaeSkill
Write-LogConsole 'setup-reverse-api-engineer' "reverse-api-engineer $installedVersion setup done: $raePath"
Write-Host 'Use: reverse-api-engineer agent --headless -u <url> -p "<what you want>" (or tools\reverse-api-engineer\rae.ps1)'
Write-Host "Note: recordings and generated .env files keep real cookies/tokens in $dataDir; run 'reverse-api-engineer purge' when done"
