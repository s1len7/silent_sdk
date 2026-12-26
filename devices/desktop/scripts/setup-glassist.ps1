# GLaSSIST(HA 음성 위성 오버레이)를 desktop에 설치하고 ESPHome 모드로 설정한다.
# 음성·오버레이는 GLaSSIST가 맡고, 알람 소리는 WSL 플레이어
# (setup-linux-voice-assistant.ps1)가 맡는다. GLaSSIST는 media_player 엔티티를
# 노출하지 않아 Assist Tools 알람 소리를 직접 낼 수 없기 때문이다.
# HA 쪽 등록(ESPHome 기기 추가, 파이프라인 지정)은 HA 화면에서 한 번 해야 한다.
# Telemetry: none (수집 없음). Ads: none. 업데이트 확인은 HA_UPDATE_CHECK=false로 끈다.
param(
    [string]$Version = '3.13.0',
    [int]$EsphomePort = 6054,
    [int]$AnimationPort = 8766,
    [string]$WakeWord = 'ok_nabu',
    [switch]$CheckOnly
)

if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
$module = 'setup-glassist'
$installDir = Join-Path $env:LOCALAPPDATA 'GLaSSIST'
$exePath = Join-Path $installDir 'GLaSSIST.exe'
$envPath = Join-Path $installDir '_internal\.env'
$changed = $false
$missing = @()

# 1. 설치: 실행 파일이 없으면 공식 릴리스 설치 파일을 받아 조용히 설치한다.
if (-not (Test-Path -LiteralPath $exePath)) {
    if ($CheckOnly) {
        $missing += "exe not found: $exePath"
    } else {
        $installerUrl = "https://github.com/SmolinskiP/GLaSSIST/releases/download/v$Version/GLaSSIST-Setup.exe"
        $installerPath = Join-Path $env:TEMP "GLaSSIST-Setup-$Version.exe"
        Write-LogConsole $module "Downloading GLaSSIST $Version installer"
        Invoke-WebRequest -Uri $installerUrl -OutFile $installerPath -UseBasicParsing
        Write-LogConsole $module 'Installing GLaSSIST silently'
        $proc = Start-Process -FilePath $installerPath -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait -PassThru
        if ($proc.ExitCode -ne 0) { throw "GLaSSIST installer failed: exit code $($proc.ExitCode)" }
        if (-not (Test-Path -LiteralPath $exePath)) { throw "GLaSSIST.exe not found after install: $exePath" }
        $changed = $true
    }
}

# 2. 설정 보장: .env의 보장 키만 맞추고 나머지(토큰 등)는 그대로 둔다.
#    값은 로그에 찍지 않는다.
$guaranteed = [ordered]@{
    CONNECTION_MODE              = 'esphome'
    DEVICE_NAME                  = 'GLaSSIST'
    ESPHOME_PORT                 = "$EsphomePort"
    ANIMATION_PORT               = "$AnimationPort"
    HA_WAKE_WORD_ENABLED         = 'true'
    HA_WAKE_WORD_MODELS          = $WakeWord
    HA_WAKE_WORD_SAVE_DETECTIONS = 'false'
    HA_ANIMATIONS_ENABLED        = 'true'
    HA_RESPONSE_TEXT_ENABLED     = 'true'
    HA_UPDATE_CHECK              = 'false'
}
$lines = @()
if (Test-Path -LiteralPath $envPath) { $lines = @(Get-Content -LiteralPath $envPath -Encoding UTF8) }
$values = @{}
foreach ($line in $lines) {
    if ($line -match '^([A-Za-z_][A-Za-z0-9_]*)=(.*)$') { $values[$matches[1]] = $matches[2] }
}
foreach ($key in $guaranteed.Keys) {
    if ($values[$key] -ne $guaranteed[$key]) {
        if ($CheckOnly) {
            $missing += "$key is not $($guaranteed[$key])"
        } else {
            $lines = @($lines | Where-Object { $_ -notmatch "^$key=" }) + "$key=$($guaranteed[$key])"
            $changed = $true
        }
    }
}
if ($changed -and -not $CheckOnly) {
    $envDir = Split-Path -Parent $envPath
    if (-not (Test-Path -LiteralPath $envDir)) { New-Item -ItemType Directory -Force $envDir | Out-Null }
    [IO.File]::WriteAllLines($envPath, $lines, (New-Object Text.UTF8Encoding($false)))
    Write-LogConsole $module 'GLaSSIST .env guaranteed keys applied (restart GLaSSIST to apply)'
}

# 3. 방화벽: HA(NAS)가 ESPHome 포트로 접속할 수 있게 인바운드 규칙을 보장한다.
#    네트워크가 Public으로 잡힐 수 있어 프로필은 Any로 둔다. 관리자 권한이
#    없으면 경고만 남기고 계속한다.
$ruleName = "GLaSSIST ESPHome $EsphomePort"
$rule = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
if (-not $rule) {
    if ($CheckOnly) {
        $missing += "firewall rule not found: $ruleName"
    } else {
        try {
            New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Action Allow `
                -Protocol TCP -LocalPort $EsphomePort -Profile Any | Out-Null
            Write-LogConsole $module "Firewall rule '$ruleName' added"
            $changed = $true
        } catch {
            Write-LogConsole $module "Firewall rule '$ruleName' not added (admin required?): $($_.Exception.Message)"
        }
    }
}

# 4. 로그인 자동 시작: HKCU Run에 실행 파일 경로를 보장한다.
$runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$runValue = (Get-ItemProperty -Path $runKey -Name 'GLaSSIST' -ErrorAction SilentlyContinue).GLaSSIST
if ($runValue -ne $exePath) {
    if ($CheckOnly) {
        $missing += 'HKCU Run GLaSSIST entry differs'
    } else {
        Set-ItemProperty -Path $runKey -Name 'GLaSSIST' -Value $exePath
        Write-LogConsole $module 'HKCU Run autostart entry applied'
        $changed = $true
    }
}

if ($CheckOnly) {
    if ($missing.Count -eq 0) {
        Write-LogConsole $module "GLaSSIST $Version configured (ESPHome $EsphomePort, animation $AnimationPort, wake word $WakeWord), skipped"
        $global:SetupStepSkipped = $true
    } else {
        Write-LogConsole $module "GLaSSIST check: $($missing -join '; ')"
    }
} elseif (-not $changed) {
    Write-LogConsole $module "GLaSSIST is already installed and configured, skipped (ESPHome $EsphomePort)"
    $global:SetupStepSkipped = $true
} else {
    Write-LogConsole $module "GLaSSIST installed and configured at $installDir (ESPHome $EsphomePort, wake word $WakeWord)"
}
