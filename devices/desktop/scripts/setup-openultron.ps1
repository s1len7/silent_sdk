# OpenUltron(음성 비서)을 desktop에 설치하고 OmniRoute 두뇌 연결 설정을 보장한다.
# 전체 셋업(setup.ps1) 마지막 단계이며 단독 실행도 된다. 서버 자동 시작은 기본 꺼짐이고,
# 예약 작업 'OpenUltron Server'를 수동으로 시작하거나 Start Ultron.cmd로 앱을 켠다.
# Telemetry(텔레메트리): upstream 전송은 꺼져 있고 로컬 SQLite 기록만 남는다 (README 확인).
param([switch]$Serve)

$installDir = Join-Path $HOME 'OpenUltron'
$configDir = Join-Path $HOME '.openjarvis'
$configPath = Join-Path $configDir 'cloud-keys.env'

if ($Serve) {
    # 예약 작업이 헤드리스로 부르는 서버 실행 경로. 화면·포커스를 건드리지 않는다.
    if (-not (Test-Path $configDir)) { New-Item -ItemType Directory -Force $configDir | Out-Null }
    Set-Location $installDir
    & (Join-Path $installDir '.venv\Scripts\python.exe') -m ultron.cli serve --host 127.0.0.1 --port 8000 *>> (Join-Path $configDir 'server.log')
    return
}

# 상태 줄은 silent-log로 보낸다. 단독 실행이면 여기서 불러오고, 없으면 Write-Host로 대체한다.
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($PSScriptRoot) { Join-Path $PSScriptRoot '..\..\..\tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$ErrorActionPreference = 'Stop'
$module = 'setup-openultron'
$repoUrl = 'https://github.com/codeWithNitish01/OpenUltron'
# 실기 검증한 커밋으로 고정한다. 갱신할 때는 이 값을 바꾸고 다시 실행한다.
$pinnedCommit = '3371dcdec511ce75bc67d2554afa93ff5aeb3edc'
$taskName = 'OpenUltron Server'
$changed = $false

# 전제 도구가 없으면 건너뛴다 (setup-git·setup-nodejs 먼저 실행, uv는 winget 설치본).
foreach ($tool in 'git', 'uv', 'node', 'npx') {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Write-LogConsole $module "$tool not found, skipped (run the earlier setup steps first)"
        $global:SetupStepSkipped = $true
        return
    }
}

# 1. 원본 받기: 없으면 clone 후 검증 커밋으로 고정한다. 고정 커밋을 바꾸면 재실행이
#    checkout으로 맞추고 의존성도 다시 설치한다 (그 밖의 자동 업데이트는 안 함).
$depsStale = $false
if (-not (Test-Path (Join-Path $installDir '.git'))) {
    if ((Test-Path $installDir) -and @(Get-ChildItem $installDir -Force).Count -gt 0) {
        throw "$installDir exists without .git (partial clone?); move it aside and run again"
    }
    Write-LogConsole $module "Cloning OpenUltron to $installDir"
    git clone $repoUrl $installDir
    if ($LASTEXITCODE -ne 0) { throw "git clone failed: exit code $LASTEXITCODE" }
    git -C $installDir checkout --quiet $pinnedCommit
    if ($LASTEXITCODE -ne 0) { throw "git checkout $pinnedCommit failed: exit code $LASTEXITCODE" }
    $changed = $true
} else {
    $head = (git -C $installDir rev-parse HEAD).Trim()
    if ($head -ne $pinnedCommit) {
        Write-LogConsole $module "OpenUltron HEAD $head differs from pinned $pinnedCommit; checking out"
        git -C $installDir fetch --quiet origin
        if ($LASTEXITCODE -ne 0) { throw "git fetch failed: exit code $LASTEXITCODE" }
        # GPU 패치가 바꾼 파일은 checkout 충돌을 막기 위해 되돌린다 (아래 3.5절이 다시 적용).
        git -C $installDir checkout --quiet -- src/ultron/ultron_desktop.py
        git -C $installDir checkout --quiet $pinnedCommit
        if ($LASTEXITCODE -ne 0) { throw "git checkout $pinnedCommit failed: exit code $LASTEXITCODE" }
        $changed = $true
        $depsStale = $true
    }
}

# 2. Python 의존성: .venv 실행 파일이 없으면 uv sync로 만든다.
$venvPython = Join-Path $installDir '.venv\Scripts\python.exe'
$venvOk = $false
if ((Test-Path $venvPython) -and -not $depsStale) {
    & $venvPython -c 'import ultron' 2>$null
    $venvOk = ($LASTEXITCODE -eq 0)
}
if (-not $venvOk) {
    Write-LogConsole $module 'Installing Python dependencies with uv sync (desktop, voice, ultron-desktop, browser)'
    Push-Location $installDir
    try {
        uv sync --extra desktop --extra voice --extra ultron-desktop --extra browser
        if ($LASTEXITCODE -ne 0) { throw "uv sync failed: exit code $LASTEXITCODE" }
    } finally { Pop-Location }
    if (-not (Test-Path $venvPython)) { throw "venv python not found after uv sync: $venvPython" }
    $changed = $true
}

# 3. frontend 의존성: 설치 완료 표식(.package-lock.json)이 없으면 설치한다.
#    npm 버전은 시험 설치 때 쓴 값으로 고정해 재현성을 맞춘다.
if ($depsStale -or -not (Test-Path (Join-Path $installDir 'frontend\node_modules\.package-lock.json'))) {
    Write-LogConsole $module 'Installing frontend dependencies with npm'
    Push-Location (Join-Path $installDir 'frontend')
    try {
        npx -y npm@11.19.0 install
        if ($LASTEXITCODE -ne 0) { throw "npm install failed: exit code $LASTEXITCODE" }
    } finally { Pop-Location }
    $changed = $true
}

# 3.5 음성 인식 GPU: NVIDIA GPU가 있으면 cublas를 venv에 넣고, desktop 앱 음성 인식을
#    GPU 우선(시험 전사 실패 시 CPU 자동 복귀)으로 패치한다. 웨이크워드는 상시 대기라 CPU로 둔다.
#    실측(2026-12-26, GTX 1060): 4.61초 음성 base.en 전사 CPU 0.763초에서 GPU 0.220초.
$cublasDll = Join-Path $installDir '.venv\Lib\site-packages\nvidia\cublas\bin\cublas64_12.dll'
if ((Get-Command nvidia-smi -ErrorAction SilentlyContinue) -and -not (Test-Path $cublasDll)) {
    Write-LogConsole $module 'Installing nvidia-cublas-cu12 for GPU speech recognition (about 600MB download)'
    uv pip install --python $venvPython 'nvidia-cublas-cu12==12.9.2.10'
    if ($LASTEXITCODE -ne 0) {
        Write-LogConsole $module "nvidia-cublas-cu12 install failed (exit $LASTEXITCODE); speech recognition stays on CPU"
    }
    $changed = $true
}
$patchScript = @'
import sys
from pathlib import Path

path = Path(sys.argv[1]) / "src" / "ultron" / "ultron_desktop.py"
text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
if "silent_sdk patch v2" in text:
    print("already")
    raise SystemExit(0)
helper_lines = [
    "",
    "",
    "def _stt_device() -> str:",
    '    """GPU STT when CUDA + cublas are present, else CPU (silent_sdk patch v2)."""',
    "    try:",
    "        import ctranslate2",
    "        import site",
    "",
    "        if ctranslate2.get_cuda_device_count() >= 1:",
    "            for base in site.getsitepackages():",
    '                dll_dir = os.path.join(base, "nvidia", "cublas", "bin")',
    '                if os.path.isfile(os.path.join(dll_dir, "cublas64_12.dll")) and os.path.isfile(',
    '                    os.path.join(dll_dir, "cublasLt64_12.dll")',
    "                ):",
    '                    globals().setdefault("_stt_dll_dirs", []).append(',
    "                        os.add_dll_directory(dll_dir)",
    "                    )",
    '                    if dll_dir not in os.environ.get("PATH", ""):',
    '                        os.environ["PATH"] = dll_dir + os.pathsep + os.environ.get("PATH", "")',
    '                    log.info("STT device: cuda")',
    '                    return "cuda"',
    "    except Exception:",
    '        log.exception("STT GPU check failed; using CPU")',
    '    log.info("STT device: cpu")',
    '    return "cpu"',
    "",
    "",
    "def _make_stt():",
    '    """Build the STT model, proving GPU encode works before trusting it."""',
    "    from faster_whisper import WhisperModel",
    "",
    '    name = os.environ.get("ULTRON_DESKTOP_STT", "base.en")',
    "    device = _stt_device()",
    '    model = WhisperModel(name, device=device, compute_type="int8")',
    '    if device == "cuda":',
    "        try:",
    "            segs, _ = model.transcribe(",
    "                np.zeros(8000, dtype=np.float32),",
    '                language="en",',
    "                beam_size=1,",
    "                without_timestamps=True,",
    "            )",
    "            list(segs)",
    "        except Exception:",
    '            log.exception("GPU STT test failed; falling back to CPU")',
    '            return WhisperModel(name, device="cpu", compute_type="int8")',
    "    return model",
    "",
]
helper = "\n".join(helper_lines) + "\n"
assert text.count("\nclass Ears:\n") == 1, "Ears anchor not found"
if "_stt_device" in text:
    # v1 패치 업그레이드: 헬퍼 본문은 그대로 두고 _make_stt만 더한다.
    make_lines = helper_lines[helper_lines.index("def _make_stt():") - 2:]
    text = text.replace(
        "(silent_sdk patch)", "(silent_sdk patch v2)"
    ).replace("\nclass Ears:\n", "\n".join(make_lines) + "\n\nclass Ears:\n")
else:
    text = text.replace("\nclass Ears:\n", helper + "\nclass Ears:\n")
for device in ('"cpu"', "_stt_device()"):
    old_lines = [
        "        stt = WhisperModel(",
        '            os.environ.get("ULTRON_DESKTOP_STT", "base.en"),',
        "            device=" + device + ",",
        '            compute_type="int8",',
        "        )",
    ]
    old = "\n".join(old_lines)
    if text.count(old) == 1:
        text = text.replace(old, "        stt = _make_stt()")
        break
else:
    raise AssertionError("stt anchor not found")
path.write_text(text, encoding="utf-8", newline="")
print("patched")
'@
$patchResult = $patchScript | & $venvPython - $installDir
if ($LASTEXITCODE -ne 0) {
    Write-LogConsole $module 'GPU speech recognition patch failed; speech recognition stays on CPU'
    $changed = $true
} elseif ($patchResult -contains 'patched') {
    Write-LogConsole $module 'GPU speech recognition patch applied to ultron_desktop.py (restart the Ultron app to apply)'
    $changed = $true
}

# 4. 두뇌 연결 설정 보장: provider·주소·모델은 고정값으로 맞추고, API 키는 기존 값을
#    유지한다. 키가 비어 있으면 OmniRoute .env의 발급 키로 채우고, 그것도 없으면
#    빠진 것을 로그에 남긴다. 비밀값은 만들지 않고 출력하지도 않는다.
$guaranteed = [ordered]@{
    ULTRON_PROVIDER    = 'custom'
    ULTRON_API_BASE    = 'http://127.0.0.1:20128/v1'
    ULTRON_BRAIN_MODEL = 'vaaya/deepseek/deepseek-v4.1-flash:free'
}
if (-not (Test-Path $configDir)) { New-Item -ItemType Directory -Force $configDir | Out-Null }
$lines = @()
if (Test-Path $configPath) { $lines = @(Get-Content $configPath -Encoding UTF8) }
$values = @{}
foreach ($line in $lines) {
    if ($line -match '^([A-Za-z_][A-Za-z0-9_]*)=(.*)$') { $values[$matches[1]] = $matches[2] }
}
foreach ($key in $guaranteed.Keys) {
    if ($values[$key] -ne $guaranteed[$key]) {
        $lines = @($lines | Where-Object { $_ -notmatch "^$key=" }) + "$key=$($guaranteed[$key])"
        $values[$key] = $guaranteed[$key]
        $changed = $true
    }
}
if ([string]::IsNullOrWhiteSpace($values['ULTRON_API_KEY'])) {
    $omniEnv = Join-Path $PSScriptRoot '..\docker\omniroute\.env'
    $omniKey = $null
    if (Test-Path $omniEnv) {
        foreach ($line in Get-Content $omniEnv) {
            if ($line -match '^OMNIROUTE_API_KEY=(.+)$') { $omniKey = $matches[1].Trim() }
        }
    }
    if ($omniKey -and $omniKey -notlike 'change-me*') {
        $lines = @($lines | Where-Object { $_ -notmatch '^ULTRON_API_KEY=' }) + "ULTRON_API_KEY=$omniKey"
        $changed = $true
        Write-LogConsole $module 'ULTRON_API_KEY filled from the OmniRoute .env issued key'
    } else {
        Write-LogConsole $module 'ULTRON_API_KEY is empty and no OmniRoute issued key was found; fill it in cloud-keys.env manually'
    }
}
if ($changed) {
    [IO.File]::WriteAllLines($configPath, $lines, (New-Object Text.UTF8Encoding($false)))
}

# 5. 서버 예약 작업: 트리거 없이 등록만 한다 (자동 시작 기본 꺼짐 유지).
#    S4U 세션 0에서 헤드리스로 돌려 창·포커스를 건드리지 않는다.
$modulePath = Join-Path $PSScriptRoot 'setup-openultron.ps1'
$desiredArgument = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$modulePath`" -Serve"
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
$hasTrigger = $task -and @($task.Triggers | Where-Object { $_.CimClass.CimClassName }).Count -gt 0
$taskOk = $task -and -not $hasTrigger -and @($task.Actions | Where-Object { $_.Arguments -eq $desiredArgument }).Count -gt 0
if (-not $taskOk) {
    $action = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument $desiredArgument
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited
    Register-ScheduledTask -TaskName $taskName -Action $action -Principal $principal -Force | Out-Null
    Write-LogConsole $module "Scheduled task '$taskName' registered (manual start, autostart off)"
    $changed = $true
}

# 6. 서버 상태는 확인만 한다. 셋업이 서버를 켜거나 끄지 않는다.
$healthy = $false
try {
    $response = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/health' -UseBasicParsing -TimeoutSec 5
    $healthy = ($response.StatusCode -eq 200)
} catch { $healthy = $false }

if (-not $changed) {
    Write-LogConsole $module "OpenUltron is already installed and configured, skipped (server healthy: $healthy)"
    $global:SetupStepSkipped = $true
} else {
    Write-LogConsole $module "OpenUltron installed and configured at $installDir (server healthy: $healthy; start it with the '$taskName' task or Start Ultron.cmd)"
}
