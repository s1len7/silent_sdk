# DuckDuckGo 브라우저(Windows 데스크톱 앱) 설치 (desktop 전용, 사용자 단위 MSIX). Run as admin.
# 공식 배포는 DuckDuckGo가 winget에 올린 DuckDuckGo.DesktopBrowser 패키지다.
# 앱을 열지 않고 기본 브라우저 변경·로그인도 하지 않는다. 첫 실행은 시작 메뉴에서 사용자가 한다.
# 텔레메트리: DuckDuckGo는 공식 도움말에서 익명 사용 통계 측정과 익명 크래시 리포트 수집을
# 밝히지만, Windows 앱에서 이를 끄는 정책(ADMX)·레지스트리·CLI 플래그·설정 파일은 공개 문서에
# 없다. 앱 데이터는 MSIX LocalState의 browser-v1.db라 문서화되지 않은 DB를 직접 고치지 않는다.
# 초기 시작 크래시는 Microsoft Windows Error Reporting을 쓰며 Windows 설정 > 개인 정보 및 보안 >
# 진단 및 피드백의 Windows 전체 설정이다(이 단계에서 바꾸지 않음).
# Docs: https://duckduckgo.com/duckduckgo-help-pages/privacy/atb
#       https://duckduckgo.com/duckduckgo-help-pages/r-legal/duckduckgo-preview-crash-report

# 상태 줄은 silent-log로 보낸다. 단독 실행이면 여기서 불러오고, 없으면 Write-Host로 대체한다.
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$logDir = if ($env:SILENT_SDK_LOG_DIR) { $env:SILENT_SDK_LOG_DIR } else { $env:TEMP }
New-Item -ItemType Directory -Force $logDir | Out-Null

function Get-DuckDuckGoPackage {
    Get-AppxPackage -Name 'DuckDuckGo.DesktopBrowser' -ErrorAction SilentlyContinue |
        Select-Object -First 1
}

$package = Get-DuckDuckGoPackage
if ($package) {
    Write-LogConsole 'setup-duckduckgo' "DuckDuckGo is already installed, skipped: $($package.PackageFullName)"
    $global:SetupStepSkipped = $true
    return
}

$winget = (Get-Command winget.exe -ErrorAction SilentlyContinue).Source
if (-not $winget) {
    throw 'winget not found. Run the winget step first'
}

Write-LogConsole 'setup-duckduckgo' 'Installing DuckDuckGo (winget DuckDuckGo.DesktopBrowser)'
$installLog = Join-Path $logDir 'duckduckgo-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $winget install --id DuckDuckGo.DesktopBrowser --exact --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1 |
        Tee-Object -FilePath $installLog
} finally {
    $ErrorActionPreference = $previous
}
if ($LASTEXITCODE -ne 0) { throw "winget install DuckDuckGo failed: exit code $LASTEXITCODE (log: $installLog)" }

$package = Get-DuckDuckGoPackage
if (-not $package) { throw "DuckDuckGo package not found after install (log: $installLog)" }
Write-LogConsole 'setup-duckduckgo' "DuckDuckGo setup done: $($package.PackageFullName)"
Write-Host 'On first run: open DuckDuckGo from the Start menu'
