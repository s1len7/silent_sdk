# Claude 데스크톱 앱 설치 (desktop 전용, 사용자 단위 설치).
# 공식 배포는 Anthropic이 winget에 올린 Anthropic.Claude 패키지다.
# Claude Code CLI(setup-claude-code.ps1)와는 다른 앱이다.
# 앱을 열지 않고 계정 가입·로그인도 하지 않는다. 첫 실행 때 사용자가 로그인한다.
# 텔레메트리·데이터: 로컬에서 끌 설정은 확인하지 못함. 모델 학습 사용은
# 계정 설정이라 이 단계에서 바꾸지 않는다.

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

function Get-ClaudeExe {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA 'AnthropicClaude\Claude.exe')
        (Join-Path $env:LOCALAPPDATA 'Programs\Claude\Claude.exe')
    )
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    return $null
}

$claudeExe = Get-ClaudeExe
if ($claudeExe) {
    $version = (Get-Item -LiteralPath $claudeExe).VersionInfo.FileVersion
    Write-LogConsole 'setup-claude' "Claude is already installed, skipped: $claudeExe (version $version)"
    $global:SetupStepSkipped = $true
    return
}

$winget = (Get-Command winget.exe -ErrorAction SilentlyContinue).Source
if (-not $winget) {
    throw 'winget not found. Run the winget step first'
}

Write-LogConsole 'setup-claude' 'Installing Claude (winget Anthropic.Claude)'
$installLog = Join-Path $logDir 'claude-install.log'
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $winget install --id Anthropic.Claude --exact --installer-type exe --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1 |
        Tee-Object -FilePath $installLog
} finally {
    $ErrorActionPreference = $previous
}
if ($LASTEXITCODE -ne 0) { throw "winget install Claude failed: exit code $LASTEXITCODE (log: $installLog)" }

$claudeExe = Get-ClaudeExe
if (-not $claudeExe) { throw "Claude.exe not found after install (log: $installLog)" }
$version = (Get-Item -LiteralPath $claudeExe).VersionInfo.FileVersion
Write-LogConsole 'setup-claude' "Claude setup done: $claudeExe (version $version)"
Write-Host 'On first run: open Claude from the Start menu and sign in'
