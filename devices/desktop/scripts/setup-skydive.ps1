# Windows Skydive(컴퓨터 제어 MCP)를 desktop에 설치하고 Tailscale 바인딩 설정을 보장한다.
# 전체 셋업(setup.ps1) 단계이며 단독 실행도 된다. 로그온 자동 시작(Run 키)을 보장한다.
# 앱을 켜면 저장된 설정으로 서버가 시작되고, Esc로 멈출 수 있다.
# Telemetry(텔레메트리): 전송 설정은 확인되지 않았고 활동 로그는 로컬에만 남는다 (README 확인).

$installDir = Join-Path $HOME 'Skydive'
$exePath = Join-Path $installDir 'Windows-Skydive.exe'
$settingsDir = Join-Path $env:LOCALAPPDATA 'Windows-Skydive'
$settingsPath = Join-Path $settingsDir 'settings.json'

if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
$module = 'setup-skydive'
# 실기 검증한 릴리스로 고정한다. 갱신할 때는 버전과 해시를 함께 바꾼다.
$version = 'v0.2.3'
$expectedHash = '27D7CB33D4289CBE9A891CC3BBDABBC1DFC54A1E7D11B567EE499E10B3198864'
$downloadUrl = "https://github.com/DollarAkshay/Windows-Skydive/releases/download/$version/Windows-Skydive.exe"
$port = 8766
$changed = $false

# 1. exe 설치 (해시가 맞으면 SKIP)
$exeOk = (Test-Path -LiteralPath $exePath) -and
    ((Get-FileHash -LiteralPath $exePath -Algorithm SHA256).Hash -eq $expectedHash)
if (-not $exeOk) {
    New-Item -ItemType Directory -Force $installDir | Out-Null
    $tmpExe = Join-Path $installDir 'Windows-Skydive.exe.download'
    Invoke-WebRequest -UseBasicParsing -Uri $downloadUrl -OutFile $tmpExe -TimeoutSec 600
    $hash = (Get-FileHash -LiteralPath $tmpExe -Algorithm SHA256).Hash
    if ($hash -ne $expectedHash) {
        Remove-Item -LiteralPath $tmpExe -Force
        throw "Skydive download hash mismatch: $hash"
    }
    Move-Item -LiteralPath $tmpExe -Destination $exePath -Force
    $changed = $true
}

# 2. Tailscale 바인딩 설정 보장 (어댑터 GUID는 장비마다 달라 실행 시점에 조회)
$adapter = Get-NetAdapter -Name 'Tailscale' -ErrorAction SilentlyContinue
if (-not $adapter) {
    Write-LogConsole $module 'Tailscale adapter not found, binding settings skipped'
    $global:SetupStepSkipped = $true
    return
}
$desired = [ordered]@{
    network     = $adapter.InterfaceGuid
    port        = $port
    retention   = 30
    toast_corner = 'bottom_left'
    toast_size  = 125
    toast_ms    = 2000
}
$current = $null
if (Test-Path -LiteralPath $settingsPath) {
    try { $current = Get-Content -Raw -LiteralPath $settingsPath | ConvertFrom-Json } catch { $current = $null }
}
$settingsOk = $current -and $current.network -eq $desired.network -and $current.port -eq $desired.port
if (-not $settingsOk) {
    New-Item -ItemType Directory -Force $settingsDir | Out-Null
    $merged = [ordered]@{}
    if ($current) {
        foreach ($prop in $current.PSObject.Properties) { $merged[$prop.Name] = $prop.Value }
    }
    foreach ($key in $desired.Keys) {
        if (-not $merged.Contains($key)) { $merged[$key] = $desired[$key] }
    }
    $merged.network = $desired.network
    $merged.port = $desired.port
    ($merged | ConvertTo-Json -Compress) | Set-Content -LiteralPath $settingsPath -Encoding UTF8
    $changed = $true
}

# 3. 로그온 자동 시작 보장 (HKCU Run 키, Autoruns Logon 탭에 보인다)
$runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$runValue = "`"$exePath`""
$currentRun = (Get-ItemProperty -Path $runKey -Name 'WindowsSkydive' -ErrorAction SilentlyContinue).WindowsSkydive
if ($currentRun -ne $runValue) {
    Set-ItemProperty -Path $runKey -Name 'WindowsSkydive' -Value $runValue
    $changed = $true
}

if ($changed) {
    Write-LogConsole $module "Windows Skydive $version installed at $installDir (Tailscale binding port $port; start the app to serve)"
} else {
    Write-LogConsole $module 'Windows Skydive is already installed and configured, skipped'
    $global:SetupStepSkipped = $true
}
