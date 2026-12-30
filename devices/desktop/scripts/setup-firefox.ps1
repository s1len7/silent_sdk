# Mozilla Firefox 설치 (desktop 전용). Run as admin.
# 공식 배포는 Mozilla가 winget에 올린 Mozilla.Firefox 패키지다.
# muse-cli가 Firefox 프로필의 muse.ai 로그인을 읽는 용도라 함께 설치한다.
# 기본 브라우저는 바꾸지 않고, 앱을 열거나 로그인하지도 않는다.
# 첫 실행 때 사용자가 muse.ai에 로그인한 뒤 muse-cli auth export를 실행한다.
# 텔레메트리·광고: 설치 폴더 distribution\policies.json 정책으로 텔레메트리,
# 스터디, 기본 브라우저 에이전트, 홈 화면 스폰서 콘텐츠를 끈다.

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

function Get-FirefoxExe {
    $candidates = @(
        (Join-Path $env:ProgramFiles 'Mozilla Firefox\firefox.exe')
        (Join-Path ${env:ProgramFiles(x86)} 'Mozilla Firefox\firefox.exe')
        (Join-Path $env:LOCALAPPDATA 'Mozilla Firefox\firefox.exe')
    )
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    return $null
}

# 모듈이 보장하는 정책값. 기존 policies.json의 다른 정책은 건드리지 않는다.
$guaranteedPolicies = [ordered]@{
    DisableTelemetry = $true
    DisableFirefoxStudies = $true
    DisableDefaultBrowserAgent = $true
    DontCheckDefaultBrowser = $true
    OverrideFirstRunPage = ''
    FirefoxHome = [ordered]@{
        SponsoredTopSites = $false
        SponsoredPocket = $false
        Snippets = $false
    }
}

function Get-PoliciesPath([string]$FirefoxExe) {
    Join-Path (Split-Path -Parent $FirefoxExe) 'distribution\policies.json'
}

function Test-PoliciesConfigured([string]$FirefoxExe) {
    $path = Get-PoliciesPath $FirefoxExe
    if (-not (Test-Path -LiteralPath $path)) { return $false }
    try {
        $policies = (Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json).policies
    } catch {
        return $false
    }
    if (-not $policies) { return $false }
    foreach ($key in $guaranteedPolicies.Keys) {
        $expected = $guaranteedPolicies[$key]
        $actual = $policies.$key
        if ($expected -is [System.Collections.IDictionary]) {
            if (-not $actual) { return $false }
            foreach ($subKey in $expected.Keys) {
                if ($actual.$subKey -ne $expected[$subKey]) { return $false }
            }
        } elseif ($actual -ne $expected) {
            return $false
        }
    }
    return $true
}

function Write-PolicyFile([string]$FirefoxExe) {
    $path = Get-PoliciesPath $FirefoxExe
    $root = [ordered]@{}
    if (Test-Path -LiteralPath $path) {
        try {
            $existing = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
            foreach ($prop in $existing.PSObject.Properties) { $root[$prop.Name] = $prop.Value }
        } catch {
            Write-LogConsole 'setup-firefox' "Existing policies.json is unreadable, rewriting: $path"
        }
    }
    $policies = [ordered]@{}
    if ($root.Contains('policies') -and $root['policies']) {
        foreach ($prop in $root['policies'].PSObject.Properties) { $policies[$prop.Name] = $prop.Value }
    }
    foreach ($key in $guaranteedPolicies.Keys) {
        $expected = $guaranteedPolicies[$key]
        if ($expected -is [System.Collections.IDictionary]) {
            $merged = [ordered]@{}
            if ($policies.Contains($key) -and $policies[$key]) {
                foreach ($prop in $policies[$key].PSObject.Properties) { $merged[$prop.Name] = $prop.Value }
            }
            foreach ($subKey in $expected.Keys) { $merged[$subKey] = $expected[$subKey] }
            $policies[$key] = $merged
        } else {
            $policies[$key] = $expected
        }
    }
    $root['policies'] = $policies
    New-Item -ItemType Directory -Force (Split-Path -Parent $path) | Out-Null
    $json = $root | ConvertTo-Json -Depth 5
    [IO.File]::WriteAllText($path, $json + "`n", (New-Object Text.UTF8Encoding($false)))
}

$firefoxExe = Get-FirefoxExe
if ($firefoxExe -and (Test-PoliciesConfigured $firefoxExe)) {
    $version = (Get-Item -LiteralPath $firefoxExe).VersionInfo.FileVersion
    Write-LogConsole 'setup-firefox' "Firefox is already installed and configured, skipped: $firefoxExe (version $version)"
    $global:SetupStepSkipped = $true
    return
}

if (-not $firefoxExe) {
    $winget = (Get-Command winget.exe -ErrorAction SilentlyContinue).Source
    if (-not $winget) {
        throw 'winget not found. Run the winget step first'
    }
    Write-LogConsole 'setup-firefox' 'Installing Firefox (winget Mozilla.Firefox)'
    $installLog = Join-Path $logDir 'firefox-install.log'
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $winget install --id Mozilla.Firefox --exact --silent --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1 |
            Tee-Object -FilePath $installLog
    } finally {
        $ErrorActionPreference = $previous
    }
    $firefoxExe = Get-FirefoxExe
    if (-not $firefoxExe) {
        throw "winget install Firefox failed: exit code $LASTEXITCODE (log: $installLog)"
    }
}

if (-not (Test-PoliciesConfigured $firefoxExe)) {
    Write-PolicyFile $firefoxExe
    if (-not (Test-PoliciesConfigured $firefoxExe)) {
        throw "Firefox policies were not applied: $(Get-PoliciesPath $firefoxExe)"
    }
    Write-LogConsole 'setup-firefox' "Firefox policies applied: $(Get-PoliciesPath $firefoxExe)"
}

$version = (Get-Item -LiteralPath $firefoxExe).VersionInfo.FileVersion
Write-LogConsole 'setup-firefox' "Firefox setup done: $firefoxExe (version $version)"
Write-Host 'On first run: open Firefox, sign in at https://muse.ai/, then run muse-cli auth export --browser firefox'
