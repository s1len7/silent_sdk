# 공용 코어 음성 상태·진단·캡션·레벨 공유 파일 계약 — tmp/voice-{state,diagnostics,caption,level}.*.
# Python standard library only. core.py가 모든 공개/비공개 이름을 재수출한다.
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path


def _core():
    """core 진입점(facade)을 호출 시점에 읽는다 — core.HERE 패치와 순환 import를 피한다."""
    import core  # noqa: PLC0415
    return core


VOICE_STATES = ("IDLE", "LISTENING", "PROCESSING")


def voice_state_path(base_dir=None):
    """Return the shared voice-state file path (repo tmp/voice-state.txt)."""
    base = base_dir or _core().HERE
    return os.path.normpath(os.path.join(base, "..", "..", "tmp", "voice-state.txt"))


def write_voice_state(state, base_dir=None):
    """Persist the current voice state (IDLE/LISTENING/PROCESSING) to the shared file."""
    state = str(state or "").strip().upper()
    if state not in VOICE_STATES:
        raise ValueError(f"unsupported voice state: {state!r} (expected one of {VOICE_STATES})")
    path = voice_state_path(base_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(state)
        fh.flush()
    return path


def read_voice_state(base_dir=None, max_age=30.0):
    """Return the shared voice state, or IDLE when missing, stale or unknown."""
    path = voice_state_path(base_dir)
    try:
        if max_age is not None and time.time() - os.path.getmtime(path) > max_age:
            return "IDLE"
        with open(path, encoding="utf-8") as fh:
            state = fh.read().strip().upper()
    except OSError:
        return "IDLE"
    return state if state in VOICE_STATES else "IDLE"


# --- 음성 진단 공유 파일 ---------------------------------------------------
# 웨이크워드가 tmp/voice-diagnostics.json에 마지막 점수·감지·마이크 생존을 쓰고,
# Nexus가 읽어 진단 한 줄로 보여 준다. 안 될 때 이유를 구분하기 위한 것이다.
VOICE_DIAGNOSTICS_FILENAME = "voice-diagnostics.json"


def voice_diagnostics_path(base_dir=None):
    base = base_dir or _core().HERE
    return Path(os.path.normpath(os.path.join(base, "..", "..", "tmp", VOICE_DIAGNOSTICS_FILENAME)))


def write_voice_diagnostics(data, base_dir=None):
    path = voice_diagnostics_path(base_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return path


def read_voice_diagnostics(base_dir=None):
    try:
        return json.loads(voice_diagnostics_path(base_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# --- 음성 캡션 공유 계약 (윈도우 하단 오버레이 + TUI 내부 캡션) -----------------
# wakeword가 tmp/voice-caption.json에 한 줄 캡션(문구·점 색·만료 시각)을 원자적으로
# 쓰고, 윈도우 오버레이(caption.ps1)와 TUI(tui.render_nexus_frame)가 같은 파일을 읽는다.
# 문구·정규화·최대 길이·단계별 표시 시간은 이 절 한 곳에만 둔다.
VOICE_CAPTION_FILENAME = "voice-caption.json"
VOICE_CAPTION_PID_FILENAME = "voice-caption.pid"
CAPTION_SCRIPT_DIR = "control-chat-ui"
CAPTION_SCRIPT_NAME = "caption.ps1"
CAPTION_POSIX_SCRIPT_NAME = "caption_posix.py"
CAPTION_MAX_CHARS = 64
CAPTION_ELLIPSIS = "…"
CAPTION_TONE_NORMAL = "normal"
CAPTION_TONE_RECORDING = "recording"
CAPTION_DEFAULT_TTL = 3.0
CAPTION_SPEECH_SECONDS_PER_CHAR = 0.18
CAPTION_SPEECH_MIN_SECONDS = 3.0
CAPTION_SPEECH_MAX_SECONDS = 180.0

CAPTION_STAGES = {
    "listening": "듣는 중",
    "recording": "녹음 중",
    "speech_ended": "발화 종료",
    "recognizing": "인식 중",
    "recognized": "인식",
    "asking": "답변 대기 중",
    "speaking": "답변 재생 중",
    "no_speech": "음성이 감지되지 않았습니다",
    "uncertain": "인식된 말이 없습니다",
    "no_reply": "답변 없음",
    "cancelled": "취소했습니다",
    "unavailable": "대화할 수 없습니다",
    "error": "처리 오류",
    "mcp_connected": "MCP 연결됨",
    "mcp_running": "MCP 실행 중",
    "mcp_disconnected": "MCP 연결 해제",
}

# 단계별 기본 표시 시간(초). 호출이 seconds를 주면 그 값을 쓴다.
CAPTION_TTL = {
    "listening": 3.0,
    "recording": 12.0,
    "speech_ended": 3.0,
    "recognizing": 10.0,
    "recognized": 5.0,
    "asking": 120.0,
    "speaking": 30.0,
    "no_speech": 4.0,
    "uncertain": 4.0,
    "no_reply": 4.0,
    "cancelled": 3.0,
    "unavailable": 6.0,
    "error": 6.0,
    "mcp_connected": 15.0,
    "mcp_running": 30.0,
    "mcp_disconnected": 5.0,
}

# 이 단계들은 본문(text, 보통 인식된 말·실행 중인 도구 이름)을 캡션 뒤에 함께 보여 준다.
CAPTION_DETAIL_STAGES = ("recognized", "asking", "speaking", "mcp_running")
# 음성 대화가 진행 중일 때는 다른 출처(MCP 등)의 캡션이 이 단계들을 덮어쓰지 않는다.
CAPTION_VOICE_PRIORITY_STAGES = ("recording", "speaking")
# 빨간 신호등(녹화등) 단계: 음성 녹음 중과 MCP 활성(연결·실행/요청 중).
# 톤 값은 기존 오버레이 계약(`recording`만 빨강)을 그대로 써서 caption.ps1·caption_posix.py도 빨간 점을 그린다.
CAPTION_RED_STAGES = ("recording", "mcp_connected", "mcp_running")
# 종료·대기 성격의 MCP 단계: Nexus 캡션의 신호등을 회색(꺼짐에 가까운 상태)으로 그린다.
CAPTION_IDLE_STAGES = ("mcp_disconnected",)
# 캡션 오버레이가 PID 파일 mtime을 1초마다 갱신하는 하트비트. 이보다 오래되면 꺼진 것으로 본다.
CAPTION_HEARTBEAT_STALE_SECONDS = 4.0
# 하트비트가 끊겼는데 프로세스가 살아 있으면 이 시간 안에는 멈춘 창으로 보고 정리한다.
CAPTION_STUCK_KILL_MAX_AGE = 60.0
_CAPTION_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]+")


def voice_caption_path(base_dir=None):
    """Return the shared caption state path (repo tmp/voice-caption.json)."""
    base = base_dir or _core().HERE
    return Path(os.path.normpath(os.path.join(base, "..", "..", "tmp", VOICE_CAPTION_FILENAME)))


def caption_pid_path(base_dir=None):
    """Return the caption overlay PID file path (repo tmp/voice-caption.pid)."""
    base = base_dir or _core().HERE
    return Path(os.path.normpath(os.path.join(base, "..", "..", "tmp", VOICE_CAPTION_PID_FILENAME)))


def _caption_script_path(base_dir=None):
    """Return the shared caption overlay script path (<silent-hub>/control-chat-ui/caption.ps1)."""
    base = base_dir or _core().HERE
    return Path(base) / CAPTION_SCRIPT_DIR / CAPTION_SCRIPT_NAME


def _posix_caption_script_path(base_dir=None):
    """Return the POSIX caption overlay script path (<silent-hub>/control-chat-ui/caption_posix.py)."""
    base = base_dir or _core().HERE
    return Path(base) / CAPTION_SCRIPT_DIR / CAPTION_POSIX_SCRIPT_NAME


def _is_windows():
    """캡션 오버레이는 윈도우에서만 띄운다(테스트에서 패치할 수 있게 분리)."""
    return os.name == "nt"


_caption_window_lock = threading.Lock()


def stop_caption_window(base_dir=None):
    """PID 파일이 가리키는 캡션 오버레이 창을 트리째 닫고 PID 파일을 지운다.

    wakeword와 remote-mcp가 같은 PID 파일(tmp/voice-caption.pid)을 쓰므로 어느 쪽이
    띄운 창이든 새 캡션을 띄우기 전에 확실하게 닫힌다.
    """
    path = caption_pid_path(base_dir)
    try:
        pid = int(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):  # PID 파일이 없거나 값이 깨졌으면 닫을 창이 없다
        pid = 0
    if pid > 0:
        if _is_windows():
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    capture_output=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except OSError:  # taskkill을 못 띄워도(이미 끝난 창 등) PID 파일 정리는 계속한다
                pass
        else:
            _stop_posix_caption_pid(pid)
    try:
        path.unlink()
    except FileNotFoundError:  # 이미 지워진 PID 파일은 그대로 둔다
        pass
    except OSError:  # 지우지 못한 PID 파일은 다음 spawn의 stop에서 다시 정리한다
        pass


def _stop_posix_caption_pid(pid):
    """POSIX에서는 cmd에 caption_posix.py가 있는 프로세스일 때만 SIGTERM을 보낸다."""
    try:
        import platform_ops  # noqa: PLC0415
        procs = list(platform_ops.iter_processes())
    except Exception:  # 프로세스 목록 조회 실패 시 다른 프로세스를 건드리지 않는다
        return False
    for proc in procs:
        if int(proc.get("pid") or 0) != int(pid):
            continue
        if CAPTION_POSIX_SCRIPT_NAME not in str(proc.get("cmd") or ""):
            continue
        import signal  # noqa: PLC0415
        try:
            os.kill(int(pid), signal.SIGTERM)
            return True
        except OSError:  # 이미 종료된 프로세스는 그대로 둔다
            return False
    return False


def _write_caption_pid(pid, base_dir=None):
    """캡션 오버레이 PID를 원자적으로 기록한다(실패해도 이미 띄운 창은 그대로 둔다)."""
    pid_path = caption_pid_path(base_dir)
    try:
        pid_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = pid_path.with_name(f"{pid_path.name}.{os.getpid()}.tmp")
        tmp.write_text(f"{int(pid)}\n", encoding="utf-8")
        os.replace(tmp, pid_path)
    except OSError:  # PID 기록 실패가 이미 띄운 창을 막지는 않는다(다음 stop은 PID 없이 지나간다)
        pass


def _read_caption_pid(base_dir=None):
    """PID 파일에서 캡션 오버레이 PID를 읽는다. 없거나 깨졌으면 0."""
    try:
        return int(caption_pid_path(base_dir).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return 0


def _caption_pid_age(base_dir=None, now=None):
    """PID 파일 mtime(오버레이 하트비트) 기준 경과 초. 파일이 없으면 None."""
    try:
        mtime = caption_pid_path(base_dir).stat().st_mtime
    except OSError:
        return None
    now = time.time() if now is None else float(now)
    return now - mtime


def _pid_alive_windows(pid):
    """Windows에서 PID가 살아 있는지 ctypes로 확인한다(프로세스 생성 없음)."""
    try:
        import ctypes  # noqa: PLC0415
        from ctypes import wintypes  # noqa: PLC0415
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetExitCodeProcess.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL
        handle = kernel32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    except Exception:  # ctypes/커널 호출 실패는 꺼진 것으로 본다
        return False


def _posix_caption_pid_alive(pid):
    """POSIX에서는 cmd에 caption_posix.py가 있는 프로세스일 때만 살아 있는 것으로 본다."""
    try:
        import platform_ops  # noqa: PLC0415
        procs = list(platform_ops.iter_processes())
    except Exception:  # 프로세스 목록 조회 실패 시 다른 프로세스를 건드리지 않는다
        return False
    for proc in procs:
        if int(proc.get("pid") or 0) != int(pid):
            continue
        if CAPTION_POSIX_SCRIPT_NAME in str(proc.get("cmd") or ""):
            return True
    return False


def _caption_process_alive(pid):
    """캡션 오버레이 PID가 실제로 살아 있는지 OS별로 확인한다(테스트에서 패치 가능)."""
    if int(pid or 0) <= 0:
        return False
    return _pid_alive_windows(pid) if _is_windows() else _posix_caption_pid_alive(pid)


def caption_overlay_alive(base_dir=None, now=None):
    """하트비트가 살아 있는 캡션 오버레이가 이미 떠 있는지 본다."""
    pid = _read_caption_pid(base_dir)
    if pid <= 0:
        return False
    age = _caption_pid_age(base_dir, now=now)
    if age is None or age > CAPTION_HEARTBEAT_STALE_SECONDS:
        return False
    return _caption_process_alive(pid)


def _terminate_caption_pid(pid):
    """캡션 오버레이 프로세스 트리를 닫는다(실패해도 예외를 내지 않는다)."""
    if _is_windows():
        try:
            subprocess.run(
                ["taskkill", "/PID", str(int(pid)), "/T", "/F"],
                capture_output=True,
                timeout=5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError):  # 이미 끝난 창 등은 그대로 둔다
            pass
    else:
        _stop_posix_caption_pid(pid)


def _kill_caption_overlay_async(pid):
    """멈춘 이전 오버레이 정리를 요청 스레드 밖(백그라운드)에서 한다."""
    try:
        threading.Thread(
            target=_terminate_caption_pid,
            args=(int(pid),),
            name="caption-stop",
            daemon=True,
        ).start()
    except RuntimeError:  # 스레드를 못 띄우면 정리를 건너뛴다
        pass


def spawn_caption_window(base_dir=None, state_path=None):
    """공유 캡션 파일을 감시하는 데스크톱 오버레이를 띄운다.

    오버레이는 한 프로세스가 tmp/voice-caption.json을 감시하며 문구·점 색을 갱신하고
    만료되면 스스로 숨는다. 그래서 이미 살아 있는 오버레이(하트비트 신선)가 있으면
    새로 띄우지 않고 None을 돌려준다. 멈춘 이전 오버레이는 요청 스레드를 막지 않도록
    백그라운드에서 정리한다. Windows는 caption.ps1(conhost --headless powershell),
    POSIX는 caption_posix.py(tkinter)가 있을 때만 띄운다.
    """
    if not _is_windows():
        script = _posix_caption_script_path(base_dir)
        if not script.is_file():
            return None
    else:
        script = _caption_script_path(base_dir)
    with _caption_window_lock:
        if caption_overlay_alive(base_dir):
            return None
        old_pid = _read_caption_pid(base_dir)
        if old_pid > 0:
            age = _caption_pid_age(base_dir)
            if age is not None and age <= CAPTION_STUCK_KILL_MAX_AGE and _caption_process_alive(old_pid):
                _kill_caption_overlay_async(old_pid)
        path = state_path or voice_caption_path(base_dir)
        parent_pid = str(os.getpid())
        try:
            if not _is_windows():
                proc = subprocess.Popen(
                    [sys.executable, str(script), "--state-path", str(path), "--parent-pid", parent_pid],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            else:
                proc = subprocess.Popen(
                    [
                        "conhost.exe",
                        "--headless",
                        "powershell.exe",
                        "-NoProfile",
                        "-ExecutionPolicy",
                        "Bypass",
                        "-File",
                        str(script),
                        "-StatePath",
                        str(path),
                        "-ParentPid",
                        parent_pid,
                    ],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
        except OSError:  # 콘솔·PowerShell/python이 없어 창을 못 띄워도 캡션 기록은 남아 있다
            return None
        _write_caption_pid(proc.pid, base_dir=base_dir)
        return proc


def normalize_caption_text(value):
    """캡션 한 줄 규칙: 줄바꿈·제어문자를 공백으로 접고 앞뒤 공백을 지운다."""
    text = _CAPTION_CONTROL_RE.sub(" ", str(value or ""))
    return " ".join(text.split())


def clip_caption_text(text, max_chars=CAPTION_MAX_CHARS):
    """캡션 최대 길이로 줄이고 잘린 경우 말줄임표를 붙인다."""
    text = normalize_caption_text(text)
    if max_chars <= 0:
        return ""
    if len(text) <= max_chars:
        return text
    if max_chars <= len(CAPTION_ELLIPSIS):
        return text[:max_chars]
    return text[:max_chars - len(CAPTION_ELLIPSIS)].rstrip() + CAPTION_ELLIPSIS


def caption_tone(stage):
    """오버레이 점 색 구분: 녹음 중과 MCP 활성/실행 중은 recording(빨강), 나머지는 normal(초록)."""
    return (CAPTION_TONE_RECORDING if str(stage or "").strip() in CAPTION_RED_STAGES
            else CAPTION_TONE_NORMAL)


def caption_signal(stage):
    """Nexus 캡션 신호등 상태: 'red'(녹음·MCP 활성/요청 중), 'idle'(MCP 해제), 'on'(그 밖의 캡션)."""
    text = str(stage or "").strip()
    if text in CAPTION_RED_STAGES:
        return "red"
    if text in CAPTION_IDLE_STAGES:
        return "idle"
    return "on"


def caption_ttl(stage, seconds=None):
    """표시 시간(초). 잘못된 값이면 단계별 기본값을 쓴다."""
    if seconds is not None:
        try:
            value = float(seconds)
        except (TypeError, ValueError):
            value = 0.0
        if math.isfinite(value) and value > 0:
            return value
    return CAPTION_TTL.get(str(stage or "").strip(), CAPTION_DEFAULT_TTL)


def caption_speech_seconds(text):
    """TTS 재생 예상 시간(초). 너무 짧거나 길지 않게 자른다."""
    length = len(normalize_caption_text(text))
    estimate = CAPTION_SPEECH_MIN_SECONDS + length * CAPTION_SPEECH_SECONDS_PER_CHAR
    return max(CAPTION_SPEECH_MIN_SECONDS, min(CAPTION_SPEECH_MAX_SECONDS, estimate))


def format_caption_elapsed(seconds):
    """경과 시간을 캡션용 짧은 문자열로 만든다(12s, 3m 20s, 1h 05m). 잘못된 값은 빈 문자열."""
    try:
        value = float(seconds)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(value):
        return ""
    total = int(max(0.0, value))
    if total < 60:
        return f"{total}s"
    if total < 3600:
        return f"{total // 60}m {total % 60:02d}s"
    return f"{total // 3600}h {(total % 3600) // 60:02d}m"


def format_caption(stage, speaker="", text="", info=""):
    """단계·발화자·본문·추가 정보를 오버레이와 TUI가 함께 쓰는 한 줄 문구로 만든다."""
    stage = str(stage or "").strip()
    base = CAPTION_STAGES.get(stage)
    if base is None:
        return ""
    detail = normalize_caption_text(text)
    if stage == "recognized" and detail:
        body = f"{base}: {detail}"
    elif stage in CAPTION_DETAIL_STAGES and detail:
        body = f"{base} · {detail}"
    else:
        body = base
    extra = normalize_caption_text(info)
    if extra:
        body = f"{body} · {extra}"
    who = normalize_caption_text(speaker)
    line = f"{who} {body}" if who else body
    return clip_caption_text(line)


def write_voice_caption(stage, speaker="", text="", seconds=None, now=None, base_dir=None,
                        info="", meta=None, expires_at=None, ttl=None):
    """캡션 상태를 tmp/voice-caption.json에 원자적으로 쓴다. 모르는 단계면 캡션을 지운다.

    info는 본문 뒤에 붙는 추가 정보(예: 접속 위치·경과 시간)이고 meta는 오버레이·갱신용
    구조화 필드다. expires_at/ttl을 주면 경과 시간 갱신 때도 표시 만료 시각을 유지한다.
    """
    stage = str(stage or "").strip()
    label = format_caption(stage, speaker, text, info=info)
    if not label:
        clear_voice_caption(base_dir)
        return None
    now = time.time() if now is None else float(now)
    ttl_value = caption_ttl(stage, seconds)
    if ttl is not None:
        try:
            ttl_candidate = float(ttl)
        except (TypeError, ValueError):
            ttl_candidate = 0.0
        if math.isfinite(ttl_candidate) and ttl_candidate > 0:
            ttl_value = ttl_candidate
    expires_value = now + ttl_value
    if expires_at is not None:
        try:
            expires_candidate = float(expires_at)
        except (TypeError, ValueError):
            expires_candidate = 0.0
        if math.isfinite(expires_candidate) and expires_candidate > now:
            expires_value = expires_candidate
    record = {
        "stage": stage,
        "speaker": normalize_caption_text(speaker),
        "text": normalize_caption_text(text),
        "label": label,
        "tone": caption_tone(stage),
        "ttl": ttl_value,
        "updated_at": now,
        "expires_at": expires_value,
    }
    if isinstance(meta, dict) and meta:
        record["meta"] = dict(meta)
    path = voice_caption_path(base_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return record


def read_voice_caption(now=None, base_dir=None):
    """만료되지 않은 공유 캡션 기록을 돌려준다. 없거나 모양이 틀리면 None."""
    try:
        record = json.loads(voice_caption_path(base_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict):
        return None
    label = record.get("label")
    if not isinstance(label, str) or not label.strip():
        return None
    now = time.time() if now is None else float(now)
    try:
        expires_at = float(record.get("expires_at") or 0)
    except (TypeError, ValueError):
        return None
    if expires_at <= now:
        return None
    record = dict(record)
    record["label"] = label.strip()
    return record


def clear_voice_caption(base_dir=None):
    """공유 캡션을 지운다. 이미 없으면 아무 일도 하지 않는다."""
    try:
        voice_caption_path(base_dir).unlink()
    except FileNotFoundError:  # 이미 지워졌으면 그대로 둔다
        pass


def voice_caption(now=None, base_dir=None):
    """TUI 캡션 한 줄. 공유 캡션 기록이 살아 있을 때만 보여 준다."""
    record = _core().read_voice_caption(now=now, base_dir=base_dir)
    return record["label"] if record else ""


def caption_voice_active(now=None, base_dir=None):
    """지금 만료 전인 음성 우선 단계(recording·speaking) 캡션이 떠 있는지."""
    record = _core().read_voice_caption(now=now, base_dir=base_dir)
    return bool(record and record.get("stage") in CAPTION_VOICE_PRIORITY_STAGES)


# --- MCP 세션 이벤트(연결·해제) 알림 공유 계약 -------------------------------
# remote-mcp가 tmp/mcp-session-event.json에 단조 증가 seq와 마스킹된 문구를 원자적으로
# 쓰고, 윈도우 트레이(tray-status.ps1)가 1초 폴링으로 새 seq만 읽어 정본
# Show-TrayNotice(로그+풍선, Windows 알림음)로 한 번 알린다. 연결됨↔연결 해제 전환에만
# 쓰고, tools/call이나 1초 경과 시간 갱신 틱은 이 파일을 쓰지 않는다.
MCP_SESSION_EVENT_FILENAME = "mcp-session-event.json"
MCP_SESSION_EVENT_KINDS = ("connected", "disconnected")


def mcp_session_event_path(base_dir=None):
    """Return the shared MCP session event path (repo tmp/mcp-session-event.json)."""
    base = base_dir or _core().HERE
    return Path(os.path.normpath(os.path.join(base, "..", "..", "tmp", MCP_SESSION_EVENT_FILENAME)))


def read_mcp_session_event(base_dir=None):
    """마지막 MCP 세션 이벤트(seq·kind·text·ts)를 돌려준다. 없거나 모양이 틀리면 None."""
    try:
        raw = json.loads(mcp_session_event_path(base_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    seq = raw.get("seq")
    if isinstance(seq, bool) or not isinstance(seq, int) or seq <= 0:
        return None
    kind = str(raw.get("kind") or "").strip()
    if kind not in MCP_SESSION_EVENT_KINDS:
        return None
    text = normalize_caption_text(raw.get("text"))
    if not text:
        return None
    record = {"seq": seq, "kind": kind, "text": clip_caption_text(text)}
    try:
        ts = float(raw.get("ts"))
    except (TypeError, ValueError):
        ts = None
    if ts is not None and math.isfinite(ts):
        record["ts"] = ts
    return record


def write_mcp_session_event(kind, text, seq=None, now=None, base_dir=None):
    """MCP 세션 이벤트를 tmp/mcp-session-event.json에 원자적으로 쓴다.

    kind는 connected/disconnected만 허용한다. seq를 주지 않으면 기존 파일의 seq+1을 쓴다.
    문구는 캡션과 같은 규칙(제어문자 정리·최대 길이)으로만 저장하고 토큰·인증 헤더는 넣지 않는다.
    """
    kind = str(kind or "").strip()
    if kind not in MCP_SESSION_EVENT_KINDS:
        raise ValueError(f"unsupported MCP session event kind: {kind!r}")
    body = clip_caption_text(text)
    if not body:
        return None
    now = time.time() if now is None else float(now)
    if seq is None:
        current = read_mcp_session_event(base_dir)
        seq = (int(current["seq"]) if current else 0) + 1
    seq = int(seq)
    if seq <= 0:
        seq = 1
    record = {"seq": seq, "kind": kind, "text": body, "ts": now}
    path = mcp_session_event_path(base_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return record


def voice_diagnostics_line(now=None, base_dir=None):
    """진단 한 줄. 기록이 없으면 그 사실을 그대로 말한다."""
    d = read_voice_diagnostics(base_dir)
    if not d:
        return "voice diag: no record (wakeword not running?)"
    now = time.time() if now is None else now
    age = max(0, int(now - float(d.get("updated_at") or now)))
    mic = "mic ok" if age <= 10 else f"mic stale {age}s"
    last = d.get("last_detected_at")
    last_txt = time.strftime("%H:%M:%S", time.localtime(last)) if last else "never"
    stage = d.get("stage") or "-"
    text = (d.get("text") or "").strip()
    if text:
        return f"voice diag: stage={stage} text={text}"
    return (f"voice diag: stage={stage} {mic} score={d.get('last_score')} thr={d.get('threshold')} "
            f"last={last_txt} backend={d.get('backend', 'builtin')}")


# --- 음성 에너지(실측 레벨·스펙트럼) 공유 파일 ---------------------------------
# 음성 인식 쪽이 tmp/voice-level.json에 실측 레벨(0.0~1.0)과 대역 배열을 원자적으로
# 쓰고, TUI·웹 Nexus가 core.resolve_voice_energy()로 읽어 오브 밝기·크기와
# 스펙트럼 애널라이저에 같이 쓴다. 실측이 없거나 오래되면 결정론적 파형으로 대체한다.
VOICE_LEVEL_FILENAME = "voice-level.json"
VOICE_LEVEL_MAX_AGE = 2.0
VOICE_LEVEL_MIN_BARS = 1
VOICE_IDLE_NOISE_CEILING = 0.05
_voice_level_cache = {}
_voice_level_cache_lock = threading.Lock()


def voice_level_path(base_dir=None):
    """Return the shared voice-level file path (repo tmp/voice-level.json)."""
    base = base_dir or _core().HERE
    return Path(os.path.normpath(os.path.join(base, "..", "..", "tmp", VOICE_LEVEL_FILENAME)))


def _clamp_voice_unit(value):
    """0.0~1.0 실수로 변환한다. 숫자가 아니면 ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"voice level must be a number: {value!r}")
    try:
        num = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"voice level must be a number: {value!r}")
    if not math.isfinite(num):
        raise ValueError(f"voice level must be finite: {value!r}")
    return max(0.0, min(1.0, num))


def write_voice_level(level, bands=None, base_dir=None):
    """Persist measured voice energy (clamped 0.0~1.0) and band values atomically."""
    value = _clamp_voice_unit(level)
    clean_bands = []
    if bands is not None:
        if isinstance(bands, (str, bytes)):
            raise ValueError("voice bands must be a sequence of numbers")
        for band in bands:
            clean_bands.append(_clamp_voice_unit(band))
    payload = {"ts": time.time(), "level": value, "bands": clean_bands}
    path = voice_level_path(base_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return path


def _parse_voice_level(raw):
    """voice-level.json 내용을 검증한다. 파손·형식 오류면 None."""
    if not isinstance(raw, dict):
        return None
    try:
        ts = float(raw.get("ts"))
        level = _clamp_voice_unit(raw.get("level"))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(ts):
        return None
    bands_raw = raw.get("bands", [])
    if bands_raw is None:
        bands_raw = []
    if not isinstance(bands_raw, list):
        return None
    bands = []
    for band in bands_raw:
        try:
            bands.append(_clamp_voice_unit(band))
        except ValueError:
            return None
    return {"ts": ts, "level": level, "bands": bands}


def read_voice_level(max_age=VOICE_LEVEL_MAX_AGE, base_dir=None):
    """Return a fresh measured voice level dict, or None when missing/stale/corrupt."""
    path = voice_level_path(base_dir)
    try:
        st = path.stat()
        raw_bytes = path.read_bytes()
    except OSError:
        return None
    with _voice_level_cache_lock:
        cached = _voice_level_cache.get(str(path))
    if cached is not None and cached[0] == raw_bytes:
        parsed = cached[1]
    else:
        try:
            raw = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raw = None
        parsed = _parse_voice_level(raw)
        with _voice_level_cache_lock:
            _voice_level_cache[str(path)] = (raw_bytes, parsed)
    if parsed is None:
        return None
    now = time.time()
    if max_age is not None:
        if now - parsed["ts"] > max_age:
            return None
        if now - st.st_mtime > max_age:
            return None
    return {"ts": parsed["ts"], "level": parsed["level"], "bands": list(parsed["bands"])}


def _resample_voice_bands(bands, num_bars):
    """Resample a band list to exactly num_bars values by linear interpolation."""
    n = max(VOICE_LEVEL_MIN_BARS, int(num_bars))
    if not bands:
        return []
    if len(bands) == n:
        return list(bands)
    if len(bands) == 1:
        return [bands[0]] * n
    out = []
    last = len(bands) - 1
    for i in range(n):
        pos = i * last / (n - 1) if n > 1 else 0.0
        lo = int(math.floor(pos))
        hi = min(last, lo + 1)
        frac = pos - lo
        out.append(bands[lo] * (1.0 - frac) + bands[hi] * frac)
    return out


def _live_bands_from_level(level, frame, num_bars):
    """When a live level arrives without bands, draw a deterministic shape at that level."""
    n = max(VOICE_LEVEL_MIN_BARS, int(num_bars))
    t = float(frame or 0.0)
    bands = []
    for i in range(n):
        pos = (i / (n - 1)) if n > 1 else 0.5
        envelope = 0.4 + 0.6 * math.sin(math.pi * pos)
        wave = 0.65 + 0.35 * math.sin(t * 0.9 + i * 0.55)
        bands.append(_clamp_voice_unit(level * envelope * wave))
    return bands


def _simulated_voice_energy(state, frame, num_bars):
    """Deterministic fallback wave when no fresh live measurement exists."""
    n = max(VOICE_LEVEL_MIN_BARS, int(num_bars))
    t = float(frame or 0.0)
    name = str(state or "").strip().upper()
    if name == "IDLE":
        # 마이크가 꺼져 소리가 없을 때는 바닥 물결조차 그리지 않는다(완전 무음).
        return 0.0, [0.0] * n
    # LISTENING / PROCESSING / SPEAKING: 활발하지만 부드럽게 이어지는 결정론적 파형
    if name == "LISTENING":
        speed, base, amp = 0.55, 0.42, 0.42
    elif name == "PROCESSING":
        speed, base, amp = 0.85, 0.52, 0.42
    elif name == "SPEAKING":
        speed, base, amp = 0.95, 0.58, 0.46
    else:
        speed, base, amp = 0.70, 0.46, 0.42
    bands = []
    for i in range(n):
        pos = (i / (n - 1)) if n > 1 else 0.5
        envelope = 0.45 + 0.55 * math.sin(math.pi * pos)
        wave = 0.5 + 0.5 * (math.sin(t * speed + i * 0.55)
                            * math.cos(t * speed * 0.37 + i * 0.21))
        bands.append(_clamp_voice_unit(base * envelope * 0.55 + amp * envelope * wave))
    level = _clamp_voice_unit(sum(bands) / len(bands)) if bands else 0.0
    return level, bands


def resolve_voice_energy(state, frame, num_bars=16, base_dir=None):
    """Return (level, bands, source) for the Nexus orb and spectrum analyzer.

    A fresh live measurement (tmp/voice-level.json) wins with source="live"
    (a live 0.0 stays 0.0). Otherwise a deterministic wave is derived from
    state/frame with source="simulated": IDLE is silent (level 0.0, all bands
    0.0), while LISTENING/PROCESSING/SPEAKING produce an active smooth waveform.
    """
    n = max(VOICE_LEVEL_MIN_BARS, int(num_bars))
    live = _core().read_voice_level(base_dir=base_dir)
    if live is not None:
        level = live["level"]
        bands = _resample_voice_bands(live["bands"], n)
        if not bands:
            bands = _live_bands_from_level(level, frame, n)
        return level, bands, "live"
    level, bands = _simulated_voice_energy(state, frame, n)
    return level, bands, "simulated"
