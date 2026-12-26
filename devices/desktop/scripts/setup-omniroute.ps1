# OmniRoute를 Docker Compose로 실행한다. 전체 셋업(setup.ps1) 마지막 단계이며 단독 실행도 된다.
# Telemetry(텔레메트리): 컨테이너 환경변수와 문서에서 opt-out 설정을 찾지 못함 (2026-12-25 확인).
# 요청 텔레메트리는 로컬 지표로 보이나 대시보드 설정은 미확인이다.

# 상태 줄은 silent-log로 보낸다. 단독 실행이면 여기서 불러오고, 없으면 Write-Host로 대체한다.
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
$module = 'setup-omniroute'
$composeDir = Join-Path $PSScriptRoot '..\docker\omniroute'
$envPath = Join-Path $composeDir '.env'
. (Join-Path $PSScriptRoot '..\..\_shared\lib-env-file.ps1')
$expectedDigest = 'sha256:8ec985a2da33731839d8c19810cc19736aee9907ef3869800e167918c090aded'
$requiredKeys = @(
    'JWT_SECRET', 'API_KEY_SECRET', 'STORAGE_ENCRYPTION_KEY',
    'STORAGE_ENCRYPTION_KEY_VERSION', 'MACHINE_ID_SALT',
    'OMNIROUTE_WS_BRIDGE_SECRET', 'INITIAL_PASSWORD', 'REQUIRE_API_KEY',
    'PORT', 'HOSTNAME', 'DATA_DIR', 'NODE_ENV'
)

# Docker가 없거나 엔진에 닿지 못하면 건너뛴다 (setup-docker 먼저 실행).
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-LogConsole $module 'Docker CLI not found, skipped (run setup-docker first)'
    $global:SetupStepSkipped = $true
    return
}
try { docker info --format '{{.ServerVersion}}' *> $null; $infoExit = $LASTEXITCODE } catch { $infoExit = 1 }
if ($infoExit -ne 0) {
    Write-LogConsole $module 'Docker engine not reachable, skipped (start Docker Desktop first)'
    $global:SetupStepSkipped = $true
    return
}

# 실제 비밀값 파일이 없거나 자리표시자가 남아 있으면 건너뛴다. 비밀값은 만들지 않고 값도 출력하지 않는다.
if (Initialize-EnvFile -EnvFile $envPath) {
    Write-LogConsole $module "Created $envPath from .env.example, skipped (fill in real values, then run this step again)"
    $global:SetupStepSkipped = $true
    return
}
$envValues = @{}
foreach ($line in Get-Content -LiteralPath $envPath) {
    if ($line -match '^([A-Za-z_][A-Za-z0-9_]*)=(.*)$') { $envValues[$matches[1]] = $matches[2] }
}
$missingKeys = @($requiredKeys | Where-Object {
    -not $envValues.ContainsKey($_) -or [string]::IsNullOrWhiteSpace($envValues[$_]) -or $envValues[$_] -like 'change-me*'
})
if ($missingKeys.Count -gt 0) {
    Write-LogConsole $module ".env is missing required values, skipped: $($missingKeys -join ', ')"
    $global:SetupStepSkipped = $true
    return
}
if ($envValues['REQUIRE_API_KEY'] -ne 'true') {
    throw 'REQUIRE_API_KEY must be true'
}
# compose의 포트·볼륨 경로와 묶인 값은 고정값과 같아야 한다.
$fixedValues = @{ PORT = '20128'; HOSTNAME = '0.0.0.0'; DATA_DIR = '/app/data'; NODE_ENV = 'production' }
foreach ($key in $fixedValues.Keys) {
    if ($envValues[$key] -ne $fixedValues[$key]) {
        throw "$key must be $($fixedValues[$key]) to match docker-compose.yml"
    }
}

function Test-OmniRouteHealthy {
    try { $status = docker inspect omniroute --format '{{.State.Status}}' 2>$null } catch { return $false }
    if ($LASTEXITCODE -ne 0 -or $status -ne 'running') { return $false }
    try { $health = docker inspect omniroute --format '{{if .State.Health}}{{.State.Health.Status}}{{end}}' 2>$null } catch { $health = $null }
    if ($health -and $health -ne 'healthy') { return $false }
    try {
        $response = Invoke-WebRequest -Uri 'http://127.0.0.1:20128/' -UseBasicParsing -TimeoutSec 10
        return ($response.StatusCode -eq 200)
    } catch {
        return $false
    }
}

# 이미 정상 실행 중이고 이미지·포트·compose 설정 해시가 같으면 건너뛴다.
# .env나 compose가 바뀌면 해시가 달라져 아래에서 재생성된다.
try { $image = docker inspect omniroute --format '{{.Config.Image}}' 2>$null } catch { $image = $null }
try { $portBinding = docker port omniroute 20128/tcp 2>$null } catch { $portBinding = $null }
try { $labels = docker inspect omniroute --format '{{json .Config.Labels}}' 2>$null } catch { $labels = $null }
$configHash = $null
Push-Location $composeDir
try {
    $hashLine = docker compose config --hash omniroute 2>$null
    if ($LASTEXITCODE -eq 0 -and $hashLine -match '([0-9a-f]{64})') { $configHash = $matches[1] }
} catch { $configHash = $null } finally { Pop-Location }
if ((Test-OmniRouteHealthy) -and $image -like "*$expectedDigest*" -and $portBinding -like '127.0.0.1:20128*' -and
    $configHash -and $labels -like "*`"com.docker.compose.config-hash`":`"$configHash`"*") {
    Write-LogConsole $module 'OmniRoute is already running and healthy, skipped'
    $global:SetupStepSkipped = $true
    return
}

# 외부 볼륨은 compose가 만들지 않으므로 없으면 먼저 만든다. 기존 데이터는 그대로 쓴다.
try { docker volume inspect omniroute-data *> $null; $volumeExit = $LASTEXITCODE } catch { $volumeExit = 1 }
if ($volumeExit -ne 0) {
    docker volume create omniroute-data | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Creating volume omniroute-data failed' }
    Write-LogConsole $module 'Created volume omniroute-data'
}

# compose 관리가 아닌 기존 컨테이너가 이름을 차지하면 제거한다. 데이터 볼륨은 유지된다.
if ($labels -and $labels -notlike '*"com.docker.compose.project":"omniroute"*') {
    try { $mounts = docker inspect omniroute --format '{{json .Mounts}}' 2>$null } catch { $mounts = $null }
    if ($mounts -and $mounts -notlike '*"Name":"omniroute-data"*') {
        throw 'Existing omniroute container uses a different volume; check its data before removing it'
    }
    Write-LogConsole $module 'Removing unmanaged omniroute container (volume data is kept)'
    docker rm -f omniroute | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Removing unmanaged omniroute container failed' }
}

Write-LogConsole $module 'Starting OmniRoute with Docker Compose'
Push-Location $composeDir
try {
    docker compose up -d
    if ($LASTEXITCODE -ne 0) { throw "docker compose up failed: exit code $LASTEXITCODE" }
} finally {
    Pop-Location
}

# healthy가 될 때까지 최대 120초 기다린다.
$deadline = (Get-Date).AddSeconds(120)
while ((Get-Date) -lt $deadline) {
    try { $state = docker inspect omniroute --format '{{.State.Status}}' 2>$null } catch { $state = $null }
    if ($state -in 'exited', 'dead') {
        throw 'OmniRoute container exited during startup; check: docker logs --tail 50 omniroute'
    }
    if (Test-OmniRouteHealthy) {
        Write-LogConsole $module 'OmniRoute is running and healthy at http://127.0.0.1:20128'
        return
    }
    Start-Sleep -Seconds 5
}
throw 'OmniRoute did not become healthy within 120 seconds; check: docker logs --tail 50 omniroute'
