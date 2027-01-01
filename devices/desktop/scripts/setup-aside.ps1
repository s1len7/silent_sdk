# Aside AI 브라우저 설치 (desktop 전용).
# 공식 다운로드 API에서 설치 파일을 받아 코드 서명을 확인한 뒤 설치한다.
# CLI도 함께 설치하고 Aside 개선 돕기(analytics)는 끈다. 계정 가입·로그인은 하지 않는다.
# silent_sdk 저장소를 Aside Project 작업 공간으로 등록한다(Aside 종료 상태에서만).
#   -CheckOnly : 설치하지 않고 설치 상태만 보고한다
param([switch]$CheckOnly)

$ErrorActionPreference = 'Stop'
$heartbeatLib = Join-Path $PSScriptRoot '..\..\_shared\lib-heartbeat.ps1'
if (Test-Path -LiteralPath $heartbeatLib) { . $heartbeatLib }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# Status lines go through silent-log (fallback keeps standalone run working)
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Information "[$Module] $Msg" -InformationAction Continue }
    }
}

function Write-SetupLog {
    param([string]$Message)
    Write-LogConsole 'aside' $Message
}

function Get-AsideExe {
    $candidates = @(
        (Join-Path $env:ProgramFiles 'Aside\Application\Aside.exe')
        (Join-Path ${env:ProgramFiles(x86)} 'Aside\Application\Aside.exe')
        (Join-Path $env:LOCALAPPDATA 'Programs\Aside\Aside.exe')
    )
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate)) { return $candidate }
    }
    return $null
}

function Get-AsideCli {
    $cli = Join-Path $env:LOCALAPPDATA 'Aside\CLI\current\aside.exe'
    if (Test-Path -LiteralPath $cli) { return $cli }
    return $null
}

function Disable-AsideAnalytic {
    param([string]$Cli)
    & $Cli settings analytics disable
    if ($LASTEXITCODE -ne 0) {
        # Aside가 꺼져 있거나 로그인 전이면 실패할 수 있다. 다음 실행에서 다시 끈다.
        Write-SetupLog 'analytics (Help improve Aside): could not turn off now, will retry next run'
        return $false
    }
    Write-SetupLog 'analytics (Help improve Aside): off'
    return $true
}

function Add-DuckDuckGoSearchEngine {
    # Aside 기본 검색엔진 목록에 DuckDuckGo가 없어 직접 넣는다.
    # Aside가 켜져 있으면 Web Data 파일이 잠겨 있어 건너뛴다.
    if (Get-Process -Name 'Aside' -ErrorAction SilentlyContinue) {
        Write-SetupLog 'search engine: Aside is running, DuckDuckGo registration skipped'
        return
    }
    $webData = Join-Path $env:LOCALAPPDATA 'Aside\User Data\Default\Web Data'
    if (-not (Test-Path -LiteralPath $webData)) {
        Write-SetupLog 'search engine: no Web Data yet (first run pending), skipped'
        return
    }
    $python = Get-ChildItem -Path (Join-Path $env:LOCALAPPDATA 'Programs\Python') -Directory -Filter 'Python3*' -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending |
        ForEach-Object { Join-Path $_.FullName 'python.exe' } |
        Where-Object { Test-Path -LiteralPath $_ } |
        Select-Object -First 1
    if (-not $python) {
        Write-SetupLog 'search engine: python not found, DuckDuckGo registration skipped'
        return
    }
    $script = Join-Path $env:TEMP 'aside-duckduckgo.py'
    @'
import sqlite3
import sys
import uuid

path = sys.argv[1]
conn = sqlite3.connect(path)
found = conn.execute(
    "select count(*) from keywords where keyword = 'duckduckgo.com'"
).fetchone()[0]
if found:
    print('already')
else:
    conn.execute(
        "insert into keywords (short_name, keyword, favicon_url, url,"
        " safe_for_autoreplace, originating_url, date_created, usage_count,"
        " input_encodings, suggest_url, prepopulate_id, created_by_policy,"
        " last_modified, sync_guid, alternate_urls, image_url,"
        " search_url_post_params, suggest_url_post_params,"
        " image_url_post_params, new_tab_url, last_visited,"
        " created_from_play_api, is_active, starter_pack_id,"
        " enforced_by_policy, featured_by_policy)"
        " values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,"
        " ?, ?, ?, ?, ?, ?, ?)",
        (
            'DuckDuckGo', 'duckduckgo.com',
            'https://duckduckgo.com/favicon.ico',
            'https://duckduckgo.com/?q={searchTerms}&ia=web',
            1, '', 0, 0, 'UTF-8',
            'https://duckduckgo.com/ac/?q={searchTerms}&type=list',
            0, 0, 0, str(uuid.uuid4()), '[]', '', '', '', '', '',
            0, 0, 1, 0, 0, 0,
        ),
    )
    conn.commit()
    print('added')
'@ | Set-Content -LiteralPath $script -Encoding utf8
    $result = & $python $script $webData
    Remove-Item -LiteralPath $script -Force -ErrorAction SilentlyContinue
    if ($LASTEXITCODE -ne 0) { throw "DuckDuckGo registration failed: exit code $LASTEXITCODE" }
    Write-SetupLog "search engine: DuckDuckGo $result"
}


function Add-AsideProjectWorkspace {
    # silent_sdk 저장소를 Aside Project 작업 공간으로 등록해, Aside 작업이
    # 저장소를 읽을 때 허용 경로 밖이라는 권한 오류로 막히지 않게 한다.
    # Aside 공식 CLI·API에는 Project 생성이나 허용 폴더 추가가 없어
    # state.db의 projects 표에 직접 넣는다. CLI 호출이 Aside를 다시 띄우므로
    # 이 등록은 analytics 끄기보다 먼저 실행한다. Aside가 켜져 있으면 DB가
    # 사용 중이라 건너뛰고 다음 실행에서 다시 시도한다.
    if (Get-Process -Name 'Aside' -ErrorAction SilentlyContinue) {
        Write-SetupLog 'project workspace: Aside is running, silent_sdk registration skipped'
        return
    }
    $stateDb = Join-Path $env:USERPROFILE '.aside\u\0\state.db'
    if (-not (Test-Path -LiteralPath $stateDb)) {
        Write-SetupLog 'project workspace: no state.db yet (first run pending), skipped'
        return
    }
    $workspace = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..\..')).Path
    $python = Get-ChildItem -Path (Join-Path $env:LOCALAPPDATA 'Programs\Python') -Directory -Filter 'Python3*' -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending |
        ForEach-Object { Join-Path $_.FullName 'python.exe' } |
        Where-Object { Test-Path -LiteralPath $_ } |
        Select-Object -First 1
    if (-not $python) {
        Write-SetupLog 'project workspace: python not found, silent_sdk registration skipped'
        return
    }
    $script = Join-Path $env:TEMP 'aside-project-workspace.py'
    @'
import sqlite3
import sys
import uuid

path, workspace = sys.argv[1], sys.argv[2]
conn = sqlite3.connect(path)
found = conn.execute(
    "select count(*) from projects where workspace_path = ? and archived_at is null",
    (workspace,),
).fetchone()[0]
if found:
    print('already')
else:
    conn.execute(
        "insert into projects (id, name, workspace_path) values (?, ?, ?)",
        (str(uuid.uuid4()), 'silent_sdk', workspace),
    )
    conn.commit()
    print('added')
'@ | Set-Content -LiteralPath $script -Encoding utf8
    $result = & $python $script $stateDb $workspace
    Remove-Item -LiteralPath $script -Force -ErrorAction SilentlyContinue
    if ($LASTEXITCODE -ne 0) { throw "Aside project workspace registration failed: exit code $LASTEXITCODE" }
    Write-SetupLog "project workspace: silent_sdk $result"
}

$asideExe = Get-AsideExe
$asideCli = Get-AsideCli
if ($asideExe) {
    $version = (Get-Item -LiteralPath $asideExe).VersionInfo.FileVersion
    Write-SetupLog "installed: $asideExe (version $version)"
}
else {
    Write-SetupLog 'not installed: no Aside.exe found'
}

if ($asideCli) { Write-SetupLog "cli installed: $asideCli" } else { Write-SetupLog 'cli not installed' }

if ($CheckOnly) {
    Write-SetupLog 'check only: nothing was installed or changed'
    if (-not $asideExe -or -not $asideCli) {
        Set-Variable -Name SetupStepSkipped -Value $true -Scope Global
    }
    return
}

if (-not $asideCli) {
    $cliInstaller = Join-Path $env:TEMP 'aside-install.ps1'
    Write-SetupLog 'downloading Aside CLI installer from releases.aside.com'
    & curl.exe -fsSL -o $cliInstaller 'https://releases.aside.com/install.ps1'
    if ($LASTEXITCODE -ne 0) { throw "CLI installer download failed: exit code $LASTEXITCODE" }
    $cliSig = Get-AuthenticodeSignature -LiteralPath $cliInstaller
    if ($cliSig.Status -ne 'Valid' -or $cliSig.SignerCertificate.Subject -notmatch 'AT YOUR SIDE') {
        throw "CLI installer signature check failed: $($cliSig.Status) $($cliSig.SignerCertificate.Subject)"
    }
    & powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File $cliInstaller
    if ($LASTEXITCODE -ne 0) { throw "Aside CLI installer failed: exit code $LASTEXITCODE" }
    Remove-Item -LiteralPath $cliInstaller -Force -ErrorAction SilentlyContinue
    $asideCli = Get-AsideCli
    if (-not $asideCli) { throw 'aside.exe CLI not found after install' }
    Write-SetupLog "cli installed: $asideCli"
}

if ($asideExe) {
    Add-DuckDuckGoSearchEngine
    Add-AsideProjectWorkspace
    $analyticsOff = Disable-AsideAnalytic -Cli $asideCli
    # Exception: aside skills install has no project-scope option (checked
        # --help; installs into coding agents globally) and Aside is proprietary,
        # so this stays global and its skill body is not committed.
        & $asideCli skills install
    $skillsOk = ($LASTEXITCODE -eq 0)
    if (-not $skillsOk) {
        Write-SetupLog "skills install failed: exit code $LASTEXITCODE, will retry next run"
    }
    if ($analyticsOff -and $skillsOk) {
        Write-SetupLog 'Aside is already installed, skipped'
        Set-Variable -Name SetupStepSkipped -Value $true -Scope Global
    }
    else {
        Write-SetupLog 'Aside is installed but some settings are pending, not skipped'
    }
    return
}

$arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'arm64' } else { 'x64' }
$downloadUrl = "https://aside.com/api/download/windows?arch=$arch"
$installer = Join-Path $env:TEMP 'AsideInstaller.exe'
Write-SetupLog "downloading Aside installer from aside.com ($arch)"
& curl.exe -fL --progress-bar -o $installer $downloadUrl
if ($LASTEXITCODE -ne 0) { throw "Download failed: exit code $LASTEXITCODE" }

$sig = Get-AuthenticodeSignature -LiteralPath $installer
if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'AT YOUR SIDE') {
    throw "Installer signature check failed: $($sig.Status) $($sig.SignerCertificate.Subject)"
}
Write-SetupLog "installer signature valid: $($sig.SignerCertificate.Subject)"

Write-SetupLog 'installing Aside'
if (Get-Command Wait-ProcessWithHeartbeat -ErrorAction SilentlyContinue) {
    $proc = Wait-ProcessWithHeartbeat -FilePath $installer -Label 'installing Aside'
    $exitCode = $proc.ExitCode
}
else {
    $proc = Start-Process -FilePath $installer -Wait -PassThru
    $exitCode = $proc.ExitCode
}
if ($exitCode -ne 0) { throw "Aside installer failed: exit code $exitCode" }
Remove-Item -LiteralPath $installer -Force -ErrorAction SilentlyContinue

function Get-AsideCli {
    $cli = Join-Path $env:LOCALAPPDATA 'Aside\CLI\current\aside.exe'
    if (Test-Path -LiteralPath $cli) { return $cli }
    return $null
}

function Disable-AsideAnalytic {
    param([string]$Cli)
    & $Cli settings analytics disable
    if ($LASTEXITCODE -ne 0) {
        # Aside가 꺼져 있거나 로그인 전이면 실패할 수 있다. 다음 실행에서 다시 끈다.
        Write-SetupLog 'analytics (Help improve Aside): could not turn off now, will retry next run'
        return
    }
    Write-SetupLog 'analytics (Help improve Aside): off'
}

$asideExe = Get-AsideExe
$asideCli = Get-AsideCli
if (-not $asideExe) {
    throw 'Aside.exe not found after install'
}
$version = (Get-Item -LiteralPath $asideExe).VersionInfo.FileVersion
Write-SetupLog "Aside installed: $asideExe (version $version)"
Add-DuckDuckGoSearchEngine
Add-AsideProjectWorkspace
Disable-AsideAnalytic -Cli $asideCli
# Exception: aside skills install has no project-scope option (checked
        # --help; installs into coding agents globally) and Aside is proprietary,
        # so this stays global and its skill body is not committed.
        & $asideCli skills install
Write-SetupLog 'next step (user): start Aside and sign in'
