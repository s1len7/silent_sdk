# =====================================================================
# setup-sandbox : 샌드박스 안에 두 번째 Pickle을 띄울 준비를 한다
# =====================================================================
# 전체 흐름 (수도코드)
#
#   만약 (샌드박스 기능 켜짐 + 설정 파일 준비됨 + 자동 실행 예약됨):
#       건너뛴다 (SKIP)                      <- 다시 실행해도 안전
#   아니면:
#       1. Windows Sandbox 기능을 켠다        <- 관리자 권한 필요, 켠 뒤 재부팅 1회
#       2. tmp\sandbox 폴더에 파일을 만든다
#            - sandbox.wsb   : 샌드박스 설정 (더블클릭하면 샌드박스가 열림)
#            - install.ps1   : 샌드박스 안에서 Pickle·winget·Muse를 설치·실행
#            - setup-winget.ps1     : 공용 winget 셋업 사본 (샌드박스 안에서 실행)
#            - setup-muse.ps1       : Muse 셋업 사본 (winget으로 Store 앱 설치)
#       3. pickle.com/download/windows에서 최신 Pickle 설치 파일(.msix)을 받는다
#       4. 로그인할 때 샌드박스가 자동으로 열리게 예약 작업을 등록한다
#
# 사용법: 로그인하면 샌드박스가 자동으로 열린다 (더블클릭 불필요)
#   -> Pickle 설치 -> winget 설치 -> 지역을 호스트와 같게 -> Muse 설치·실행
#   -> 로그인은 각각 직접 (샌드박스 기본 지역 '세계'는 Store 소스가 거부함)
# 주의: 샌드박스는 닫으면 안쪽이 전부 지워진다. 열 때마다 설치와 로그인을 다시 한다.
#       같은 Pickle 계정이면 일일 사용량 한도는 본체 Pickle과 공유한다.
#       최신 설치 파일 주소는 pickle.com/download/windows가 알려 준다
#       (홈페이지 HTML에는 .msix 링크가 직접 들어 있지 않다).
# 텔레메트리·데이터: Windows Sandbox에는 여기서 끌 별도 설정이 없고,
#       Pickle 계정·데이터 설정은 앱 안에서 한다.
# =====================================================================

# =====================================================================
# 1단계: 로그 출력 준비
#   셋업 전체 실행이면 공용 로그를 쓰고, 혼자 실행해도 동작하게 한다
# =====================================================================
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'

# =====================================================================
# 2단계: 파일이 놓일 자리 정하기
#   저장소 루트 아래 tmp\sandbox 폴더를 쓴다 (git에는 안 올라감)
# =====================================================================
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$sandboxDir = Join-Path $repoRoot 'tmp\sandbox'
$wsbPath = Join-Path $sandboxDir 'sandbox.wsb'
$installPath = Join-Path $sandboxDir 'install.ps1'
$wingetSrc = Join-Path $repoRoot 'devices\generic-windows\scripts\setup-winget.ps1'
$museSrc = Join-Path $PSScriptRoot 'setup-muse.ps1'
$wingetDest = Join-Path $sandboxDir 'setup-winget.ps1'
$museDest = Join-Path $sandboxDir 'setup-muse.ps1'

# =====================================================================
# 3단계: 샌드박스 안에서 돌 설치 스크립트 내용
#   샌드박스가 열리면 이 스크립트가 자동으로 실행된다
#   공유 폴더의 .msix를 설치하고 -> Pickle을 실행하고 -> 창을 열어 둔 채 로그를 남긴다
# =====================================================================
$installScript = @'
# Runs inside Windows Sandbox at logon: install Pickle from the .msix in the
# mapped host folder, then winget (setup-winget.ps1), then Muse from the
# Microsoft Store (setup-muse.ps1). Each step logs start/result to
# install-steps.log so the failing step is identifiable from the host.
$ErrorActionPreference = 'Stop'
$sandboxHome = 'C:\Users\WDAGUtilityAccount\sandbox'
$stepLog = "$sandboxHome\install-steps.log"
function Write-Step([string]$Msg) {
    $line = "[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $Msg
    Write-Host $line
    try { Add-Content -LiteralPath $stepLog -Value $line -Encoding utf8 } catch {}
}
# The sandbox image cannot load Microsoft.PowerShell.Archive, so
# setup-winget.ps1's Expand-Archive fails there. Shim it with .NET zip.
function Expand-Archive {
    param(
        [Parameter(Position = 0)][string]$Path,
        [Parameter(Position = 1)][string]$DestinationPath,
        [switch]$Force
    )
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    if (Test-Path -LiteralPath $DestinationPath) {
        Remove-Item -LiteralPath $DestinationPath -Recurse -Force
    }
    [System.IO.Compression.ZipFile]::ExtractToDirectory($Path, $DestinationPath)
}
try { Start-Transcript -Path "$sandboxHome\install.log" -Force | Out-Null } catch {}
try { Set-Content -LiteralPath $stepLog -Value '' -Encoding utf8 } catch {}
try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $isAdmin = ([Security.Principal.WindowsPrincipal]$identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    Write-Step "START user=$($identity.Name) isAdmin=$isAdmin"

    # Step 1: Pickle
    try {
        $msixFile = Get-ChildItem "$sandboxHome\*.msix" -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if (-not $msixFile) { throw 'No .msix file in C:\Users\WDAGUtilityAccount\sandbox' }
        Write-Step "PICKLE installing $($msixFile.Name)"
        Add-AppxPackage -Path $msixFile.FullName -ErrorAction Stop
        $package = Get-AppxPackage -Name 'Pickle.Desktop' -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $package) { throw 'Pickle package Pickle.Desktop not found after install' }
        Write-Step "PICKLE OK $($package.PackageFullName)"
        Start-Process 'shell:AppsFolder\Pickle.Desktop_kjx22g8qze1fg!Main'
    } catch {
        Write-Step "PICKLE FAILED: $($_.Exception.Message)"
    }

    # Step 2: winget (App Installer) via the shared setup-winget.ps1
    $wingetOk = $false
    try {
        Write-Step 'WINGET installing via setup-winget.ps1'
        & "$sandboxHome\setup-winget.ps1"
        $alias = "$env:LOCALAPPDATA\Microsoft\WindowsApps\winget.exe"
        if (Test-Path $alias) {
            $version = & $alias --version
            Write-Step "WINGET OK version=$version alias=$alias"
            $wingetOk = $true
        } else {
            throw "winget alias not found after setup: $alias"
        }
    } catch {
        Write-Step "WINGET FAILED: $($_.Exception.Message)"
        Write-Step "WINGET stack: $($_.ScriptStackTrace)"
    }

    # Step 3: Muse via the shared setup-muse.ps1 (needs winget on PATH)
    if ($wingetOk) {
        try {
            $windowsApps = "$env:LOCALAPPDATA\Microsoft\WindowsApps"
            if ($env:PATH -notlike "*$windowsApps*") { $env:PATH = "$windowsApps;$env:PATH" }
            # The sandbox region defaults to "World" (GeoId 39070), which the
            # msstore source rejects (0x8a15003b Rest API internal error).
            # Set the host region (baked in by setup-sandbox.ps1).
            try {
                Set-WinHomeLocation -GeoId __GEOID__
                Write-Step 'MUSE region set to GeoId __GEOID__ (host region)'
            } catch { Write-Step "MUSE region set failed: $($_.Exception.Message)" }
            Write-Step 'MUSE installing via setup-muse.ps1'
            & "$sandboxHome\setup-muse.ps1"
            $muse = Get-AppxPackage -Name 'Facebook.Muse' -ErrorAction SilentlyContinue | Select-Object -First 1
            if (-not $muse) { throw 'Muse package Facebook.Muse not found after install' }
            Write-Step "MUSE OK $($muse.PackageFullName)"
            Start-Process 'shell:AppsFolder\Facebook.Muse_8xx8rvfyw5nnt!App'
        } catch {
            Write-Step "MUSE FAILED: $($_.Exception.Message)"
            Write-Step "MUSE stack: $($_.ScriptStackTrace)"
        }
    } else {
        Write-Step 'MUSE SKIPPED: winget step failed'
    }
    Write-Step 'DONE'
} catch {
    Write-Step "FAILED: $($_.Exception.Message)"
} finally {
    try { Stop-Transcript | Out-Null } catch {}
    Write-Host '[sandbox] Press Enter to close this window.'
    [void](Read-Host)
}
'@
# 샌드박스 지역을 호스트와 같게 맞추기 위해 호스트 GeoId를 심는다.
# 호스트가 '세계'(39070)면 Store 소스가 거부하므로 한국(134)으로 대신한다.
$hostGeoId = (Get-WinHomeLocation).GeoId
if ($hostGeoId -eq 39070) { $hostGeoId = 134 }
$installScript = $installScript.Replace('__GEOID__', [string]$hostGeoId)

# =====================================================================
# 4단계: 샌드박스 설정 파일(.wsb) 내용
#   더블클릭하면 이 설정대로 샌드박스가 열린다
#   호스트 폴더를 샌드박스 안 C:\Users\WDAGUtilityAccount\sandbox로 공유하고, 열릴 때 3단계 스크립트를 실행한다
# =====================================================================
$wsbContent = @"
<Configuration>
  <VGpu>Enable</VGpu>
  <Networking>Enable</Networking>
  <MemoryInMB>8192</MemoryInMB>
  <ClipboardRedirection>Enable</ClipboardRedirection>
  <MappedFolders>
    <MappedFolder>
      <HostFolder>$sandboxDir</HostFolder>
      <SandboxFolder>C:\Users\WDAGUtilityAccount\sandbox</SandboxFolder>
      <ReadOnly>false</ReadOnly>
    </MappedFolder>
  </MappedFolders>
  <LogonCommand>
    <Command>powershell.exe -ExecutionPolicy Bypass -File C:\Users\WDAGUtilityAccount\sandbox\install.ps1</Command>
  </LogonCommand>
</Configuration>
"@

# =====================================================================
# 5단계: 이미 준비됐는지 검사
#   기능 켜짐 + 파일 2개 내용이 맞음 + 설치 파일 있음 -> 전부 맞으면 건너뛴다 (SKIP)
#   하나라도 빠졌으면 빠진 것만 아래에서 채운다
# =====================================================================
$feature = Get-WindowsOptionalFeature -Online -FeatureName 'Containers-DisposableClientVM' -ErrorAction SilentlyContinue
$featureOn = $feature -and $feature.State -eq 'Enabled'
function Test-FileContent([string]$Path, [string]$Expected) {
    if (-not (Test-Path -LiteralPath $Path)) { return $false }
    $actual = (Get-Content -LiteralPath $Path -Raw) -replace "`r`n", "`n"
    return $actual.TrimEnd() -eq ($Expected -replace "`r`n", "`n").TrimEnd()
}
$filesOk = (Test-FileContent $wsbPath $wsbContent) -and (Test-FileContent $installPath $installScript) -and
    (Test-FileContent $wingetDest (Get-Content -LiteralPath $wingetSrc -Raw)) -and
    (Test-FileContent $museDest (Get-Content -LiteralPath $museSrc -Raw))
$msixInDir = Get-ChildItem (Join-Path $sandboxDir '*.msix') -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1

$taskName = 'Sandbox'
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
$taskOk = $task -and ($task.Actions[0].Execute -match 'WindowsSandbox\.exe$') -and
    ($task.Actions[0].Arguments -eq $wsbPath) -and
    ($task.Triggers[0].CimClass.CimClassName -eq 'MSFT_TaskLogonTrigger')

# =====================================================================
# 8단계: Pickle 설치 파일(.msix) 최신으로 챙기기
#   pickle.com/download/windows가 최신 파일 주소를 알려 준다.
#   폴더에 같은 파일이 이미 있으면 받지 않고, 없거나 옛 버전이면 받는다.
#   사이트에 못 닿으면 다운로드 폴더의 최신 Pickle*.msix로 대신한다.
# =====================================================================
New-Item -ItemType Directory -Force $sandboxDir | Out-Null
$latestUrl = & curl.exe -s -o NUL -w '%{redirect_url}' 'https://pickle.com/download/windows'
$latestMsixName = if ($latestUrl) { Split-Path $latestUrl -Leaf }
if ($latestMsixName -and (-not $msixInDir -or $msixInDir.Name -ne $latestMsixName)) {
    Write-LogConsole 'setup-sandbox' "Downloading latest Pickle installer: $latestMsixName"
    & curl.exe -fL --progress-bar -o (Join-Path $sandboxDir $latestMsixName) 'https://pickle.com/download/windows'
    if ($LASTEXITCODE -ne 0) { throw "Downloading Pickle installer failed: exit code $LASTEXITCODE" }
    Get-ChildItem (Join-Path $sandboxDir 'Pickle*.msix') |
        Where-Object { $_.Name -ne $latestMsixName } |
        Remove-Item -Force
    $msixInDir = Get-Item (Join-Path $sandboxDir $latestMsixName)
} elseif (-not $msixInDir) {
    $downloadMsix = Get-ChildItem (Join-Path $env:USERPROFILE 'Downloads\Pickle*.msix') -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($downloadMsix) {
        Copy-Item -LiteralPath $downloadMsix.FullName -Destination $sandboxDir -Force
        Write-LogConsole 'setup-sandbox' "Copied installer into sandbox folder: $($downloadMsix.Name)"
        $msixInDir = Get-Item (Join-Path $sandboxDir $downloadMsix.Name)
    } else {
        Write-Host "No Pickle .msix found. Put one in $sandboxDir before opening the sandbox"
    }
}

if ($featureOn -and $filesOk -and $taskOk -and $msixInDir) {
    Write-LogConsole 'setup-sandbox' "Sandbox is ready, skipped: $wsbPath"
    $global:SetupStepSkipped = $true
    return
}

# =====================================================================
# 6단계: Windows Sandbox 기능 켜기
#   꺼져 있으면 관리자 권한으로 켠다. 켠 직후에는 재부팅해야 샌드박스가 열린다
# =====================================================================
if (-not $featureOn) {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $isAdmin = ([Security.Principal.WindowsPrincipal]$identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $isAdmin) {
        throw 'Windows Sandbox feature is off and this session is not administrator. Run setup as administrator to enable it'
    }
    Write-LogConsole 'setup-sandbox' 'Enabling Windows Sandbox feature (Containers-DisposableClientVM)'
    $result = Enable-WindowsOptionalFeature -Online -FeatureName 'Containers-DisposableClientVM' -All -NoRestart
    if ($result.RestartNeeded) {
        Write-Host 'Restart Windows once before opening the sandbox: the feature applies after reboot'
    }
}

# =====================================================================
# 7단계: 설정 파일 쓰기와 셋업 스크립트 사본 복사
#   3단계·4단계에서 만든 내용을 실제 파일로 저장한다
# =====================================================================
New-Item -ItemType Directory -Force $sandboxDir | Out-Null
Set-Content -LiteralPath $wsbPath -Value $wsbContent -Encoding utf8
Set-Content -LiteralPath $installPath -Value $installScript -Encoding utf8
Copy-Item -LiteralPath $wingetSrc -Destination $wingetDest -Force
Copy-Item -LiteralPath $museSrc -Destination $museDest -Force

# =====================================================================
# 9단계: 로그인할 때 자동으로 열리게 예약 작업 등록
#   로그인하면 샌드박스가 알아서 열린다. .wsb 더블클릭이 필요 없다.
#   이미 열려 있으면 Windows가 알아서 기존 창을 보여 준다.
# =====================================================================
if (-not $taskOk) {
    $action = New-ScheduledTaskAction -Execute 'C:\Windows\System32\WindowsSandbox.exe' -Argument $wsbPath
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Force | Out-Null
    Write-LogConsole 'setup-sandbox' "Registered logon task: $taskName"
}

# =====================================================================
# 10단계: 완료 안내
#   다음 로그인부터 자동으로 열린다고 알려 준다
# =====================================================================
Write-LogConsole 'setup-sandbox' "Sandbox setup done: $wsbPath"
Write-Host 'The sandbox now opens automatically at logon. Sign in to Pickle and Muse inside it'
