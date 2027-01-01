# 숨은 이스터 에그: 일반 명령 화면에서 `iddqd` 입력을 감지해 오리지널 둠(doom-ascii)을 실행한다.
# doom_ascii 바이너리와 WAD는 저장소에 넣지 않으며, 사용자가 직접 준비하거나 안내 화면에서 y로 동의할 때만 내려받는다.
# Python 표준 라이브러리만 사용한다.
from __future__ import annotations

import io
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile

from tui_keys import normalize_hotkey

# 시퀀스·에셋 계약
IDDQD_SEQUENCE = "iddqd"
DEFAULT_TIMEOUT_S = 3.0

ENV_DOOM_DIR = "SILENT_HUB_DOOM_DIR"
ENV_DOOM_WAD = "SILENT_HUB_DOOM_WAD"
ENV_DOOM_SCALING = "SILENT_HUB_DOOM_SCALING"
DOOM_HOME_SUBPATH = (".silent-hub", "doom")

BINARY_NAMES = ("doom_ascii", "doom_ascii.exe", "doom-ascii", "doom-ascii.exe")
WAD_NAMES = ("doom.wad", "doom2.wad", "doom1.wad", "freedoom1.wad", "freedoom2.wad")
DOOM_CHARS = ("block", "ascii", "braille")
DEFAULT_CHARS = "block"
DEFAULT_SCALING = 3
LEGACY_WINDOWS_SCALING = 4

DOOM_REPO_URL = "https://github.com/wojciech-graj/doom-ascii"
DOOM_RELEASES_URL = "https://github.com/wojciech-graj/doom-ascii/releases"
DOOM_RELEASE_API = "https://api.github.com/repos/wojciech-graj/doom-ascii/releases/latest"
DOWNLOAD_USER_AGENT = "silent-hub-doom-launcher"
DOWNLOAD_TIMEOUT_S = 15
CLEAR_SCREEN = "\x1b[H\x1b[J"

# tools/silent-log를 쓸 수 있으면 logfmt 한 줄로 남기고, 없으면 stderr 폴백으로 남긴다(macros.py와 같은 방식).
_SILENT_LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "silent-log")
if _SILENT_LOG_DIR not in sys.path:
    sys.path.insert(0, _SILENT_LOG_DIR)
try:
    import silent_log  # type: ignore
except Exception:  # 단독 실행 등 silent-log가 없는 환경에서는 stderr 폴백만 쓴다
    silent_log = None


def _log(level, msg, **fields):
    """DOOM 런처 이벤트를 logfmt 한 줄로 남긴다(메시지는 영어)."""
    if silent_log is not None:
        silent_log.log(level, msg, **fields)
        return
    parts = [f"level={level}", "module=silent-hub-doom", f"msg={json.dumps(msg, ensure_ascii=False)}"]
    for key, value in fields.items():
        parts.append(f"{key}={json.dumps(str(value), ensure_ascii=False)}")
    sys.stderr.write(" ".join(parts) + "\n")


class IddqdDetector:
    """일반 명령 화면의 키 입력에서 `iddqd` 시퀀스를 감지한다.

    - 대소문자 구분 없음(tui_keys.normalize_hotkey로 두벌식 한글 자모도 같은 물리 키로 본다)
    - timeout_s 안에 이어서 입력돼야 하며, 중간에 다른 키가 오면 진행을 버린다
    - 겹친 입력(`i i d d q d`)도 놓치지 않는다
    - 시퀀스가 완성되면 True를 돌려주고 진행을 초기화한다
    """

    def __init__(self, timeout_s=DEFAULT_TIMEOUT_S, clock=time.monotonic):
        self.timeout_s = float(timeout_s)
        self._clock = clock
        self._matched = ""
        self._last_at = None

    @property
    def pending(self):
        """지금까지 맞춘 접두사. 비어 있으면 시퀀스 진행 중이 아니다."""
        return self._matched

    def reset(self):
        """진행 중인 시퀀스를 버린다."""
        self._matched = ""
        self._last_at = None

    def feed(self, key, now=None):
        """키 하나를 먹여 시퀀스가 완성되면 True, 아니면 False."""
        if not key:
            return False
        now = self._clock() if now is None else float(now)
        if self._last_at is not None and now - self._last_at > self.timeout_s:
            self.reset()
        if len(key) != 1:
            self.reset()  # enter·방향키·click 같은 특수 키는 오타로 보고 진행을 버린다
            return False
        candidate = self._matched + normalize_hotkey(key)
        if candidate == IDDQD_SEQUENCE:
            self.reset()
            return True
        # 시퀀스의 접두사로 다시 시작할 수 있는 가장 긴 접미사만 남긴다(겹친 입력 처리).
        suffix = ""
        for size in range(min(len(candidate), len(IDDQD_SEQUENCE) - 1), 0, -1):
            tail = candidate[-size:]
            if IDDQD_SEQUENCE.startswith(tail):
                suffix = tail
                break
        self._matched = suffix
        self._last_at = now if suffix else None
        return False


def doom_search_dirs(env=None, home=None):
    """에셋 탐색 폴더: SILENT_HUB_DOOM_DIR → ~/.silent-hub/doom 순서(중복 제거)."""
    env = os.environ if env is None else env
    home_dir = os.path.expanduser("~") if home is None else str(home)
    dirs = []
    custom = str(env.get(ENV_DOOM_DIR) or "").strip()
    if custom:
        dirs.append(os.path.expandvars(os.path.expanduser(custom)))
    default_dir = os.path.join(home_dir, *DOOM_HOME_SUBPATH)
    if default_dir not in dirs:
        dirs.append(default_dir)
    return dirs


def _list_dir_files(directory):
    """폴더 안 파일을 소문자 이름 → 실제 경로로 돌려준다(없거나 못 읽으면 빈 dict)."""
    try:
        names = os.listdir(directory)
    except OSError:  # 폴더가 없거나 읽을 수 없으면 다음 후보로 넘어간다
        return {}
    files = {}
    for name in names:
        path = os.path.join(directory, name)
        if os.path.isfile(path) and name.lower() not in files:
            files[name.lower()] = path
    return files


def find_doom_binary(env=None, home=None, which=None):
    """doom_ascii 실행 파일 경로: 탐색 폴더 → PATH 순서, 없으면 None."""
    for directory in doom_search_dirs(env=env, home=home):
        files = _list_dir_files(directory)
        for name in BINARY_NAMES:
            if name in files:
                return files[name]
    which = shutil.which if which is None else which
    for name in BINARY_NAMES:
        found = which(name)
        if found:
            return found
    return None


def find_doom_wad(env=None, home=None):
    """WAD 파일 경로: SILENT_HUB_DOOM_WAD 최우선 → 탐색 폴더의 우선순위 WAD(대소문자 무시)."""
    env = os.environ if env is None else env
    override = str(env.get(ENV_DOOM_WAD) or "").strip()
    if override:
        path = os.path.expandvars(os.path.expanduser(override))
        if os.path.isfile(path):
            return path
        _log("warn", "doom wad override missing", env=ENV_DOOM_WAD, path=path)
    for directory in doom_search_dirs(env=env, home=home):
        files = _list_dir_files(directory)
        for name in WAD_NAMES:
            if name in files:
                return files[name]
    return None


def find_doom_assets(env=None, home=None, which=None):
    """바이너리·WAD 탐색 결과를 한 번에 돌려준다.

    반환: {"binary": 경로|None, "wad": 경로|None, "missing": ["binary"|"wad"...],
           "dir": 설치·안내에 쓸 첫 번째 탐색 폴더, "dirs": 탐색 폴더 목록}
    """
    env = os.environ if env is None else env
    dirs = doom_search_dirs(env=env, home=home)
    binary = find_doom_binary(env=env, home=home, which=which)
    wad = find_doom_wad(env=env, home=home)
    missing = []
    if not binary:
        missing.append("binary")
    if not wad:
        missing.append("wad")
    return {"binary": binary, "wad": wad, "missing": missing, "dir": dirs[0], "dirs": dirs}


def doom_scaling_default(env=None, os_name=None):
    """기본 scaling: SILENT_HUB_DOOM_SCALING → Windows 레거시 cmd.exe 감지 시 4, 그 외 3."""
    env = os.environ if env is None else env
    raw = str(env.get(ENV_DOOM_SCALING) or "").strip()
    if raw:
        try:
            value = int(raw)
        except ValueError:
            value = 0
        if value >= 1:
            return value
        _log("warn", "invalid doom scaling ignored", env=ENV_DOOM_SCALING, value=raw)
    os_name = os.name if os_name is None else os_name
    # Windows Terminal(WT_SESSION)이나 다른 터미널(TERM_PROGRAM)이 아니면 구형 conhost·cmd.exe로 보고 글자를 키운다.
    if os_name == "nt" and not env.get("WT_SESSION") and not env.get("TERM_PROGRAM"):
        return LEGACY_WINDOWS_SCALING
    return DEFAULT_SCALING


def build_doom_command(binary, wad, *, chars=None, scaling=None, env=None, os_name=None):
    """`doom_ascii -iwad <wad> -chars <block|ascii|braille> -scaling <N>` 인자 목록을 만든다."""
    env = os.environ if env is None else env
    chars = chars if chars in DOOM_CHARS else DEFAULT_CHARS
    if scaling is None:
        scaling = doom_scaling_default(env=env, os_name=os_name)
    try:
        scaling = int(scaling)
    except (TypeError, ValueError):
        scaling = 0
    if scaling < 1:
        scaling = DEFAULT_SCALING
    return [str(binary), "-iwad", str(wad), "-chars", chars, "-scaling", str(scaling)]


def _release_asset_for(assets, sys_platform, machine):
    """공식 릴리스 자산 중 이 OS·아키텍처용 zip을 고른다(없으면 None)."""
    platform_key = str(sys_platform or "").lower()
    machine_key = str(machine or "").lower()
    if platform_key.startswith("win"):
        arch = "i686-w64" if machine_key in ("x86", "i386", "i686") else "x86_64-w64"
        suffix = arch + ".zip"
    elif platform_key.startswith("linux"):
        if machine_key not in ("x86_64", "amd64"):
            return None
        suffix = "x86_64-linux.zip"
    else:
        return None  # macOS 등 공식 바이너리가 없는 플랫폼은 직접 빌드만 안내한다
    for asset in assets or []:
        name = str(asset.get("name") or "").lower()
        if name.endswith(suffix):
            return asset
    return None


def _fetch_bytes(opener, url, *, headers=None, timeout=DOWNLOAD_TIMEOUT_S):
    """opener(urlopen)로 URL 내용을 바이트로 읽는다."""
    request = urllib.request.Request(url, headers=headers or {})
    response = opener(request, timeout=timeout)
    try:
        return response.read()
    finally:
        close = getattr(response, "close", None)
        if callable(close):
            close()


def _download_failed(reason):
    _log("warn", "doom binary download failed", reason=reason)
    return {"ok": False, "path": None, "error": reason}


def _extract_zip(payload, dest):
    """zip에서 파일만 꺼내 dest에 평평하게 푼다(폴더 경로가 붙은 항목은 이름만 쓴다)."""
    os.makedirs(dest, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = os.path.basename(info.filename.replace("\\", "/"))
            if not name or name in (".", ".."):
                continue
            with archive.open(info) as src, open(os.path.join(dest, name), "wb") as out:
                shutil.copyfileobj(src, out)


def _make_executable(path):
    """POSIX에서 내려받은 실행 파일에 실행 권한을 준다(Windows는 그대로)."""
    if os.name == "nt":
        return
    try:
        os.chmod(path, os.stat(path).st_mode | 0o755)
    except OSError:  # 권한 변경 실패는 실행 시점 오류 메시지로 확인한다
        pass


def download_doom_ascii(dest_dir=None, *, env=None, home=None, sys_platform=None, machine=None,
                        opener=None):
    """공식 GitHub Releases의 doom_ascii를 dest_dir에 내려받아 설치한다(사용자가 y를 눌렀을 때만 호출).

    반환: {"ok": bool, "path": 설치된 실행 파일 경로|None, "error": 실패 사유|""}
    """
    env = os.environ if env is None else env
    sys_platform = sys.platform if sys_platform is None else sys_platform
    machine = platform.machine() if machine is None else machine
    opener = urllib.request.urlopen if opener is None else opener
    dest = dest_dir or doom_search_dirs(env=env, home=home)[0]
    _log("info", "doom binary download start", platform=sys_platform, machine=machine, dest=dest)
    try:
        raw = _fetch_bytes(opener, DOOM_RELEASE_API, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": DOWNLOAD_USER_AGENT,
        })
        release = json.loads(raw.decode("utf-8"))
        asset = _release_asset_for(release.get("assets") or [], sys_platform, machine)
        if asset is None:
            return _download_failed("이 플랫폼에 맞는 공식 doom_ascii 릴리스 파일이 없습니다")
        payload = _fetch_bytes(opener, asset["browser_download_url"],
                               headers={"User-Agent": DOWNLOAD_USER_AGENT})
        _extract_zip(payload, dest)
    except (urllib.error.URLError, OSError, ValueError, zipfile.BadZipFile) as exc:
        return _download_failed(f"다운로드 실패: {exc}")
    files = _list_dir_files(dest)
    binary = next((files[name] for name in BINARY_NAMES if name in files), None)
    if not binary:
        return _download_failed("내려받은 파일에 doom_ascii 실행 파일이 없습니다")
    _make_executable(binary)
    _log("info", "doom binary installed", path=binary)
    return {"ok": True, "path": binary, "error": ""}


def render_guidance_screen(assets, notice=""):
    """바이너리·WAD가 없을 때 보여 줄 안내 화면 문자열(누락 항목·공식 링크·설치 경로)."""
    missing = set(assets.get("missing") or [])
    lines = [
        "DOOM — 오리지널 둠 터미널 런처 (doom-ascii)",
        "",
    ]
    if "binary" in missing:
        lines.append("[누락] doom_ascii 실행 파일")
    if "wad" in missing:
        lines.append("[누락] WAD 파일 (DOOM.WAD 등)")
    lines += [
        "",
        "doom_ascii는 소리를 지원하지 않습니다(터미널 ASCII 렌더링 전용).",
        "파일은 자동으로 내려받지 않습니다. 아래 방법으로 직접 준비하세요.",
        "",
        "1) doom_ascii 실행 파일 (Windows는 doom_ascii.exe)",
        f"   - 공식 저장소: {DOOM_REPO_URL}",
        f"   - 릴리스 내려받기: {DOOM_RELEASES_URL}",
        "   - 받은 실행 파일을 이 폴더에 넣으세요: ~/.silent-hub/doom/",
        "     (Windows: %USERPROFILE%\\.silent-hub\\doom\\)",
        "",
        "2) WAD 파일 (게임 데이터)",
        "   - 본인이 가진 DOOM.WAD / doom2.wad 또는 무료 shareware doom1.wad",
        "   - 같은 폴더(~/.silent-hub/doom/)에 넣으세요.",
        "   - 찾는 순서: DOOM.WAD → doom2.wad → doom1.wad → freedoom1.wad → freedoom2.wad",
        "   - 다른 폴더·파일 지정: SILENT_HUB_DOOM_DIR / SILENT_HUB_DOOM_WAD 환경변수",
    ]
    if notice:
        lines += ["", notice]
    lines.append("")
    if "binary" in missing:
        lines.append("[y] doom_ascii 자동 내려받기 시도   [아무 키] silent-hub로 복귀")
    else:
        lines.append("[아무 키] silent-hub로 복귀")
    return "\n".join(lines) + "\n"


def _default_write(text):
    sys.stdout.write(text)
    sys.stdout.flush()


def _default_read_key(timeout=0.5):
    """기본 키 읽기(단독 실행·테스트용): 표준 입력에서 한 글자. 입력이 닫혔으면 None."""
    try:
        char = sys.stdin.read(1)
    except OSError:  # 입력이 닫힌 환경에서는 더 기다리지 않고 복귀한다
        return None
    return char or None


def _wait_for_key(read_key, timeout=0.5):
    """안내 화면에서 키 하나를 받을 때까지 기다린다(입력이 닫히면 빈 문자열)."""
    while True:
        key = read_key(timeout)
        if key is None:
            return ""
        if key:
            return key


def launch_doom(*, suspend_terminal=None, resume_terminal=None, runner=None, read_key=None,
                write=None, env=None, home=None, os_name=None, sys_platform=None, machine=None,
                which=None, opener=None):
    """`iddqd`가 감지됐을 때 호출한다: 에셋 확인 → 안내 화면 또는 doom_ascii 실행 → TUI 복귀.

    suspend_terminal/resume_terminal은 tui.py의 터미널 상태 전환 콜백이다. 반환값은 상태줄에 쓸 안내 문구다.
    """
    env = os.environ if env is None else env
    write = _default_write if write is None else write
    read_key = _default_read_key if read_key is None else read_key
    runner = subprocess.run if runner is None else runner
    notice = ""
    while True:
        assets = find_doom_assets(env=env, home=home, which=which)
        if assets["binary"] and assets["wad"]:
            break
        _log("warn", "doom assets missing", missing=",".join(assets["missing"]))
        write(CLEAR_SCREEN + render_guidance_screen(assets, notice=notice))
        key = _wait_for_key(read_key)
        if key and key.lower() == "y" and not assets["binary"]:
            write(CLEAR_SCREEN + "doom_ascii 내려받는 중...\n")
            result = download_doom_ascii(assets["dir"], env=env, home=home, sys_platform=sys_platform,
                                         machine=machine, opener=opener)
            if result["ok"]:
                notice = f"doom_ascii 설치됨: {result['path']}"
            else:
                notice = f"자동 내려받기 실패: {result['error']}\n수동 설치 링크: {DOOM_RELEASES_URL}"
            continue
        if resume_terminal is not None:
            resume_terminal()
        return "DOOM: 필요한 파일이 없어 안내 화면을 닫았습니다"

    argv = build_doom_command(assets["binary"], assets["wad"], env=env, os_name=os_name)
    _log("info", "doom launch", binary=str(assets["binary"]), wad=str(assets["wad"]))
    started = time.monotonic()
    if suspend_terminal is not None:
        suspend_terminal()
    status = "ok"
    message = "DOOM 종료 — silent-hub TUI로 복귀"
    try:
        result = runner(argv)
        code = getattr(result, "returncode", 0)
        if code not in (0, None):
            status = "exit_error"
            message = f"DOOM 종료(코드 {code}) — silent-hub TUI로 복귀"
    except KeyboardInterrupt:
        status = "interrupted"
        message = "DOOM 중단 — silent-hub TUI로 복귀"
    except FileNotFoundError as exc:  # 실행 파일이 사라졌거나 실행 권한이 없는 경우
        status = "missing"
        message = f"doom_ascii를 실행할 수 없습니다: {exc}"
    except OSError as exc:  # 실행 실패가 TUI를 죽이지 않게 상태줄 문구로 알린다
        status = "error"
        message = f"doom_ascii 실행 실패: {exc}"
    finally:
        if resume_terminal is not None:
            resume_terminal()
    elapsed_ms = int((time.monotonic() - started) * 1000)
    _log("info" if status == "ok" else "warn", "doom exit", status=status, elapsed_ms=elapsed_ms)
    return message
