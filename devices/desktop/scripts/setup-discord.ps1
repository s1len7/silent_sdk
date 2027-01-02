# Discord 데스크톱 앱 설치 (desktop 전용, 사용자 단위 설치).
# Telemetry: Discord 데이터 수집은 계정 설정이라 설치 모듈에서 끌 수 없음.
# 공식 배포 경로에서 설치 파일을 받아 코드 서명을 확인한 뒤 조용히 설치한다.
# 계정 가입·로그인은 하지 않는다. 자동 실행(HKCU Run) 항목은 매 실행마다 정리한다.
#   -CheckOnly : 설치하지 않고 설치·자동 실행 상태만 보고한다
param([switch]$CheckOnly)

$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

$ErrorActionPreference = 'Stop'
$heartbeatLib = if ($repoRoot) { Join-Path $repoRoot 'tools\shared\lib-heartbeat.ps1' }
if (Test-Path -LiteralPath $heartbeatLib) { . $heartbeatLib }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# Status lines go through silent-log (fallback keeps standalone run working)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($repoRoot) { Join-Path $repoRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Information "[$Module] $Msg" -InformationAction Continue }
    }
}

function Write-SetupLog {
    param([string]$Message)
    Write-LogConsole 'discord' $Message
}

function Get-DiscordExe {
    $root = Join-Path $env:LOCALAPPDATA 'Discord'
    if (-not (Test-Path -LiteralPath $root)) { return $null }
    if (-not (Test-Path -LiteralPath (Join-Path $root 'Update.exe'))) { return $null }
    $candidate = Get-ChildItem -LiteralPath $root -Directory -Filter 'app-*' -ErrorAction SilentlyContinue |
        Sort-Object {
            $parsed = $null
            if ([version]::TryParse($_.Name.Substring(4), [ref]$parsed)) { $parsed } else { [version]'0.0' }
        } -Descending |
        ForEach-Object { Join-Path $_.FullName 'Discord.exe' } |
        Where-Object { Test-Path -LiteralPath $_ } |
        Select-Object -First 1
    return $candidate
}

function Get-DiscordAutostart {
    $runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    $entry = Get-ItemProperty -Path $runKey -Name 'Discord' -ErrorAction SilentlyContinue
    if ($entry) { return [string]$entry.Discord }
    return $null
}

function Remove-DiscordAutostart {
    [CmdletBinding(SupportsShouldProcess)]
    [OutputType([bool])]
    param()
    $runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    if (-not (Get-DiscordAutostart)) {
        Write-SetupLog 'autostart: no HKCU Run entry'
        return $false
    }
    if (-not $PSCmdlet.ShouldProcess('HKCU Run entry Discord', 'Remove')) {
        return $false
    }
    Remove-ItemProperty -Path $runKey -Name 'Discord'
    if (Get-DiscordAutostart) {
        throw 'Discord HKCU Run entry still present after removal'
    }
    Write-SetupLog 'autostart: removed HKCU Run entry'
    return $true
}

$discordExe = Get-DiscordExe
$autostart = Get-DiscordAutostart
if ($discordExe) {
    $version = (Get-Item -LiteralPath $discordExe).VersionInfo.FileVersion
    Write-SetupLog "installed: $discordExe (version $version)"
}
else {
    Write-SetupLog "not installed: no Discord.exe under $env:LOCALAPPDATA\Discord"
}
if ($autostart) {
    Write-SetupLog "autostart: HKCU Run entry present"
}
else {
    Write-SetupLog 'autostart: no HKCU Run entry'
}

if ($CheckOnly) {
    Write-SetupLog 'check only: nothing was installed or changed'
    if (-not $discordExe) {
        Set-Variable -Name SetupStepSkipped -Value $true -Scope Global
    }
    return
}

if ($discordExe) {
    $removed = Remove-DiscordAutostart
    if ($removed) {
        Write-SetupLog 'Discord is already installed; autostart removed'
    }
    else {
        Write-SetupLog 'Discord is already installed, skipped'
        Set-Variable -Name SetupStepSkipped -Value $true -Scope Global
    }
    return
}

# 공식 배포 경로. ARM64는 아키텍처를 지정한 배포 주소를 쓴다.
$downloadUrl = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') {
    'https://discord.com/api/downloads/distributions/app/installers/latest?arch=arm64&channel=stable&platform=win'
}
else {
    'https://discord.com/api/download?platform=win'
}
$installer = Join-Path $env:TEMP 'DiscordSetup.exe'
Write-SetupLog "downloading Discord installer from discord.com"
& curl.exe -fL --progress-bar -o $installer $downloadUrl
if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }

$sig = Get-AuthenticodeSignature -LiteralPath $installer
if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'Discord') {
    throw "Installer signature check failed: $($sig.Status) $($sig.SignerCertificate.Subject)"
}
Write-SetupLog "installer signature valid: $($sig.SignerCertificate.Subject)"

Write-SetupLog 'installing Discord (per-user, silent)'
if (Get-Command Wait-ProcessWithHeartbeat -ErrorAction SilentlyContinue) {
    $proc = Wait-ProcessWithHeartbeat -FilePath $installer -ArgumentList '--silent' -Label 'installing Discord'
    $exitCode = $proc.ExitCode
}
else {
    $proc = Start-Process -FilePath $installer -ArgumentList '--silent' -Wait -PassThru
    $exitCode = $proc.ExitCode
}
if ($exitCode -ne 0) { throw "Discord installer failed: exit code $exitCode" }
Remove-Item -LiteralPath $installer -Force -ErrorAction SilentlyContinue

$discordExe = Get-DiscordExe
if (-not $discordExe) {
    throw "Discord.exe not found after install (expected under $env:LOCALAPPDATA\Discord)"
}
[void](Remove-DiscordAutostart)
$version = (Get-Item -LiteralPath $discordExe).VersionInfo.FileVersion
Write-SetupLog "Discord installed: $discordExe (version $version)"
Write-SetupLog 'next step (user): start Discord and sign in'
