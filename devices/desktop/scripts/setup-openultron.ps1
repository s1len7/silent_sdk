# OpenUltron(음성 비서)을 desktop에 설치하고 OmniRoute 두뇌 연결 설정을 보장한다.
# 전체 셋업(setup.ps1) 마지막 단계이며 단독 실행도 된다. 서버 자동 시작은 기본 꺼짐이고,
# 예약 작업 'OpenUltron Server'를 수동으로 시작하거나 Start Ultron.cmd로 앱을 켠다.
# Telemetry(텔레메트리): upstream 전송은 꺼져 있고 로컬 SQLite 기록만 남는다 (README 확인).
param([switch]$Serve)

$repoRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

$installDir = Join-Path $HOME 'OpenUltron'
$configDir = Join-Path $HOME '.openjarvis'
$configPath = Join-Path $configDir 'cloud-keys.env'

# 상태 줄은 silent-log로 보낸다. 단독 실행이면 여기서 불러오고, 없으면 Write-Host로 대체한다.
if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($repoRoot) { Join-Path $repoRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

if ($Serve) {
    # 예약 작업이 사용자 세션에서 헤드리스로 부르는 서버 실행 경로. 콘솔 창은 뜨지 않고, PC 제어로 여는 앱·웹 창만 화면에 뜬다.
    if (-not (Test-Path $configDir)) { New-Item -ItemType Directory -Path $configDir -Force | Out-Null }
    Set-Location $installDir
    $serverLog = Join-Path $configDir 'server.log'
    $serverExe = Join-Path $installDir '.venv\Scripts\python.exe'
    if (Get-Command Write-LogfmtFile -ErrorAction SilentlyContinue) {
        # 서버 출력도 공용 상한(1 MB × 3개 보관 · 회전본 14일 삭제)으로 회전한다.
        & $serverExe -m ultron.cli serve --host 127.0.0.1 --port 8000 2>&1 | ForEach-Object { Write-LogfmtFile $serverLog 'info' ([string]$_) @{ module = 'openultron' } }
    } else {
        & $serverExe -m ultron.cli serve --host 127.0.0.1 --port 8000 *>> $serverLog
    }
    return
}

$ErrorActionPreference = 'Stop'
. (Join-Path $repoRoot 'tools\shared\lib-autostart.ps1')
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
        git -C $installDir checkout --quiet -- src/ultron/ultron_desktop.py src/ultron/ultron_voice.py src/ultron/voice_id.py src/ultron/server/ultron_brain.py frontend/src/pages/UltronPage.tsx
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

# 3.5 음성 인식 GPU·한국어: 웨이크워드·인식·음성을 한국어로 바꾸고, NVIDIA GPU가 있으면 cublas를 venv에 넣고, desktop 앱 음성 인식을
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
if "silent_sdk patch v18" in text:
    print("already")
    raise SystemExit(0)
helper_lines = [
    "",
    "",
    "def _stt_device() -> str:",
    '    """GPU STT when CUDA + cublas are present, else CPU (silent_sdk patch v18)."""',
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
    '    name = os.environ.get("ULTRON_DESKTOP_STT", "base")',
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
    # v1 \ud328\uce58 \uc5c5\uadf8\ub808\uc774\ub4dc: \ud5ec\ud37c \ubcf8\ubb38\uc740 \uadf8\ub300\ub85c \ub450\uace0 _make_stt\ub9cc \ub354\ud55c\ub2e4.
    make_lines = (
        helper_lines[helper_lines.index("def _make_stt():") - 2:]
        if "def _make_stt" not in text
        else []
    )
    text = (
        text.replace("(silent_sdk patch v17)", "(silent_sdk patch v18)")
    .replace("(silent_sdk patch v16)", "(silent_sdk patch v18)")
    .replace("(silent_sdk patch v15)", "(silent_sdk patch v18)")
    .replace("(silent_sdk patch v14)", "(silent_sdk patch v18)")
    .replace("(silent_sdk patch v13)", "(silent_sdk patch v18)")
    .replace("(silent_sdk patch v12)", "(silent_sdk patch v18)")
    .replace("(silent_sdk patch v11)", "(silent_sdk patch v18)")
    .replace("(silent_sdk patch v10)", "(silent_sdk patch v18)")
    .replace("(silent_sdk patch v2)", "(silent_sdk patch v18)")
        .replace("(silent_sdk patch v3)", "(silent_sdk patch v18)")
        .replace("(silent_sdk patch v4)", "(silent_sdk patch v18)")
        .replace("(silent_sdk patch v5)", "(silent_sdk patch v18)")
        .replace("(silent_sdk patch v6)", "(silent_sdk patch v18)")
        .replace("(silent_sdk patch v7)", "(silent_sdk patch v18)")
        .replace("(silent_sdk patch v8)", "(silent_sdk patch v18)")
        .replace("(silent_sdk patch v9)", "(silent_sdk patch v18)")
        .replace("(silent_sdk patch)", "(silent_sdk patch v18)")
        .replace("\nclass Ears:\n", "\n".join(make_lines) + "\n\nclass Ears:\n")
    )
else:
    text = text.replace("\nclass Ears:\n", helper + "\nclass Ears:\n")
combos = (
    [(d, m) for d in ('"cpu"', "_stt_device()") for m in ("base.en", "base")]
    if "stt = _make_stt()" not in text
    else []
)
for device, model_name in combos:
    old_lines = [
        "        stt = WhisperModel(",
        '            os.environ.get("ULTRON_DESKTOP_STT", "' + model_name + '"),',
        "            device=" + device + ",",
        '            compute_type="int8",',
        "        )",
    ]
    old = "\n".join(old_lines)
    if text.count(old) == 1:
        text = text.replace(old, "        stt = _make_stt()")
        break
else:
    assert "stt = _make_stt()" in text, "stt anchor not found"
# \ud55c\uad6d\uc5b4 \uc6e8\uc774\ud06c\uc6cc\ub4dc\u00b7\uc778\uc2dd\u00b7\uc74c\uc131 (silent_sdk patch v18)
ko_pairs = [
    ('+ _ULTRON + r"\\b\\W*"', '+ _ULTRON + r"(?:s|\uc544|\uc57c|\uc774|\uc740|\ub294)?\\W*"'),
    ('r"\\b" + _ULTRON + r"\\b"', '_ULTRON'),
    ('\\b\\W*$"', '(?:\\s*\ud574(?:\uc918)?|\ud574\uc918|\uc918|\uc694)?\\W*$"'),
    ('s["voice"] in ("", "en-GB-RyanNeural")', 's["voice"] == "en-GB-RyanNeural"'),




    ('"ULTRON_DESKTOP_STT", "base.en"', '"ULTRON_DESKTOP_STT", "base"'),
    ("old ron|ultr\u00f3n)", "old ron|ultr\u00f3n|\uc6b8\ud2b8\ub860|\uc6b8\ud2b8\ub7f0|\uc6b8\ud2b8\ub871|\uc62c\ud2b8\ub860)"),
    ("(hey|hi|he|okay|ok)?", "(hey|hi|he|okay|ok|\ud5e4\uc774|\ud558\uc774|\uc624\ucf00\uc774)?"),
    ('WhisperModel("tiny.en"', 'WhisperModel("tiny"'),
    ('language="en",', 'language="ko",'),
    ('hotwords="Ultron"', 'hotwords="\uc6b8\ud2b8\ub860"'),
    ('or "en"', 'or "ko"'),
    ('"voice": "",  # "" = Ultron voice', '"voice": "ko-KR-InJoonNeural",'),
    ('s["voice"] == "en-GB-RyanNeural"', 's["voice"] == "en-GB-RyanNeural"'),
    ('s["voice"] = ""', 's["voice"] = "ko-KR-InJoonNeural"'),
    ('"Yes, sir?"', '"\ub124, \ub9d0\uc500\ud558\uc138\uc694."'),
    ("ruko|bas|chup)", "ruko|bas|chup|\uadf8\ub9cc|\uba48\ucdb0|\uc870\uc6a9\ud788|\ucde8\uc18c)"),
    ("thank you|thanks for watching|you|bye|",
     "thank you|thanks for watching|you|bye|\uac10\uc0ac\ud569\ub2c8\ub2e4|\uc2dc\uccad\ud574 \uc8fc\uc154\uc11c \uac10\uc0ac\ud569\ub2c8\ub2e4|"),
    ('_STT_HINTS = "Ultron, bug bounty, recon, scope, findings, Telegram, Gmail, calendar, reminder, YouTube, Chrome."',
     '_STT_HINTS = "\uc6b8\ud2b8\ub860, \uce98\ub9b0\ub354, \ub9ac\ub9c8\uc778\ub354, \uc720\ud29c\ube0c, \ud06c\ub86c, \ud154\ub808\uadf8\ub7a8, \uc9c0\uba54\uc77c."'),
]
for old, new in ko_pairs:
    if old not in text and new in text:
        continue
    assert old in text, "ko anchor not found: " + old
    text = text.replace(old, new)

# HUD frontend + server voice Korean (silent_sdk patch v18)
root = Path(sys.argv[1])
hud_path = root / "frontend" / "src" / "pages" / "UltronPage.tsx"
hud = hud_path.read_text(encoding="utf-8").replace("\r\n", "\n")
hud_pairs = [
    ("lang: 'en-IN' | 'en-GB' | 'en-US' | 'hi-IN' | 'pt-BR';",
     "lang: 'ko-KR' | 'en-IN' | 'en-GB' | 'en-US' | 'hi-IN' | 'pt-BR';"),
    ("lang: 'en-IN',", "lang: 'ko-KR',"),
    ("if (saved.ultron !== 2) Object.assign(saved, { ultron: 2, engine: 'ultron', accent: 'ultron' });",
     "if (saved.ultron !== 2) Object.assign(saved, { ultron: 2, engine: 'ultron', accent: 'ultron' });\n"
     "    if (saved.ultron !== 4) Object.assign(saved, { ultron: 4, lang: 'ko-KR', engine: 'ultron' });"),
    ("if (saved.ultron !== 3) Object.assign(saved, { ultron: 3, lang: 'ko-KR' });",
     "if (saved.ultron !== 4) Object.assign(saved, { ultron: 4, lang: 'ko-KR', engine: 'ultron' });"),
    ("s.lang === 'pt-BR'",
     "s.lang === 'ko-KR'\n"
     "      ? 'Always reply in Korean, whatever language the request is in. Keep English tech words in Latin letters.'\n"
     "      : s.lang === 'pt-BR'"),
    ("${s.lang === 'hi-IN' ? language :",
     "${s.lang === 'hi-IN' || s.lang === 'ko-KR' ? language :"),
    ("ultra on|\uc6b8\ud2b8\ub860|\uc6b8\ud2b8\ub7f0|\uc6b8\ud2b8\ub871)/i;",
     "ultra on|\uc6b8\ud2b8\ub860|\uc6b8\ud2b8\ub7f0|\uc6b8\ud2b8\ub871|\uc6d4\ud2b8\ub860|\uc6b8\ud2b8\ub86c)/i;"),
    (r"const WAKE = /\b(ultron|ultrons|ultran|altron|alltron|all tron|ul tron|ultra on)\b/i;",
     "const WAKE = /(ultron|ultrons|ultran|altron|alltron|all tron|ul tron|ultra on|"
     "\uc6b8\ud2b8\ub860|\uc6b8\ud2b8\ub7f0|\uc6b8\ud2b8\ub871|\uc6d4\ud2b8\ub860|\uc6b8\ud2b8\ub86c)/i;"),
    ("(stop|wait|hold on|enough|shut up|quiet|ruko|bas|chup|"
     "\uadf8\ub9cc|\uba48\ucdb0|\uc870\uc6a9\ud788|\ucde8\uc18c)(\ud574\uc918|\ud574|\uc918)?\\b",
     "(stop|wait|hold on|enough|shut up|quiet|ruko|bas|chup|"
     "\uadf8\ub9cc|\uba48\ucdb0|\uc870\uc6a9\ud788|\ucde8\uc18c)(\ud574\uc918|\ud574|\uc918)?(?![a-z])"),
    ("(stop|wait|hold on|enough|shut up|quiet|ruko|bas|chup)\\b",
     "(stop|wait|hold on|enough|shut up|quiet|ruko|bas|chup|"
     "\uadf8\ub9cc|\uba48\ucdb0|\uc870\uc6a9\ud788|\ucde8\uc18c)(\ud574\uc918|\ud574|\uc918)?(?![a-z])"),
    ("|| 'Yes?'", "|| '\\ub124?'"),
    ('<option value="en-IN">English (India)</option>',
     '<option value="ko-KR">\ud55c\uad6d\uc5b4</option>\n'
     '                <option value="en-IN">English (India)</option>'),
    ('<option value="ko-KR">\ud55c\uad6d\uc5b4</option>', '<option value="ko-KR">Korean</option>'),
    ("{settings.engine === 'browser' ? (",
     "{settings.engine === 'ultron' ? (\n              <label>\n                Voice\n                <select value=\"ko-KR-InJoonNeural\" disabled>\n                  <option value=\"ko-KR-InJoonNeural\">InJoon \u2014 Korean male</option>\n                </select>\n              </label>\n            ) : settings.engine === 'browser' ? ("),
    ("kokoroVoice: string;", "kokoroVoice: string;\n  ultronVoice: string;"),
    ("kokoroVoice: 'bm_george',", "kokoroVoice: 'bm_george',\n  ultronVoice: 'ko-KR-InJoonNeural',"),
    ("async function ultronSpeech(text: string, signal?: AbortSignal): Promise<Blob> {",
     "async function ultronSpeech(text: string, signal?: AbortSignal, voice?: string): Promise<Blob> {"),
    ("body: JSON.stringify({ text: text.slice(0, 1500) }),",
     "body: JSON.stringify({ text: text.slice(0, 1500), voice }),"),
    ("ultronSpeech(clean, abort.signal)", "ultronSpeech(clean, abort.signal, s.ultronVoice)"),
    ("ultronSpeech(part)", "ultronSpeech(part, undefined, s.ultronVoice)"),
    ('<select value="ko-KR-InJoonNeural" disabled>\n                  <option value="ko-KR-InJoonNeural">InJoon \u2014 Korean male</option>\n                </select>',
     '<select value={settings.ultronVoice} onChange={(e) => update({ ultronVoice: e.target.value })}>\n                  <option value="ko-KR-InJoonNeural">InJoon \u2014 Korean male</option>\n                  <option value="ko-KR-HyunsuMultilingualNeural">Hyunsu \u2014 Korean male</option>\n                  <option value="ko-KR-SunHiNeural">SunHi \u2014 Korean female</option>\n                </select>'),
    ("orb: 'neural',", "orb: 'classic',"),
    ("if (saved.orb !== 'neural' && saved.orb !== 'classic') delete saved.orb;",
     "saved.orb = 'classic';"),
    ("const [support, setSupport] = useState(() => !onPhone() && !sessionStorage.getItem('ultron.support'));",
     "const [support, setSupport] = useState(() => false);"),
    ("callMe: '\uc8fc\uc778\ub2d8',", "callMe: '\ub2d8',"),
    ("if (saved.ultron !== 5) Object.assign(saved, { ultron: 5, lang: 'ko-KR', engine: 'ultron', callMe: '\uc8fc\uc778\ub2d8' });",
     "if (saved.ultron !== 6) Object.assign(saved, { ultron: 6, lang: 'ko-KR', engine: 'ultron', callMe: '\ub2d8' });"),
    ("callMe: 'sir',", "callMe: '\ub2d8',"),
    ("if (saved.ultron !== 4) Object.assign(saved, { ultron: 4, lang: 'ko-KR', engine: 'ultron' });",
     "if (saved.ultron !== 6) Object.assign(saved, { ultron: 6, lang: 'ko-KR', engine: 'ultron', callMe: '\ub2d8' });"),
    ("${s.callMe || '\uc8fc\uc778\ub2d8'}", "${s.callMe || '\ub2d8'}"),
    ("${s.callMe || 'sir'}", "${s.callMe || '\ub2d8'}"),
    ("const reply: string[] = spokenRef.current.toLowerCase().match(/[a-z0-9']+/g) ?? [];",
     "const reply: string[] = spokenRef.current.toLowerCase().match(/[a-z0-9'\\uac00-\\ud7a3]+/g) ?? [];"),
    ("const all: string[] = heard.toLowerCase().match(/[a-z0-9']+/g) ?? [];",
     "const all: string[] = heard.toLowerCase().match(/[a-z0-9'\\uac00-\\ud7a3]+/g) ?? [];"),
    ("const words = all.filter((w) => w.length > 3);",
     "const words = all.filter((w) => w.length > 1);"),
    ("const norm = (w: string) => w.toLowerCase().replace(/[^a-z0-9']/g, '');",
     "const norm = (w: string) => w.toLowerCase().replace(/[^a-z0-9'\\uac00-\\ud7a3]/g, '');"),
    ("if (!/[a-z0-9\\u0900-\\u097f]/i.test(clean)) return;",
     "if (!/[a-z0-9\\u0900-\\u097f\\uac00-\\ud7a3]/i.test(clean)) return;"),
    ("const hindi = /[\\u0900-\\u097f]/.test(text);",
     "const hindi = /[\\u0900-\\u097f]/.test(text);\n"
     "        const korean = /[\\uac00-\\ud7a3]/.test(text);"),
    ("speakNative(text, hindi ? 'hi-IN' : s.lang)",
     "speakNative(text, hindi ? 'hi-IN' : korean ? 'ko-KR' : s.lang)"),
    ("const v = hindi ? speechSynthesis.getVoices().find((x) => x.lang === 'hi-IN') : pickBrowserVoice(s.browserVoice);",
     "const v = hindi ? speechSynthesis.getVoices().find((x) => x.lang === 'hi-IN') "
     ": korean ? speechSynthesis.getVoices().find((x) => x.lang.startsWith('ko')) "
     ": pickBrowserVoice(s.browserVoice);"),
    ("if (hindi) u.lang = 'hi-IN';",
     "if (hindi) u.lang = 'hi-IN';\n        if (korean) u.lang = 'ko-KR';"),
]
for old, new in hud_pairs:
    if new in hud:
        continue
    assert old in hud, "hud anchor not found: " + old[:60]
    hud = hud.replace(old, new)
hud_path.write_text(hud, encoding="utf-8", newline="")
voice_path = root / "src" / "ultron" / "ultron_voice.py"
voice = voice_path.read_text(encoding="utf-8").replace("\r\n", "\n")
voice = voice.replace('"en-US-ChristopherNeural"', '"ko-KR-InJoonNeural"')
voice_path.write_text(voice, encoding="utf-8", newline="")
vid_path = root / "src" / "ultron" / "voice_id.py"
vid = vid_path.read_text(encoding="utf-8").replace("\r\n", "\n")
vid_pairs = [
    ('"Ultron, what\'s the weather like today?"',
     '"\uc6b8\ud2b8\ub860, \uc624\ub298 \ub0a0\uc528 \uc5b4\ub54c?"'),
    ('"Ultron, open my email and read the latest message."',
     '"\uc6b8\ud2b8\ub860, \uc774\uba54\uc77c \uc5f4\uace0 \ucd5c\uc2e0 \uba54\uc77c \uc77d\uc5b4\uc918."'),
    ('"Ultron, set a timer for ten minutes and remind me to stretch."',
     '"\uc6b8\ud2b8\ub860, \uc2ed \ubd84 \ud0c0\uc774\uba38 \ub9de\ucd94\uace0 \uc2a4\ud2b8\ub808\uce6d\ud558\ub77c\uace0 \uc54c\ub824\uc918."'),
]
for old, new in vid_pairs:
    if new in vid:
        continue
    assert old in vid, "voice_id anchor not found: " + old[:40]
    vid = vid.replace(old, new)
vid_path.write_text(vid, encoding="utf-8", newline="")

brain_path = root / "src" / "ultron" / "server" / "ultron_brain.py"
brain = brain_path.read_text(encoding="utf-8").replace("\r\n", "\n")
for old, new in [
    ("class _SpeakRequest(BaseModel):\n    text: str = Field(max_length=1500)",
     "class _SpeakRequest(BaseModel):\n    text: str = Field(max_length=1500)\n    voice: str | None = None"),
    ("audio, sr = ultron_voice.synth(req.text)",
     "allowed = {\"ko-KR-InJoonNeural\", \"ko-KR-HyunsuMultilingualNeural\", \"ko-KR-SunHiNeural\"}\n        audio, sr = ultron_voice.synth(req.text, req.voice if req.voice in allowed else None)"),
]:
    if new in brain:
        continue
    assert old in brain, "brain anchor not found: " + old[:40]
    brain = brain.replace(old, new, 1)
brain_path.write_text(brain, encoding="utf-8", newline="")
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
# 한국어 다국어 모델(tiny·base)을 셋업 단계에서 확보한다. 캐시에 있으면 빠르다.
& $venvPython -c "from huggingface_hub import snapshot_download; [snapshot_download('Systran/faster-whisper-' + m) for m in ('tiny', 'base')]"
if ($LASTEXITCODE -ne 0) {
    Write-LogConsole $module 'Whisper model download failed; the app will retry on first start'
}

# 4. 두뇌 연결 설정 보장: provider·주소·모델은 고정값으로 맞추고, API 키는 기존 값을
#    유지한다. 키가 비어 있으면 OmniRoute .env의 발급 키로 채우고, 그것도 없으면
#    빠진 것을 로그에 남긴다. 비밀값은 만들지 않고 출력하지도 않는다.
$guaranteed = [ordered]@{
    ULTRON_PROVIDER    = 'custom'
    ULTRON_API_BASE    = 'http://silent-nas.local:20128/v1'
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
#    Interactive로 사용자 세션에서 헤드리스로 돌린다. PC 제어(앱·웹 열기, 창 찾기)는
#    실제 화면 세션에서 동작해야 하며 세션 0에서 연 창은 화면에 뜨지 않는다. 로그인 전에는 시작되지 않는다.
$modulePath = Join-Path $PSScriptRoot 'setup-openultron.ps1'
$desiredArgument = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$modulePath`" -Serve"
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
$hasTrigger = $task -and @($task.Triggers | Where-Object { $_.CimClass.CimClassName }).Count -gt 0
$taskOk = $task -and -not $hasTrigger -and $task.Principal.LogonType -eq 'Interactive' -and @($task.Actions | Where-Object { $_.Arguments -eq $desiredArgument }).Count -gt 0 -and
    $task.Settings.RestartCount -eq 3 -and "$($task.Settings.RestartInterval)" -eq 'PT1M'
if (-not $taskOk) {
    Register-AutostartTask -TaskName $taskName -Execute 'conhost.exe' -Argument $desiredArgument `
        -Trigger None -LogonType Interactive -RunLevel Limited -RestartCount 3 -RestartIntervalMinutes 1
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
