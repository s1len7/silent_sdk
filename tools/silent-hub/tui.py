# Rich zero-dependency TUI over tools/silent-hub/core.py — 진입점·콘솔 입출력·메인 루프.
# silent-log-exception: CLI 출력·오류 표시는 print 사용
# 화면 렌더링은 tui_* 모듈로 나뉘고, 이 파일이 모든 공개 이름을 그대로 재수출한다
# (tui.render_frame·tui.SS_* 등 기존 호출부와 웹 web/tui_page.py·테스트 호환).
# Python standard library only: Works with msvcrt (Windows) or termios (POSIX).


import argparse
import ctypes
import os
import shutil
import subprocess
import sys
import threading
import time

import core
import macros

from tui_keys import (
    KO_TO_EN_KEY,
    _canonical_key,
    common_view_target,
    hint_help_lines,
    is_back_or_quit,
    is_control_key,
    list_step,
    nexus_allows_view_switch,
    normalize_hotkey,
    tab_view_step,
    view_switch_step,
)
from tui_style import (
    ANSI_RE,
    BASE_FONT_PX,
    CARD_MIN_H,
    COMPACT_BANNER,
    GRADIENT_STOPS,
    LOADING_PULSE_FRAMES,
    MIN_TERM_H,
    MIN_TERM_W,
    NARROW_MONITOR_W,
    SPINNER_FRAMES,
    THEME,
    VIEWPORT_PAD_H,
    VIEWPORT_PAD_W,
    _bg_code,
    _bg_fg_code,
    _box_line,
    _box_rule,
    _box_titled_rule,
    _c,
    _clamp_size,
    _clip,
    _compose_top_line,
    _disp_width,
    _fg_code,
    _fit_frame_to_viewport,
    _format_fkey_bar,
    _fps_tag,
    _gradient_line,
    _overlay_ansi,
    _overlay_right,
    _pad,
    _rgb,
    _scale_rgb,
    _theme_palette,
    _truncate_ansi,
    _use_color,
    _version_tag,
    _viewport_size,
)
from tui_screensaver import (
    RAIN_GLYPHS,
    SPECTRUM_GLYPHS,
    SPECTRUM_RAINBOW_HUE_SPAN,
    SPECTRUM_RAINBOW_SATURATION,
    SS_ASPECT,
    SS_BASE_INTERVAL,
    SS_COLORS,
    SS_DRIFT,
    SS_FORMULA,
    SS_FRAME_INTERVAL,
    SS_GLYPHS,
    SS_HINT_SUFFIX,
    SS_ORB,
    SS_ORB_LEVEL_LUM_MAX,
    SS_ORB_LEVEL_LUM_MIN,
    SS_ORB_LEVEL_SCALE_MAX,
    SS_ORB_LEVEL_SCALE_MIN,
    SS_PULSE_AMP,
    SS_RAIN_BODY_DIST,
    SS_RAIN_HEAD_RANGE,
    SS_RAIN_ROWS_PER_SEC,
    SS_RAIN_TAIL_DIST,
    SS_RAIN_WRAP_EXTRA,
    SS_SEED,
    SS_SPEED,
    SS_SPEED_DEFAULT,
    SS_TARGET_FPS,
    _drift_wave,
    _orb_drift_center,
    _resample_spectrum_bands,
    _rain_head_offset,
    render_screensaver_frame,
    render_spectrum_bars,
    render_vui_frame,
)
from tui_voice import (
    VOICE_FOOTER,
    VOICE_FORMULA,
    VOICE_ORB,
    VOICE_PALETTES,
    VOICE_PULSE_AMP,
    VOICE_SPEED_DEFAULT,
    VOICE_SUBTITLE,
    render_voice_frame,
)
from tui_nexus import (
    NEXUS_BLUR_HINT,
    NEXUS_CAPTION_MIN_WIDTH,
    NEXUS_CHAT_MIN_HEIGHT,
    NEXUS_CHAT_TITLE,
    NEXUS_CHAT_TITLE_MIN,
    NEXUS_CHAT_TITLE_MIN_HINT,
    NEXUS_CHAT_TOP_RESERVE,
    NEXUS_HEIGHT_COMMANDS,
    NEXUS_MIN_BUTTON,
    NEXUS_MONITOR_COMMANDS,
    NEXUS_RAIN_COMMANDS,
    NEXUS_REPO_COMMANDS,
    NEXUS_RESTORE_BUTTON,
    NEXUS_SPECTRUM_MAX_WIDTH_RATIO,
    NEXUS_SPECTRUM_MIN_WIDTH,
    NEXUS_SPECTRUM_SAFE_LEFT_MIN,
    NEXUS_SYS_COMMANDS,
    NEXUS_SYS_CRIT_PCT,
    NEXUS_SYS_MIN_BOX_W,
    NEXUS_SYS_POLL_SECONDS,
    NEXUS_SYS_TITLE,
    NEXUS_SYS_WARN_PCT,
    NEXUS_SYS_WIDE_BOX_W,
    NEXUS_SYS_WIDE_MIN_WIDTH,
    NEXUS_THEME_COMMANDS,
    _nexus_fmt_disk_pair,
    _nexus_fmt_gb_pair,
    _nexus_fmt_pct,
    _nexus_fmt_uptime,
    _nexus_sys_box_lines,
    _nexus_sys_compact_parts,
    _nexus_sys_content_lines,
    _nexus_sys_gauge,
    _nexus_sys_metric,
    _nexus_sys_narrow_line,
    _nexus_sys_rgb,
    _nexus_sys_title_parts,
    _nexus_title_parts,
    _orb_free_right_col,
    clamp_nexus_chat_height,
    nexus_apply_input,
    nexus_caption_layout,
    nexus_chat_command,
    nexus_chat_drag_height,
    nexus_chat_is_border_row,
    nexus_chat_layout,
    nexus_click_action,
    nexus_click_target,
    nexus_handle_key,
    nexus_height_command,
    nexus_spectrum_layout,
    nexus_sys_click_action,
    nexus_sys_layout,
    nexus_theme_command,
    render_nexus_frame,
)
from tui_monitor import (
    _loading_pulse_wave,
    _loading_word_rgb,
    _read_tail_logs,
    _status_badge,
    render_frame,
    render_loading_frame,
)
from tui_repo import (
    _load_repo_size_module,
    _repo_node_at,
    render_repo_size_frame,
    repo_size_listing,
    repo_size_root,
)
from tui_m11 import (
    M11_AGENT_OP_MENU_ITEMS,
    M11_AGENT_PROMPT_MAX,
    M11_DELETE_MENU_ITEMS,
    M11_OP_MENU_ITEMS,
    M11_TUI_SORT_LABELS,
    M11_TUI_SORTS,
    _load_tui_page_module,
    find_m11_launcher,
    launch_m11,
    m11_agent_targets,
    m11_copy,
    m11_cycle_root,
    m11_delete,
    m11_dir_input,
    m11_display_items,
    m11_drive_step,
    m11_grid_columns,
    m11_grid_move,
    m11_help_lines,
    m11_invert_selection,
    m11_list_agents,
    m11_mkdir,
    m11_move,
    m11_op_targets,
    m11_quick_jump,
    m11_rename,
    m11_roots_match,
    m11_run_agent,
    m11_select_all,
    m11_toggle_reverse,
    normalize_m11_key,
    render_m11_frame,
)
from tui_pages import (
    PAGE_TITLES,
    filter_services_status,
    find_page_service,
    handle_page_key,
    page_hint,
    render_page_frame,
)
from tui_macros import render_macros_frame
from tui_busy import BusyTracker, busy_done_text
from tui_doom import IddqdDetector, launch_doom
from tui_shell import (
    APP_SHELL_MENU_ITEMS,
    APP_SHELL_TABS,
    APP_SHELL_VIEW_ALIASES,
    _app_shell_tab_geometry,
    _app_shell_theme_name,
    app_shell_click_tab,
    app_shell_layout,
    render_app_shell,
    SETTINGS_ROWS,
    render_settings_frame,
)

# 시계 초 표시가 건너뛰지 않도록 1초  # seconds per main-view refresh in the console loop
MAIN_INTERVAL = 1.0


if os.name == "nt":
    import msvcrt
else:
    import select
    import termios
    import tty


def _detect_ime_lang(fallback="EN"):
    """Detect Korean/English IME state on Windows via IMM32; otherwise return fallback."""
    if os.name == "nt":
        try:
            import ctypes
            user32 = ctypes.windll.user32
            imm32 = ctypes.windll.imm32
            hwnd = user32.GetForegroundWindow()
            if hwnd:
                himc = imm32.ImmGetContext(hwnd)
                if himc:
                    try:
                        return "한" if imm32.ImmGetOpenStatus(himc) else "EN"
                    finally:
                        imm32.ImmReleaseContext(hwnd, himc)
        except Exception as exc:  # IME 상태 조회 실패 시 fallback 사용, 단 로그는 남김
            print(f"[tui] IME status failed: {exc}", file=sys.stderr)
    return fallback


# 네 화면(Nexus·Monitor·M11·Settings)이 함께 쓰는 음성 상태 목록(core 정본).
VOICE_STATES = core.VOICE_STATES


# --- 터미널 마우스 입력(SGR·Windows MOUSE_EVENT) ---
_last_mouse = {"x": 0, "y": 0, "button": 0, "left_down": False}


def _parse_sgr_mouse(seq):
    """SGR 마우스 시퀀스 `[<b;x;yM|m` → 왼쪽 버튼 press면 'click'.

    왼쪽 버튼을 누른 채 이동(b=32)하면 위치만 갱신하고(드래그), 떼면 left_down을 내린다.
    두 경우 모두 키 이벤트가 아니므로 ""를 돌려주고 run_tui가 last_mouse_position()을 본다.
    """
    try:
        b, x, y = (int(p) for p in seq[2:-1].split(";"))
    except ValueError:
        return ""
    if seq.endswith("m"):  # 떼기: 왼쪽 버튼이면 드래그 종료만 표시하고 클릭으로 치지 않는다
        if b < 64 and (b & 3) == 0:
            _last_mouse["left_down"] = False
        return ""
    if b >= 64:  # 휠
        return ""
    if b == 32:  # 왼쪽 버튼 누른 채 이동(드래그)
        if _last_mouse.get("left_down"):
            _last_mouse.update(x=x, y=y, button=32)
        return ""
    if (b & 3) != 0:  # 왼쪽 버튼만
        return ""
    _last_mouse.update(x=x, y=y, button=b, left_down=True)
    return "click"


def last_mouse_position():
    """마지막 왼쪽 클릭·드래그의 터미널 좌표(1-based x=열, y=행)."""
    return _last_mouse["x"], _last_mouse["y"]


def mouse_left_down():
    """마지막으로 본 마우스 상태가 왼쪽 버튼을 누르고 있는지."""
    return bool(_last_mouse.get("left_down"))


# --- Windows 콘솔 네이티브 입력(ReadConsoleInputW) ---
# Windows 콘솔 STDIN 모드 비트 (GetConsoleMode / SetConsoleMode)
WIN_STD_INPUT_HANDLE = -10
ENABLE_MOUSE_INPUT = 0x0010
ENABLE_QUICK_EDIT_MODE = 0x0040
ENABLE_EXTENDED_FLAGS = 0x0080
ENABLE_VIRTUAL_TERMINAL_INPUT = 0x0200
# ENABLE_VIRTUAL_TERMINAL_INPUT은 켜지 않는다: VT 입력을 켜면 마우스·포커스 이벤트가 SGR 문자로
# 바뀌어 msvcrt.getwch가 비문자 레코드에서 멈춘다. EXTENDED_FLAGS와 함께 마우스 입력만 켜서
# KEY_EVENT·MOUSE_EVENT를 ReadConsoleInputW로 직접 읽는다.
WIN_NATIVE_INPUT_FLAGS = ENABLE_EXTENDED_FLAGS | ENABLE_MOUSE_INPUT
WIN_CLEAR_INPUT_MASK = ENABLE_QUICK_EDIT_MODE | ENABLE_VIRTUAL_TERMINAL_INPUT

# Windows 콘솔 INPUT_RECORD 종류와 값
WIN_KEY_EVENT = 0x0001
WIN_MOUSE_EVENT = 0x0002
WIN_MOUSE_MOVED = 0x0001
WIN_LEFT_BUTTON = 0x0001
WIN_VK_TO_KEY = {
    0x09: "tab",        # VK_TAB
    0x0D: "enter",      # VK_RETURN
    0x08: "backspace",  # VK_BACK
    0x1B: "esc",        # VK_ESCAPE
    0x26: "up",         # VK_UP
    0x28: "down",       # VK_DOWN
    0x25: "left",       # VK_LEFT
    0x27: "right",      # VK_RIGHT
    0x21: "pageup",     # VK_PRIOR
    0x22: "pagedown",   # VK_NEXT
    0x24: "home",       # VK_HOME
    0x23: "end",        # VK_END
    0x70: "f1",         # VK_F1 (M11 도움말)
    0x71: "f2",         # VK_F2 (M11 이름 변경)
    0x72: "f3",         # VK_F3 (M11 파일 미리보기)
    0x73: "f4",         # VK_F4
    0x74: "f5",         # VK_F5 (M11 복사)
    0x75: "f6",         # VK_F6 (M11 이동)
    0x76: "f7",         # VK_F7 (M11 폴더 만들기)
    0x77: "f8",         # VK_F8 (M11 삭제)
    0x78: "f9",         # VK_F9
    0x79: "f10",        # VK_F10 (M11 MCD)
    0x7A: "f11",        # VK_F11 (M11 QCD)
    0x7B: "f12",        # VK_F12 (M11 Menu)
}
# ReadConsoleInputW dwControlKeyState 수정키 비트
WIN_ALT_PRESSED = 0x0001 | 0x0002    # RIGHT_ALT_PRESSED | LEFT_ALT_PRESSED
WIN_CTRL_PRESSED = 0x0004 | 0x0008   # RIGHT_CTRL_PRESSED | LEFT_CTRL_PRESSED
WIN_SHIFT_PRESSED = 0x0010           # SHIFT_PRESSED
# Ctrl+문자 토큰: Windows는 Ctrl+I가 Tab(0x09)과 다른 키 이벤트라 구분해 받는다.
WIN_CTRL_LETTER_TOKENS = {0x49: "ctrl+i", 0x5A: "ctrl+z"}  # VK 'I', VK 'Z'
# POSIX 이스케이프 시퀀스 → 키 이름(F1~F12·Shift+화살표 포함)
POSIX_ESC_KEYS = {
    "[A": "up", "[B": "down", "[D": "left", "[C": "right",
    "[5~": "pageup", "[6~": "pagedown",
    "[H": "home", "[1~": "home", "[7~": "home", "OH": "home",
    "[F": "end", "[4~": "end", "[8~": "end", "OF": "end",
    "OP": "f1", "OQ": "f2", "OR": "f3", "OS": "f4",
    "[11~": "f1", "[12~": "f2", "[13~": "f3", "[14~": "f4",
    "[15~": "f5", "[17~": "f6", "[18~": "f7", "[19~": "f8", "[20~": "f9",
    "[21~": "f10", "[23~": "f11", "[24~": "f12",
    "[1;2D": "shift+left", "[1;2C": "shift+right", "[Z": "shift+tab",
}


def _decode_esc_sequence(seq):
    """ESC 뒤에 온 시퀀스(CSI/SS3 또는 ESC+문자)를 키 토큰으로 바꾼다."""
    if not seq:
        return "esc"
    if seq in POSIX_ESC_KEYS:
        return POSIX_ESC_KEYS[seq]
    # POSIX Alt+문자: ESC 뒤 50ms 안에 온 글자 하나. '['·'O'는 시퀀스 접두라 제외한다.
    if len(seq) == 1 and seq not in ("[", "O") and seq.isprintable() and not seq.isspace():
        return "alt+" + (seq.lower() if seq.isalpha() else seq)
    return ""
WIN_POLL_INTERVAL_S = 0.002


class _WinCoord(ctypes.Structure):
    _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]


class _WinKeyEventRecord(ctypes.Structure):
    _fields_ = [
        ("bKeyDown", ctypes.c_int),
        ("wRepeatCount", ctypes.c_ushort),
        ("wVirtualKeyCode", ctypes.c_ushort),
        ("wVirtualScanCode", ctypes.c_ushort),
        ("uChar", ctypes.c_wchar),
        ("dwControlKeyState", ctypes.c_uint),
    ]


class _WinMouseEventRecord(ctypes.Structure):
    _fields_ = [
        ("dwMousePosition", _WinCoord),
        ("dwButtonState", ctypes.c_uint),
        ("dwControlKeyState", ctypes.c_uint),
        ("dwEventFlags", ctypes.c_uint),
    ]


class _WinInputRecordEvent(ctypes.Union):
    _fields_ = [("KeyEvent", _WinKeyEventRecord), ("MouseEvent", _WinMouseEventRecord)]


class _WinInputRecord(ctypes.Structure):
    _fields_ = [("EventType", ctypes.c_ushort), ("Event", _WinInputRecordEvent)]


# Windows 네이티브 콘솔 입력 캐시: (kernel32, STDIN handle), 비콘솔이면 False
_win_native_input = None


def _win_configure_kernel32(kernel32):
    """HANDLE이 ctypes 기본 int 변환으로 잘리지 않게 Win32 함수 서명을 지정한다."""
    kernel32.GetStdHandle.argtypes = [ctypes.c_uint32]
    kernel32.GetStdHandle.restype = ctypes.c_void_p
    kernel32.GetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    kernel32.GetConsoleMode.restype = ctypes.c_int
    kernel32.SetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel32.SetConsoleMode.restype = ctypes.c_int
    kernel32.PeekConsoleInputW.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
    ]
    kernel32.PeekConsoleInputW.restype = ctypes.c_int
    kernel32.ReadConsoleInputW.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
    ]
    kernel32.ReadConsoleInputW.restype = ctypes.c_int


def _win_console_input():
    """Windows STDIN이 콘솔이면 (kernel32, handle), 아니면 (None, None). 조회 결과는 캐시한다."""
    global _win_native_input
    if _win_native_input is None:
        try:
            kernel32 = ctypes.windll.kernel32
            _win_configure_kernel32(kernel32)
            handle = kernel32.GetStdHandle(WIN_STD_INPUT_HANDLE)
            mode = ctypes.c_uint32()
            if handle and kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                _win_native_input = (kernel32, handle)
            else:
                _win_native_input = False
        except Exception:
            _win_native_input = False
    return _win_native_input or (None, None)


def _win_record_key(record):
    """INPUT_RECORD 하나를 해석한다. 키/클릭이면 키 문자열, 무시할 이벤트면 None.

    Alt+문자는 'alt+<c>', Ctrl+I·Ctrl+Z는 'ctrl+i'·'ctrl+z', Shift+화살표는 'shift+left/right'로 돌려준다.
    """
    if record.EventType == WIN_KEY_EVENT:
        key_event = record.Event.KeyEvent
        if not key_event.bKeyDown:
            return None  # 키 뗌
        vk = key_event.wVirtualKeyCode
        state = int(key_event.dwControlKeyState or 0)
        alt = bool(state & WIN_ALT_PRESSED)
        ctrl = bool(state & WIN_CTRL_PRESSED)
        shift = bool(state & WIN_SHIFT_PRESSED)
        if ctrl and not alt and vk in WIN_CTRL_LETTER_TOKENS:
            return WIN_CTRL_LETTER_TOKENS[vk]
        base = WIN_VK_TO_KEY.get(vk)
        ch = key_event.uChar
        if base is None:
            if alt and (not ch or ch == "\x00") and 0x41 <= vk <= 0x5A:
                ch = chr(vk)  # Alt+문자는 uChar가 비어 있을 수 있어 VK에서 글자를 얻는다
            if ch and ch != "\x00":
                base = ch  # 한글·영문·기호·Ctrl+C(0x03) 등
        if base is None:
            return None
        if alt:
            if len(base) == 1 and base.isprintable():
                return "alt+" + (base.lower() if base.isalpha() else base)
            if base != "enter":
                return "alt+" + base
        if shift and base in ("left", "right", "up", "down", "home", "end", "pageup", "pagedown", "tab"):
            return "shift+" + base
        return base
    if record.EventType == WIN_MOUSE_EVENT:
        mouse = record.Event.MouseEvent
        left = bool(mouse.dwButtonState & WIN_LEFT_BUTTON)
        # 왼쪽 버튼 press → 클릭. 이동·더블클릭·휠·우클릭은 클릭으로 치지 않는다
        if mouse.dwEventFlags == 0 and left:
            _last_mouse.update(x=mouse.dwMousePosition.X + 1, y=mouse.dwMousePosition.Y + 1,
                               button=0, left_down=True)
            return "click"
        if (mouse.dwEventFlags & WIN_MOUSE_MOVED) and left:
            # 왼쪽 버튼을 누른 채 이동 = 경계선 드래그. 위치만 갱신한다
            _last_mouse.update(x=mouse.dwMousePosition.X + 1, y=mouse.dwMousePosition.Y + 1,
                               button=32)
            return None
        if mouse.dwEventFlags == 0 and mouse.dwButtonState == 0:
            _last_mouse["left_down"] = False  # 왼쪽 버튼 릴리즈
        return None  # 버튼 릴리즈·우클릭·휠·더블클릭 등은 클릭으로 치지 않는다
    return None  # FOCUS_EVENT·MENU_EVENT·WINDOW_BUFFER_SIZE_EVENT 등은 소비만 하고 무시한다


def _win_read_console_key(kernel32, handle, timeout):
    """Peek/ReadConsoleInputW로 콘솔 입력 레코드를 읽어 키나 클릭만 반환한다(블로킹 없음)."""
    deadline = time.monotonic() + timeout
    record = _WinInputRecord()
    count = ctypes.c_uint32()
    while True:
        if kernel32.PeekConsoleInputW(handle, ctypes.byref(record), 1, ctypes.byref(count)) and count.value > 0:
            if not kernel32.ReadConsoleInputW(handle, ctypes.byref(record), 1, ctypes.byref(count)):
                return ""
            key = _win_record_key(record)
            if key is not None:
                return key
        if time.monotonic() >= deadline:
            return ""
        time.sleep(WIN_POLL_INTERVAL_S)


def _win_wait_kbhit(timeout_s):
    """Windows 콘솔에 키가 들어올 때까지 timeout_s 동안 짧게 기다린다."""
    deadline = time.monotonic() + timeout_s
    while True:
        if msvcrt.kbhit():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.001)


def _win_read_msvcrt_key(timeout):
    """리다이렉션·비콘솔 stdin용 기존 msvcrt 입력 경로(폴백)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if msvcrt.kbhit():
            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0"):
                ext = msvcrt.getwch()
                return {"H": "up", "P": "down", "K": "left", "M": "right"}.get(ext, "")
            if ch == "\x08":
                return "backspace"
            if ch == "\r":
                return "enter"
            if ch == "\t":
                return "tab"
            if ch == "\x1b":
                # VT 마우스(SGR): ESC [ < b ; x ; y M — 조각이 늦게 도착할 수 있어 POSIX처럼 잠시 기다린다
                seq = ""
                while len(seq) < 32:
                    if not _win_wait_kbhit(0.05 if not seq else 0.005):
                        break
                    seq += msvcrt.getwch()
                    if seq.startswith("[<"):
                        if seq[-1] in "Mm":
                            break
                        continue
                    if seq.startswith("["):
                        if len(seq) >= 2 and "@" <= seq[-1] <= "~":
                            break
                        continue
                    if len(seq) >= 2:
                        break
                if seq.startswith("[<"):
                    return _parse_sgr_mouse(seq)
                return _decode_esc_sequence(seq)
            return ch
        time.sleep(min(0.005, max(0.0, deadline - time.monotonic())))
    return ""


def _read_key(timeout=1.0):
    if os.name == "nt":
        kernel32, handle = _win_console_input()
        if handle:
            return _win_read_console_key(kernel32, handle, timeout)
        return _win_read_msvcrt_key(timeout)

    fd = sys.stdin.fileno()

    def read_char(wait):
        """fd에서 글자 하나를 직접 읽는다(버퍼 IO를 거치지 않아 select와 섞여도 남은 바이트를 안 잃는다)."""
        ready, _, _ = select.select([fd], [], [], wait)
        if not ready:
            return None
        try:
            first = os.read(fd, 1)
        except OSError:
            return None
        if not first:
            return ""  # EOF
        lead = first[0]
        need = 4 if lead >= 0xF0 else 3 if lead >= 0xE0 else 2 if lead >= 0xC0 else 1
        data = first
        while len(data) < need:
            more, _, _ = select.select([fd], [], [], 0.05)
            if not more:
                break
            try:
                chunk = os.read(fd, need - len(data))
            except OSError:
                break
            if not chunk:
                break
            data += chunk
        return data.decode("utf-8", "replace")

    ch = read_char(timeout)
    if not ch:
        return ""
    if ch == "\x1b":
        seq = ""
        while len(seq) < 32:
            chunk = read_char(0.05 if not seq else 0.005)
            if not chunk:
                break
            seq += chunk
            if seq.startswith("[<"):
                if seq[-1] in "Mm":
                    break
                continue
            if seq.startswith("["):
                # CSI는 파라미터(0-9;?) 뒤 마지막 바이트(@~)에서 끝난다
                if len(seq) >= 2 and "@" <= seq[-1] <= "~":
                    break
                continue
            if len(seq) >= 2:
                break
        if seq.startswith("[<"):
            return _parse_sgr_mouse(seq)
        return _decode_esc_sequence(seq)
    if ch == "\t":
        return "tab"  # POSIX Ctrl+I는 Tab(0x09)과 같은 바이트라 Tab은 상위 탭 전환, 찾기는 Alt+I다
    if ch == "\x1a":
        return "ctrl+z"  # M11 탭에서만 ISIG를 꺼 Ctrl+Z를 키로 받는다
    if ch in ("\x7f", "\x08"):
        return "backspace"
    if ch in ("\r", "\n"):
        return "enter"
    return ch


# Windows 콘솔 STDIN 원래 모드 (종료 시 복원용, 비콘솔이면 None)
_orig_win_stdin_mode = None


def _enable_vt_on_windows():
    """Windows 콘솔 STDIN에 네이티브 마우스 입력을 켜고 원래 모드를 기억한다."""
    global _orig_win_stdin_mode, _win_native_input
    if os.name == "nt":
        os.system("")
        try:
            kernel32 = ctypes.windll.kernel32
            _win_configure_kernel32(kernel32)
            handle = kernel32.GetStdHandle(WIN_STD_INPUT_HANDLE)
            mode = ctypes.c_uint32()
            if handle and kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                if _orig_win_stdin_mode is None:
                    _orig_win_stdin_mode = mode.value
                # QUICK_EDIT와 VT 입력을 끄고 EXTENDED_FLAGS와 함께 마우스 입력을 켜야
                # 마우스 클릭이 MOUSE_EVENT 레코드로 STDIN에 들어온다
                new_mode = (mode.value & ~WIN_CLEAR_INPUT_MASK) | WIN_NATIVE_INPUT_FLAGS
                kernel32.SetConsoleMode(handle, new_mode)
                _win_native_input = (kernel32, handle)
            else:
                _win_native_input = False
        except Exception:
            _win_native_input = False  # 리다이렉션·비콘솔 stdin은 콘솔 모드가 없어 msvcrt 폴백을 쓴다


def _restore_vt_on_windows():
    """종료 시 Windows STDIN 콘솔 모드를 원래대로 되돌린다."""
    global _orig_win_stdin_mode, _win_native_input
    if os.name != "nt":
        return
    _win_native_input = None
    orig = _orig_win_stdin_mode
    _orig_win_stdin_mode = None
    if orig is None:
        return
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(WIN_STD_INPUT_HANDLE)
        kernel32.SetConsoleMode(handle, orig)
    except Exception:
        pass  # 복원 실패가 종료를 막지 않게 한다




# --- 화면 점진 렌더(바뀐 줄만 다시 그린다) ---
class _FrameDiffer:
    """Line-by-line VT diff renderer with synchronized output (OpenTUI-style)."""

    def __init__(self):
        self._prev_lines = []
        self._prev_size = None

    def reset(self):
        self._prev_lines = []
        self._prev_size = None

    def render(self, frame, size=None):
        lines = frame.split("\n")
        if self._prev_size != size or not self._prev_lines:
            resized = self._prev_size is not None and self._prev_size != size
            self._prev_lines = lines
            self._prev_size = size
            body = "\n".join(f"\x1b[{i + 1};1H{ln}\x1b[K" for i, ln in enumerate(lines))
            home = "\x1b[H" if resized else ""
            return f"\x1b[?2026h{home}{body}\x1b[J\x1b[?2026l"

        chunks = []
        for i, ln in enumerate(lines):
            prev = self._prev_lines[i] if i < len(self._prev_lines) else None
            if ln != prev:
                chunks.append(f"\x1b[{i + 1};1H{ln}\x1b[K")
        if len(self._prev_lines) > len(lines):
            for i in range(len(lines), len(self._prev_lines)):
                chunks.append(f"\x1b[{i + 1};1H\x1b[K")

        self._prev_lines = lines
        self._prev_size = size
        if not chunks:
            return ""
        return "\x1b[?2026h" + "".join(chunks) + "\x1b[?2026l"


def pair_input_default():
    """Phones 페어링 입력칸 기본값: 마지막 성공 대상(host:port)만. 6자리 코드는 미리 채우지 않는다."""
    return core.load_last_pair_target()


# --- 메인 루프: 입력 → 상태 조회 → 프레임 렌더 ---
def run_tui(config_path, macros_config=None):
    config_path = os.path.abspath(config_path)
    base_dir = os.path.dirname(config_path)
    keybindings = core.load_tui_keybindings(config_path=config_path, base_dir=base_dir)
    active_theme = core.get_tui_theme(config_path=config_path, base_dir=base_dir)
    shell_cfg = core.get_tui_shell_config(config_path=config_path, base_dir=base_dir)
    try:
        voice_backend = core.get_voice_backend(config_path) or ""
    except Exception:
        voice_backend = ""
    _enable_vt_on_windows()
    # POSIX 터미널은 SGR 마우스 추적(1002: 버튼 누른 채 이동 포함)을 직접 켠다. 종료 시 finally에서 끈다
    posix_mouse = (os.name != "nt" and bool(getattr(sys.stdout, "isatty", lambda: False)())
                   and bool(getattr(sys.stdin, "isatty", lambda: False)()))
    if posix_mouse:
        sys.stdout.write("\x1b[?1002h\x1b[?1006h")
        sys.stdout.flush()

    message = ""
    query = ""
    filtering = False
    show_logs = False
    help_open = False  # ? 도움말 오버레이(정본 키 힌트 전체 보기)
    screensaver = False
    nexus = True  # 첫 화면은 Nexus
    settings_view = False
    settings_selected = 0
    settings_capture = None
    page_view = None  # services/ssh/tasks/agents/reason/scrcpy TUI 페이지
    page_selected = 0
    page_message = ""
    page_checked = set()  # scrcpy 페이지 다중 선택(시리얼)
    page_pair_mode = False  # Phones 페어링 입력 모드(host:port 코드)
    page_pair_input = ""
    refreshing = False
    storage_view = False  # Storage 탭(저장소 용량): 구 Monitor 안 d 키 상세 뷰에서 독립 탭으로 승격
    repo_root = repo_size_root()
    repo_mod = None
    repo_tree = None
    repo_path_parts = []
    repo_selected = 0
    repo_include_git = False
    repo_sort = "size"
    repo_scanning = False
    repo_error = ""
    repo_lock = threading.Lock()
    # M11 탭(터미널 단일 창 다중 열 그리드): 웹 M11 탭과 같은 tui_page.m11_listing()을 쓴다
    m11_view = False
    inner_focus = False  # M11 두 단계 포커스: False=Shell(허브 전환), True=Inner(탭 내부 조작)
    m11_path = ""
    m11_sort = "name"
    m11_reverse = False
    m11_hidden = False
    m11_cursor = 0
    m11_selected = set()
    m11_listing_data = None
    m11_error = ""
    # M11 1단계(읽기 확장)·2단계(파일 쓰기) 상태: 루트 목록·빠른 찾기·미리보기·작업 모달
    m11_ext = {
        "root": str(repo_root),
        "roots": [],
        "search": "",
        "search_mode": False,
        "search_at": 0.0,
        "preview": None,
        "preview_offset": 0,
        "help": False,
        "help_offset": 0,
        "op": None,
        "agent_op": None,
        "agent_out": None,
        "agent_last": None,
        "agent_offset": 0,
        "agent_running": "",
        "root_gen": 0,
        "notice": "",
        "isig_off": False,
    }
    # Macros 탭: 등록된 매크로 목록·검증 상태·기본 dry-run 미리보기(실제 실행은 확인 후)
    macros_view = False
    macros_config_path = str(macros_config) if macros_config else str(macros.DEFAULT_CONFIG_PATH)
    macros_loaded = None
    macros_summary = None
    macros_cursor = 0
    macros_trace = None
    macros_preview_name = ""
    macros_message = ""
    macros_error = ""
    macros_confirm_apply = False

    def load_macros_tab():
        """macros.py 정본으로 설정을 검증하고 목록·검증 상태를 읽는다(없거나 무효면 사유 표시)."""
        nonlocal macros_loaded, macros_summary, macros_cursor, macros_error
        try:
            loaded = macros.load_macros(macros_config_path)
        except macros.MacroError:
            macros_loaded = None
            macros_summary = macros.load_summary(macros_config_path)
            macros_error = str(macros_summary.get("error") or "macro config invalid")
            macros_cursor = 0
            core.record_error("macros", None, message=macros_error)
            return
        macros_loaded = loaded
        macros_error = ""
        core.clear_error("macros")
        macros_summary = {
            "available": True,
            "macros": macros.list_summary(loaded),
            "error": None,
            "configFile": os.path.basename(macros_config_path),
            "dryRunDefault": True,
        }
        macros_cursor = max(0, min(macros_cursor, len(macros_summary["macros"]) - 1)) \
            if macros_summary["macros"] else 0

    def load_m11_listing(path=None):
        nonlocal m11_listing_data, m11_error, m11_cursor
        target = m11_path if path is None else path
        try:
            page_mod = _load_tui_page_module()
            data = page_mod.m11_listing(target, root=m11_ext["root"], sort=m11_sort,
                                        reverse=m11_reverse, show_hidden=m11_hidden)
        except Exception as err:
            m11_error = str(getattr(err, "message", "") or err)
            m11_listing_data = None
            m11_cursor = 0
            core.record_error("m11", None, message=m11_error)
            return None
        m11_error = ""
        m11_listing_data = data
        core.clear_error("m11")
        entries = data.get("entries") or []
        total = len(entries) + len(load_m11_roots())
        m11_cursor = max(0, min(m11_cursor, total - 1)) if total else 0
        return data

    def load_m11_roots():
        """드라이브/루트 전환 목록(저장소 루트 기준 허용 목록)을 한 번 읽는다."""
        if not m11_ext["roots"]:
            try:
                page_mod = _load_tui_page_module()
                roots = page_mod.m11_roots(str(repo_root))
            except Exception:
                roots = [str(repo_root)]
            m11_ext["roots"] = list(roots) or [str(repo_root)]
        return m11_ext["roots"]

    def m11_reset_view_state():
        m11_ext["search"] = ""
        m11_ext["search_mode"] = False
        m11_ext["preview"] = None
        m11_ext["preview_offset"] = 0
        m11_ext["help"] = False
        m11_ext["help_offset"] = 0
        m11_ext["op"] = None
        m11_ext["agent_op"] = None
        m11_ext["agent_out"] = None
        m11_ext["agent_offset"] = 0

    def switch_m11_root(step=None, chosen=None):
        """드라이브 전환: chosen(드라이브 버튼) 또는 step 순환으로 루트를 옮기고 다시 읽는다."""
        nonlocal m11_path, m11_cursor, m11_error
        roots = load_m11_roots()
        if chosen is not None:
            idx = next((i for i, r in enumerate(roots) if m11_roots_match(r, chosen)), -1)
            if idx < 0:
                m11_ext["notice"] = "허용되지 않은 드라이브입니다."
                return False
            chosen = roots[idx]
            m11_ext["notice"] = "드라이브 전환: " + str(chosen)
        else:
            _idx, chosen = m11_cycle_root(roots, m11_ext["root"], 1 if step is None else step)
        m11_ext["root"] = chosen
        m11_path = ""
        m11_cursor = 0
        m11_error = ""
        m11_selected.clear()
        m11_ext["agent_last"] = None
        m11_ext["root_gen"] = int(m11_ext.get("root_gen") or 0) + 1
        m11_reset_view_state()
        load_m11_listing("")
        return True

    def open_m11_preview(entries, index):
        """현재 커서 파일을 읽기 전용으로 미리 본다. 폴더는 안내만 반환."""
        entry = entries[index] if entries and 0 <= index < len(entries) else None
        if not entry:
            return None
        if entry.get("is_up") or entry.get("is_dir"):
            return "미리보기는 파일에서만 엽니다."
        rel = str(entry.get("rel") or entry.get("name") or "")
        try:
            page_mod = _load_tui_page_module()
            m11_ext["preview"] = page_mod.m11_preview(rel, root=m11_ext["root"])
        except Exception as err:
            m11_ext["preview"] = {
                "name": str(entry.get("name") or rel),
                "error": str(getattr(err, "message", "") or err),
                "lines": [], "truncated": False,
            }
        m11_ext["preview_offset"] = 0
        return None

    def m11_op_prompt():
        """진행 중인 파일 작업 모달의 상태줄 문구. 없으면 None."""
        op = m11_ext.get("op")
        if not op:
            return None
        kind = op.get("kind")
        targets = list(op.get("targets") or [])
        if kind == "delete":
            names = ", ".join(targets[:3]) + (" …" if len(targets) > 3 else "")
            tail = " (폴더는 내용까지 삭제)" if op.get("recursive") else ""
            return f"삭제 확인: {names}{tail} — y 확인 / 다른 키 취소"
        label = {"copy": "복사", "move": "이동", "mkdir": "폴더", "rename": "이름"}.get(kind, kind)
        return f"{label} 대상 경로: {op.get('input') or ''}▏ (Enter 실행 · Esc 취소)"

    def m11_reload_after_op():
        m11_selected.clear()
        m11_ext["search"] = ""
        load_m11_listing(m11_path)

    def m11_apply_op(kind, value, op):
        """입력을 확정한 M11 파일 작업을 실행하고 결과를 m11_ext['notice']에 남긴다."""
        root = m11_ext["root"]
        targets = list(op.get("targets") or [])
        try:
            if kind == "copy":
                res = m11_copy(targets, value, root=root)
                notice = f"복사 {res.get('count', 0)}개 완료: {', '.join(res.get('copied') or [])}"
            elif kind == "move":
                res = m11_move(targets, value, root=root)
                notice = f"이동 {res.get('count', 0)}개 완료: {', '.join(res.get('moved') or [])}"
            elif kind == "mkdir":
                res = m11_mkdir(value, root=root)
                notice = "폴더 생성: " + str(res.get("path") or "")
            elif kind == "rename":
                res = m11_rename(targets[0], value, root=root) if targets else None
                moved = ((res or {}).get("moved") or [""])[0]
                notice = f"이름 변경: {targets[0]} → {moved}" if targets else "이름 변경 완료"
            else:
                notice = "알 수 없는 작업"
        except Exception as err:
            notice = "오류: " + str(getattr(err, "message", "") or err)
        m11_ext["notice"] = notice
        m11_reload_after_op()

    def m11_apply_delete(targets, recursive):
        try:
            res = m11_delete(targets, root=m11_ext["root"], confirm=True,
                             recursive=bool(recursive))
            notice = f"삭제 {res.get('count', 0)}개 완료: {', '.join(res.get('deleted') or [])}"
        except Exception as err:
            notice = "오류: " + str(getattr(err, "message", "") or err)
        m11_ext["notice"] = notice
        m11_reload_after_op()

    def m11_agent_prompt():
        """진행 중인 에이전트 프롬프트 모달의 상태줄 문구. 없으면 None."""
        op = m11_ext.get("agent_op")
        if not op:
            return None
        return (f"에이전트[{op.get('agent') or ''}]에 보내기({len(op.get('targets') or [])}개): "
                f"{op.get('input') or ''}▏ (Tab 에이전트 · Enter 실행 · Esc 취소)")

    def m11_active_prompt():
        return m11_agent_prompt() if m11_ext.get("agent_op") is not None else m11_op_prompt()

    def m11_active_menu_items():
        if m11_ext.get("agent_op") is not None:
            return M11_AGENT_OP_MENU_ITEMS
        if m11_ext.get("op") is None:
            return None
        return (M11_DELETE_MENU_ITEMS if m11_ext["op"].get("kind") == "delete"
                else M11_OP_MENU_ITEMS)

    def m11_open_agent_prompt(targets):
        """활성 별칭 목록을 읽어 에이전트 프롬프트 모달을 연다. 브리지가 없으면 안내만 남긴다."""
        if m11_ext.get("agent_running"):
            m11_ext["notice"] = f"에이전트 실행 중: {m11_ext['agent_running']}…"
            return
        info = m11_list_agents(base_dir=base_dir)
        aliases = [str(a.get("alias") or "") for a in (info.get("agents") or [])
                   if a.get("alias")]
        if not info.get("bridge") or not aliases:
            m11_ext["notice"] = "에이전트 브리지를 사용할 수 없습니다."
            return
        default = str(info.get("default") or "")
        m11_ext["agent_op"] = {
            "agent": default if default in aliases else aliases[0],
            "agents": aliases, "targets": list(targets), "input": "",
            "root": m11_ext["root"],
        }
        m11_ext["notice"] = ""

    def start_m11_agent(agent, prompt_text, targets, root=None):
        """비차단 실행: 백그라운드 스레드가 m11_run_agent를 부르고 메인 루프 drain이 결과를 받는다.

        제출 순간의 루트와 루트 세대를 고정해, 실행 중 루트가 바뀌면 낡은 결과를 버린다.
        """
        run_root = str(root if root is not None else m11_ext["root"])
        run_gen = int(m11_ext.get("root_gen") or 0)
        m11_ext["agent_running"] = str(agent)
        m11_ext["notice"] = f"에이전트 실행 중: {agent}…"

        def work():
            try:
                res = m11_run_agent(agent, prompt_text, targets,
                                    root=run_root, base_dir=base_dir)
                out = dict(res)
            except Exception as err:
                out = {"agent": str(agent), "error": str(getattr(err, "message", "") or err),
                       "paths": list(targets), "reply": "", "truncated": False,
                       "line_count": 0, "bytes": 0, "elapsed_ms": 0}
            out["_root"] = run_root
            out["_root_gen"] = run_gen
            with results_lock:
                m11_agent_results.append(out)

        threading.Thread(target=work, daemon=True).start()

    def m11_agent_lines(agent_out):
        if not isinstance(agent_out, dict) or agent_out.get("error"):
            return []
        return str(agent_out.get("reply") or "").splitlines()

    def start_repo_scan():
        nonlocal repo_scanning, repo_error, repo_mod
        with repo_lock:
            if repo_scanning:
                return
            repo_scanning = True
            repo_error = ""
        def work():
            nonlocal repo_tree, repo_scanning, repo_error, repo_mod
            try:
                if repo_mod is None:
                    repo_mod = _load_repo_size_module()
                tree = repo_mod.scan(str(repo_root))
                with repo_lock:
                    repo_tree = tree
                core.clear_error("storage scan")
            except Exception as err:
                with repo_lock:
                    repo_error = str(err)
                core.record_error("storage scan", err)
            finally:
                with repo_lock:
                    repo_scanning = False
        threading.Thread(target=work, daemon=True).start()
    chat_log = core.chat_log_lines(limit=core.CHAT_LOG_DISPLAY_LIMIT,
                                   config_path=config_path, base_dir=base_dir)
    if not chat_log:
        chat_log = ["[sys] agent-bridge 채팅에 연결됩니다. (/monitor로 Services 이동)"]

    def append_chat(lines, persist=True):
        """채팅 로그에 줄을 더해 최근 100줄만 남기고, 영속 로그(tmp/nexus-chat.jsonl)에도 기록한다."""
        items = [str(line) for line in (lines or [])]
        if not items:
            return
        chat_log.extend(items)
        del chat_log[:-core.CHAT_LOG_DISPLAY_LIMIT]
        if not persist:
            return
        try:
            core.chat_log_append(items, config_path=config_path, base_dir=base_dir)
        except (OSError, ValueError) as err:  # 저장에 실패해도 이번 화면 대화는 계속 보여 준다
            chat_log.append(f"[sys] 채팅 로그 저장 실패: {err}")
            del chat_log[:-core.CHAT_LOG_DISPLAY_LIMIT]

    chat_results = []  # background agent-bridge replies waiting to append
    m11_agent_results = []  # background M11 agent runs waiting for the main loop drain
    chat_input = ""
    nexus_minimized = False  # Nexus 채팅 패널 최소화 상태([_] ↔ [□])
    nexus_sys_minimized = False  # Nexus SYS 리소스 패널 최소화 상태([_] ↔ [□], 초기 펼침)
    nexus_focused = True  # Nexus 진입 기본값: 채팅 입력란에 키보드 포커스
    chat_height = core.get_tui_chat_height(config_path=config_path, base_dir=base_dir)  # chatHeight (None=자동)
    chat_drag_active = False  # 경계선 드래그 진행 중
    # SYS 리소스는 매 프레임 조회하지 않고 배경 스레드가 2초마다 캐시한다
    sys_lock = threading.Lock()
    sys_cache = {"info": None}

    def _start_sys_poller():
        def work():
            while True:
                try:
                    info = core.get_system_resources(base_dir)
                except Exception as err:
                    core.record_error("system resources", err)
                    info = None
                if info is not None:
                    with sys_lock:
                        sys_cache["info"] = info
                    core.clear_error("system resources")
                time.sleep(NEXUS_SYS_POLL_SECONDS)
        threading.Thread(target=work, daemon=True).start()

    _start_sys_poller()
    ss_show_rain = core.get_tui_rain(config_path=config_path, base_dir=base_dir)  # 코드레인 기본값(tray-config.json tui.rain) · r 키·/rain 토글
    voice_state_idx = 0  # start in IDLE
    ime_lang = _detect_ime_lang("EN")
    ss_frame = 0
    fps_value = None
    fps_count = 0
    fps_window_start = time.monotonic()
    next_frame_at = time.monotonic()
    last_input = time.monotonic()
    idle_seconds = 60.0
    # 첫 상태 조회가 느리므로 스피너를 돌리며 배경에서 가져온다
    _spin_done = threading.Event()
    def _spinner():
        i = 0
        while not _spin_done.is_set():
            ts = shutil.get_terminal_size((78, 24))
            vw, vh = _viewport_size(ts)
            fr = render_loading_frame(vw, vh, frame_no=i, spinner_frame=i,
                                      color=True, theme=active_theme,
                                      version=core.get_version(base_dir).get("label"))
            sys.stdout.write("\x1b[H" + fr + "\x1b[J")
            sys.stdout.flush()
            i += 1
            _spin_done.wait(0.08)
        sys.stdout.write("\x1b[H\x1b[J")
        sys.stdout.flush()
    threading.Thread(target=_spinner, daemon=True).start()
    try:
        update_info = core.check_update(base_dir, fetch=False)
        status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)
    finally:
        _spin_done.set()
    version_tag = _version_tag(status.get("version"))  # 시작 시 1회 — 프레임마다 git을 부르지 않는다
    pending = {}  # name -> True (Processing 표시)
    busy = BusyTracker()  # 공용 busy 스피너·중복 가드·완료 큐(이슈 #209 Batch 0)
    differ = _FrameDiffer()
    iddqd = IddqdDetector()  # 숨은 이스터 에그: 일반 명령 화면의 iddqd 입력 감지기
    status_polling = False
    status_poll_lock = threading.Lock()
    last_status_polls = {}  # view -> 마지막 상태 폴링 시작 시각(탭별 주기, core_refresh 정본)
    last_ime_check = 0.0
    last_view = None
    results = []  # (message, new_status or None, new_update_info or None)
    results_lock = threading.Lock()

    def run_bg(fn, label=None):
        def work():
            try:
                msg, new_status, new_update = fn()
            except Exception as err:
                # 이름을 붙이면 완료 처리에서 그 작업의 안내만 지울 수 있다
                prefix = f"{label}: failed" if label is not None else "failed"
                core.record_error(label or "background task", err)  # 오류 정본(로그 + 상태 표시)
                msg, new_status, new_update = f"{prefix}: {err}", None, None
            else:
                core.clear_error(label or "background task")
            with results_lock:
                results.append((msg, new_status, new_update))
        threading.Thread(target=work, daemon=True).start()

    def send_chat(text):
        def work():
            try:
                res = core.send_agent_chat(text, base_dir=base_dir)
                entry = f"[{res['model']}] {res['reply']}"
            except Exception as err:
                entry = f"[err] {core.record_error('agent-bridge', err)}"
            else:
                core.clear_error("agent-bridge")
            with results_lock:
                chat_results.append(entry)
        threading.Thread(target=work, daemon=True).start()

    def service_action(action, svc_name):
        def fn():
            if svc_name == core.SANDBOX_NAME:
                # 샌드박스는 실행만 한다. 종료는 안쪽 작업이 사라지므로
                # TUI에서 하지 않고 샌드박스 창에서 직접 닫게 한다.
                if action == "start":
                    msg = f"{svc_name}: {core.start_sandbox()}"
                else:
                    msg = f"{svc_name}: 종료는 TUI에서 하지 않습니다 (샌드박스 창에서 닫으세요)"
                new_status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)
                return msg, new_status, None
            target = core.find_service(config_path, svc_name)
            if action == "start":
                res = core.start_service(target)
                msg = f"{target['name']}: {res}"
            else:
                pids = core.stop_service(config_path, target)
                msg = f"{target['name']}: stopped pids={pids}"
            new_status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)
            return msg, new_status, None
        pending[svc_name] = True
        run_bg(fn, svc_name)

    def apply_view(view_name):
        """탭(core.VIEW_ORDER)으로 TUI 화면 상태를 전환한다.

        구 Monitor 탭 별칭(main·monitor)은 Services로, 구 Storage 하위 뷰(repo·repo_size)는
        독립 Storage 탭으로 이어진다(APP_SHELL_VIEW_ALIASES = core.VIEW_ALIASES).
        """
        nonlocal nexus, screensaver, storage_view, m11_view, macros_view, settings_view, page_view
        nonlocal m11_cursor, ss_frame, nexus_minimized, nexus_focused, chat_drag_active
        nonlocal macros_confirm_apply, macros_message, page_selected, page_message, page_checked
        nonlocal page_pair_mode, page_pair_input, inner_focus, help_open
        nonlocal message
        chat_drag_active = False
        inner_focus = False  # 탭을 옮기면 항상 Shell 포커스로 돌아간다
        help_open = False
        view_name = APP_SHELL_VIEW_ALIASES.get(view_name, view_name)
        nexus = view_name == "nexus"
        screensaver = view_name == "screensaver"
        settings_view = view_name == "settings"
        storage_view = view_name == "storage"
        m11_view = view_name == "m11"
        macros_view = view_name == "macros"
        if not macros_view:
            # Macros 탭을 떠나면 대기 중인 y 확인과 안내 문구를 함께 버린다
            # (돌아왔을 때 첫 키가 삼켜지거나, 남은 안내가 y 확인을 기다리게 하지 않게).
            if macros_confirm_apply:
                macros_message = ""
            macros_confirm_apply = False
        page_view = view_name if view_name in PAGE_TITLES else None
        # 페이지를 옮기면 이전 페이지에서 남긴 선택과 안내 문구를 버린다
        page_selected = 0
        page_message = ""
        page_checked.clear()
        page_pair_mode = False
        page_pair_input = ""
        message = ""
        if nexus:
            # 전환키로 Nexus에 들어오면 포커스가 없어 채팅창이 1줄 바(최소화)로 접힌다
            nexus_minimized = True
            nexus_focused = False
            ss_frame = 0
        elif screensaver:
            ss_frame = 0
        elif storage_view and repo_tree is None:
            start_repo_scan()
        elif m11_view:
            m11_selected.clear()
            m11_cursor = 0
            m11_reset_view_state()
            load_m11_listing(m11_path)
        elif macros_view:
            load_macros_tab()

    def _shell_flags():
        return {
            "show_menu_bar": bool(shell_cfg.get("menuBar", core.DEFAULT_TUI_SHELL["menuBar"])),
            "show_tab_bar": bool(shell_cfg.get("tabBar", core.DEFAULT_TUI_SHELL["tabBar"])),
            "show_status_bar": bool(shell_cfg.get("statusBar", core.DEFAULT_TUI_SHELL["statusBar"])),
        }

    def _shell_layout(width, height):
        return app_shell_layout(width, height, **_shell_flags())

    def _wrap_shell(active_view, body_frame, width, height, state, hint=""):
        return render_app_shell(
            width, height,
            active_view=active_view,
            body_lines=body_frame.split("\n"),
            version=version_tag,
            state=state,
            theme=active_theme,
            voice_backend=voice_backend,
            hint=hint,
            errors=status.get("errors") if isinstance(status, dict) else None,
            **_shell_flags(),
        )

    def _tab_click_view(x, y, layout):
        # last_mouse_position()은 1-based, app_shell_click_tab은 0-based 좌표
        return app_shell_click_tab(int(x) - 1, int(y) - 1, layout)

    def _page_status_for(view):
        """페이지 렌더과 키 처리(선택·실행 대상)가 같은 스냅샷을 쓰게 한다."""
        st = status
        if view == "scrcpy":
            # 폰 목록은 core_scrcpy 캐시에서 읽는다
            return dict(st, scrcpy=core.scrcpy_cached_list())
        if view == "reason":
            # Reason 상태는 로컬 CLI/MCP 캐시에서 읽는다(원격 OAuth·refresh_token 미호출)
            return dict(st, reason=core.reason_cached_status())
        if view == "services" and query:
            return filter_services_status(st, query)
        return st

    def _switch_tab_view(view_name):
        """탭 바 클릭 결과를 TUI 뷰로 전환한다(M11은 터미널 단일 창 다중 열 그리드)."""
        nonlocal message
        view_name = APP_SHELL_VIEW_ALIASES.get(view_name, view_name)
        if view_name in core.VIEW_ORDER:
            apply_view(view_name)
            return True
        label = next((t["label"] for t in APP_SHELL_TABS if t["view"] == view_name), view_name)
        message = f"{label}: 웹 {label} 탭에서 설정"
        return False

    old_attrs = None
    if os.name != "nt" and sys.stdin.isatty():
        fd = sys.stdin.fileno()
        old_attrs = termios.tcgetattr(fd)
        tty.setcbreak(fd)

    def _sync_m11_isig():
        """M11 탭에 있는 동안만 POSIX ISIG를 꺼 Ctrl+Z를 키로 받고, 탭을 나가면 되돌린다."""
        if os.name == "nt" or old_attrs is None:
            return
        want_off = bool(m11_view)
        if bool(m11_ext.get("isig_off")) == want_off:
            return
        try:
            fd = sys.stdin.fileno()
            attrs = termios.tcgetattr(fd)
            if want_off:
                attrs[3] = attrs[3] & ~termios.ISIG
            else:
                # 원래 터미널 모드(old_attrs)의 ISIG 비트로 되돌린다
                attrs[3] = (attrs[3] & ~termios.ISIG) | (old_attrs[3] & termios.ISIG)
            termios.tcsetattr(fd, termios.TCSADRAIN, attrs)
            m11_ext["isig_off"] = want_off
        except Exception as err:  # 터미널 모드 변경 실패도 상태줄에 원인을 드러낸다
            m11_ext["notice"] = ("ISIG 변경 실패: " + str(err))[:80]

    try:
        def _write_frame(frame_str, view_name, size):
            nonlocal last_view
            if view_name != last_view:
                differ.reset()
                last_view = view_name
            vw, vh = max(1, int(size[0])), max(1, int(size[1]))
            fitted = _fit_frame_to_viewport(frame_str, vw, vh)
            out = differ.render(fitted, size=(vw, vh))
            if out:
                sys.stdout.write(out)
                sys.stdout.flush()

        def _doom_suspend_terminal():
            """DOOM 실행 동안 TUI 터미널 상태(마우스 추적·커서·입력 모드)를 잠시 되돌린다."""
            _restore_vt_on_windows()
            if posix_mouse:
                sys.stdout.write("\x1b[?1006l\x1b[?1002l")
            sys.stdout.write("\x1b[?25h\x1b[0m")
            sys.stdout.flush()
            if old_attrs is not None:
                termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, old_attrs)

        def _doom_resume_terminal():
            """DOOM 종료 뒤 TUI 화면과 입력 상태를 다시 켠다."""
            _enable_vt_on_windows()
            if old_attrs is not None:
                tty.setcbreak(sys.stdin.fileno())
            if posix_mouse:
                sys.stdout.write("\x1b[?1002h\x1b[?1006h")
            sys.stdout.write("\x1b[H\x1b[J\x1b[?25l")
            sys.stdout.flush()
            differ.reset()

        def _poll_status_bg(view_name=None):
            """지금 보는 탭의 주기로 상태 스냅샷을 백그라운드 갱신한다(한 번에 하나만)."""
            nonlocal status_polling
            with status_poll_lock:
                if status_polling:
                    return False
                status_polling = True
            max_age = core.view_overview_max_age(view_name)
            def work():
                nonlocal status_polling
                try:
                    # Agents/Tasks는 overview 캐시가 허용 나이를 넘었으면 이 배경 스레드에서
                    # 지금 한 번 다시 조회한다(화면 루프는 캐시만 읽어 막히지 않는다).
                    if view_name in ("tasks", "agents") and core.overview_stale(max_age):
                        core.overview(force=True)
                    ns = core.build_status(config_path, force=False, base_dir=base_dir,
                                           include_overview=False, overview_max_age=max_age)
                    core.clear_error("status poll")
                    with results_lock:
                        results.append(("", ns, None))
                except Exception as exc:  # 상태 조회 실패는 다음 주기에 다시 시도하고 화면은 이전 상태를 유지한다
                    core.record_error("status poll", exc)  # 같은 오류는 정본이 source로 묶어 한 번만 로그한다
                finally:
                    with status_poll_lock:
                        status_polling = False
            threading.Thread(target=work, daemon=True).start()
            return True

        def poll_view_status(view_now):
            """지금 보이는 탭이 폴링 대상이고 정책 주기(core_refresh 정본)가 지났을 때만 백그라운드 갱신한다."""
            if core.view_needs_status(view_now):
                now_poll = time.monotonic()
                interval = core.view_refresh_seconds(view_now)
                if core.refresh_due(interval, last_status_polls.get(view_now, 0.0), now_poll):
                    if _poll_status_bg(view_now):
                        last_status_polls[view_now] = now_poll
                        return True
            return False

        sys.stdout.write("\x1b[?25l")
        sys.stdout.flush()
        while True:
            page_loading = False  # 페이지 로딩 화면(Reason·Phones 등) 표시 중이면 키 대기를 짧게 한다
            _sync_m11_isig()
            try:
                _st = core.read_voice_state(base_dir=base_dir, max_age=30.0)
                voice_state_idx = VOICE_STATES.index(_st)
            except Exception:  # 음성 상태 파일이 없거나 깨져도 직전 상태로 계속 그린다
                pass
            with results_lock:
                done, results[:] = results[:], []
                chat_done, chat_results[:] = chat_results[:], []
                m11_agent_done, m11_agent_results[:] = m11_agent_results[:], []
            for busy_done in busy.drain():
                message = busy_done_text(busy_done)
            if busy.active:
                message = busy.status_text()
            if chat_done:
                append_chat(chat_done)
            if m11_agent_done:
                out = m11_agent_done[-1]
                m11_ext["agent_running"] = ""
                if (out.get("_root_gen") == int(m11_ext.get("root_gen") or 0)
                        and out.get("_root") == m11_ext.get("root")):
                    m11_ext["agent_out"] = out
                    m11_ext["agent_last"] = out
                    m11_ext["agent_offset"] = 0
                    m11_ext["preview"] = None
                    m11_ext["preview_offset"] = 0
                    if out.get("error"):
                        m11_ext["notice"] = "에이전트 오류: " + str(out.get("error"))
                    else:
                        m11_ext["notice"] = "에이전트 응답: " + str(out.get("agent") or "")
                else:
                    m11_ext["notice"] = "에이전트 결과를 버렸습니다(루트 변경)"
            for msg, new_status, new_update in done:
                if msg:
                    message = msg
                    if page_message == "Checking update...":
                        page_message = msg
                if new_status is not None:
                    status = new_status
                if new_update is not None:
                    update_info = new_update
                if refreshing and (msg == "Refreshed" or (msg and msg.startswith("failed:"))):
                    refreshing = False
                    if page_message == "새로고침 중":
                        # 성공하면 키 안내로 돌아가고, 실패는 페이지 안내로 남긴다
                        page_message = "" if msg == "Refreshed" else msg
                for name in list(pending):
                    if msg.startswith(name + ":"):
                        pending.pop(name, None)
                        if ": failed: " in msg:
                            page_message = msg
                        elif page_message in (f"{name}: Processing...", f"{name}: 처리 중"):
                            page_message = msg
            for svc in status.get("services") or []:
                svc["pending"] = svc["name"] in pending
            _sandbox = status.get("sandbox")
            if isinstance(_sandbox, dict) and _sandbox.get("name"):
                _sandbox["pending"] = _sandbox["name"] in pending
            fps_count += 1
            fps_elapsed = time.monotonic() - fps_window_start
            if fps_elapsed >= 1.0:
                fps_value = fps_count / fps_elapsed
                fps_count = 0
                fps_window_start = time.monotonic()
            all_services = status.get("services") or []

            if nexus:
                ts = shutil.get_terminal_size((78, 24))
                sw, sh = _viewport_size(ts)
                nexus_lay = _shell_layout(sw, sh)
                nexus_body_h = nexus_lay["content_height"]
                # 경계선 드래그 중이면 포인터 행으로 높이를 실시간 갱신하고, 버튼을 떼면 저장한다
                if chat_drag_active:
                    if mouse_left_down():
                        _mx, _my = last_mouse_position()
                        drag_row = max(0, min(int(_my) - 1 - nexus_lay["content_top"], nexus_body_h - 1))
                        new_h = clamp_nexus_chat_height(nexus_body_h - drag_row, nexus_body_h)
                        if new_h != chat_height:
                            chat_height = new_h
                    else:
                        chat_drag_active = False
                        try:
                            core.save_tui_chat_height(chat_height, config_path=config_path)
                        except (OSError, ValueError) as err:
                            append_chat([f"[sys] 채팅창 높이 저장 실패: {err}"])
                names = [s["name"] for s in all_services if s.get("alive")]
                with sys_lock:
                    sys_info = dict(sys_cache["info"]) if sys_cache["info"] else None
                voice_level, voice_bands, _voice_src = core.resolve_voice_energy(
                    VOICE_STATES[voice_state_idx], ss_frame, base_dir=base_dir)
                nexus_body = render_nexus_frame(width=sw, height=nexus_body_h, frame_no=ss_frame,
                                                names=names, voice_state=VOICE_STATES[voice_state_idx],
                                                show_rain=ss_show_rain, fps=fps_value,
                                                sys_info=sys_info, sys_minimized=nexus_sys_minimized,
                                                chat_height=chat_height,
                                                voice_level=voice_level, voice_bands=voice_bands,
                                                chat_log=chat_log, chat_input=chat_input,
                                                minimized=nexus_minimized, focused=nexus_focused,
                                                version=version_tag, theme=active_theme)
                frame = _wrap_shell("nexus", nexus_body, sw, sh, VOICE_STATES[voice_state_idx],
                                    hint=message)
                ss_frame += 1
                _write_frame(frame, "nexus", (sw, sh))
                next_frame_at += SS_FRAME_INTERVAL
                key = _read_key(timeout=max(0.0, next_frame_at - time.monotonic()))
                if next_frame_at < time.monotonic() - SS_FRAME_INTERVAL:
                    next_frame_at = time.monotonic()
                if key:
                    last_input = time.monotonic()
                    # Nexus 채팅 입력 포커스 중이 아니면 다른 탭과 같은 공통 제어키(탭 전환·숫자)를 쓴다.
                    # 포커스 중에는 입력을 가로채지 않는다(Tab은 포커스/접힘 토글, 숫자는 채팅 입력).
                    nexus_blocked = not nexus_allows_view_switch(nexus_focused, nexus_minimized)
                    target_view = common_view_target(key, keybindings, "nexus", blocked=nexus_blocked)
                    if target_view is not None:
                        apply_view(target_view)
                        continue
                    mx, my = last_mouse_position()
                    if key == "click":
                        tab_view = _tab_click_view(mx, my, nexus_lay)
                        if tab_view:
                            _switch_tab_view(tab_view)
                            continue
                        # 채팅창 맨 윗줄 경계선 클릭 → 드래그 시작([_] 버튼·최소화 바는 제외)
                        border_lay = nexus_chat_layout(sw, nexus_body_h, nexus_minimized,
                                                       chat_height=chat_height)
                        if nexus_chat_is_border_row(mx - 1, my - nexus_lay["content_top"] - 1, border_lay):
                            chat_drag_active = True
                            continue
                    r = nexus_handle_key(key, chat_input, nexus_minimized, nexus_focused,
                                         sw, nexus_body_h, mx, my - nexus_lay["content_top"],
                                         nexus_sys_minimized, chat_height=chat_height)
                    chat_input = r["chat_input"]
                    nexus_minimized, nexus_focused = r["minimized"], r["focused"]
                    nexus_sys_minimized = r.get("sys_minimized", nexus_sys_minimized)
                    if r["append"]:
                        append_chat(r["append"])
                    if r.get("send"):
                        send_chat(r["send"])
                    if r["command"] == "exit":
                        apply_view("services")
                    elif r["command"] == "monitor":
                        apply_view("services")  # 구 Monitor 화면은 Services 탭으로 흡수됐다
                    elif r["command"] == "rain":
                        ss_show_rain = not ss_show_rain
                        append_chat([f"[sys] 코드레인 {'ON' if ss_show_rain else 'OFF'}"])
                    elif r["command"] == "sys":
                        nexus_sys_minimized = not nexus_sys_minimized
                        append_chat([f"[sys] SYS 패널 {'접힘' if nexus_sys_minimized else '펼침'}"])
                    elif r["command"] == "repo_size":
                        apply_view("storage")  # 저장소 용량은 독립 Storage 탭이다
                    elif r["command"] == "theme":
                        action, arg = r.get("theme_action"), r.get("theme")
                        if action == "set" and arg in core.THEMES:
                            try:
                                active_theme = core.set_tui_theme(arg, config_path=config_path, base_dir=base_dir)
                                append_chat([f"[sys] 테마 전환: {active_theme}"])
                            except (ValueError, OSError) as err:
                                append_chat([f"[sys] 테마 저장 실패: {err}"])
                        elif action == "set" and arg:
                            append_chat([f"[sys] 알 수 없는 테마: {arg} (사용 가능: {', '.join(core.THEME_NAMES)})"])
                        else:
                            append_chat([f"[sys] 테마: {', '.join(core.THEME_NAMES)} (현재: {active_theme}) · /theme <이름>"])
                    elif r["command"] == "height":
                        hv = r.get("height")
                        if hv == "invalid":
                            append_chat([f"[sys] 사용법: /height <{NEXUS_CHAT_MIN_HEIGHT} 이상 정수> · /height auto"])
                        elif hv is None:
                            chat_height = None
                            try:
                                core.save_tui_chat_height(None, config_path=config_path)
                                append_chat(["[sys] 채팅창 높이: 자동"])
                            except (OSError, ValueError) as err:
                                append_chat([f"[sys] 채팅창 높이 저장 실패: {err}"])
                        else:
                            chat_height = clamp_nexus_chat_height(hv, nexus_body_h)
                            try:
                                core.save_tui_chat_height(chat_height, config_path=config_path)
                                append_chat([f"[sys] 채팅창 높이: {chat_height}줄"])
                            except (OSError, ValueError) as err:
                                append_chat([f"[sys] 채팅창 높이 저장 실패: {err}"])
                if not key:
                    # Nexus도 화면에 보이는 동안 상태 폴링을 정책 주기(core_refresh: nexus 3초)로 실행한다
                    poll_view_status("nexus")
                continue

            if screensaver:
                ts = shutil.get_terminal_size((78, 24))
                sw, sh = _viewport_size(ts)
                names = [s["name"] for s in all_services if s.get("alive")]
                frame = render_screensaver_frame(
                    width=sw,
                    height=sh,
                    frame_no=ss_frame,
                    names=names,
                    voice_state=VOICE_STATES[voice_state_idx],
                    show_rain=ss_show_rain,
                    fps=fps_value,
                    version=version_tag,
                    theme=active_theme,
                )
                ss_frame += 1
                _write_frame(frame, "screensaver", (sw, sh))
                next_frame_at += SS_FRAME_INTERVAL
                key = _read_key(timeout=max(0.0, next_frame_at - time.monotonic()))
                if next_frame_at < time.monotonic() - SS_FRAME_INTERVAL:
                    next_frame_at = time.monotonic()  # 밀린 프레임은 버리고 다시 맞춘다
                if key:
                    last_input = time.monotonic()
                    if key in KO_TO_EN_KEY:
                        ime_lang = "한"
                    elif len(key) == 1 and key.isascii() and key.isalpha():
                        ime_lang = "EN"
                    kl = normalize_hotkey(key)
                    step = view_switch_step(key, keybindings)
                    if step is not None:
                        apply_view(core.step_view("screensaver", step))
                        continue
                    if kl == "r":
                        ss_show_rain = not ss_show_rain
                    else:
                        screensaver = False
                        message = "스크린세이버 종료"
                continue

            logs = _read_tail_logs(base_dir, limit=5) if show_logs else None
            ts = shutil.get_terminal_size((80, 24))
            vw, vh = _viewport_size(ts)
            main_lay = _shell_layout(vw, vh)
            main_body_h = main_lay["content_height"]
            now_mono = time.monotonic()
            if now_mono - last_ime_check >= 0.5:
                ime_lang = _detect_ime_lang(ime_lang)
                last_ime_check = now_mono
            render_tab = (page_view or ("storage" if storage_view
                                        else "macros" if macros_view
                                        else "settings" if settings_view
                                        else "m11" if m11_view else "services"))
            help_lines = (hint_help_lines(render_tab, "shell", width=max(8, vw - 4))
                          if help_open and not m11_view else None)
            if storage_view:
                with repo_lock:
                    r_tree, r_scan, r_err, r_mod = repo_tree, repo_scanning, repo_error, repo_mod
                body = render_repo_size_frame(
                    r_tree,
                    rel_parts=repo_path_parts,
                    selected=repo_selected,
                    include_git=repo_include_git,
                    sort_by=repo_sort,
                    scanning=r_scan,
                    error=r_err,
                    repo_name=repo_root.name,
                    fmt_fn=r_mod.fmt if r_mod else None,
                    width=vw,
                    height=main_body_h,
                    message=message,
                    help_lines=help_lines,
                )
                main_view = "storage"
            elif page_view:
                page_status = _page_status_for(page_view)
                page_checked_marks = ()
                scrcpy_busy = False
                if page_view == "scrcpy":
                    # 폰 목록은 core_scrcpy 캐시에서 읽고(오래되면 배경 갱신), 선택 표시를 넘긴다
                    page_checked_marks = page_checked
                    cst = core.scrcpy_connect_status()
                    scrcpy_busy = bool(cst.get("running"))
                    if scrcpy_busy:
                        page_message = "연결 중..."
                    elif page_message == "연결 중...":
                        page_message = cst.get("message") or ""
                    pst = core.scrcpy_pair_status()
                    if pst.get("running"):
                        page_message = "페어링 중..."
                    elif page_message == "페어링 중...":
                        page_message = pst.get("message") or ""
                page_notice = page_message
                if page_view == "scrcpy" and page_pair_mode:
                    # 입력 중인 코드는 화면에만 보이고, Enter 뒤 버퍼를 비워 상태·로그에 남기지 않는다.
                    page_notice = f"페어링: {page_pair_input}_  (host:port 코드 · Enter 실행 · Esc 취소)"
                # 새로고침·폰 연결처럼 시간이 걸리는 작업 중에는 첫 실행 로딩 화면을 재사용한다.
                page_loading = bool(refreshing) or (page_view == "scrcpy" and scrcpy_busy)
                loading_frame = int(time.monotonic() * 12.5)  # 80ms 프레임(첫 실행 스피너와 같은 속도)
                if page_view == "services":
                    # 구 Monitor 탭의 요약·필터·업데이트 배지·로그 꼬리·SSH 한 줄을 Services가 흡수한다
                    with sys_lock:
                        sys_info = dict(sys_cache["info"]) if sys_cache["info"] else None
                    body = render_page_frame(page_view, page_status, width=vw, height=main_body_h,
                                             theme=active_theme, selected=page_selected,
                                             message=message or page_message, checked=page_checked_marks,
                                             update_info=update_info, query=query,
                                             filtering=filtering, log_lines=logs,
                                             show_logs=show_logs, sys_info=sys_info,
                                             ime_lang=ime_lang, full_status=status,
                                             loading=page_loading, loading_frame=loading_frame,
                                             help_lines=help_lines)
                else:
                    body = render_page_frame(page_view, page_status, width=vw, height=main_body_h,
                                             theme=active_theme, selected=page_selected,
                                             message=message or page_notice, checked=page_checked_marks,
                                             loading=page_loading, loading_frame=loading_frame,
                                             help_lines=help_lines)
                main_view = page_view
            elif macros_view:
                body = render_macros_frame(
                    macros_summary,
                    width=vw,
                    height=main_body_h,
                    cursor=macros_cursor,
                    trace=macros_trace,
                    preview_name=macros_preview_name,
                    message=macros_message or message,
                    error=macros_error,
                    theme=active_theme,
                    help_lines=help_lines,
                )
                main_view = "macros"
            elif settings_view:
                body = render_settings_frame(
                    width=vw,
                    height=main_body_h,
                    theme=active_theme,
                    theme_name=active_theme,
                    rain=ss_show_rain,
                    voice_backend=voice_backend,
                    keybindings=keybindings,
                    selected=settings_selected,
                    capture=settings_capture,
                    message=message,
                    help_lines=help_lines,
                )
                main_view = "settings"
            elif m11_view:
                if m11_listing_data is None and not m11_error:
                    load_m11_listing(m11_path)
                try:
                    root_label = _load_tui_page_module().m11_root_label(m11_ext["root"])
                except Exception:
                    root_label = ""
                body = render_m11_frame(
                    m11_listing_data,
                    width=vw,
                    height=main_body_h,
                    cursor=m11_cursor,
                    selected=m11_selected,
                    error=m11_error,
                    theme=active_theme,
                    reverse=m11_reverse,
                    search=m11_ext["search"],
                    preview=m11_ext["preview"],
                    preview_offset=m11_ext["preview_offset"],
                    root_label=root_label,
                    notice=m11_ext.get("notice") or message,
                    prompt=m11_active_prompt(),
                    menu_items=m11_active_menu_items(),
                    agent=m11_ext.get("agent_out"),
                    agent_offset=m11_ext.get("agent_offset", 0),
                    roots=load_m11_roots(),
                    current_root=m11_ext["root"],
                    help_lines=m11_help_lines(vw) if m11_ext.get("help") else None,
                    help_offset=m11_ext.get("help_offset", 0),
                    focus_mode="inner" if inner_focus else "shell",
                )
                main_view = "m11"
            else:
                # 안전 폴백: 활성 탭이 없으면 기본 탭인 Services를 그린다(구 Monitor 자리).
                page_status = _page_status_for("services")
                with sys_lock:
                    sys_info = dict(sys_cache["info"]) if sys_cache["info"] else None
                body = render_page_frame("services", page_status, width=vw, height=main_body_h,
                                         theme=active_theme, selected=page_selected,
                                         message=message or page_message, update_info=update_info,
                                         query=query, filtering=filtering, log_lines=logs,
                                         show_logs=show_logs, sys_info=sys_info,
                                         ime_lang=ime_lang, full_status=status,
                                         help_lines=help_lines)
                main_view = "services"
            frame = _wrap_shell(main_view, body, vw, vh, VOICE_STATES[voice_state_idx])
            _write_frame(frame, main_view, (vw, vh))

            key = _read_key(timeout=0.08 if (pending or refreshing or page_loading or busy.active) else 0.5)  # 로딩 펄스·시계 갱신
            if not key:
                if time.monotonic() - last_input >= idle_seconds:
                    screensaver = True
                    ss_frame = 0
                    continue
                # 지금 보이는 탭만 활성 갱신한다(안 보는 탭은 폴링하지 않는다).
                view_now = (page_view or ("storage" if storage_view
                                          else "macros" if macros_view else "settings" if settings_view
                                          else "m11" if m11_view else "services"))
                poll_view_status(view_now)
                continue
            last_input = time.monotonic()

            if filtering:
                if is_control_key(key, "back"):
                    query = ""
                    filtering = False
                    page_message = "필터 해제"
                elif is_control_key(key, "enter"):
                    filtering = False
                    page_message = f"필터 적용: '{query}'" if query else "필터 해제"
                elif key == "backspace":
                    query = query[:-1]
                elif len(key) == 1 and key.isprintable():
                    query += key
                continue

            if settings_view and settings_capture is not None:
                # 키 설정 캡처 중에는 어떤 키도 탭 전환으로 새지 않고 그대로 새 바인딩으로 받는다.
                if key != "esc":
                    keybindings = core.save_tui_settings(
                        {"keybindings": {settings_capture: key}},
                        config_path=config_path, base_dir=base_dir)["keybindings"]
                    message = f"{settings_capture} = {key}"
                settings_capture = None
                continue

            if key in KO_TO_EN_KEY:
                ime_lang = "한"
            elif len(key) == 1 and key.isascii() and key.isalpha():
                ime_lang = "EN"
            kl = normalize_hotkey(key)
            cur_view = (page_view or ("storage" if storage_view
                                      else "macros" if macros_view else "settings" if settings_view
                                      else "m11" if m11_view else "services"))
            # 텍스트 입력·모달 상태(M11 오버레이·페어링 입력·설정 키 캡처)에서는 공통 제어키가 입력을 가로채지 않는다.
            m11_modal = m11_view and (
                m11_ext.get("op") is not None
                or m11_ext.get("agent_op") is not None
                or m11_ext.get("agent_out") is not None
                or m11_ext.get("preview") is not None
                or m11_ext.get("help")
                or m11_ext.get("search_mode"))
            controls_blocked = bool(page_pair_mode or m11_modal or (m11_view and inner_focus))
            target_view = common_view_target(key, keybindings, cur_view,
                                             blocked=controls_blocked)
            if target_view is not None:
                apply_view(target_view)
                continue
            if key == "click":
                mx, my = last_mouse_position()
                tab_view = _tab_click_view(mx, my, main_lay)
                if tab_view:
                    _switch_tab_view(tab_view)
                    continue
            if help_open:
                # ? 도움말 오버레이에서는 닫기키만 받는다.
                if is_control_key(key, "back") or key == "?" or is_back_or_quit(key):
                    help_open = False
                continue
            if key == "?" and not m11_view and not page_pair_mode:
                # 폭이 좁아 힌트에서 생략된 키까지 전체 안내를 보여 준다(M11은 F1 도움말).
                help_open = True
                continue
            if settings_view:
                step = list_step(key)
                if is_back_or_quit(key):
                    apply_view("services")
                elif is_control_key(key, "refresh"):
                    # 자동 폴링이 없는 탭의 공통 새로고침: tray-config.json에서 설정값을 다시 읽는다.
                    # 깨진 JSON·잘못된 voice.backend에서도 TUI가 종료되지 않게 전부 읽은 뒤 한 번에 반영한다.
                    try:
                        new_theme = core.get_tui_theme(config_path=config_path, base_dir=base_dir)
                        new_rain = core.get_tui_rain(config_path=config_path, base_dir=base_dir)
                        new_voice = core.get_voice_backend(config_path) or ""
                        new_keybindings = core.load_tui_keybindings(config_path=config_path, base_dir=base_dir)
                    except Exception as exc:
                        message = f"설정 새로고침 실패: {exc}"
                        core.record_error("settings refresh", exc)
                    else:
                        active_theme = new_theme
                        ss_show_rain = new_rain
                        voice_backend = new_voice
                        keybindings = new_keybindings
                        core.clear_error("settings refresh")
                        message = "설정 새로고침"
                elif step:
                    settings_selected = (settings_selected + step) % len(SETTINGS_ROWS)
                elif is_control_key(key, "enter") or key == " ":
                    row = SETTINGS_ROWS[settings_selected]
                    try:
                        if row == "theme":
                            names = list(core.THEME_NAMES)
                            nxt = names[(names.index(active_theme) + 1) % len(names)]
                            active_theme = core.set_tui_theme(nxt, config_path=config_path, base_dir=base_dir)
                            message = f"테마: {active_theme}"
                        elif row == "rain":
                            ss_show_rain = not ss_show_rain
                            core.save_tui_settings({"rain": ss_show_rain},
                                                   config_path=config_path, base_dir=base_dir)
                            message = f"코드레인 기본값: {'ON' if ss_show_rain else 'OFF'}"
                        elif row == "voice":
                            target = "glassist" if voice_backend == "builtin" else "builtin"
                            core.switch_voice_backend(config_path, target)
                            voice_backend = target
                            message = f"음성 백엔드: {target}"
                        else:
                            settings_capture = row
                            message = "새 키를 누르세요 (Esc 취소)"
                    except Exception as exc:
                        message = f"설정 실패: {exc}"
                        core.record_error("voice-switch" if row == "voice" else "settings", exc)
                    else:
                        core.clear_error("voice-switch" if row == "voice" else "settings")
                continue
            if storage_view:
                step = list_step(key)
                if is_back_or_quit(key):
                    apply_view("services")
                    continue
                if is_control_key(key, "refresh"):
                    start_repo_scan()
                    continue
                if kl == "g":
                    repo_include_git = not repo_include_git
                    repo_selected = 0
                    continue
                if kl == "t":
                    repo_sort = "name" if repo_sort == "size" else "size"
                    repo_selected = 0
                    continue
                with repo_lock:
                    r_tree = repo_tree
                if r_tree:
                    _, _, entries, _ = repo_size_listing(
                        r_tree, rel_parts=repo_path_parts,
                        include_git=repo_include_git, sort_by=repo_sort)
                    if step:
                        if entries:
                            repo_selected = (repo_selected + step) % len(entries)
                    elif (is_control_key(key, "enter") or kl == "l") and entries:
                        repo_selected = max(0, min(repo_selected, len(entries) - 1))
                        name, _, is_dir = entries[repo_selected]
                        if is_dir and name != "(files)":
                            repo_path_parts.append(name)
                            repo_selected = 0
                    elif kl in ("h", "backspace") and repo_path_parts:
                        repo_path_parts.pop()
                        repo_selected = 0
                continue
            if macros_view:
                items = (macros_summary or {}).get("macros") or []
                if macros_confirm_apply:
                    macros_confirm_apply = False
                    if kl == "y":
                        name = items[macros_cursor]["name"] if items else ""
                        try:
                            trace = macros.run_macro(name, macros_loaded or {}, apply=True)
                            macros_trace = macros.public_trace(trace)
                            macros_preview_name = name
                            macros_message = f"실행 완료: {name}"
                            macros_error = ""
                            core.clear_error("macros")
                        except subprocess.TimeoutExpired:
                            # dpapi 비밀값 조회가 제한 시간을 넘겨도 TUI를 죽이지 않고 사유만 표시한다.
                            macros_error = "실행 실패: 제한 시간 초과 (비밀값 조회)"
                            macros_message = ""
                            core.record_error("macros", None, message=macros_error)
                        except (macros.MacroError, OSError) as err:
                            macros_error = str(err)[:200]
                            macros_message = ""
                            core.record_error("macros", err)
                    else:
                        macros_message = "실행 취소"
                    continue
                if is_back_or_quit(key):
                    apply_view("services")
                    continue
                if is_control_key(key, "refresh"):
                    load_macros_tab()
                    macros_message = "목록 새로고침"
                    continue
                step = list_step(key)
                if step:
                    if items:
                        macros_cursor = (macros_cursor + step) % len(items)
                    continue
                if is_control_key(key, "enter") and items and macros_loaded is not None:
                    name = items[macros_cursor]["name"]
                    try:
                        trace = macros.run_macro(name, macros_loaded, apply=False)
                        macros_trace = macros.public_trace(trace)
                        macros_preview_name = name
                        macros_message = "미리보기 완료 (키 입력 없음)"
                        macros_error = ""
                        core.clear_error("macros")
                    except macros.MacroError as err:
                        macros_error = str(err)[:200]
                        macros_message = ""
                        core.record_error("macros", err)
                    continue
                if kl == "a" and items:
                    macros_confirm_apply = True
                    macros_message = (f"실제 키 입력: {items[macros_cursor]['name']} — "
                                      "현재 포커스 창에 입력됩니다. y 확인, 다른 키 취소")
                    continue
                continue
            if m11_view:
                if not inner_focus:
                    # Shell 포커스: 허브 전환키(←/→·Tab/Shift+Tab·1-9)는 위 공통 디스패처가 처리하고,
                    # 여기서는 Enter(Inner 조작 진입)와 Esc/q(Services 복귀)만 받는다.
                    if is_control_key(key, "enter"):
                        inner_focus = True
                        m11_ext["notice"] = ""
                        continue
                    if is_back_or_quit(key):
                        apply_view("services")
                        continue
                    continue
                entries = (m11_listing_data or {}).get("entries") or []
                roots = load_m11_roots()
                # 커서는 목록 항목 + 끝에 붙은 드라이브 버튼([-A-] …)을 함께 가리킨다
                display_items = m11_display_items(entries, roots, m11_ext["root"])
                # 에이전트 프롬프트 모달이 열려 있으면 그 키만 처리한다
                agent_op = m11_ext.get("agent_op")
                if agent_op is not None:
                    if is_control_key(key, "back"):
                        m11_ext["agent_op"] = None
                        m11_ext["notice"] = "취소"
                        continue
                    if key == "tab":
                        aliases = list(agent_op.get("agents") or [])
                        if aliases:
                            cur = str(agent_op.get("agent") or "")
                            idx = aliases.index(cur) if cur in aliases else -1
                            agent_op["agent"] = aliases[(idx + 1) % len(aliases)]
                        continue
                    if is_control_key(key, "enter"):
                        prompt_text = str(agent_op.get("input") or "").strip()
                        if not prompt_text:
                            m11_ext["notice"] = "프롬프트를 입력하세요."
                            continue
                        picked = m11_ext["agent_op"]
                        m11_ext["agent_op"] = None
                        m11_ext["agent_out"] = None
                        m11_ext["agent_offset"] = 0
                        m11_ext["preview"] = None
                        m11_ext["preview_offset"] = 0
                        start_m11_agent(picked.get("agent"), prompt_text,
                                        list(picked.get("targets") or []),
                                        picked.get("root") or m11_ext["root"])
                        continue
                    if key == "backspace":
                        agent_op["input"] = str(agent_op.get("input") or "")[:-1]
                        continue
                    if (key and len(key) == 1 and key.isprintable() and key != "\t"
                            and len(str(agent_op.get("input") or "")) < M11_AGENT_PROMPT_MAX):
                        agent_op["input"] = str(agent_op.get("input") or "") + key
                        continue
                    continue
                # 마지막 에이전트 결과 오버레이가 열려 있으면 닫기·스크롤만 처리한다
                agent_out = m11_ext.get("agent_out")
                if agent_out is not None:
                    total_lines = len(m11_agent_lines(agent_out))
                    if is_back_or_quit(key):
                        m11_ext["agent_out"] = None
                        m11_ext["agent_offset"] = 0
                        continue
                    if kl == "j" or key == "down":
                        m11_ext["agent_offset"] = min(max(0, total_lines - 1),
                                                      m11_ext["agent_offset"] + 1)
                        continue
                    if kl == "k" or key == "up":
                        m11_ext["agent_offset"] = max(0, m11_ext["agent_offset"] - 1)
                        continue
                    if key == " " or key == "pagedown":
                        m11_ext["agent_offset"] = min(max(0, total_lines - 1),
                                                      m11_ext["agent_offset"] + 10)
                        continue
                    if key == "pageup":
                        m11_ext["agent_offset"] = max(0, m11_ext["agent_offset"] - 10)
                        continue
                    if key == "home":
                        m11_ext["agent_offset"] = 0
                        continue
                    if key == "end":
                        m11_ext["agent_offset"] = max(0, total_lines - 1)
                        continue
                    continue
                # 파일 작업 입력·삭제 확인 모달이 열려 있으면 그 키만 처리한다
                op = m11_ext.get("op")
                if op is not None:
                    kind = op.get("kind")
                    if kind == "delete":
                        targets = list(op.get("targets") or [])
                        recursive = bool(op.get("recursive"))
                        m11_ext["op"] = None
                        if key in ("y", "Y"):
                            m11_apply_delete(targets, recursive)
                        else:
                            m11_ext["notice"] = "삭제 취소"
                        continue
                    if is_control_key(key, "back"):
                        m11_ext["op"] = None
                        m11_ext["notice"] = "취소"
                        continue
                    if is_control_key(key, "enter"):
                        value = str(op.get("input") or "")
                        m11_ext["op"] = None
                        m11_apply_op(kind, value, op)
                        continue
                    if key == "backspace":
                        op["input"] = str(op.get("input") or "")[:-1]
                        continue
                    if key and len(key) == 1 and key.isprintable() and key != "\t":
                        op["input"] = str(op.get("input") or "") + key
                        continue
                    continue
                # 미리보기 창이 열려 있으면 닫기·스크롤만 처리한다
                if m11_ext["preview"] is not None:
                    preview_data = m11_ext["preview"]
                    total_lines = len(preview_data.get("lines") or [])
                    if is_control_key(key, "back") or key == "f3" or kl == "v":
                        m11_ext["preview"] = None
                        m11_ext["preview_offset"] = 0
                        continue
                    if kl == "j" or key == "down":
                        m11_ext["preview_offset"] = min(max(0, total_lines - 1),
                                                        m11_ext["preview_offset"] + 1)
                        continue
                    if kl == "k" or key == "up":
                        m11_ext["preview_offset"] = max(0, m11_ext["preview_offset"] - 1)
                        continue
                    if key == " " or key == "pagedown":
                        m11_ext["preview_offset"] = min(max(0, total_lines - 1),
                                                        m11_ext["preview_offset"] + 10)
                        continue
                    if key == "pageup":
                        m11_ext["preview_offset"] = max(0, m11_ext["preview_offset"] - 10)
                        continue
                    if key == "home":
                        m11_ext["preview_offset"] = 0
                        continue
                    if key == "end":
                        m11_ext["preview_offset"] = max(0, total_lines - 1)
                        continue
                    continue
                # F1 도움말 오버레이가 열려 있으면 닫기·스크롤만 처리한다
                if m11_ext.get("help"):
                    total_lines = len(m11_help_lines(vw))
                    if is_control_key(key, "back") or key == "f1" or normalize_m11_key(key) in ("help", "quit"):
                        m11_ext["help"] = False
                        m11_ext["help_offset"] = 0
                        continue
                    if kl == "j" or key == "down":
                        m11_ext["help_offset"] = min(max(0, total_lines - 1),
                                                      m11_ext["help_offset"] + 1)
                        continue
                    if kl == "k" or key == "up":
                        m11_ext["help_offset"] = max(0, m11_ext["help_offset"] - 1)
                        continue
                    if key == " " or key == "pagedown":
                        m11_ext["help_offset"] = min(max(0, total_lines - 1),
                                                      m11_ext["help_offset"] + 10)
                        continue
                    if key == "pageup":
                        m11_ext["help_offset"] = max(0, m11_ext["help_offset"] - 10)
                        continue
                    if key == "home":
                        m11_ext["help_offset"] = 0
                        continue
                    if key == "end":
                        m11_ext["help_offset"] = max(0, total_lines - 1)
                        continue
                    continue
                # '/' 로 연 찾기 입력 모드: 글자는 그대로 검색어에 쌓고 Esc/Enter로 빠져나간다
                if m11_ext["search_mode"]:
                    if is_control_key(key, "back"):
                        m11_ext["search_mode"] = False
                        m11_ext["search"] = ""
                        continue
                    if is_control_key(key, "enter"):
                        m11_ext["search_mode"] = False
                        continue
                    if key in ("up", "down"):
                        m11_ext["search_mode"] = False
                    elif key == "backspace":
                        m11_ext["search"] = m11_ext["search"][:-1]
                        if m11_ext["search"]:
                            idx = m11_quick_jump(entries, m11_ext["search"], 0)
                            if idx >= 0:
                                m11_cursor = idx
                        continue
                    elif key in ("\x0c", "ctrl+l"):
                        idx = m11_quick_jump(entries, m11_ext["search"], m11_cursor + 1)
                        if idx >= 0:
                            m11_cursor = idx
                        continue
                    elif key and len(key) == 1 and key.isprintable():
                        m11_ext["search"] += key
                        idx = m11_quick_jump(entries, m11_ext["search"], 0)
                        if idx >= 0:
                            m11_cursor = idx
                        else:
                            m11_ext["notice"] = "찾는 항목 없음: " + m11_ext["search"]
                        continue
                    else:
                        continue
                if is_control_key(key, "back"):
                    if m11_ext["search"]:
                        m11_ext["search"] = ""
                        m11_ext["search_mode"] = False
                        continue
                    # 모달·오버레이가 모두 닫혔을 때 Esc는 Inner → Shell 포커스로 돌아간다.
                    inner_focus = False
                    m11_ext["notice"] = "SHELL 포커스 · ←/→ 탭 전환, Enter 조작 진입"
                    continue
                # 디코더 토큰(Alt+문자·F1/F10~F12)을 M11 논리 동작으로 정규화한다
                action = normalize_m11_key(key)
                if action == "quit":
                    # 원작 Alt+X는 M11 탭을 나간다(q는 빠른 찾기 문자다)
                    apply_view("services")
                    continue
                if action == "help":
                    m11_ext["help"] = True
                    m11_ext["help_offset"] = 0
                    m11_ext["preview"] = None
                    m11_ext["notice"] = ""
                    continue
                if action == "find":
                    # 파일 찾기는 Ctrl+I(Windows)·Alt+I 전용이다(Tab은 상위 탭 전환).
                    m11_ext["search_mode"] = True
                    m11_ext["search"] = ""
                    m11_ext["notice"] = "찾기: 글자 입력 (Ctrl-L/n 다음 결과, Esc 지우기)"
                    continue
                if action in ("mcd", "qcd", "menu"):
                    m11_ext["notice"] = {
                        "mcd": "MCD 트리 화면은 다음 개편에서 제공합니다.",
                        "qcd": "QCD 즐겨찾기는 다음 개편에서 제공합니다.",
                        "menu": "풀다운 메뉴는 다음 개편에서 제공합니다.",
                    }[action]
                    continue
                m11_aliases = {"copy": "c", "move": "m", "mkdir": "K", "rename": "R",
                               "delete": "d", "view": "v"}
                if action in m11_aliases:
                    # Alt+C/M/K/R/D/V는 기존 파일 작업 단축키의 별칭이다
                    key = m11_aliases[action]
                    kl = normalize_hotkey(key)
                # 그리드 이동: ←/→는 한 열(행 수)씩, ↑/↓는 ±1, Home/End/PgUp/PgDn(열 우선)
                if key in ("up", "down", "left", "right", "home", "end", "pageup", "pagedown"):
                    m11_cursor = m11_grid_move(m11_cursor, key, len(display_items), vw, main_body_h)
                    continue
                # 2단계 파일 작업: c/F5 복사, m/F6 이동, K/F7 폴더, R/F2 이름, d/F8 삭제(확인 후)
                if key == "f5" or kl == "c":
                    targets = m11_op_targets(display_items, m11_cursor, m11_selected)
                    if not targets:
                        m11_ext["notice"] = "복사할 항목이 없습니다."
                    else:
                        m11_ext["op"] = {"kind": "copy", "targets": targets,
                                         "input": m11_dir_input(m11_path)}
                        m11_ext["notice"] = ""
                    continue
                if key == "f6" or kl == "m":
                    targets = m11_op_targets(display_items, m11_cursor, m11_selected)
                    if not targets:
                        m11_ext["notice"] = "이동할 항목이 없습니다."
                    else:
                        m11_ext["op"] = {"kind": "move", "targets": targets,
                                         "input": m11_dir_input(m11_path)}
                        m11_ext["notice"] = ""
                    continue
                if key == "f7" or key == "K":
                    m11_ext["op"] = {"kind": "mkdir", "targets": [],
                                     "input": m11_dir_input(m11_path)}
                    m11_ext["notice"] = ""
                    continue
                if key == "f2" or key == "R":
                    entry = (display_items[m11_cursor]
                             if display_items and 0 <= m11_cursor < len(display_items) else None)
                    if not entry or entry.get("is_up") or entry.get("is_drive"):
                        m11_ext["notice"] = "이름을 바꿀 항목이 없습니다."
                    else:
                        rel = str(entry.get("rel") or entry.get("name") or "")
                        m11_ext["op"] = {"kind": "rename", "targets": [rel],
                                         "input": str(entry.get("name") or "")}
                        m11_ext["notice"] = ""
                    continue
                if key == "f8" or kl == "d":
                    targets = m11_op_targets(display_items, m11_cursor, m11_selected)
                    if not targets:
                        m11_ext["notice"] = "삭제할 항목이 없습니다."
                    else:
                        picked = set(targets)
                        recursive = any(e.get("is_dir") and str(e.get("rel") or "") in picked
                                        for e in entries)
                        m11_ext["op"] = {"kind": "delete", "targets": targets,
                                         "recursive": recursive}
                        m11_ext["notice"] = ""
                    continue
                # 3단계 CLI 에이전트: e 프롬프트 모달, g 마지막 결과 다시 열기
                if kl == "e":
                    targets = m11_agent_targets(display_items, m11_cursor, m11_selected)
                    if not targets:
                        m11_ext["notice"] = "보낼 항목이 없습니다."
                    else:
                        m11_open_agent_prompt(targets)
                    continue
                if kl == "g":
                    last_out = m11_ext.get("agent_last")
                    if last_out is not None:
                        m11_ext["agent_out"] = dict(last_out)
                        m11_ext["agent_offset"] = 0
                        m11_ext["preview"] = None
                        m11_ext["preview_offset"] = 0
                        m11_ext["notice"] = ""
                    else:
                        m11_ext["notice"] = "에이전트 결과가 없습니다."
                    continue
                if kl == "j":
                    m11_cursor = m11_grid_move(m11_cursor, "down", len(display_items), vw, main_body_h)
                    continue
                if kl == "k":
                    m11_cursor = m11_grid_move(m11_cursor, "up", len(display_items), vw, main_body_h)
                    continue
                if (is_control_key(key, "enter") or kl == "l") and display_items:
                    entry = display_items[m11_cursor]
                    if entry.get("is_drive"):
                        switch_m11_root(chosen=entry.get("root_path"))
                        continue
                    if entry.get("is_dir"):
                        if entry.get("is_up"):
                            parent = (m11_listing_data or {}).get("parent")
                            if parent is not None:
                                m11_path = parent
                                m11_cursor = 0
                                m11_reset_view_state()
                                load_m11_listing(m11_path)
                        else:
                            m11_path = str(entry.get("rel") or "")
                            m11_cursor = 0
                            m11_reset_view_state()
                            load_m11_listing(m11_path)
                    else:
                        m11_ext["notice"] = "파일 실행은 터미널 m11(b 키)에서 합니다."
                    continue
                if kl in ("h", "backspace"):
                    parent = (m11_listing_data or {}).get("parent")
                    if parent is not None:
                        m11_path = parent
                        m11_cursor = 0
                        m11_reset_view_state()
                        load_m11_listing(m11_path)
                    continue
                if key == " ":
                    if display_items:
                        entry = display_items[m11_cursor]
                        if not entry.get("is_up") and not entry.get("is_drive"):
                            rel = str(entry.get("rel") or entry.get("name") or "")
                            if rel in m11_selected:
                                m11_selected.discard(rel)
                            else:
                                m11_selected.add(rel)
                            if m11_cursor < len(display_items) - 1:
                                m11_cursor += 1
                    continue
                if kl == "a":
                    m11_selected = m11_select_all(entries, m11_selected)
                    m11_ext["search"] = ""
                    continue
                if key == "*":
                    m11_selected = m11_invert_selection(entries, m11_selected)
                    m11_ext["search"] = ""
                    continue
                if kl == "t":
                    idx = M11_TUI_SORTS.index(m11_sort) if m11_sort in M11_TUI_SORTS else 0
                    m11_sort = M11_TUI_SORTS[(idx + 1) % len(M11_TUI_SORTS)]
                    m11_cursor = 0
                    load_m11_listing(m11_path)
                    continue
                if kl == "o":
                    m11_reverse = m11_toggle_reverse(m11_reverse)
                    m11_cursor = 0
                    load_m11_listing(m11_path)
                    continue
                if kl == "x":
                    m11_hidden = not m11_hidden
                    m11_cursor = 0
                    load_m11_listing(m11_path)
                    continue
                if is_control_key(key, "refresh"):
                    load_m11_listing(m11_path)
                    continue
                if kl == "b":
                    spec = find_m11_launcher(repo_root)
                    if not spec:
                        m11_ext["notice"] = "외부 m11을 찾을 수 없습니다(bun 또는 tools/m11 바이너리 없음)"
                    else:
                        try:
                            if old_attrs is not None:
                                termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, old_attrs)
                            sys.stdout.write("\x1b[?25h")
                            sys.stdout.flush()
                            launch_m11(repo_root, run=True)
                        finally:
                            if os.name != "nt" and sys.stdin.isatty():
                                tty.setcbreak(sys.stdin.fileno())
                            m11_ext["isig_off"] = False  # 외부 m11에서 돌아오면 M11 ISIG 설정을 다시 적용한다
                            _sync_m11_isig()
                            sys.stdout.write("\x1b[?25l")
                            sys.stdout.flush()
                            differ.reset()
                    continue
                if key in ("[", "]"):
                    # [ / ] : 선택막대를 드라이브 버튼 줄 사이로 옮긴다(Enter로 그 드라이브로 전환)
                    if roots and display_items:
                        target = m11_drive_step(display_items, m11_cursor,
                                                -1 if key == "[" else 1)
                        m11_cursor = max(0, min(target, len(display_items) - 1))
                    continue
                if kl == "v" or key == "f3":
                    note = open_m11_preview(display_items, m11_cursor)
                    if note:
                        m11_ext["notice"] = note
                    continue
                if key in ("\x0c", "ctrl+l") or kl == "n":
                    if m11_ext["search"]:
                        idx = m11_quick_jump(entries, m11_ext["search"], m11_cursor + 1)
                        if idx >= 0:
                            m11_cursor = idx
                    continue
                if is_control_key(key, "search"):
                    m11_ext["search_mode"] = True
                    m11_ext["search"] = ""
                    m11_ext["notice"] = "찾기: 글자 입력 (Ctrl-L/n 다음 결과, Esc 지우기)"
                    continue
                if key and len(key) == 1 and key.isprintable() and not key.isspace():
                    now = time.monotonic()
                    if now - m11_ext["search_at"] > 1.5:
                        m11_ext["search"] = ""
                    m11_ext["search"] += key
                    m11_ext["search_at"] = now
                    idx = m11_quick_jump(entries, m11_ext["search"], 0)
                    if idx >= 0:
                        m11_cursor = idx
                    else:
                        m11_ext["notice"] = "찾는 항목 없음: " + m11_ext["search"]
                    continue
                continue
            if page_view:
                page_status = _page_status_for(page_view)
                page_checked_marks = page_checked if page_view == "scrcpy" else ()
                if page_pair_mode:
                    # Phones 페어링 입력 모드: host:port 코드 입력 → Enter로 adb pair 실행
                    if is_control_key(key, "back"):
                        page_pair_mode = False
                        page_pair_input = ""
                        page_message = "페어링 취소"
                    elif is_control_key(key, "enter"):
                        pair_text = page_pair_input.strip()
                        page_pair_mode = False
                        page_pair_input = ""  # 코드를 상태·화면에 남기지 않는다
                        parts = pair_text.split()
                        if len(parts) == 2:
                            started, pair_msg = core.scrcpy_start_pair(parts[0], parts[1])
                            page_message = "페어링 중..." if started else pair_msg
                        else:
                            page_message = "페어링 형식: host:port 코드 (예: 192.168.0.5:37000 123456)"
                    elif key == "backspace":
                        page_pair_input = page_pair_input[:-1]
                    elif key and len(key) == 1 and key.isprintable() and len(page_pair_input) < 96:
                        page_pair_input += key
                    continue
                if page_view == "services":
                    # 구 Monitor 탭의 키(iddqd·필터·로그 꼬리·업데이트·Storage 이동·종료)를 Services가 흡수한다
                    if iddqd.feed(key):
                        page_message = launch_doom(suspend_terminal=_doom_suspend_terminal,
                                                   resume_terminal=_doom_resume_terminal,
                                                   read_key=_read_key)
                        continue
                    if iddqd.pending:
                        # 시퀀스가 맞아가는 키(예: iddq의 q)는 종료·단축키로 처리하지 않고 다음 키를 기다린다
                        continue
                    if is_control_key(key, "search"):
                        filtering = True
                        page_message = "필터 입력 중 (Enter 확정 / Esc 해제)"
                        continue
                    if kl == "l":
                        show_logs = not show_logs
                        page_message = "로그 패널 표시" if show_logs else "로그 패널 숨김"
                        continue
                    if kl == "u":
                        page_message = "Checking update..."
                        def _update():
                            info = core.check_update(base_dir, fetch=True)
                            if info["fetch_error"]:
                                msg = f"fetch failed: {core.record_error('update check', None, message=info['fetch_error'])}"
                            else:
                                core.clear_error("update check")
                                if info["update_available"]:
                                    msg = f"update available: {info['remote']['label']}"
                                else:
                                    msg = f"up to date: {info['running']['label']}"
                            return msg, None, info
                        run_bg(_update)
                        continue
                    if kl == "d":
                        # 구 Monitor d 키(Storage 상세)와 같은 진입: 독립 Storage 탭으로 이동
                        apply_view("storage")
                        continue
                    if key == " " or kl == "m":
                        screensaver = True
                        ss_frame = 0
                        continue
                    if is_back_or_quit(key):
                        break
                elif is_back_or_quit(key):
                    apply_view("services")
                    continue
                if page_view == "scrcpy" and kl == "p":
                    page_pair_mode = True
                    page_pair_input = pair_input_default()  # 마지막 성공 대상만 미리 채운다(코드 없음)
                    page_message = "페어링: host:port 코드"
                    continue
                page_selected, page_action = handle_page_key(
                    page_view, key, page_selected, page_status, checked=page_checked_marks)
                if page_action:
                    kind, value = page_action
                    if kind == "mark":
                        serial = str(value or "")
                        if serial in page_checked:
                            page_checked.discard(serial)
                            page_message = f"{serial}: 선택 해제"
                        else:
                            page_checked.add(serial)
                            page_message = f"{serial}: 선택"
                    elif kind == "connect":
                        _, page_message = core.scrcpy_start_connect(value)
                    elif kind == "connect_all":
                        _, page_message = core.scrcpy_start_connect(None)
                    elif kind == "toggle":
                        # Services 필터(query)와 무관하게 status의 서비스·샌드박스에서 대상 찾기
                        svc = find_page_service(status, value)
                        if svc is None:
                            page_message = f"{value}: 서비스를 찾을 수 없음"
                        elif value in pending:
                            page_message = f"{value}: 처리 중"
                        else:
                            service_action(
                                "start" if svc.get("sandbox") or not svc.get("alive")
                                else "stop", value)
                            page_message = f"{value}: Processing..."
                    elif kind == "refresh":
                        refreshing = True
                        if page_view == "scrcpy":
                            core.scrcpy_refresh_async()
                        elif page_view == "reason":
                            core.reason_refresh_async()
                        run_bg(lambda: ("Refreshed",
                                        core.build_status(config_path, force=True,
                                                          base_dir=base_dir,
                                                          include_overview=True),
                                        None))
                        page_message = "새로고침 중"
                    else:
                        page_message = str(value)
                continue
    finally:
        _restore_vt_on_windows()
        if posix_mouse:
            sys.stdout.write("\x1b[?1006l\x1b[?1002l")
        sys.stdout.write("\x1b[?25h")
        sys.stdout.flush()
        if old_attrs is not None:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, old_attrs)
    return 0


# --- CLI 진입점 ---
def main(argv=None):
    parser = argparse.ArgumentParser(description="Lightweight TUI over tools/silent-hub/core.py")
    parser.add_argument("--config", default=core.DEFAULT_CONFIG_PATH, help="Path to tray-config.json")
    parser.add_argument("--once", action="store_true", help="Print one rendered frame and exit")
    parser.add_argument("--screensaver-once", action="store_true", help="Print one code-rain screensaver frame and exit")
    parser.add_argument("--voice-once", action="store_true", help="Print one neural voice HUD frame and exit")
    parser.add_argument("--macros-config", default=None, help="Path to macros.local.json")
    parser.add_argument("--color", action="store_true", help="Force ANSI TrueColor output")
    args = parser.parse_args(argv)
    if args.voice_once:
        config_path = os.path.abspath(args.config)
        base_dir = os.path.dirname(config_path)
        meta = core.load_meta(config_path)
        theme = core.get_tui_theme(config_path=config_path, base_dir=base_dir)
        print(render_voice_frame(app_name=meta["appName"], color=True if args.color else None, theme=theme))
        return 0
    if args.screensaver_once:
        config_path = os.path.abspath(args.config)
        base_dir = os.path.dirname(config_path)
        theme = core.get_tui_theme(config_path=config_path, base_dir=base_dir)
        status = core.build_status(config_path, force=False, base_dir=base_dir, include_overview=False)
        names = [s["name"] for s in (status.get("services") or []) if s.get("alive")]
        print(render_screensaver_frame(names=names, color=True if args.color else None,
                                        version=_version_tag(status.get("version")), theme=theme))
        return 0
    if args.once:
        config_path = os.path.abspath(args.config)
        base_dir = os.path.dirname(config_path)
        theme = core.get_tui_theme(config_path=config_path, base_dir=base_dir)
        status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)
        update_info = core.check_update(base_dir, fetch=False)
        print(render_frame(status, selected=0, update_info=update_info, color=True if args.color else None,
                           theme=theme))
        return 0
    return run_tui(args.config, macros_config=args.macros_config)


if __name__ == "__main__":
    raise SystemExit(main())
