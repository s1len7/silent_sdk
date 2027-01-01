# GLaSSIST(HA 음성 위성 오버레이)를 desktop에 설치하고 ESPHome 모드로 설정한다.
# 3.14.0부터 ESPHome 모드에서 media_player 엔티티를 노출해 Assist Tools
# 알람 소리도 GLaSSIST가 직접 낸다.
# HA 쪽 등록(ESPHome 기기 추가, 파이프라인 지정)은 HA 화면에서 한 번 해야 한다.
# Telemetry: none (수집 없음). Ads: none. 업데이트 확인은 HA_UPDATE_CHECK=false로 끈다.
param(
    [string]$Version = '3.14.0',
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
$restartNeeded = $false

# exe 파일 버전을 [version]으로 읽는다. 비었거나 형식이 다르면 $null.
# '3.14' 같은 짧은 형식은 '3.14.0'으로 맞춰 비교한다.
function Get-ExeVersion([string]$Path) {
    try {
        $v = [version](Get-Item -LiteralPath $Path).VersionInfo.FileVersion
        $build = if ($v.Build -lt 0) { 0 } else { $v.Build }
        $revision = if ($v.Revision -lt 0) { 0 } else { $v.Revision }
        return [version]::new($v.Major, $v.Minor, $build, $revision)
    } catch { return $null }
}

# 앱을 사용자 세션에서 띄운다. SSH 세션 0에서 직접 실행하면 오버레이와
# 마이크가 사용자 화면과 분리되므로, 세션 0에서는 일회성 예약 작업(/it)으로
# 넘기고 작업은 지운다. 로그인한 사용자가 없으면 $false.
function Start-GLaSSIST {
    [CmdletBinding(SupportsShouldProcess)]
    [OutputType([bool])]
    param()
    if (-not $PSCmdlet.ShouldProcess('GLaSSIST', 'Start')) { return $false }
    if ((Get-Process -Id $PID).SessionId -ne 0) {
        Start-Process -FilePath $exePath
    } else {
        $explorer = Get-Process explorer -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $explorer) { return $false }
        $taskName = 'silent-sdk-glassist-restart'
        try {
            & schtasks /create /tn $taskName /tr "`"$exePath`"" /sc once /st 00:00 /it /f | Out-Null
            if ($LASTEXITCODE -ne 0) { return $false }
            & schtasks /run /tn $taskName | Out-Null
            if ($LASTEXITCODE -ne 0) { return $false }
        } finally {
            # 작업이 없을 때의 삭제 실패가 종료 오류로 번지지 않게 한다.
            $prevEap = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            & schtasks /delete /tn $taskName /f 2>&1 | Out-Null
            $ErrorActionPreference = $prevEap
        }
    }
    # 실제로 떴는지 프로세스로 확인하고 나서야 성공으로 본다.
    foreach ($i in 1..10) {
        Start-Sleep -Seconds 1
        $running = @(Get-Process -Name 'GLaSSIST' -ErrorAction SilentlyContinue |
            Where-Object { try { $_.Path -eq $exePath } catch { $false } })
        if ($running.Count -gt 0) { return $true }
    }
    return $false
}

# 1. 설치: 실행 파일이 없거나 설치된 버전이 목표보다 낮으면 공식 릴리스
#    설치 파일을 받아 조용히 설치(업그레이드)한다. 목표보다 높은 버전은
#    내리지 않는다.
$installedVersion = $null
if (Test-Path -LiteralPath $exePath) { $installedVersion = Get-ExeVersion $exePath }
$needsInstall = (-not $installedVersion) -or ($installedVersion -lt [version]$Version)
if ($needsInstall) {
    if ($CheckOnly) {
        $found = if ($installedVersion) { "$installedVersion" } else { 'none' }
        $missing += "GLaSSIST $Version not installed (found: $found)"
    } else {
        # 릴리스 태그는 3.14.0부터 v 접두사가 없고 그 전에는 있었다.
        $installerPath = Join-Path $env:TEMP "GLaSSIST-Setup-$Version.exe"
        $downloaded = $false
        $downloadError = $null
        foreach ($tag in @($Version, "v$Version")) {
            $installerUrl = "https://github.com/SmolinskiP/GLaSSIST/releases/download/$tag/GLaSSIST-Setup.exe"
            try {
                Write-LogConsole $module "Downloading GLaSSIST $Version installer"
                Invoke-WebRequest -Uri $installerUrl -OutFile $installerPath -UseBasicParsing -TimeoutSec 600
                $downloaded = $true
                break
            } catch {
                $downloadError = $_.Exception.Message
                Write-LogConsole $module "Download failed for tag $tag, trying next"
            }
        }
        if (-not $downloaded) { throw "GLaSSIST $Version installer download failed: $downloadError" }
        # 실행 중이면 파일 잠금을 피하려고 먼저 멈추고, 설정 적용이 끝난 뒤
        # Start-GLaSSIST로 사용자 세션에서 다시 띄운다.
        $running = @(Get-Process -Name 'GLaSSIST' -ErrorAction SilentlyContinue |
            Where-Object { try { $_.Path -eq $exePath } catch { $false } })
        foreach ($p in $running) {
            Write-LogConsole $module "Stopping running GLaSSIST (pid $($p.Id)) for upgrade"
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        }
        foreach ($p in $running) {
            try { Wait-Process -Id $p.Id -Timeout 10 -ErrorAction Stop } catch {
                if (Get-Process -Id $p.Id -ErrorAction SilentlyContinue) {
                    throw "GLaSSIST (pid $($p.Id)) did not stop; upgrade aborted"
                }
            }
        }
        if ($running.Count -gt 0) { $restartNeeded = $true }
        try {
            Write-LogConsole $module 'Installing GLaSSIST silently'
            $proc = Start-Process -FilePath $installerPath -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait -PassThru
            if ($proc.ExitCode -ne 0) { throw "GLaSSIST installer failed: exit code $($proc.ExitCode)" }
            if (-not (Test-Path -LiteralPath $exePath)) { throw "GLaSSIST.exe not found after install: $exePath" }
            $newVersion = Get-ExeVersion $exePath
            if (-not $newVersion -or $newVersion -lt [version]$Version) {
                throw "GLaSSIST version after install is $newVersion, expected $Version"
            }
            Write-LogConsole $module "GLaSSIST $newVersion installed"
        } catch {
            # 설치가 실패해도 원래 실행 중이던 앱은 다시 띄워 둔다.
            if ($restartNeeded -and (Test-Path -LiteralPath $exePath) -and (Start-GLaSSIST)) {
                Write-LogConsole $module 'GLaSSIST restarted after failed upgrade'
            }
            throw
        }
        $changed = $true
    }
}

# 2. 설정 보장: .env의 보장 키만 맞추고 나머지(토큰 등)는 그대로 둔다.
#    값은 로그에 찍지 않는다.
#    호출어 오탐·미탐 측정 중(2026-12-28): 감지 클립을 저장해 점수 분포를
#    모으고, VAD 임계값은 권장값 0.5로 올린다. 감지 임계값 0.5는 측정
#    결과가 나오면 그때 재검토한다.
$guaranteed = [ordered]@{
    CONNECTION_MODE              = 'esphome'
    DEVICE_NAME                  = 'GLaSSIST'
    ESPHOME_PORT                 = "$EsphomePort"
    ANIMATION_PORT               = "$AnimationPort"
    HA_WAKE_WORD_ENABLED         = 'true'
    HA_WAKE_WORD_MODELS          = $WakeWord
    HA_WAKE_WORD_THRESHOLD       = '0.5'
    HA_WAKE_WORD_VAD_THRESHOLD   = '0.5'
    HA_WAKE_WORD_SAVE_DETECTIONS = 'true'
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
$envChanged = $false
foreach ($key in $guaranteed.Keys) {
    if ($values[$key] -ne $guaranteed[$key]) {
        if ($CheckOnly) {
            $missing += "$key is not $($guaranteed[$key])"
        } else {
            $lines = @($lines | Where-Object { $_ -notmatch "^$key=" }) + "$key=$($guaranteed[$key])"
            $changed = $true
            $envChanged = $true
        }
    }
}
if ($envChanged -and -not $CheckOnly) {
    $envDir = Split-Path -Parent $envPath
    if (-not (Test-Path -LiteralPath $envDir)) { New-Item -ItemType Directory -Force $envDir | Out-Null }
    [IO.File]::WriteAllLines($envPath, $lines, (New-Object Text.UTF8Encoding($false)))
    Write-LogConsole $module 'GLaSSIST .env guaranteed keys applied'
    # 설정은 재시작해야 적용된다. 실행 중이면 멈추고 끝에서 다시 띄운다.
    $running = @(Get-Process -Name 'GLaSSIST' -ErrorAction SilentlyContinue |
        Where-Object { try { $_.Path -eq $exePath } catch { $false } })
    foreach ($p in $running) {
        Write-LogConsole $module "Stopping running GLaSSIST (pid $($p.Id)) to apply settings"
        Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
    }
    foreach ($p in $running) {
        try { Wait-Process -Id $p.Id -Timeout 10 -ErrorAction Stop } catch {
            if (Get-Process -Id $p.Id -ErrorAction SilentlyContinue) {
                throw "GLaSSIST (pid $($p.Id)) did not stop; settings applied but restart aborted"
            }
        }
    }
    if ($running.Count -gt 0) { $restartNeeded = $true }
}

# 멈춘 앱은 뒤 단계(방화벽·자동 시작) 예외와 무관하게 먼저 다시 띄운다.
if ($restartNeeded -and -not $CheckOnly) {
    if (Start-GLaSSIST) {
        Write-LogConsole $module 'GLaSSIST restarted in the user session'
    } else {
        Write-LogConsole $module 'GLaSSIST was running; restart it in the user session to apply the changes'
    }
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
