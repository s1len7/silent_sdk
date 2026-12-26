# WSL Linux Voice Assistant를 알람 소리 플레이어로 유지한다.
# GLaSSIST(setup-glassist.ps1)가 media_player 엔티티를 노출하지 않아, Assist
# Tools 알람 소리는 이 위성의 media_player로 재생한다. 음성 대화는 GLaSSIST가
# 맡으므로 이 위성은 플레이어 역할만 한다.
# HA 쪽 등록(ESPHome 기기, Assist Tools 플레이어 지정)은 HA 화면에서 한 번 해야 한다.
# Telemetry: none (수집 없음). Ads: none.
param(
    [string]$Distro = 'Ubuntu-24.04',
    [int]$Port = 6053,
    [string]$ClientName = 'desktop',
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
$module = 'setup-linux-voice-assistant'
$repoUrl = 'https://github.com/OHF-Voice/linux-voice-assistant.git'
$changed = $false
$missing = @()

function Invoke-WslBash {
    param([string]$Script)
    $output = & wsl.exe --distribution $Distro --exec bash -lc $Script
    return @{ Output = @($output); ExitCode = $LASTEXITCODE }
}

# 1. WSL 배포판 확인: 없으면 건너뛴다.
$distroList = (& wsl.exe --list --quiet) -replace "`0", ''
if ($distroList -notcontains $Distro) {
    Write-LogConsole $module "WSL distro $Distro not found, skipped"
    $global:SetupStepSkipped = $true
    return
}

# 2. 소스·설정 보장: ~/linux-voice-assistant에 clone하고, WSLg PulseAudio
#    .env와 /mnt/wslg 마운트 override를 보장한다.
$probe = Invoke-WslBash -Script 'test -d $HOME/linux-voice-assistant/.git && echo present || echo absent'
if ($probe.Output -notcontains 'present') {
    if ($CheckOnly) {
        $missing += 'linux-voice-assistant clone not found in WSL'
    } else {
        Write-LogConsole $module 'Cloning linux-voice-assistant into WSL home'
        $clone = Invoke-WslBash -Script "git clone $repoUrl `$HOME/linux-voice-assistant"
        if ($clone.ExitCode -ne 0) { throw "git clone failed in WSL: exit code $($clone.ExitCode)" }
        $changed = $true
    }
}

$envLines = @(
    "CLIENT_NAME=$ClientName"
    'LVA_PULSE_SERVER=unix:/mnt/wslg/PulseServer'
    'LVA_XDG_RUNTIME_DIR=/mnt/wslg/runtime-dir'
    'LVA_PULSE_COOKIE=/mnt/wslg/runtime-dir/pulse/cookie'
)
$overrideLines = @(
    'services:'
    '  linux-voice-assistant:'
    '    volumes:'
    '      - /mnt/wslg:/mnt/wslg'
)
if (-not $CheckOnly) {
    $envText = ($envLines -join "`n") + "`n"
    $overrideText = ($overrideLines -join "`n") + "`n"
    $writeScript = @"
cd `$HOME/linux-voice-assistant || exit 1
changed=0
printf '%s' '$envText' > .env.new
cmp -s .env .env.new || { mv .env.new .env; changed=1; }
rm -f .env.new
printf '%s' '$overrideText' > docker-compose.override.yml.new
cmp -s docker-compose.override.yml docker-compose.override.yml.new || { mv docker-compose.override.yml.new docker-compose.override.yml; changed=1; }
rm -f docker-compose.override.yml.new
echo changed=`$changed
"@
    $write = Invoke-WslBash -Script $writeScript
    if ($write.ExitCode -ne 0) { throw "writing LVA config in WSL failed: exit code $($write.ExitCode)" }
    if ($write.Output -contains 'changed=1') {
        Write-LogConsole $module 'LVA .env and compose override applied'
        $changed = $true
    }
} else {
    $check = Invoke-WslBash -Script "cd `$HOME/linux-voice-assistant && grep -qx 'CLIENT_NAME=$ClientName' .env && grep -q '/mnt/wslg' docker-compose.override.yml && echo ok || echo ng"
    if ($check.Output -notcontains 'ok') { $missing += 'LVA .env or compose override differs' }
}

# 3. 컨테이너: 돌고 있지 않으면 compose로 올린다 (restart: unless-stopped).
$ps = Invoke-WslBash -Script 'docker ps --format "{{.Names}}" 2>/dev/null | grep -c linux-voice-assistant || true'
$running = @($ps.Output | Where-Object { $_ -match '^[1-9]' }).Count -gt 0
if (-not $running) {
    if ($CheckOnly) {
        $missing += 'LVA container is not running'
    } else {
        Write-LogConsole $module 'Starting LVA container with docker compose'
        $up = Invoke-WslBash -Script 'cd $HOME/linux-voice-assistant && docker compose up -d'
        if ($up.ExitCode -ne 0) { throw "docker compose up failed in WSL: exit code $($up.ExitCode)" }
        $changed = $true
    }
}

# 4. portproxy: HA(NAS)가 Windows 포트로 접속하면 WSL IP로 넘긴다.
#    WSL IP는 재부팅마다 바뀔 수 있어 현재 IP와 다르면 다시 건다 (관리자 필요).
$ipResult = Invoke-WslBash -Script 'hostname -I'
$wslIp = (@($ipResult.Output) -join ' ').Split(' ', [StringSplitOptions]::RemoveEmptyEntries) | Select-Object -First 1
$proxyText = (netsh interface portproxy show v4tov4) -join "`n"
$proxyOk = $wslIp -and ($proxyText -match "0\.0\.0\.0\s+$Port\s+$([regex]::Escape($wslIp))\s+$Port")
if (-not $proxyOk) {
    if ($CheckOnly) {
        $missing += "portproxy $Port does not point at WSL IP $wslIp"
    } elseif ($wslIp) {
        try {
            netsh interface portproxy delete v4tov4 listenaddress=0.0.0.0 listenport=$Port | Out-Null
            netsh interface portproxy add v4tov4 listenaddress=0.0.0.0 listenport=$Port connectaddress=$wslIp connectport=$Port | Out-Null
            if ($LASTEXITCODE -ne 0) { throw "netsh portproxy exit code $LASTEXITCODE" }
            Write-LogConsole $module "portproxy $Port -> $wslIp`:$Port applied"
            $changed = $true
        } catch {
            Write-LogConsole $module "portproxy not updated (admin required?): $($_.Exception.Message)"
        }
    }
}

# 5. 방화벽: HA(NAS) 접속용 인바운드 규칙을 보장한다 (프로필 Any).
$ruleName = "LVA ESPHome $Port"
$rule = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
if (-not $rule) {
    if ($CheckOnly) {
        $missing += "firewall rule not found: $ruleName"
    } else {
        try {
            New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Action Allow `
                -Protocol TCP -LocalPort $Port -Profile Any | Out-Null
            Write-LogConsole $module "Firewall rule '$ruleName' added"
            $changed = $true
        } catch {
            Write-LogConsole $module "Firewall rule '$ruleName' not added (admin required?): $($_.Exception.Message)"
        }
    }
}

if ($CheckOnly) {
    if ($missing.Count -eq 0) {
        Write-LogConsole $module "LVA alarm player configured (port $Port, WSL $wslIp), skipped"
        $global:SetupStepSkipped = $true
    } else {
        Write-LogConsole $module "LVA check: $($missing -join '; ')"
    }
} elseif (-not $changed) {
    Write-LogConsole $module "LVA alarm player is already configured and running, skipped (port $Port)"
    $global:SetupStepSkipped = $true
} else {
    Write-LogConsole $module "LVA alarm player configured (port $Port, WSL $wslIp)"
}
