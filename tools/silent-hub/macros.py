#!/usr/bin/env python3
"""Local keyboard macro runner for tools/silent-hub (stdlib only).

Executes ordered typing sequences (text, secret, key, sleep, voice) using Win32
SendInput (KEYEVENTF_UNICODE) on Windows so paste-blocked login forms work
without putting passwords in git or clipboard. Key steps accept a single key
(tab, enter, ...) or a '+'-joined modifier combo such as ctrl+a, shift+tab,
or ctrl+shift+t.

Default mode is dry-run; pass --apply to actually emit keystrokes.
Secret values are never logged or printed.
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Callable, Iterable

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent
SILENT_LOG_DIR = REPO_ROOT / "tools" / "silent-log"
if str(SILENT_LOG_DIR) not in sys.path:
    sys.path.insert(0, str(SILENT_LOG_DIR))

try:
    import silent_log  # type: ignore
except Exception:  # pragma: no cover - fallback when run standalone
    silent_log = None


def _log(level: str, msg: str, **fields: object) -> None:
    if silent_log is not None:
        fn = getattr(silent_log, f"log_{level}", None)
        if callable(fn):
            fn("silent-hub-macros", msg, **fields)
            return
    parts = [f"level={level}", "service=silent-hub-macros", f"msg={json.dumps(msg, ensure_ascii=False)}"]
    for key, val in fields.items():
        parts.append(f"{key}={json.dumps(str(val), ensure_ascii=False)}")
    sys.stderr.write(" ".join(parts) + "\n")


DEFAULT_CONFIG_PATH = SCRIPT_DIR / ".runtime" / "state" / "macros.local.json"
DEFAULT_DPAPI_DIR = SCRIPT_DIR / ".runtime" / "state" / "secrets"
BW_GET_SECRET_PS1 = REPO_ROOT / "tools" / "bw-session" / "Get-SilentSecret.ps1"

ALLOWED_KEYS = {
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "space": 0x20,
    "backspace": 0x08,
    "escape": 0x1B,
    "esc": 0x1B,
    "arrowup": 0x26,
    "up": 0x26,
    "arrowdown": 0x28,
    "down": 0x28,
    "arrowleft": 0x25,
    "left": 0x25,
    "arrowright": 0x27,
    "right": 0x27,
    "`": 0xC0,  # VK_OEM_3 (grave/backtick)
    "backtick": 0xC0,
    "grave": 0xC0,
}

MODIFIER_KEYS = {
    "ctrl": 0x11,
    "shift": 0x10,
    "alt": 0x12,
}
MODIFIER_ALIASES = {
    "ctrl": "ctrl",
    "control": "ctrl",
    "shift": "shift",
    "alt": "alt",
    "menu": "alt",
}

ALLOWED_STEP_TYPES = {"text", "secret", "key", "sleep", "voice"}
MAX_SLEEP_MS = 30_000
# voice 단계 기본값·상한. 백엔드는 어댑터로 교체한다(아래 VoiceAdapter 절).
DEFAULT_VOICE_BACKEND = "dummy"
DEFAULT_VOICE_TIMEOUT_MS = 30_000
MAX_VOICE_TIMEOUT_MS = 120_000
DEFAULT_VOICE_POLL_MS = 100
DEFAULT_DUMMY_VOICE_MS = 1_000
MAX_DUMMY_VOICE_MS = 60_000
MAX_DELAY_SEC = 60.0


class MacroError(RuntimeError):
    """Raised when macro configuration, validation, or execution fails."""


def _key_vk(key_name: str) -> int:
    """Return the virtual-key code for a normalized base key name."""
    if key_name in ALLOWED_KEYS:
        return ALLOWED_KEYS[key_name]
    if len(key_name) == 1 and ("a" <= key_name <= "z" or "0" <= key_name <= "9"):
        return ord(key_name.upper())
    raise MacroError(f"unsupported key: {key_name!r}")


def _parse_key_combo(raw: object) -> tuple[tuple[str, ...], str]:
    """Validate a key or '+'-joined modifier combo and return (modifiers, base key)."""
    if not isinstance(raw, str):
        raise MacroError(f"key must be a string: {raw!r}")
    combo = raw.strip().lower()
    if not combo:
        raise MacroError("key must not be empty")
    parts = [part.strip() for part in combo.split("+")]
    if any(not part for part in parts):
        raise MacroError(f"key combo has an empty part: {raw!r}")
    if len(parts) == 1:
        if parts[0] in MODIFIER_ALIASES:
            raise MacroError(f"modifier needs a main key: {raw!r}")
        _key_vk(parts[0])
        return (), parts[0]

    modifiers: list[str] = []
    for part in parts[:-1]:
        canonical = MODIFIER_ALIASES.get(part)
        if canonical is None:
            raise MacroError(f"unsupported modifier: {part!r}")
        if canonical in modifiers:
            raise MacroError(f"duplicate modifier: {part!r}")
        modifiers.append(canonical)
    main_key = parts[-1]
    if main_key in MODIFIER_ALIASES:
        raise MacroError(f"modifier needs a main key: {raw!r}")
    _key_vk(main_key)
    return tuple(modifiers), main_key


def normalize_key_combo(raw: object) -> str:
    """Validate and canonicalize a key combo (e.g. 'Control+Shift+T' -> 'ctrl+shift+t')."""
    modifiers, main_key = _parse_key_combo(raw)
    return "+".join((*modifiers, main_key))


def key_combo_vks(key_combo: str) -> tuple[list[int], int]:
    """Return (modifier virtual keys in order, main key virtual key)."""
    modifiers, main_key = _parse_key_combo(key_combo)
    return [MODIFIER_KEYS[name] for name in modifiers], _key_vk(main_key)


def send_key_combo(key_combo: str, send_vk: Callable[[int, bool], None]) -> None:
    """Send a key combo: modifiers down, main key down/up, modifiers up in reverse.

    send_vk(vk, is_up) is injected so the exact event order is testable off Windows.
    The finally block releases any modifier already pressed so a failure mid-combo
    never leaves a modifier stuck down.
    """
    modifier_vks, main_vk = key_combo_vks(key_combo)
    pressed: list[int] = []
    try:
        for vk in modifier_vks:
            send_vk(vk, False)
            pressed.append(vk)
        send_vk(main_vk, False)
        send_vk(main_vk, True)
    finally:
        release_errors: list[BaseException] = []
        for vk in reversed(pressed):
            try:
                send_vk(vk, True)
            except Exception as exc:
                release_errors.append(exc)
        if release_errors and sys.exc_info()[0] is None:
            raise release_errors[0]


def _validate_secret_ref(ref: object) -> str:
    if not isinstance(ref, str) or ":" not in ref:
        raise MacroError(f"invalid secret_ref (expected env:<VAR> or dpapi:<NAME>): {ref!r}")
    scheme, name = ref.split(":", 1)
    scheme = scheme.strip().lower()
    name = name.strip()
    if scheme not in {"env", "dpapi"} or not name:
        raise MacroError(f"unsupported secret_ref scheme or empty name: {ref!r}")
    if any(ch in name for ch in ("/", "\\", "..")):
        raise MacroError(f"invalid secret_ref name: {ref!r}")
    return f"{scheme}:{name}"


# --- voice 단계 어댑터 -------------------------------------------------------
# 음성 입력 방식이 아직 미정이라 시작/종료 인지 경계만 인터페이스로 분리한다.
# 새 방식은 VoiceAdapter를 구현해 register_voice_backend()로 등록하고,
# 매크로 단계의 "backend" 값으로 고른다. 기본은 더미(가정 동작)이며,
# "state-file"은 기존 공유 파일(tmp/voice-state.txt·voice-diagnostics.json)을 읽는다.

VOICE_STATES = {"IDLE", "LISTENING", "PROCESSING"}
VOICE_ACTIVE_STATES = {"LISTENING", "PROCESSING"}
VOICE_ACTIVE_STAGES = {"listening", "recording", "speech_ended", "recognizing", "asking", "speaking"}
VOICE_TERMINAL_STAGES = {"recognized", "no_speech", "uncertain", "no_reply", "cancelled", "unavailable", "error"}


class VoiceAdapter:
    """음성 입력 어댑터 인터페이스: start()로 시작을 알리고 is_done()으로 종료를 인지한다."""

    name = "base"

    def start(self) -> None:
        raise NotImplementedError

    def is_done(self) -> bool:
        raise NotImplementedError


class DummyVoiceAdapter(VoiceAdapter):
    """실제 음성 모듈 없이 duration_ms 뒤 종료된 것으로 가정하는 더미 어댑터."""

    name = "dummy"

    def __init__(self, duration_ms: int = DEFAULT_DUMMY_VOICE_MS, *, clock=time.monotonic):
        self.duration_ms = duration_ms
        self._clock = clock
        self._deadline: float | None = None

    def start(self) -> None:
        self._deadline = self._clock() + self.duration_ms / 1000.0

    def is_done(self) -> bool:
        return self._deadline is not None and self._clock() >= self._deadline


class StateFileVoiceAdapter(VoiceAdapter):
    """기존 음성 공유 파일을 읽어 활성→종료 전이를 인지하는 어댑터.

    시작 자체는 앞 단계 키 입력 등이 일으킨다고 가정하고, 이 어댑터는
    LISTENING/PROCESSING(또는 진단 활성 단계)을 본 뒤 IDLE/종료 단계로
    돌아오는 것만 기다린다. 활성 상태를 한 번도 못 보면 timeout으로 실패한다.
    """

    name = "state-file"

    def __init__(self, *, state_path: Path | None = None, diagnostics_path: Path | None = None):
        tmp_dir = REPO_ROOT / "tmp"
        self.state_path = state_path or tmp_dir / "voice-state.txt"
        self.diagnostics_path = diagnostics_path or tmp_dir / "voice-diagnostics.json"
        self._seen_active = False

    def _read_state(self) -> str:
        """voice-state.txt의 현재 상태(대문자). 없거나 읽을 수 없거나 모르는 값이면 ''."""
        try:
            state = self.state_path.read_text(encoding="utf-8").strip().upper()
        except OSError:
            return ""
        return state if state in VOICE_STATES else ""

    def _read_stage(self) -> str:
        try:
            data = json.loads(self.diagnostics_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        return str(data.get("stage", "")).strip().lower() if isinstance(data, dict) else ""

    def start(self) -> None:
        # voice-state.txt를 1차 신호로 삼고, 파일이 없거나 값이 이상할 때만 진단 stage를 본다.
        state = self._read_state()
        if state:
            self._seen_active = state in VOICE_ACTIVE_STATES
        else:
            self._seen_active = self._read_stage() in VOICE_ACTIVE_STAGES

    def is_done(self) -> bool:
        state = self._read_state()
        if state:
            if state in VOICE_ACTIVE_STATES:
                self._seen_active = True
                return False
            if state == "IDLE":
                # 빌트인 웨이크워드는 IDLE로 끝나면서 voice-diagnostics.json의 stage를
                # speaking 등 활성 단계로 남겨 둔다. state가 있으면 stage는 보지 않는다.
                return self._seen_active
        # state 파일이 없거나 알 수 없는 값일 때만 진단 stage로 대신 판단한다.
        stage = self._read_stage()
        if stage in VOICE_ACTIVE_STAGES:
            self._seen_active = True
            return False
        return self._seen_active and stage in VOICE_TERMINAL_STAGES


VOICE_BACKENDS: dict[str, Callable[[dict], VoiceAdapter]] = {
    "dummy": lambda step: DummyVoiceAdapter(step.get("duration_ms", DEFAULT_DUMMY_VOICE_MS)),
    "state-file": lambda step: StateFileVoiceAdapter(),
}


def register_voice_backend(name: str, factory: Callable[[dict], VoiceAdapter]) -> None:
    """새 음성 백엔드 팩토리를 등록한다(step dict를 받아 어댑터를 반환)."""
    key = str(name or "").strip().lower()
    if not key or not callable(factory):
        raise MacroError(f"invalid voice backend registration: {name!r}")
    VOICE_BACKENDS[key] = factory


def create_voice_adapter(step: dict) -> VoiceAdapter:
    backend = str(step.get("backend", DEFAULT_VOICE_BACKEND)).strip().lower()
    factory = VOICE_BACKENDS.get(backend)
    if factory is None:
        raise MacroError(
            f"unknown voice backend: {backend!r} (known: {', '.join(sorted(VOICE_BACKENDS))})"
        )
    return factory(step)


def wait_voice_done(adapter: VoiceAdapter, *, timeout_ms: int, poll_ms: int,
                    sleeper: Callable[[float], None] | None = None,
                    clock=time.monotonic) -> int:
    """어댑터 종료를 폴링으로 기다리고 경과 ms를 반환한다. timeout이면 MacroError."""
    sleep_fn = sleeper or time.sleep
    started = clock()
    deadline = started + timeout_ms / 1000.0
    while True:
        if adapter.is_done():
            return int(round((clock() - started) * 1000))
        if clock() >= deadline:
            raise MacroError(
                f"voice input did not finish within {timeout_ms}ms (backend={adapter.name})"
            )
        sleep_fn(min(poll_ms, max(1, int((deadline - clock()) * 1000))) / 1000.0)


def _validate_ms(value: object, name: str, idx: int, field: str, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
        raise MacroError(f"macro '{name}' step[{idx}] '{field}' must be int in {lo}..{hi}")
    return value


def validate_macro(name: str, spec: object) -> list[dict]:
    """Validate a single macro entry and return normalized steps."""
    if not isinstance(spec, dict):
        raise MacroError(f"macro '{name}' must be an object")
    raw_steps = spec.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise MacroError(f"macro '{name}' must define a non-empty 'steps' list")

    normalized: list[dict] = []
    for idx, step in enumerate(raw_steps):
        if not isinstance(step, dict):
            raise MacroError(f"macro '{name}' step[{idx}] must be an object")
        step_type = str(step.get("type", "")).strip().lower()
        if step_type not in ALLOWED_STEP_TYPES:
            raise MacroError(f"macro '{name}' step[{idx}] has unsupported type: {step_type!r}")

        if step_type == "text":
            value = step.get("value")
            if not isinstance(value, str):
                raise MacroError(f"macro '{name}' step[{idx}] 'text' requires string 'value'")
            normalized.append({"type": "text", "value": value})
        elif step_type == "secret":
            ref = _validate_secret_ref(step.get("ref"))
            normalized.append({"type": "secret", "ref": ref})
        elif step_type == "key":
            try:
                key_name = normalize_key_combo(step.get("key", ""))
            except MacroError as exc:
                raise MacroError(f"macro '{name}' step[{idx}] {exc}") from exc
            normalized.append({"type": "key", "key": key_name})
        elif step_type == "voice":
            backend = str(step.get("backend", DEFAULT_VOICE_BACKEND)).strip().lower()
            if backend not in VOICE_BACKENDS:
                raise MacroError(
                    f"macro '{name}' step[{idx}] unknown voice backend: {backend!r} "
                    f"(known: {', '.join(sorted(VOICE_BACKENDS))})"
                )
            normalized.append({
                "type": "voice",
                "backend": backend,
                "timeout_ms": _validate_ms(step.get("timeout_ms", DEFAULT_VOICE_TIMEOUT_MS),
                                           name, idx, "timeout_ms", 100, MAX_VOICE_TIMEOUT_MS),
                "poll_ms": _validate_ms(step.get("poll_ms", DEFAULT_VOICE_POLL_MS),
                                        name, idx, "poll_ms", 10, 5_000),
                "duration_ms": _validate_ms(step.get("duration_ms", DEFAULT_DUMMY_VOICE_MS),
                                            name, idx, "duration_ms", 0, MAX_DUMMY_VOICE_MS),
            })
        elif step_type == "sleep":
            ms = step.get("ms")
            if not isinstance(ms, int) or ms < 0 or ms > MAX_SLEEP_MS:
                raise MacroError(
                    f"macro '{name}' step[{idx}] 'sleep' ms must be int in 0..{MAX_SLEEP_MS}"
                )
            normalized.append({"type": "sleep", "ms": ms})
    return normalized


def load_macros(config_path: Path | str | None = None) -> dict[str, dict]:
    """Load and validate macros JSON config."""
    path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    if not path.is_file():
        raise MacroError(f"macro config not found: {path}")
    try:
        # PowerShell 5.1이 저장한 UTF-8 BOM 파일도 읽는다(web_apply_enabled·core_config와 같은 방식).
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise MacroError(f"failed to parse macro config {path}: {exc}") from exc

    macros = raw.get("macros") if isinstance(raw, dict) else None
    if not isinstance(macros, dict):
        raise MacroError("macro config must contain a top-level 'macros' object")

    for name, spec in macros.items():
        validate_macro(name, spec)
    return macros


def list_summary(macros: dict[str, dict]) -> list[dict]:
    """목록 표시용 요약: 이름·설명·스텝 수·타입별 개수·hasSecret만 담는다.

    텍스트 값·비밀값·secret ref는 싣지 않는다. load_macros()로 검증된 dict를 받는다.
    """
    summary: list[dict] = []
    for name, spec in macros.items():
        raw_steps = spec.get("steps") if isinstance(spec, dict) else None
        steps = raw_steps if isinstance(raw_steps, list) else []
        types = {kind: 0 for kind in ("text", "secret", "key", "sleep", "voice")}
        for step in steps:
            kind = str(step.get("type", "")).strip().lower() if isinstance(step, dict) else ""
            if kind in types:
                types[kind] += 1
        summary.append({
            "name": str(name),
            "description": str(spec.get("description", "")) if isinstance(spec, dict) else "",
            "steps": len(steps),
            "types": types,
            "hasSecret": types["secret"] > 0,
        })
    return summary


def public_trace(trace: list[dict]) -> list[dict]:
    """비밀값 길이 등 내부 정보를 뺀 공개용 trace 복사본(원본 불변)."""
    out: list[dict] = []
    for row in trace or []:
        item = dict(row) if isinstance(row, dict) else {"value": row}
        if item.get("type") == "secret":
            item.pop("length", None)
        out.append(item)
    return out


def _safe_error_text(message: str, config_path: Path | str | None = None) -> str:
    """오류 문구에서 설정 파일 절대경로를 파일 이름으로 바꾸고 300자로 자른다."""
    text = str(message or "")
    if config_path is not None:
        path = Path(config_path)
        for token in (str(path), str(path.resolve())):
            if token:
                text = text.replace(token, path.name)
    return text[:300]


def load_summary(config_path: Path | str | None = None) -> dict:
    """설정 파일 상태를 예외 없이 요약한다(웹·TUI 목록/검증 상태용).

    반환: {"available", "macros", "error", "configFile", "dryRunDefault"}.
    파일 없음/파싱 실패/검증 실패는 사유를 정규화하고 절대경로를 숨긴다.
    """
    path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    info = {"available": False, "macros": [], "error": None,
            "configFile": path.name, "dryRunDefault": True}
    if not path.is_file():
        info["error"] = "macro config not found"
        return info
    try:
        # PowerShell 5.1이 저장한 UTF-8 BOM 파일도 읽는다(web_apply_enabled·core_config와 같은 방식).
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        info["error"] = "macro config parse error"
        return info
    macros = raw.get("macros") if isinstance(raw, dict) else None
    if not isinstance(macros, dict):
        info["error"] = "macro config invalid: macro config must contain a top-level 'macros' object"
        return info
    try:
        for name, spec in macros.items():
            validate_macro(name, spec)
    except MacroError as exc:
        info["error"] = ("macro config invalid: " + _safe_error_text(str(exc), path))[:300]
        return info
    info["available"] = True
    info["macros"] = list_summary(macros)
    return info


def web_apply_enabled(config_path: Path | str | None = None) -> bool:
    """tray-config.json의 macros.webApply가 정확히 true인지(기본 false)."""
    if not config_path:
        return False
    try:
        cfg = json.loads(Path(config_path).read_text(encoding="utf-8-sig"))
    except Exception:
        return False
    macros_cfg = cfg.get("macros") if isinstance(cfg, dict) else None
    return isinstance(macros_cfg, dict) and macros_cfg.get("webApply") is True


def _resolve_dpapi_secret(name: str, dpapi_dir: Path | None = None) -> str:
    if sys.platform != "win32":
        raise MacroError(f"dpapi secret '{name}' can only be decrypted on Windows")

    secret_dir = dpapi_dir or DEFAULT_DPAPI_DIR
    secret_file = secret_dir / f"{name}.dpapi"
    if secret_file.is_file():
        ps_cmd = (
            "$enc = Get-Content -Raw -LiteralPath $env:SILENT_MACRO_DPAPI_FILE; "
            "$sec = ConvertTo-SecureString $enc; "
            "$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec); "
            "try { [Console]::Out.Write([Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)) } "
            "finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }"
        )
        env = dict(os.environ)
        env["SILENT_MACRO_DPAPI_FILE"] = str(secret_file)
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
        if proc.returncode != 0:
            raise MacroError(f"dpapi decryption failed for '{name}' (exit={proc.returncode})")
        if not proc.stdout:
            raise MacroError(f"dpapi secret '{name}' decrypted to empty value")
        return proc.stdout

    if BW_GET_SECRET_PS1.is_file():
        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-File",
                str(BW_GET_SECRET_PS1),
                "-Name",
                name,
            ],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
        if proc.returncode == 0 and proc.stdout:
            return proc.stdout.rstrip("\r\n")
        raise MacroError(f"dpapi secret '{name}' not found in {secret_dir} or Get-SilentSecret.ps1")

    raise MacroError(f"dpapi secret file not found: {secret_file}")


def resolve_secret(ref: str, *, environ: dict[str, str] | None = None, dpapi_dir: Path | None = None) -> str:
    """Resolve env:<VAR> or dpapi:<NAME> secret value without logging it."""
    normalized = _validate_secret_ref(ref)
    scheme, name = normalized.split(":", 1)
    if scheme == "env":
        env_map = os.environ if environ is None else environ
        val = env_map.get(name)
        if not val:
            raise MacroError(f"environment variable not set for secret_ref: {normalized}")
        return val
    return _resolve_dpapi_secret(name, dpapi_dir=dpapi_dir)


# --- Win32 SendInput backend ------------------------------------------------

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004


class _Win32Typer:
    """Emit keyboard events via Win32 SendInput (KEYEVENTF_UNICODE for text)."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise MacroError("SendInput typing is only supported on Windows")

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [
                ("wVk", wintypes.WORD),
                ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
            ]

        class _INPUT_UNION(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]

        self._INPUT = INPUT
        self._KEYBDINPUT = KEYBDINPUT
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._user32.SendInput.argtypes = (
            wintypes.UINT,
            ctypes.POINTER(INPUT),
            ctypes.c_int,
        )
        self._user32.SendInput.restype = wintypes.UINT

    def _send_inputs(self, items: list) -> None:
        arr = (self._INPUT * len(items))(*items)
        sent = self._user32.SendInput(len(items), arr, ctypes.sizeof(self._INPUT))
        if sent != len(items):
            err = ctypes.get_last_error()
            raise MacroError(f"SendInput failed (sent={sent}/{len(items)}, err={err})")

    def send_text(self, text: str) -> None:
        for ch in text:
            code = ord(ch)
            down = self._INPUT(
                type=INPUT_KEYBOARD,
                union=self._INPUT._fields_[1][1](
                    ki=self._KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=None)
                ),
            )
            up = self._INPUT(
                type=INPUT_KEYBOARD,
                union=self._INPUT._fields_[1][1](
                    ki=self._KEYBDINPUT(
                        wVk=0,
                        wScan=code,
                        dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP,
                        time=0,
                        dwExtraInfo=None,
                    )
                ),
            )
            self._send_inputs([down, up])

    def _send_vk(self, vk: int, is_up: bool) -> None:
        flags = KEYEVENTF_KEYUP if is_up else 0
        event = self._INPUT(
            type=INPUT_KEYBOARD,
            union=self._INPUT._fields_[1][1](
                ki=self._KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=None)
            ),
        )
        self._send_inputs([event])

    def send_key(self, key_name: str) -> None:
        send_key_combo(key_name, self._send_vk)


def _validate_delay_sec(value: object) -> float:
    """Validate the pre-run delay in seconds (0..MAX_DELAY_SEC)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MacroError(f"delay_sec must be a number: {value!r}")
    delay = float(value)
    if not (0.0 <= delay <= MAX_DELAY_SEC):
        raise MacroError(f"delay_sec must be between 0 and {MAX_DELAY_SEC:g}: {value!r}")
    return delay


def run_macro(
    name: str,
    macros: dict[str, dict],
    *,
    apply: bool = False,
    delay_sec: float = 0.0,
    sender_text: Callable[[str], None] | None = None,
    sender_key: Callable[[str], None] | None = None,
    sleeper: Callable[[float], None] | None = None,
    secret_resolver: Callable[[str], str] | None = None,
    voice_adapter_factory: Callable[[dict], VoiceAdapter] | None = None,
) -> list[dict]:
    """Run (or dry-run) a named macro and return masked execution trace."""
    if name not in macros:
        raise MacroError(f"macro not found: {name}")
    delay = _validate_delay_sec(delay_sec)
    steps = validate_macro(name, macros[name])

    resolver = secret_resolver or resolve_secret
    sleep_fn = sleeper or time.sleep
    if apply and (sender_text is None or sender_key is None):
        typer = _Win32Typer()
        sender_text = sender_text or typer.send_text
        sender_key = sender_key or typer.send_key

    trace: list[dict] = []
    if delay > 0:
        if apply:
            _log(
                "info",
                "macro delayed before first step",
                macro=name,
                delay_sec=delay,
                applied=apply,
                event="macro_delay_start",
            )
            sleep_fn(delay)
        trace.append({"index": -1, "type": "delay", "delay_sec": delay, "applied": apply})
    for idx, step in enumerate(steps):
        step_type = step["type"]
        if step_type == "text":
            val = step["value"]
            if apply:
                assert sender_text is not None
                sender_text(val)
            trace.append({"index": idx, "type": "text", "length": len(val), "applied": apply})
        elif step_type == "secret":
            ref = step["ref"]
            if apply:
                secret_val = resolver(ref)
                assert sender_text is not None
                sender_text(secret_val)
                secret_len = len(secret_val)
                del secret_val
            else:
                secret_len = None
            trace.append({"index": idx, "type": "secret", "ref": ref, "value": "***", "length": secret_len, "applied": apply})
        elif step_type == "key":
            key_name = step["key"]
            if apply:
                assert sender_key is not None
                sender_key(key_name)
            trace.append({"index": idx, "type": "key", "key": key_name, "applied": apply})
        elif step_type == "sleep":
            ms = step["ms"]
            if apply:
                sleep_fn(ms / 1000.0)
            trace.append({"index": idx, "type": "sleep", "ms": ms, "applied": apply})
        elif step_type == "voice":
            elapsed_ms = None
            if apply:
                adapter = (voice_adapter_factory or create_voice_adapter)(step)
                adapter.start()
                elapsed_ms = wait_voice_done(
                    adapter, timeout_ms=step["timeout_ms"], poll_ms=step["poll_ms"],
                    sleeper=sleep_fn,
                )
            trace.append({"index": idx, "type": "voice", "backend": step["backend"],
                          "timeout_ms": step["timeout_ms"], "elapsed_ms": elapsed_ms,
                          "applied": apply})

    _log("info", "macro finished", macro=name, steps=len(steps), applied=apply)
    return trace


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Local keyboard macro runner for silent-hub")
    parser.add_argument(
        "--config",
        default=str(DEFAULT_CONFIG_PATH),
        help="Path to macros.local.json",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="List configured macros")
    sub.add_parser("validate", help="Validate macro configuration")
    p_run = sub.add_parser("run", help="Run a macro (dry-run unless --apply is set)")
    p_run.add_argument("name", help="Macro name")
    p_run.add_argument("--apply", action="store_true", help="Actually send keystrokes")
    p_run.add_argument(
        "--delay-sec",
        type=float,
        default=0.0,
        metavar="SECONDS",
        help=f"Wait SECONDS (0-{MAX_DELAY_SEC:g}) before the first step (only with --apply)",
    )
    return parser


def _emit(payload: object, as_json: bool, lines: Iterable[str]) -> None:
    if as_json:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    else:
        for line in lines:
            sys.stdout.write(line + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        macros = load_macros(args.config)
        if args.command == "list":
            summary = [
                {
                    "name": item["name"],
                    "description": item["description"],
                    "steps": item["steps"],
                }
                for item in list_summary(macros)
            ]
            lines = [f"{item['name']} ({item['steps']} steps) - {item['description']}" for item in summary]
            _emit({"macros": summary}, args.json, lines or ["(no macros configured)"])
            return 0
        if args.command == "validate":
            _emit(
                {"ok": True, "count": len(macros)},
                args.json,
                [f"OK: {len(macros)} macro(s) validated"],
            )
            return 0
        if args.command == "run":
            trace = run_macro(args.name, macros, apply=args.apply, delay_sec=args.delay_sec)
            mode = "APPLIED" if args.apply else "DRY-RUN"
            step_count = sum(1 for row in trace if row["type"] != "delay")
            header = f"[{mode}] {args.name} ({step_count} steps"
            if args.delay_sec:
                header += f", delay={args.delay_sec:g}s"
            header += ")"
            lines = [header]
            for row in trace:
                if row["type"] == "delay":
                    state = "waited" if row["applied"] else "skipped"
                    lines.append(f"  delay: {row['delay_sec']:g}s ({state})")
                elif row["type"] == "secret":
                    lines.append(f"  {row['index']}: secret {row['ref']} -> ***")
                elif row["type"] == "text":
                    lines.append(f"  {row['index']}: text (len={row['length']})")
                elif row["type"] == "key":
                    lines.append(f"  {row['index']}: key {row['key']}")
                elif row["type"] == "sleep":
                    lines.append(f"  {row['index']}: sleep {row['ms']}ms")
                elif row["type"] == "voice":
                    lines.append(f"  {row['index']}: voice backend={row['backend']} "
                                 f"timeout={row['timeout_ms']}ms elapsed={row['elapsed_ms']}")
            _emit(
                {
                    "macro": args.name,
                    "applied": args.apply,
                    "delay_sec": float(args.delay_sec),
                    "trace": trace,
                },
                args.json,
                lines,
            )
            return 0
    except MacroError as exc:
        _log("error", str(exc), command=args.command)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
