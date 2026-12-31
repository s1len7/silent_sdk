# Rich zero-dependency TUI over tools/silent-tray/core.py.
# silent-log-exception: CLI 출력·오류 표시는 print 사용
# Python standard library only: ANSI 24-bit gradient banner, dual-bar
# inspired top/bottom bars, filter (/), log preview toggle (l), and live
# update loading indicator. Works with msvcrt (Windows) or termios (POSIX).
import argparse
import colorsys
import ctypes
import datetime
import math
import os
from pathlib import Path
import random
import re
import shutil
import webbrowser
import subprocess
import threading
import sys
import time
import unicodedata

import core

# Standard 2-set Korean (Dubeolsik) -> English QWERTY mapping for hotkeys
KO_TO_EN_KEY = {
    "ㅂ": "q", "ㅃ": "q", "ㅈ": "w", "ㅉ": "w", "ㄷ": "e", "ㄸ": "e",
    "ㄱ": "r", "ㄲ": "r", "ㅅ": "t", "ㅆ": "t", "ㅛ": "y", "ㅕ": "u",
    "ㅑ": "i", "ㅐ": "o", "ㅒ": "o", "ㅔ": "p", "ㅖ": "p",
    "ㅁ": "a", "ㄴ": "s", "ㅇ": "d", "ㄹ": "f", "ㅎ": "g",
    "ㅗ": "h", "ㅓ": "j", "ㅏ": "k", "ㅣ": "l",
    "ㅋ": "z", "ㅌ": "x", "ㅊ": "c", "ㅍ": "v", "ㅠ": "b",
    "ㅜ": "n", "ㅡ": "m",
}


def normalize_hotkey(key):
    """Map Korean 2-set jamo hotkeys to their physical English key equivalents."""
    if not key or len(key) != 1:
        return key
    if key in KO_TO_EN_KEY:
        return KO_TO_EN_KEY[key]
    return key.lower()


def _canonical_key(key):
    """설정 키 이름과 입력 키를 같은 꼴로 맞춘다(한글 자모는 물리 키로, 영문은 소문자로)."""
    text = str(key or "").strip()
    if not text:
        return ""
    return normalize_hotkey(text) if len(text) == 1 else text.lower()


def view_switch_step(key, keybindings=None):
    """키 입력이 화면 전환키면 -1(prevView)·+1(nextView), 아니면 None."""
    pressed = _canonical_key(key)
    if not pressed:
        return None
    kb = keybindings if isinstance(keybindings, dict) else core.DEFAULT_TUI_KEYBINDINGS
    for name, step in (("prevView", -1), ("nextView", 1)):
        bound = kb.get(name)
        if not isinstance(bound, str) or not bound.strip():
            bound = core.DEFAULT_TUI_KEYBINDINGS[name]
        if pressed == _canonical_key(bound):
            return step
    return None


def nexus_allows_view_switch(focused, minimized):
    """Nexus 채팅 입력란 포커스 중에는 방향키를 화면 전환에 빼앗지 않는다."""
    return not (focused and not minimized)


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


ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

# Single source of truth for terminal bounds across every view in this TUI.
MIN_TERM_W = 36
MIN_TERM_H = 12
# Shared viewport padding reserved around the full terminal grid; console
# (_viewport_size) and web (web/tui_page.py SS.padW/padH) use the same values.
VIEWPORT_PAD_W = 1
VIEWPORT_PAD_H = 0  # 하단에 쓰이지 않던 2줄 예약을 제거해 스크롤·빈 줄을 없앤다
# TUI Monitor responsive thresholds (inner width = box width - 4 borders).
NARROW_MONITOR_W = 54   # below this, services switch to the stacked 2-line card
CARD_MIN_H = 18         # below this height, narrow cards fall back to 1 line
TALL_MONITOR_H = 34     # at/above this height, fill leftover rows with a panel
# 로딩 화면 스피너·하트비트 펄스 프레임
SPINNER_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
LOADING_PULSE_FRAMES = 16  # 약 1초 주기(80ms 프레임 기준)의 사인파 펄스
# 상한 없음: 터미널 크기를 그대로 채운다 (가변 해상도).

# Screensaver single source of truth: other renderers (web canvas test) inject
# these values instead of copying them, so console and web cannot drift apart.
SS_TARGET_FPS = 20
SS_FRAME_INTERVAL = 1.0 / SS_TARGET_FPS  # seconds per frame in the console loop
SS_BASE_INTERVAL = 0.16  # animation formulas were tuned at this interval
MAIN_INTERVAL = 1.0  # 시계 초 표시가 건너뛰지 않도록 1초  # seconds per main-view refresh in the console loop
SS_SEED = 42
SS_CYCLE_LEN = 28  # silhouette fade/jump cycle in base frames (~4.5s)
SS_FADE_FRAMES = 4
SS_ASPECT = 2.05  # terminal cell height/width ratio for round orbs
SS_RAIN_ROWS_PER_SEC = 20.0  # rain fall speed, independent of frame rate
SS_RAIN_BODY_DIST = 5
SS_RAIN_TAIL_DIST = 11
SS_SPEED = {"IDLE": 0.14, "LISTENING": 0.34, "PROCESSING": 0.55}
SS_SPEED_DEFAULT = 0.35
SS_PULSE_AMP = {"IDLE": 0.12, "default": 0.2}
# 오브 유영: 상하·좌우 물리 진폭을 같게 맞추고(SS_ASPECT 보정), 비정수비 주파수와
# 2차 고조파·위상차로 같은 궤적이 반복되지 않게 한다. 실제 진폭은 화면 여백에 맞춰 축소한다.
SS_DRIFT = {"x_freq": 0.07, "x_amp": 0.06, "x_phase": 0.0,
            "y_freq": 0.11, "y_amp": 0.14, "y_phase": 1.3,
            "x_harm_freq": 0.17, "x_harm_ratio": 0.25,
            "y_harm_freq": 0.23, "y_harm_ratio": 0.25}
SS_ORB = {"max_r_w": 0.38, "max_r_h": 0.40, "core_r": 0.62, "ring_r": 0.88,
          "core_inner": 0.33, "core_outer": 0.90, "ring_width": 0.38,
          "wobble1": 0.16, "wobble2": 0.12, "wobble_scale": 0.22}
# 음성 레벨(0.0~1.0)에 따른 오브 반지름·맥박·밝기 배수. 레벨이 없으면(voice_level=None)
# 기존 화면과 똑같이 배수 1.0으로 그린다.
SS_ORB_LEVEL_SCALE_MIN = 1.0
SS_ORB_LEVEL_SCALE_MAX = 1.16
SS_ORB_LEVEL_LUM_MIN = 1.0
SS_ORB_LEVEL_LUM_MAX = 1.25
SPECTRUM_GLYPHS = " ▁▂▃▄▅▆▇█"
SPECTRUM_RAINBOW_SATURATION = 0.85
SPECTRUM_RAINBOW_HUE_SPAN = 0.82
# 하위 호환용 기본 테마(crt-green) 팔레트. 실제 렌더는 core.THEMES[테마] 정본을 쓴다.
SS_COLORS = core.THEMES[core.DEFAULT_TUI_THEME]
SS_HINT_SUFFIX = "[Space]상태 [a]오브/아트 [r]레인 [Esc]복귀"
SS_POS_SEED_STEP = 97
SS_RAIN_HEAD_RANGE = 2  # heads start in [0, height * this]
SS_RAIN_WRAP_EXTRA = 8  # heads wrap at height + this
SS_SIL_ALPHA_MIN = 0.05
SS_SIL_EYE_CHARS = "▓▀═"
SS_GLYPHS = {"core_a": "@", "core_b": "*", "body_hi": "#", "body_mid": "%",
             "body_lo": "~", "ring_cross": "+", "ring_dot": "·"}
SS_FORMULA = {"wobble_ang1": 5, "wobble_t1": 1.4, "wobble_ang2": 7,
              "wobble_t2": 1.1, "shade_ang": 9, "shade_dist": 3.0,
              "shade_t": 2.0, "shade_hi": 0.2, "shade_lo": -0.2,
              "shade_bold": 0.35, "ring_segments": 12,
              "cross_dx": 0.8, "cross_dy": 0.5}


def _rain_head_offset(frame_no):
    return int(frame_no * SS_FRAME_INTERVAL * SS_RAIN_ROWS_PER_SEC)


def _fps_tag(fps):
    return f"{fps:.0f}fps" if fps is not None else ""


def _overlay_right(line, tag, width):
    # 색상 코드 없는 평문 줄 오른쪽 끝에 태그를 얹는다
    if not tag or width <= len(tag):
        return line
    plain = ANSI_RE.sub("", line)
    return plain[: width - len(tag)].ljust(width - len(tag)) + tag


def _clamp_size(width, height):
    return max(MIN_TERM_W, int(width)), max(MIN_TERM_H, int(height))


def _viewport_size(ts=None):
    """Canonical viewport bounds (columns - VIEWPORT_PAD_W, lines - VIEWPORT_PAD_H)."""
    if ts is None:
        ts = shutil.get_terminal_size((78, 24))
    return (max(1, int(ts.columns) - VIEWPORT_PAD_W),
            max(1, int(ts.lines) - VIEWPORT_PAD_H))


def _truncate_ansi(line, max_cols):
    """Truncate a single line to at most max_cols display columns, preserving ANSI."""
    if max_cols <= 0:
        return ""
    out = []
    cols = 0
    has_ansi = False
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch == "\x1b" and i + 1 < n and line[i + 1] == "[":
            has_ansi = True
            j = i + 2
            while j < n and not ("@" <= line[j] <= "~"):
                j += 1
            if j < n:
                j += 1
            out.append(line[i:j])
            i = j
            continue
        w = _disp_width(ch)
        if cols + w > max_cols:
            break
        out.append(ch)
        cols += w
        i += 1
    if has_ansi and (i < n):
        out.append("\x1b[0m")
    return "".join(out)


def _fit_frame_to_viewport(frame, max_width, max_height):
    """Clamp every rendered view to the shared viewport width and height."""
    lines = frame.split("\n")[: max(1, int(max_height))]
    return "\n".join(_truncate_ansi(ln, max(1, int(max_width))) for ln in lines)


def _scale_rgb(rgb, factor):
    """RGB 튜플을 밝기 배수로 조절한다(0~255 클램프)."""
    return tuple(max(0, min(255, int(round(float(c) * factor)))) for c in rgb[:3])


def _resample_spectrum_bands(bands, count):
    """대역 목록을 count개 막대로 선형 보간해 맞춘다."""
    count = max(1, int(count))
    if not bands:
        return []
    if len(bands) == count:
        return list(bands)
    if len(bands) == 1:
        return [bands[0]] * count
    out = []
    last = len(bands) - 1
    for i in range(count):
        pos = i * last / (count - 1) if count > 1 else 0.0
        lo = int(pos)
        hi = min(last, lo + 1)
        frac = pos - lo
        out.append(bands[lo] * (1.0 - frac) + bands[hi] * frac)
    return out


def render_spectrum_bars(bands, width, height=2, palette=None, rainbow=False):
    """스펙트럼 애널라이저(▁▂▃▄▅▆▇█)를 폭·높이에 맞춰 그린다.

    막대 수는 폭에 맞춰 줄이고(막대 1칸 + 간격 1칸), 값 0.0~1.0은 height*8칸
    높이로 매핑해 오버플로가 없고, 막대 묶음은 width 기준 좌우 가운데 정렬한다.
    기본(rainbow=False)은 palette(현재 테마 팔레트)의 orb_shades 색을 따르고,
    rainbow=True를 명시한 호출(또는 spectrumRainbow 테마)만 무지개 그라데이션을 쓴다.
    빈 입력·0 이하 크기·전 대역 0 이하(완전 무음)면 빈 문자열.
    """
    try:
        width = int(width)
        height = int(height)
    except (TypeError, ValueError):
        return ""
    if width <= 0 or height <= 0 or not bands:
        return ""
    vals = []
    for band in bands:
        try:
            value = float(band)
        except (TypeError, ValueError):
            value = 0.0
        if value != value:  # NaN
            value = 0.0
        vals.append(max(0.0, min(1.0, value)))
    if not vals:
        return ""
    # 모든 대역이 0 이하이면 완전 무음: 낮은 막대조차 그리지 않는다.
    if max(vals) <= 0.0:
        return ""
    max_bars = max(1, (width + 1) // 2)  # 막대 n개 + 간격 n-1칸 <= width
    count = max_bars  # 대역이 적어도 폭 전체로 보간해 한 행을 채운다
    vals = _resample_spectrum_bands(vals, count)
    pal = _theme_palette(palette)
    # 기본은 테마 팔레트 색. rainbow=True를 명시한 호출만 레인보우 그라데이션을 쓴다.
    use_rainbow = bool(rainbow)
    total_units = height * 8
    rows = []
    for row in range(height):
        cells = []
        for i, value in enumerate(vals):
            units = int(round(value * total_units)) - (height - 1 - row) * 8
            units = max(0, min(8, units))
            glyph = SPECTRUM_GLYPHS[units]
            if glyph != " ":
                t = (i / (count - 1)) if count > 1 else 0.0
                if use_rainbow:
                    hue = (t * SPECTRUM_RAINBOW_HUE_SPAN
                           + (row / max(1, height)) * 0.06) % 1.0
                    r, g, b = colorsys.hsv_to_rgb(hue, SPECTRUM_RAINBOW_SATURATION, 1.0)
                    r, g, b = int(r * 255), int(g * 255), int(b * 255)
                else:
                    shades = pal.get("orb_shades") or [pal.get("orb_body", (96, 255, 144))]
                    idx = min(len(shades) - 1, max(0, int(t * len(shades))))
                    r, g, b = shades[idx]
                cells.append(_rgb(glyph, r, g, b, True, bold=units >= 7))
            else:
                cells.append(" ")
            if i < count - 1:
                cells.append(" ")
        content = "".join(cells)
        content_w = count * 2 - 1
        left = max(0, (width - content_w) // 2)
        rows.append(_truncate_ansi(" " * left + content, width))
    return "\n".join(rows)




ASCII_BANNER = [
    " ____  _ _            _     ____            _ ",
    "/ ___|(_) | ___ _ __ | |_  / ___| _   _ ___| |_ ___ _ __ ___",
    r"\___ \| | |/ _ \ '_ \| __| \___ \| | | / __| __/ _ \ '_ ` _ \ ",
    " ___) | | |  __/ | | | |_   ___) | |_| \\__ \\ ||  __/ | | | | |",
    "|____/|_|_|\\___|_| |_|\\__| |____/ \\__, |___/\\__\\___|_| |_| |_|",
    "                                  |___/",
]

# Compact 4-line fallback used on narrower screens or inside the main box
COMPACT_BANNER = [
    "  ███████╗██╗██╗     ███████╗███╗   ██╗████████╗",
    "  ██╔════╝██║██║     ██╔════╝████╗  ██║╚══██╔══╝",
    "  ███████╗██║██║     █████╗  ██╔██╗ ██║   ██║   ",
    "  ╚════██║██║██║     ██╔══╝  ██║╚██╗██║   ██║   ",
    "  ███████║██║███████╗███████╗██║ ╚████║   ██║   ",
    "  ╚══════╝╚═╝╚══════╝╚══════╝╚═╝  ╚═══╝   ╚═╝   ",
]

# Warm coral -> amber -> cyan gradient (24-bit RGB stops)
GRADIENT_STOPS = [
    (22, 92, 44),
    (35, 133, 64),
    (96, 255, 144),
    (225, 255, 225),
]

if os.name == "nt":
    import msvcrt
else:
    import select
    import termios
    import tty


def _use_color(color=None):
    if color is not None:
        return bool(color)
    if os.environ.get("NO_COLOR"):
        return False
    return sys.stdout.isatty()


def _c(text, code, enabled):
    return f"\x1b[{code}m{text}\x1b[0m" if enabled else text


def _rgb(text, r, g, b, enabled, bold=False):
    if not enabled:
        return text
    prefix = "1;" if bold else ""
    return f"\x1b[{prefix}38;2;{r};{g};{b}m{text}\x1b[0m"


def _theme_palette(theme=None):
    """테마 이름(또는 팔레트 dict)을 팔레트로 바꾼다. None·미지 값은 기본 테마(crt-green)."""
    if isinstance(theme, dict):
        return theme
    if theme:
        pal = core.THEMES.get(str(theme).strip().lower())
        if pal is not None:
            return pal
    return core.THEMES[core.DEFAULT_TUI_THEME]


def _fg_code(rgb, bold=False):
    """RGB 튜플을 전경 SGR 코드 문자열로 바꾼다."""
    return "38;2;%d;%d;%d%s" % (rgb[0], rgb[1], rgb[2], ";1" if bold else "")


def _bg_fg_code(bg, fg, bold=False):
    """배경+전경 SGR 코드 문자열 (짝이 항상 함께 붙는다)."""
    return "48;2;%d;%d;%d;" % (bg[0], bg[1], bg[2]) + _fg_code(fg, bold)


def _bg_code(rgb):
    return "48;2;%d;%d;%d" % (rgb[0], rgb[1], rgb[2])


def _gradient_line(line, row_idx, total_rows, enabled, stops=None, discrete=False):
    if not enabled or not line:
        return line
    n = max(1, len(line) - 1)
    out = []
    stops = stops or GRADIENT_STOPS
    segs = len(stops) - 1
    for i, ch in enumerate(line):
        if ch == " ":
            out.append(" ")
            continue
        t = ((i / n) * 0.8 + (row_idx / max(1, total_rows)) * 0.2)
        t = max(0.0, min(1.0, t))
        scaled = t * segs
        idx = min(segs - 1, int(scaled))
        frac = scaled - idx
        if discrete:
            # EGA처럼 제한 팔레트 테마는 중간 보간 없이 단계 색만 쓴다
            c1 = stops[min(len(stops) - 1, int(round(scaled)))]
            r, g, b = int(c1[0]), int(c1[1]), int(c1[2])
        else:
            c1, c2 = stops[idx], stops[idx + 1]
            r = int(c1[0] + (c2[0] - c1[0]) * frac)
            g = int(c1[1] + (c2[1] - c1[1]) * frac)
            b = int(c1[2] + (c2[2] - c1[2]) * frac)
        out.append(f"\x1b[38;2;{r};{g};{b}m{ch}")
    out.append("\x1b[0m")
    return "".join(out)


def _disp_width(text):
    """Terminal cell width ignoring ANSI codes."""
    plain = ANSI_RE.sub("", text)
    width = 0
    for ch in plain:
        eaw = unicodedata.east_asian_width(ch)
        width += 2 if eaw in ("W", "F") else 1
    return width


def _pad(text, width):
    gap = width - _disp_width(text)
    return text + (" " * max(0, gap))


def _clip(text, width):
    # ANSI 색상 코드는 폭 0으로 통과시킨다. 문자 수로 자르면 코드 중간이 잘려
    # "~[38;2;..." 같은 조각이 화면에 그대로 보인다.
    out = []
    cur = 0
    i = 0
    while i < len(text):
        m = ANSI_RE.match(text, i)
        if m:
            out.append(m.group(0))
            i = m.end()
            continue
        ch = text[i]
        w = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if cur + w > width:
            break
        out.append(ch)
        cur += w
        i += 1
    result = "".join(out)
    if "\x1b[" in result and not result.endswith("\x1b[0m"):
        result += "\x1b[0m"
    return result


def _box_line(content, inner_w, color_on, border_code=None):
    if border_code is None:
        border_code = _fg_code(core.THEMES[core.DEFAULT_TUI_THEME]["border"])
    bar = _c("│", border_code, color_on)
    return f"{bar} {_pad(content, inner_w)} {bar}"


def _box_rule(left, mid, right, inner_w, color_on, border_code=None):
    if border_code is None:
        border_code = _fg_code(core.THEMES[core.DEFAULT_TUI_THEME]["border"])
    return _c(left + (mid * (inner_w + 2)) + right, border_code, color_on)


def _status_badge(svc, color_on=False, palette=None):
    # Pure ASCII-width symbols keep every terminal aligned identically.
    pal = _theme_palette(palette)
    if svc.get("pending"):
        return _c("~ PROC", _fg_code(pal["warn"], True), color_on)
    if svc["alive"] and (svc["port"] <= 0 or svc["portOk"]):
        return _c("* OK  ", _fg_code(pal["ok"], True), color_on)
    if svc["alive"]:
        return _c("! WARN", _fg_code(pal["warn"], True), color_on)
    if svc["expectedOff"]:
        return _c("- OFF ", _fg_code(pal["off"]), color_on)
    return _c("x DOWN", _fg_code(pal["down"], True), color_on)


def _read_tail_logs(base_dir, limit=5):
    if not base_dir:
        return []
    candidates = [
        os.path.join(base_dir, "tray-status.log"),
        os.path.join(base_dir, "monitor-server.log"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    lines = [ln.rstrip("\r\n") for ln in fh.readlines()]
                return lines[-limit:]
            except Exception:
                continue
    return []


# Original sunglasses-suit agent silhouette (safe generic motif, no movie still)
AGENT_SILHOUETTE = [
    "              .:===++===:.              ",
    "           .=*#%%@@@@%%#*+=.            ",
    "          =*#@@@@@@@@@@@@@#*=           ",
    "         +#@@@@@@@@@@@@@@@@@#+          ",
    "        +%@@@@@@@@@@@@@@@@@@@%+         ",
    "        #@  ▓▓▓▓▓▓▓▓  ▓▓▓▓▓▓ @#         ",
    "        #@  ▓▓▓▓▓▓▓▓══▓▓▓▓▓▓ @#         ",
    "        +%@@  ▀▀▀▀▀▀  ▀▀▀▀▀▀@%+         ",
    "         +#@@%###%%%%%###%@@#+          ",
    "          =#@@@%*+===+*%@@@#=           ",
    "           :*%@@%#**##%@@%*:            ",
    "             :=*%@@@@@%*-:              ",
    "          .:=*#%@@*+%@@%#*+:.           ",
    "      .:=*#%%@@@@@%#%@@@@@%%#*+:.       ",
    "   .-+#%%@@@@@@%##%@@%##%@@@@@@%%#=-.   ",
    "  -*%%@@@@@@@@#**%@@@@%**#@@@@@@@@%%*-  ",
    " -*%@@@@@@@@@%***#@@@@#***%@@@@@@@@@%*- ",
]

RAIN_GLYPHS = "0123456789ABCDEFGHJKLMNPQRSTUVWXYZ#$%*+=:."


_ART_CACHE = {}


def load_screensaver_art(img_path, target_width=44):
    """Load crisp ASCII/Braille art from a local image via ascii-image-converter or a .txt file.

    Falls back to None (built-in silhouette) when missing or converter is unavailable.
    """
    if not img_path:
        return None
    abs_path = os.path.abspath(os.path.expanduser(str(img_path)))
    if not os.path.isfile(abs_path):
        return None
    key = (abs_path, int(target_width))
    if key in _ART_CACHE:
        return _ART_CACHE[key]

    lines = None
    if abs_path.lower().endswith(".txt"):
        try:
            with open(abs_path, encoding="utf-8", errors="replace") as fh:
                lines = [ANSI_RE.sub("", ln.rstrip("\r\n")) for ln in fh.readlines()]
            lines = [ln for ln in lines if ln.strip() or len(lines) <= 4] or None
        except Exception:
            lines = None
    else:
        exe = shutil.which("ascii-image-converter")
        if exe:
            try:
                proc = subprocess.run(
                    [exe, abs_path, "--braille", "--width", str(max(20, min(int(target_width), 72)))],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if proc.returncode == 0 and proc.stdout.strip():
                    lines = [ANSI_RE.sub("", ln.rstrip("\r\n")) for ln in proc.stdout.splitlines()]
            except Exception:
                lines = None

    _ART_CACHE[key] = lines
    return lines


def _fps_tag(fps):
    return f"{fps:.0f}fps" if fps is not None else ""


def _overlay_right(line, tag, width):
    # 색상 코드 없는 평문 줄 오른쪽 끝에 태그를 얹는다
    if not tag or width <= len(tag):
        return line
    plain = ANSI_RE.sub("", line)
    return plain[: width - len(tag)].ljust(width - len(tag)) + tag


def _version_tag(version):
    """상단 좌측에 표시할 버전 문자열. core.get_version() 결과(dict)나 문자열을 받고 없으면 빈 문자열."""
    if isinstance(version, dict):
        calver = str(version.get("version") or "")
        return f"v{calver}" if calver and calver != "unknown" else ""
    text = str(version or "").strip()
    return text if text and text != "unknown" else ""


def _compose_top_line(width, center, left="", right=""):
    # 좌측 태그(버전)·가운데 문구(시계)·우측 태그(fps)가 겹치지 않도록 폭을 계산해 배치한다
    left = _clip(left, width)
    left_w = _disp_width(left)
    right = _clip(right, max(0, width - left_w - (1 if left_w else 0)))
    right_w = _disp_width(right)
    start = left_w + (1 if left_w else 0)
    end = width - right_w - (1 if right_w else 0)
    body = _clip(center, max(0, end - start))
    body_w = _disp_width(body)
    pad = max(start, (width - body_w) // 2)
    pad = min(pad, max(start, end - body_w))
    line = left + (" " * (pad - left_w)) + body
    tail = width - _disp_width(line) - right_w
    if tail > 0:
        line += " " * tail
    return line + right


def _drift_wave(t_frame, freq, phase, harm_freq, harm_ratio):
    # 기본파 + 2차 고조파를 합쳐 ±1 안으로 정규화한 유영 파형
    return (math.sin(t_frame * freq + phase)
            + harm_ratio * math.sin(t_frame * harm_freq + phase * 2.0)) / (1.0 + harm_ratio)


def _orb_drift_center(t_frame, width, height, max_r):
    """오브 유영 중심(cx, cy). 상하·좌우 물리 진폭을 같게 맞추고 안전 범위로 클램프한다.

    상단 시계 줄(y=0)·하단 힌트 줄(y=height-1)·화면 밖을 침범하지 않도록
    오브가 실제로 그리는 최대 반지름(링 두께·흔들림 포함)을 뺀 여백 안에서만 움직인다.
    """
    aspect = SS_ASPECT
    orb_r = (max_r * SS_ORB["ring_r"] + SS_ORB["ring_width"]
             + max_r * SS_ORB["wobble_scale"] * (SS_ORB["wobble1"] + SS_ORB["wobble2"]))
    # 행 0(시계)·행 height-1(힌트)을 뺀 가운데가 기준 중심
    center_x, center_y = (width - 1) / 2.0, (height - 1) / 2.0
    # 중심이 움직여도 오브가 시계·힌트 줄과 좌우 가장자리에 닿지 않는 최대 거리(물리 단위)
    room_y = center_y - orb_r
    room_x = center_x / aspect - orb_r
    if room_y <= 0 or room_x <= 0:
        return center_x, center_y
    # 물리 단위(행 높이) 진폭: 좌우는 칸 폭을 SS_ASPECT로 보정한 뒤 상하와 같은 값으로 맞춘다
    want_x = (width * SS_DRIFT["x_amp"]) / aspect
    want_y = height * SS_DRIFT["y_amp"]
    amp = min(want_x, want_y, room_x, room_y)
    wave_x = _drift_wave(t_frame, SS_DRIFT["x_freq"], SS_DRIFT["x_phase"],
                         SS_DRIFT["x_harm_freq"], SS_DRIFT["x_harm_ratio"])
    wave_y = _drift_wave(t_frame, SS_DRIFT["y_freq"], SS_DRIFT["y_phase"],
                         SS_DRIFT["y_harm_freq"], SS_DRIFT["y_harm_ratio"])
    cx = center_x + wave_x * amp * aspect
    cy = center_y + wave_y * amp
    # 안전 클램프: 오브가 시계 줄·힌트 줄·화면 밖으로 나가지 않는다
    cx = max(min(cx, width - 1.0 - orb_r * aspect), orb_r * aspect)
    cy = max(min(cy, height - 1.0 - orb_r), orb_r)
    return cx, cy


def render_screensaver_frame(
    width=78,
    height=24,
    frame_no=0,
    names=None,
    color=None,
    seed=SS_SEED,
    art_lines=None,
    voice_state="PROCESSING",
    show_orb=True,
    show_rain=True,
    fps=None,
    version=None,
    theme=None,
    voice_level=None,
):
    """Render unified green code-rain screensaver with optional neural voice orb."""
    pal = _theme_palette(theme)
    color_on = _use_color(color)
    width, height = _clamp_size(width, height)
    t_frame = frame_no * SS_FRAME_INTERVAL / SS_BASE_INTERVAL
    rng = random.Random(seed + int(t_frame) * 3)
    sil_src = art_lines if art_lines else AGENT_SILHOUETTE
    sil_h = len(sil_src)
    sil_w = max((len(ln) for ln in sil_src), default=1)

    # Burn-in protection: fade out/in and jump to a new random spot every ~5s
    cycle_len = SS_CYCLE_LEN
    cycle_idx = int(t_frame) // cycle_len
    phase = int(t_frame) % cycle_len
    if phase < SS_FADE_FRAMES:
        alpha = (phase + 1) / SS_FADE_FRAMES
    elif phase >= cycle_len - SS_FADE_FRAMES:
        alpha = max(0.0, (cycle_len - 1 - phase) / SS_FADE_FRAMES)
    else:
        alpha = 1.0

    pos_rng = random.Random(seed + cycle_idx * SS_POS_SEED_STEP)
    max_y = max(0, height - sil_h - 1)
    max_x = max(0, width - sil_w)
    top_y = pos_rng.randint(0, max_y) if max_y > 0 else 0
    left_x = pos_rng.randint(0, max_x) if max_x > 0 else 0

    aspect = SS_ASPECT
    speed = SS_SPEED.get(voice_state, SS_SPEED_DEFAULT)
    pulse_amp = SS_PULSE_AMP["IDLE"] if voice_state == "IDLE" else SS_PULSE_AMP["default"]
    level_val = None
    if voice_level is not None:
        try:
            level_val = max(0.0, min(1.0, float(voice_level)))
        except (TypeError, ValueError):
            level_val = None
    if level_val is None or level_val <= 0.0:
        # 무음·IDLE·voice_level 미지정은 기존 원래 밝기·크기(1.0)를 유지한다
        orb_scale, lum_factor, level_pulse = 1.0, 1.0, 1.0
    else:
        orb_scale = (SS_ORB_LEVEL_SCALE_MIN
                     + (SS_ORB_LEVEL_SCALE_MAX - SS_ORB_LEVEL_SCALE_MIN) * level_val)
        lum_factor = (SS_ORB_LEVEL_LUM_MIN
                      + (SS_ORB_LEVEL_LUM_MAX - SS_ORB_LEVEL_LUM_MIN) * level_val)
        level_pulse = 0.4 + 0.6 * level_val
    restricted = bool(pal.get("restrictedPalette"))
    pulse = 1.0 + pulse_amp * level_pulse * math.sin(t_frame * speed)
    t = t_frame * speed
    max_r = min((width / aspect) * SS_ORB["max_r_w"], height * SS_ORB["max_r_h"]) * orb_scale
    # Neural orb center drifts gently around screen center, balanced in both axes
    cx, cy = _orb_drift_center(t_frame, width, height, max_r)
    core_r = max_r * SS_ORB["core_r"] * pulse
    ring_r = max_r * SS_ORB["ring_r"]

    # Column heads drift downward deterministically per frame
    # 저사양 모드(show_rain=False)에서는 컬럼 계산 자체를 건너뛴다
    heads = None
    if show_rain:
        col_rng = random.Random(seed)
        heads = [(col_rng.randint(0, height * SS_RAIN_HEAD_RANGE) + _rain_head_offset(frame_no)) % (height + SS_RAIN_WRAP_EXTRA) for _ in range(width)]

    lines = []
    for y in range(height):
        row = []
        for x in range(width):
            orb_ch = None
            orb_rgb = None
            orb_bold = False
            if show_orb and height >= MIN_TERM_H:
                dx = (x - cx) / aspect
                dy = y - cy
                dist_orb = math.hypot(dx, dy)
                ang = math.atan2(dy, dx)
                wobble = (SS_ORB["wobble1"] * math.sin(ang * SS_FORMULA["wobble_ang1"] + t * SS_FORMULA["wobble_t1"])
                          + SS_ORB["wobble2"] * math.cos(ang * SS_FORMULA["wobble_ang2"] - t * SS_FORMULA["wobble_t2"]))
                eff_r = dist_orb - wobble * (max_r * SS_ORB["wobble_scale"])
                # 오브는 배경과 같은 그린 톤이되 배경 코드레인보다 밝게 둬서 부각시킨다
                if eff_r < core_r * SS_ORB["core_inner"]:
                    orb_ch = SS_GLYPHS["core_a"] if (x + y + int(t_frame)) % 2 == 0 else SS_GLYPHS["core_b"]
                    orb_rgb = pal["orb_core"]
                    if not restricted and lum_factor != 1.0:
                        orb_rgb = _scale_rgb(orb_rgb, lum_factor)
                    orb_bold = True
                elif eff_r < core_r * SS_ORB["core_outer"]:
                    shade = math.sin(ang * SS_FORMULA["shade_ang"] + dist_orb * SS_FORMULA["shade_dist"] - t * SS_FORMULA["shade_t"])
                    orb_ch = (SS_GLYPHS["body_hi"] if shade > SS_FORMULA["shade_hi"]
                              else (SS_GLYPHS["body_mid"] if shade > SS_FORMULA["shade_lo"] else SS_GLYPHS["body_lo"]))
                    shades = pal["orb_shades"] if voice_state != "IDLE" else pal["orb_shades_idle"]
                    depth = 1 - min(1.0, eff_r / (core_r * SS_ORB["core_outer"]))
                    level = (shade + 1) / 2 * 0.6 + depth * 0.4
                    shade_idx = min(4, max(0, int(level * 5)))
                    if level_val is not None:
                        shade_idx = min(4, shade_idx + int(round(level_val * 2)))
                    orb_rgb = shades[shade_idx]
                    if not restricted and lum_factor != 1.0:
                        orb_rgb = _scale_rgb(orb_rgb, lum_factor)
                    orb_bold = shade > SS_FORMULA["shade_bold"]
                elif abs(dist_orb - ring_r) < SS_ORB["ring_width"] and (int((ang + math.pi) * SS_FORMULA["ring_segments"]) + int(t_frame) // 2) % 3 != 0:
                    orb_ch = SS_GLYPHS["ring_cross"] if (abs(dx) < SS_FORMULA["cross_dx"] or abs(dy) < SS_FORMULA["cross_dy"]) else SS_GLYPHS["ring_dot"]
                    orb_rgb = pal["orb_ring"] if voice_state != "IDLE" else pal["orb_ring_idle"]
                    if not restricted and lum_factor != 1.0:
                        orb_rgb = _scale_rgb(orb_rgb, lum_factor)

            if orb_ch is not None:
                row.append(_rgb(orb_ch, *orb_rgb, color_on, bold=orb_bold))
            elif not show_rain:
                # 코드레인 글리프·색상 출력을 건너뛰고 공백으로 바로 채운다 (ANSI 전송량 절감)
                row.append(" ")
            else:
                dist = heads[x] - y
                if dist == 0:
                    ch = rng.choice(RAIN_GLYPHS)
                    row.append(_rgb(ch, *pal["rain_head"], color_on, bold=True))
                elif 0 < dist < SS_RAIN_BODY_DIST:
                    ch = rng.choice(RAIN_GLYPHS)
                    row.append(_rgb(ch, *pal["rain_body"], color_on))
                elif SS_RAIN_BODY_DIST <= dist < SS_RAIN_TAIL_DIST:
                    ch = rng.choice(RAIN_GLYPHS)
                    row.append(_rgb(ch, *pal["rain_tail"], color_on))
                else:
                    row.append(" ")
        lines.append("".join(row))

    # Overlay date+time clock on top line and unified status/hint on bottom
    if height >= 4:
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        tag = pal.get("headerTag") or ""
        # codec 테마처럼 무전 태그가 있는 테마만 주파수/PTT 표기를 앞에 붙인다
        clk = f" {tag}  ·  {now_str}  ·  ● {voice_state} " if tag else f" {now_str}  ·  ● {voice_state} "
        clk_line = _compose_top_line(width, clk, left=_version_tag(version), right=_fps_tag(fps))
        lines[0] = _rgb(clk_line, *pal["clock"], color_on, bold=True)
        if voice_state == "LISTENING" and color_on:
            # 녹음 중 표시는 테마와 별개로 빨간색 (● LISTENING 부분만)
            marker = "● LISTENING"
            pos = clk_line.find(marker)
            if pos >= 0:
                before = _rgb(clk_line[:pos], *pal["clock"], color_on, bold=True)
                mid = _rgb(marker, 255, 48, 48, color_on, bold=True)
                after = _rgb(clk_line[pos + len(marker):], *pal["clock"], color_on, bold=True)
                lines[0] = before + mid + after
        hint = _clip(SS_HINT_SUFFIX, width)
        pad_x = max(0, (width - _disp_width(hint)) // 2)
        plain_line = (" " * pad_x) + hint
        lines[-1] = _rgb(plain_line, *pal["hint"], color_on, bold=True)
    return "\n".join(lines)


VOICE_STATES = core.VOICE_STATES
# Voice HUD single source of truth (same rule as SS_* above)
VOICE_SPEED_DEFAULT = 0.3
VOICE_PULSE_AMP = {"IDLE": 0.08, "LISTENING": 0.16, "default": 0.22}
VOICE_PALETTES = core.THEMES[core.DEFAULT_TUI_THEME]["voice_states"]
VOICE_COLORS = {"header": core.THEMES[core.DEFAULT_TUI_THEME]["voice_header"],
                "sub": core.THEMES[core.DEFAULT_TUI_THEME]["voice_sub"],
                "footer": core.THEMES[core.DEFAULT_TUI_THEME]["voice_footer"]}
VOICE_ORB = {"max_r_w": 0.44, "max_r_h": 0.48, "outer_r": 0.96,
             "inner_r": 0.72, "core_r": 0.42, "core_inner": 0.48,
             "core_mid": 0.85, "core_outer": 1.15, "inner_width": 0.38,
             "outer_width": 0.42, "wobble_scale": 0.25}
VOICE_FORMULA = {"wobble1": 0.18, "wobble_ang1": 5, "wobble_t1": 1.4,
                 "wobble2": 0.14, "wobble_ang2": 7, "wobble_t2": 1.1,
                 "wobble3": 0.10, "wobble_dist": 2.2, "wobble_t3": 1.8,
                 "shade_ang": 9, "shade_dist": 3.1, "shade_t": 2.2,
                 "shade_hi": 0.25, "shade_lo": -0.2, "shade_bold": 0.35,
                 "speckle_ang": 13, "speckle_t": 2.0, "speckle_min": 0.1,
                 "tick_ang": 24, "tick_t": 0.5, "tick_hi": 0.55,
                 "tick_lo": -0.2, "ring_segments": 14,
                 "cross_dx": 0.8, "cross_dy": 0.5}
VOICE_SUBTITLE = "NEURAL VOICE INTERFACE"

# 웹 음성인식 화면 색상 테마. 콘솔 팔레트(SS_COLORS)와 같은 그린 계열을 한곳에서 관리한다.
BASE_FONT_PX = 12  # 모든 화면 공통 기준 글자 크기(px)
THEME = {
    "bg_center": "#0a1f12", "bg_mid": "#06130b", "bg_edge": "#030805",
    "panel": "rgba(10,32,18,0.55)", "panel_border": "rgba(64,232,112,0.28)",
    "text": "#eaffef", "text_dim": "rgba(159,232,180,0.75)",
    "orb_glow": "rgba(64,232,112,0.55)",
    "orb_stops": ["#f2fff4", "#8dffab", "#2fbf5f", "rgba(18,92,44,0.15)"],
    "ring": "rgba(125,255,154,0.35)",
    "bar_hi": "#c9ffd6", "bar_mid": "#40e870", "bar_lo": "rgba(34,140,70,0.8)",
    "label": "rgba(159,232,180,0.9)", "grid": "rgba(64,232,112,0.14)",
    "axis": "rgba(159,232,180,0.5)", "axis_dim": "rgba(159,232,180,0.6)",
    "spec_top_hi": "#eaffef", "spec_top": "#7dff9a", "spec_bottom": "rgba(18,92,44,0.85)",
}
VOICE_FOOTER = "[Space] 상태전환  [a] 오브  [Esc/아무 키] 복귀"


NEXUS_CHAT_TITLE = " silent-tray chat "
NEXUS_CHAT_TITLE_MIN = " silent-tray chat · 최소화 "
NEXUS_CHAT_TITLE_MIN_HINT = " silent-tray chat · 최소화 ([□] 클릭/Tab 복원) "
NEXUS_MIN_BUTTON = "[_]"
NEXUS_RESTORE_BUTTON = "[□]"
NEXUS_MONITOR_COMMANDS = ("/monitor", "/mon", "/모니터")
NEXUS_RAIN_COMMANDS = ("/rain", "/레인")
NEXUS_REPO_COMMANDS = ("/repo", "/disk", "/디스크", "/storage", "/용량")
NEXUS_THEME_COMMANDS = ("/theme", "/테마")
NEXUS_SYS_COMMANDS = ("/sys", "/리소스")
NEXUS_BLUR_HINT = " [클릭] 채팅 포커스 · [m] 모니터 · [r] 레인 "

# Nexus SYS 리소스 패널 단일 정본 상수 (TUI·웹이 같은 레이아웃 계산을 쓴다)
NEXUS_SYS_TITLE = " SYS "
NEXUS_SYS_WIDE_MIN_WIDTH = 72  # 이 폭 이상이면 상단 우측 박스 배치를 시도한다
NEXUS_SYS_MIN_BOX_W = 13       # 제목줄(`┌─ SYS ─[_]─┐`)과 값 한 칸이 들어가는 최소 폭
NEXUS_SYS_WIDE_BOX_W = 38      # 게이지 10칸 + 상세(11.4/16.0G)까지 들어가는 선호 폭
NEXUS_SYS_WARN_PCT = 75.0
NEXUS_SYS_CRIT_PCT = 90.0
NEXUS_SYS_POLL_SECONDS = 2.0   # 리소스 조회 주기(매 프레임 조회 금지)

# Nexus 채팅창 높이 조절 (경계선 드래그·/height·tmp/tui-state.json chatHeight)
NEXUS_CHAT_MIN_HEIGHT = 4        # 제목줄+로그 1줄+입력줄+하단 경계선이 최소로 들어가는 높이
NEXUS_CHAT_TOP_RESERVE = 6       # 채팅창을 키워도 VUI 상단(오브·스펙트럼)에 남겨 둘 최소 줄 수
NEXUS_HEIGHT_COMMANDS = ("/height", "/높이")


def clamp_nexus_chat_height(height, view_height, *, min_reserve_top=NEXUS_CHAT_TOP_RESERVE):
    """채팅창 높이를 [NEXUS_CHAT_MIN_HEIGHT, view_height - min_reserve_top] 안으로 클램프한다.

    창이 작아져도 최소 4줄과 상단 VUI 여유를 지켜 레이아웃이 깨지지 않는다.
    """
    view_h = int(view_height)
    max_h = max(NEXUS_CHAT_MIN_HEIGHT, view_h - max(0, int(min_reserve_top)))
    try:
        h = int(height)
    except (TypeError, ValueError):
        h = NEXUS_CHAT_MIN_HEIGHT
    return max(NEXUS_CHAT_MIN_HEIGHT, min(h, max_h))


def nexus_chat_layout(width, height, minimized=False, chat_height=None):
    """Nexus 채팅 패널 높이와 최소화/복원 버튼 자리(0-based, 프레임 기준).

    render_nexus_frame과 마우스 히트박스가 이 함수 하나만 본다.
    버튼은 채팅 패널 첫 줄(제목줄) 오른쪽 끝 `─[_]─┐` 자리 3칸이다.
    chat_height=None이면 기존 자동 높이(높이의 24%, 최소 5줄)를 쓴다. 값이 있으면
    clamp_nexus_chat_height로 창 크기에 맞춰 클램프해 적용한다(최소화 중에는 1줄).
    """
    width, height = _clamp_size(width, height)
    if minimized:
        chat_h = 1
    elif chat_height is None:
        chat_h = max(5, int(height * 0.24))
    else:
        chat_h = clamp_nexus_chat_height(chat_height, height)
        # 아주 낮은 터미널에서도 VUI 1줄은 남긴다
        chat_h = min(chat_h, max(1, height - 1))
    vui_h = max(1, height - chat_h)
    button_w = 3
    button_col = width - button_w - 2  # 오른쪽 `─┐` 두 칸을 남긴다
    return {
        "width": width,
        "height": height,
        "minimized": bool(minimized),
        "chat_h": chat_h,
        "vui_h": vui_h,
        "chat_top": vui_h,
        "button_row": vui_h,
        "button_col": button_col,
        "button_w": button_w,
        "button_label": NEXUS_RESTORE_BUTTON if minimized else NEXUS_MIN_BUTTON,
        "action": "restore" if minimized else "minimize",
    }


def nexus_chat_is_border_row(col, row, layout):
    """0-based (col, row)가 채팅창 맨 윗줄 경계선(드래그 히트박스)인지 판별한다.

    최소화 바에서는 드래그를 받지 않고, 오른쪽 `[_]`/`[□]` 버튼 3칸도 제외한다.
    """
    if not layout or layout.get("minimized") or layout.get("chat_h", 0) <= 1:
        return False
    row, col = int(row), int(col)
    if row != layout["chat_top"]:
        return False
    if not (0 <= col < layout["width"]):
        return False
    bcol = layout["button_col"]
    if bcol <= col < bcol + layout["button_w"]:
        return False
    return True


def nexus_chat_drag_height(row, layout):
    """드래그 중 포인터가 놓인 0-based 행을 채팅창 높이(줄)로 바꾼다."""
    view_h = int(layout["height"])
    return clamp_nexus_chat_height(view_h - int(row), view_h)


def nexus_click_action(x, y, width, height, minimized=False):
    """터미널 마우스 좌표(1-based x=열, y=행)가 버튼 위면 'minimize' 또는 'restore'."""
    lay = nexus_chat_layout(width, height, minimized)
    col, row = int(x) - 1, int(y) - 1
    if row == lay["button_row"] and lay["button_col"] <= col < lay["button_col"] + lay["button_w"]:
        return lay["action"]
    return None


def nexus_click_target(x, y, width, height, minimized=False):
    """Nexus 클릭 위치(1-based) → 'minimize'|'restore'|'chat'|'outside'."""
    lay = nexus_chat_layout(width, height, minimized)
    col, row = int(x) - 1, int(y) - 1
    if row == lay["button_row"] and lay["button_col"] <= col < lay["button_col"] + lay["button_w"]:
        return lay["action"]
    if lay["button_row"] <= row < lay["height"] and 0 <= col < lay["width"]:
        return "chat"
    return "outside"


def _orb_free_right_col(width, height):
    """VUI 오브가 칠 수 있는 가로 범위의 오른쪽 끝 다음 칸(0-based).

    render_screensaver_frame의 max_r·orb_r·유영 진폭 공식을 그대로 써서
    SYS 패널이 오브와 겹치지 않는 자리를 계산한다. 음성 레벨 1.0에서
    오브가 커지는 최대 배수(SS_ORB_LEVEL_SCALE_MAX)까지 포함한다.
    """
    width, height = _clamp_size(width, height)
    max_r = min((width / SS_ASPECT) * SS_ORB["max_r_w"], height * SS_ORB["max_r_h"])
    max_r *= SS_ORB_LEVEL_SCALE_MAX
    orb_r = (max_r * SS_ORB["ring_r"] + SS_ORB["ring_width"]
             + max_r * SS_ORB["wobble_scale"] * (SS_ORB["wobble1"] + SS_ORB["wobble2"]))
    center_x, center_y = (width - 1) / 2.0, (height - 1) / 2.0
    room_y = center_y - orb_r
    room_x = center_x / SS_ASPECT - orb_r
    amp = 0.0
    if room_y > 0 and room_x > 0:
        amp = min((width * SS_DRIFT["x_amp"]) / SS_ASPECT,
                  height * SS_DRIFT["y_amp"], room_x, room_y)
    right = center_x + amp * SS_ASPECT + orb_r * SS_ASPECT
    return int(math.ceil(right))


def nexus_sys_layout(width, height, minimized=False, sys_minimized=False, chat_height=None):
    """Nexus SYS 리소스 패널의 자리·크기·버튼 히트박스(0-based, 프레임 기준).

    render_nexus_frame과 마우스 히트박스가 이 함수 하나만 본다.
    - 넓은 화면(width >= 72)에서 VUI 오브 오른쪽에 자리가 있으면 상단 우측 박스(mode="wide").
    - 그 밖에는 채팅 패널 바로 위 1줄 컴팩트 바(mode="narrow").
    게이지·상세 정보는 박스 안쪽 폭에 맞춰 단계적으로 줄인다.
    """
    chat_lay = nexus_chat_layout(width, height, minimized, chat_height=chat_height)
    width, height = chat_lay["width"], chat_lay["height"]
    vui_h = chat_lay["vui_h"]
    sys_minimized = bool(sys_minimized)
    button_w = 3
    mode = "narrow"
    row, col, box_w, box_h = max(0, vui_h - 1), 0, width, 1
    bar_w, detail, show_uptime = 0, "none", False
    if width >= NEXUS_SYS_WIDE_MIN_WIDTH and vui_h >= 5:
        # VUI는 최소 높이(MIN_TERM_H)로 클램프돼 그려지므로 실제 그려지는 높이로 오브를 잰다
        orb_right = _orb_free_right_col(width, max(MIN_TERM_H, vui_h))
        free = width - orb_right
        if free >= NEXUS_SYS_MIN_BOX_W:
            mode = "wide"
            box_w = min(NEXUS_SYS_WIDE_BOX_W, free)
            col = width - box_w
            inner_w = box_w - 4
            if inner_w >= 34:
                bar_w, detail = 10, "full"
            elif inner_w >= 29:
                bar_w, detail = 10, "short"
            elif inner_w >= 20:
                bar_w, detail = 10, "none"
            elif inner_w >= 17:
                bar_w, detail = 6, "none"
            else:
                bar_w, detail = 0, "none"
            show_uptime = inner_w >= 11
            full_h = 2 + 3 + (1 if show_uptime else 0)
            top = 1 if vui_h >= 1 + full_h else 0
            if vui_h < top + full_h and show_uptime:
                show_uptime = False
                full_h = 5
                top = 1 if vui_h >= 1 + full_h else 0
            box_h = 1 if sys_minimized else full_h
            row = top
    inner_w = max(0, box_w - 4)
    button_col = col + box_w - button_w - 2  # 박스 오른쪽 `─┐` 두 칸을 남긴다
    return {
        "width": width,
        "height": height,
        "minimized": bool(minimized),
        "mode": mode,
        "row": row,
        "col": col,
        "w": box_w,
        "h": box_h,
        "inner_w": inner_w,
        "vui_h": vui_h,
        "bar_w": bar_w,
        "detail": detail,
        "show_uptime": bool(show_uptime),
        "button_row": row,
        "button_col": button_col,
        "button_w": button_w,
        "button_label": NEXUS_RESTORE_BUTTON if sys_minimized else NEXUS_MIN_BUTTON,
        "action": "restore" if sys_minimized else "minimize",
    }


def nexus_sys_click_action(x, y, width, height, minimized=False, sys_minimized=False, chat_height=None):
    """터미널 마우스 좌표(1-based)가 SYS 버튼 위면 'minimize' 또는 'restore', 아니면 None."""
    lay = nexus_sys_layout(width, height, minimized, sys_minimized, chat_height=chat_height)
    col, row = int(x) - 1, int(y) - 1
    if row == lay["button_row"] and lay["button_col"] <= col < lay["button_col"] + lay["button_w"]:
        return lay["action"]
    return None


NEXUS_SPECTRUM_MAX_WIDTH_RATIO = 1.0
NEXUS_SPECTRUM_MIN_WIDTH = 16
NEXUS_SPECTRUM_SAFE_LEFT_MIN = 8


def nexus_spectrum_layout(width, height, minimized=False, sys_info=None, sys_minimized=False,
                          chat_height=None):
    """Nexus 스펙트럼 애널라이저 자리(행·열). 오브 아래~채팅창 위 중앙이다.

    채팅 패널(vui_h행부터)과 겹치지 않고, VUI 힌트 줄(vui_h-1) 바로 위에 놓는다.
    SYS 패널과 같은 행이면 SYS 왼쪽 빈 곳으로 줄여 밀고, 자리가 없으면 None.
    """
    lay = nexus_chat_layout(width, height, minimized, chat_height=chat_height)
    w, vui_h = lay["width"], lay["vui_h"]
    if vui_h < 6 or w < 8:
        return None
    spec_h = 2 if vui_h >= 12 else 1
    bottom_row = vui_h - 2  # 힌트 줄(vui_h-1) 바로 위
    rows = [r for r in range(bottom_row - spec_h + 1, bottom_row + 1) if r >= 1]  # 시계 줄(0) 회피
    if not rows:
        return None
    spec_h = len(rows)
    spec_w = min(w - 2, max(NEXUS_SPECTRUM_MIN_WIDTH, int(w * NEXUS_SPECTRUM_MAX_WIDTH_RATIO)))
    spec_w = max(1, min(spec_w, w))
    area_left, area_right = 0, w  # [left, right)
    if sys_info is not None or sys_minimized:
        slay = nexus_sys_layout(width, height, minimized, sys_minimized, chat_height=chat_height)
        sys_rows = range(slay["row"], slay["row"] + slay["h"])
        if any(r in sys_rows for r in rows):
            # 넓은 SYS 박스는 오른쪽 정렬이다. 그 왼쪽 빈 곳만 쓴다.
            area_right = slay["col"]
            if area_right < NEXUS_SPECTRUM_SAFE_LEFT_MIN:
                return None
    avail_w = area_right - area_left
    spec_w = min(spec_w, avail_w)
    if spec_w < 8:
        return None
    col = area_left + max(0, (avail_w - spec_w) // 2)
    return {"rows": rows, "row": rows[0], "height": spec_h, "col": col,
            "width": spec_w}


NEXUS_CAPTION_MIN_WIDTH = 12


def nexus_caption_layout(width, height, minimized=False, sys_info=None, sys_minimized=False,
                         chat_height=None):
    """Nexus 캡션 줄 자리(행·열·폭). 스펙트럼 바로 위, 스펙트럼이 없으면 힌트 줄 바로 위다.

    시계(0행)·진단(1행)·스펙트럼·힌트 줄과 겹치지 않게 잡고, SYS 패널과 같은 행이면
    SYS 왼쪽 빈 곳만 쓴다. 자리가 없으면 None.
    """
    lay = nexus_chat_layout(width, height, minimized, chat_height=chat_height)
    w, vui_h = lay["width"], lay["vui_h"]
    if vui_h < 5 or w < NEXUS_CAPTION_MIN_WIDTH:
        return None
    spec_lay = nexus_spectrum_layout(width, height, minimized=minimized, sys_info=sys_info,
                                     sys_minimized=sys_minimized, chat_height=chat_height)
    spec_top = spec_lay["row"] if spec_lay is not None else vui_h - 1
    row = min(vui_h - 2, spec_top - 1)
    cap_w = w
    if sys_info is not None or sys_minimized:
        slay = nexus_sys_layout(width, height, minimized, sys_minimized, chat_height=chat_height)
        if slay["row"] <= row < slay["row"] + slay["h"] and slay["col"] > 0:
            cap_w = slay["col"]
    if row < 2 or cap_w < NEXUS_CAPTION_MIN_WIDTH:
        return None
    return {"row": row, "col": 0, "width": cap_w}


def _nexus_sys_title_parts(w, label):
    """SYS 제목줄을 (앞부분+채움, 버튼 라벨, 끝 `─┐`)로 나눈다. 각각 폭을 맞춘다."""
    prefix = "┌─" + NEXUS_SYS_TITLE
    button_col = w - 5  # 버튼 3칸 + `─┐` 2칸
    fill = max(0, button_col - _disp_width(prefix))
    return prefix + "─" * fill, label, "─┐"


def _nexus_fmt_pct(pct):
    if pct is None:
        return "--%"
    try:
        return f"{int(round(float(pct)))}%"
    except (TypeError, ValueError):
        return "--%"


def _nexus_fmt_gb_pair(used, total):
    """RAM 용량 → '11.4/16.0G' (값이 없으면 None)."""
    if used is None or total is None:
        return None
    try:
        u, t = float(used), float(total)
    except (TypeError, ValueError):
        return None
    return f"{u:.1f}/{t:.1f}G"


def _nexus_fmt_disk_pair(used, total):
    """디스크 용량 → '190/500G' (작은 값은 소수 첫째 자리까지)."""
    if used is None or total is None:
        return None
    try:
        u, t = float(used), float(total)
    except (TypeError, ValueError):
        return None
    if u >= 100 and t >= 100:
        return f"{u:.0f}/{t:.0f}G"
    return f"{u:.1f}/{t:.1f}G"


def _nexus_fmt_uptime(seconds):
    if seconds is None:
        return "--"
    try:
        s = max(0, int(seconds))
    except (TypeError, ValueError):
        return "--"
    days, rem = divmod(s, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours:02d}h"
    if hours > 0:
        return f"{hours}h {minutes:02d}m"
    return f"{minutes}m {secs:02d}s"


def _nexus_sys_rgb(pct, pal):
    try:
        v = float(pct)
    except (TypeError, ValueError):
        return pal["off"]
    if v >= NEXUS_SYS_CRIT_PCT:
        return pal["down"]
    if v >= NEXUS_SYS_WARN_PCT:
        return pal["warn"]
    return pal["ok"]


def _nexus_sys_gauge(pct, width, color_on, rgb, empty_rgb):
    width = max(0, int(width))
    try:
        ratio = max(0.0, min(1.0, float(pct) / 100.0)) if pct is not None else 0.0
    except (TypeError, ValueError):
        ratio = 0.0
    filled = max(0, min(width, int(round(ratio * width))))
    on = _c("█" * filled, _fg_code(rgb), color_on) if filled else ""
    off = _c("░" * (width - filled), _fg_code(empty_rgb), color_on) if width - filled else ""
    return on + off


def _nexus_sys_metric(label, pct, detail, bar_w, color_on, pal):
    """한 줄 내용: 게이지가 있으면 `CPU  [████░░░░] 42% (11.4/16.0G)`, 없으면 `CPU 42%`."""
    rgb = _nexus_sys_rgb(pct, pal)
    dim = _fg_code(pal["text_dim"])
    pct_txt = _c(_nexus_fmt_pct(pct), _fg_code(rgb, True), color_on)
    if bar_w:
        bar = _nexus_sys_gauge(pct, bar_w, color_on, rgb, pal["off"])
        label_txt = f"{label:<4}"
        text = _c(label_txt, dim, color_on) + " " + bar + " " + pct_txt
    else:
        text = _c(label, dim, color_on) + " " + pct_txt
    if detail:
        text += " " + _c(detail, dim, color_on)
    return text


def _nexus_sys_content_lines(sys_info, lay, pal, color_on):
    info = sys_info or {}
    inner_w = lay["inner_w"]
    bar_w = lay["bar_w"]
    detail_mode = lay["detail"]

    def detail_text(used_key, total_key, disk=False):
        if detail_mode == "none":
            return ""
        used, total = info.get(used_key), info.get(total_key)
        pair = (_nexus_fmt_disk_pair(used, total) if disk
                else _nexus_fmt_gb_pair(used, total))
        if pair is None:
            return ""
        return f"({pair})" if detail_mode == "full" else pair

    rows = [
        _nexus_sys_metric("CPU", info.get("cpu_pct"), "", bar_w, color_on, pal),
        _nexus_sys_metric("RAM", info.get("ram_pct"),
                          detail_text("ram_used_gb", "ram_total_gb"), bar_w, color_on, pal),
        _nexus_sys_metric("DISK", info.get("disk_pct"),
                          detail_text("disk_used_gb", "disk_total_gb", disk=True),
                          bar_w, color_on, pal),
    ]
    if lay["show_uptime"]:
        dim = _fg_code(pal["text_dim"])
        up_label = f"{'UP':<4}"
        up_txt = _c(_nexus_fmt_uptime(info.get("uptime_s")), _fg_code(pal["text"], True), color_on)
        rows.append(_c(up_label, dim, color_on) + " " + up_txt)
    return [_clip(row, inner_w) for row in rows]


def _nexus_sys_compact_parts(sys_info, color_on, pal):
    info = sys_info or {}
    dim = _fg_code(pal["text_dim"])
    parts = []
    for label, key in (("CPU", "cpu_pct"), ("RAM", "ram_pct"), ("DISK", "disk_pct")):
        pct = info.get(key)
        parts.append(f"{_c(label, dim, color_on)} "
                     f"{_c(_nexus_fmt_pct(pct), _fg_code(_nexus_sys_rgb(pct, pal), True), color_on)}")
    return parts


def _nexus_sys_narrow_line(sys_info, w, label, color_on, pal):
    """좁은 화면용 1줄 컴팩트 바: `┌─ SYS ─ CPU 42% RAM 71% DISK 38% ──[_]─┐`."""
    border = _fg_code(pal["border_bright"])
    prefix_plain = "┌─" + NEXUS_SYS_TITLE + "─ "
    # 값 뒤 공백 1칸 + 채움 `─` 최소 1칸 + 버튼 3칸 + `─┐` 2칸을 남긴다
    max_content = max(0, w - _disp_width(prefix_plain) - 1 - 3 - 2 - 1)
    parts = _nexus_sys_compact_parts(sys_info, color_on, pal)
    chosen = ""
    for sep in (" · ", " "):
        for keep in (3, 2, 1):
            cand = sep.join(parts[:keep])
            if _disp_width(cand) <= max_content:
                chosen = cand
                break
        if chosen:
            break
    if not chosen:
        chosen = _clip(parts[0], max_content)
    fill = max(0, w - _disp_width(prefix_plain) - _disp_width(chosen) - 1 - 3 - 2)
    return (_c(prefix_plain, border, color_on) + chosen + " "
            + _c("─" * fill, border, color_on)
            + _c(label, "1;" + border, color_on) + _c("─┐", border, color_on))


def _nexus_sys_box_lines(sys_info, lay, pal, color_on, sys_minimized):
    """SYS 패널을 그린 각 줄(ANSI 포함 가능). 모든 줄의 표시 폭은 lay['w']와 같다."""
    w = lay["w"]
    border = _fg_code(pal["border_bright"])
    head_l, label, head_r = _nexus_sys_title_parts(w, lay["button_label"])
    title = (_c(head_l, border, color_on) + _c(label, "1;" + border, color_on)
             + _c(head_r, border, color_on))
    if lay["mode"] == "narrow":
        if sys_minimized:
            return [title]
        return [_nexus_sys_narrow_line(sys_info, w, lay["button_label"], color_on, pal)]
    if sys_minimized:
        return [title]
    inner_w = lay["inner_w"]
    lines = [title]
    for content in _nexus_sys_content_lines(sys_info, lay, pal, color_on):
        lines.append(_c("│", border, color_on) + " "
                     + _pad(_clip(content, inner_w), inner_w) + " "
                     + _c("│", border, color_on))
    lines.append(_c("└" + "─" * max(0, w - 2) + "┘", border, color_on))
    return lines


def _overlay_ansi(line, start_col, width, insert):
    """ANSI 한 줄의 [start_col, start_col+width) 칸을 insert 문자열로 교체한다."""
    out = []
    cur = 0
    i = 0
    done = False
    end_col = start_col + width
    n = len(line)
    while i < n:
        m = ANSI_RE.match(line, i)
        if m:
            if cur >= end_col and not done:
                out.append(insert)
                done = True
            if not (start_col <= cur < end_col):
                out.append(m.group(0))
            i = m.end()
            continue
        ch = line[i]
        cw = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if cur >= end_col and not done:
            out.append(insert)
            done = True
        if cur < start_col or cur >= end_col:
            out.append(ch)
        cur += cw
        i += 1
    if not done:
        out.append(insert)
    return "".join(out)


def nexus_apply_input(key, minimized, focused, width, height, mx=0, my=0):
    """Nexus 입력 하나에 대한 (minimized, focused) 전이.

    이제 접힘은 포커스에 연동된다: 포커스가 있으면 펼침, 없으면 1줄 바로 접힘.
    - Tab: 포커스/접힘 토글.
    - click: [_]→접힘+블러, [□]/접힌 1줄 바→펼침+포커스,
             채팅창 내부→포커스, 그 외(VUI)→블러+1줄 바 접힘.
    """
    eff_min = bool(minimized) or not bool(focused)
    if key == "tab":
        if eff_min:
            return False, True
        return True, False
    if key == "click":
        target = nexus_click_target(mx, my, width, height, eff_min)
        if target == "minimize":
            return True, False
        if target in ("restore", "chat"):
            return False, True
        return True, False
    return eff_min, bool(focused) and not eff_min


def nexus_theme_command(text):
    """`/theme [이름]` 슬래시 명령을 (action, theme)로 해석한다.

    ('list', None)이면 목록만, ('set', 이름)이면 전환 요청. 테마 명령이 아니면 None.
    """
    parts = str(text or "").strip().split()
    if not parts or parts[0].lower() not in NEXUS_THEME_COMMANDS:
        return None
    if len(parts) == 1:
        return ("list", None)
    return ("set", parts[1].strip().lower())


def nexus_height_command(text):
    """`/height <N>`·`/높이 <N>`·`/height auto`·`/height reset`을 ("height", 값)로 해석한다.

    값은 N(정수) | None(auto/reset) | "invalid"(인자 없음·숫자 아님). 높이 명령이 아니면 None.
    """
    parts = str(text or "").strip().split()
    if not parts or parts[0].lower() not in NEXUS_HEIGHT_COMMANDS:
        return None
    arg = parts[1].strip().lower() if len(parts) > 1 else ""
    if arg in ("auto", "reset"):
        return ("height", None)
    if not arg:
        return ("height", "invalid")
    try:
        value = int(arg)
    except ValueError:
        return ("height", "invalid")
    if value < NEXUS_CHAT_MIN_HEIGHT:
        return ("height", "invalid")
    return ("height", value)


def nexus_chat_command(text):
    """채팅 입력이 슬래시 명령이면 'monitor'|'rain'|'repo_size'|'theme'|'sys'|'height', 아니면 None."""
    cmd = (text or "").strip().lower()
    if cmd in NEXUS_MONITOR_COMMANDS:
        return "monitor"
    if cmd in NEXUS_RAIN_COMMANDS:
        return "rain"
    if cmd in NEXUS_REPO_COMMANDS:
        return "repo_size"
    if cmd in NEXUS_SYS_COMMANDS:
        return "sys"
    if nexus_theme_command(text) is not None:
        return "theme"
    if nexus_height_command(text) is not None:
        return "height"
    return None


def nexus_handle_key(key, chat_input, minimized, focused, width, height, mx=0, my=0,
                     sys_minimized=False, chat_height=None):
    """Nexus 키 입력 하나를 처리한 결과(상태 전이·명령·추가할 로그)를 돌려준다.

    포커스가 있으면 타이핑·백스페이스·Enter(채팅/슬래시 명령)를,
    포커스가 없으면(최소화 포함) 단축키 m(모니터 화면)·r(코드레인 토글)만 받는다.
    슬래시 명령 /storage·/용량(및 하위 호환 /repo·/disk·/디스크)은 command="repo_size"(저장소 용량 화면)를,
    /sys·/리소스는 command="sys"(SYS 리소스 패널 접기/펼치기)를 돌려준다.
    SYS 패널 [_]/[□] 클릭은 sys_minimized를 뒤집는다.
    """
    eff_min = bool(minimized) or not bool(focused)
    eff_focused = bool(focused) and not eff_min
    res = {"chat_input": chat_input, "append": [], "minimized": eff_min,
           "focused": eff_focused, "sys_minimized": sys_minimized, "command": None}
    if key == "esc":
        res["command"] = "exit"
    elif key == "click":
        sys_action = nexus_sys_click_action(mx, my, width, height, eff_min, sys_minimized,
                                            chat_height=chat_height)
        if sys_action:
            res["sys_minimized"] = sys_action == "minimize"
        else:
            res["minimized"], res["focused"] = nexus_apply_input(
                key, eff_min, eff_focused, width, height, mx, my)
    elif key == "tab":
        res["minimized"], res["focused"] = nexus_apply_input(
            key, eff_min, eff_focused, width, height, mx, my)
    elif not eff_focused:
        if normalize_hotkey(key) == "m":
            res["command"] = "monitor"
        elif normalize_hotkey(key) == "r":
            res["command"] = "rain"
        elif key in ("enter", "/"):
            # 1줄 바에서도 Enter·/ 로 채팅 포커스를 잡으면 자동으로 펼쳐진다
            res["minimized"], res["focused"] = False, True
            if key == "/":
                res["chat_input"] = chat_input + "/"
    elif key == "enter":
        text = chat_input.strip()
        if text:
            cmd = nexus_chat_command(text)
            if cmd:
                res["chat_input"] = ""
                res["command"] = cmd
                if cmd == "theme":
                    action, arg = nexus_theme_command(text)
                    res["theme_action"] = action
                    res["theme"] = arg
                elif cmd == "height":
                    res["height"] = nexus_height_command(text)[1]
            else:
                res["append"] = ["silent> " + text]
                res["chat_input"] = ""
                res["send"] = text
    elif key == "backspace":
        res["chat_input"] = chat_input[:-1]
    elif len(key) == 1 and key.isprintable():
        res["chat_input"] = chat_input + key
    return res


def _nexus_title_parts(lay, minimized, tag=""):
    """제목줄을 (앞부분+채움, 버튼 라벨, 끝 `─┐`)로 나눈다. 각각 폭을 맞춘다."""
    max_title_w = lay["button_col"] - 2  # `┌─` 두 칸
    # codec 테마처럼 헤더 태그가 있는 테마는 제목에 무전 주파수 꼬리를 붙인다
    tagged = (NEXUS_CHAT_TITLE.rstrip() + f" · {tag} ") if tag else NEXUS_CHAT_TITLE
    candidates = ([NEXUS_CHAT_TITLE_MIN_HINT, NEXUS_CHAT_TITLE_MIN] if minimized else []) + [tagged, NEXUS_CHAT_TITLE]
    title = NEXUS_CHAT_TITLE
    for cand in candidates:
        if _disp_width(cand) <= max_title_w:
            title = cand
            break
    prefix = "┌─" + title
    fill = "─" * max(0, lay["button_col"] - _disp_width(prefix))
    return prefix + fill, lay["button_label"], "─┐"


def render_nexus_frame(width=78, height=24, frame_no=0, names=None, color=None,
                       voice_state="PROCESSING", show_orb=True, show_rain=True, fps=None,
                       chat_log=None, chat_input="", minimized=False, focused=True,
                       version=None, art_lines=None, theme=None,
                       sys_info=None, sys_minimized=False, chat_height=None,
                       voice_level=None, voice_bands=None):
    """Nexus: 위쪽 VUI(오브+코드레인), 아래쪽 채팅 패널(완전한 박스 프레임).

    minimized=True면 채팅 패널이 복원 버튼([□])이 있는 제목줄 한 줄로 접히고
    VUI가 그만큼 화면을 채운다. focused=False면 입력 커서를 숨기고
    포커스·모니터 단축키 힌트를 입력줄 오른쪽에 보여 준다.
    sys_info(dict)가 있으면 SYS 리소스 패널을 겹쳐 그린다. 넓은 화면은 VUI 오른쪽 위,
    좁은 화면은 채팅 패널 바로 위 1줄 컴팩트 바다. sys_minimized=True면 제목줄만 남긴다.
    chat_height가 있으면 clamp_nexus_chat_height로 클램프한 높이를 쓴다(None=자동).
    voice_level/voice_bands(0.0~1.0)가 없으면 core.resolve_voice_energy()로 상태·프레임
    기반 값을 구해 오브 밝기·크기와 오브 아래 스펙트럼 애널라이저에 쓴다.
    """
    pal = _theme_palette(theme)
    color_on = _use_color(color)
    # 채팅 입력 포커스가 있을 때만 펼쳐진다. 포커스가 없으면 1줄 바로 자동 접힘.
    focused = bool(focused)
    minimized = bool(minimized) or not focused
    orb_arg = None  # voice_level을 넘기지 않는 기존 호출은 오브를 기존 그대로 그린다
    if voice_level is None:
        if voice_bands:
            resolved_bands = list(voice_bands)
        else:
            _level, resolved_bands, _src = core.resolve_voice_energy(voice_state, frame_no)
    else:
        try:
            orb_level = max(0.0, min(1.0, float(voice_level)))
        except (TypeError, ValueError):
            orb_level = 0.0
        orb_arg = orb_level
        if voice_bands:
            resolved_bands = list(voice_bands)
        else:
            n = 16
            resolved_bands = [
                max(0.0, min(1.0, orb_level * (0.45 + 0.55 * math.sin(math.pi * i / (n - 1)))))
                for i in range(n)
            ]
    lay = nexus_chat_layout(width, height, minimized, chat_height=chat_height)
    width, height = lay["width"], lay["height"]
    chat_h, vui_h = lay["chat_h"], lay["vui_h"]
    top = render_screensaver_frame(width=width, height=vui_h, frame_no=frame_no,
                                   names=names, color=color, voice_state=voice_state,
                                   show_orb=show_orb, show_rain=show_rain, fps=fps, version=version,
                                   art_lines=art_lines, theme=pal, voice_level=orb_arg)
    # VUI 최소 높이(12)보다 낮은 터미널에서도 채팅 바가 잘리지 않게 줄 수를 맞춘다
    top_lines = top.split("\n")[:vui_h]
    if top_lines:
        diag = _clip(core.voice_diagnostics_line(), max(0, width - 2))
        if diag:
            r = 1 if len(top_lines) > 2 else 0
            top_lines[r] = _overlay_ansi(top_lines[r], 1, _disp_width(diag), diag)
    if sys_info is not None or sys_minimized:
        slay = nexus_sys_layout(width, height, minimized=minimized, sys_minimized=sys_minimized,
                                chat_height=chat_height)
        box_lines = _nexus_sys_box_lines(sys_info, slay, pal, color_on, bool(sys_minimized))
        for idx, box_line in enumerate(box_lines):
            r = slay["row"] + idx
            if 0 <= r < len(top_lines):
                base = top_lines[r]
                if _disp_width(base) < slay["col"] + slay["w"]:
                    base += " " * (slay["col"] + slay["w"] - _disp_width(base))
                top_lines[r] = _overlay_ansi(base, slay["col"], slay["w"], box_line)
    # 오브 아래 ~ 채팅창 위 중앙에 스펙트럼 애널라이저(높이 부족 시 1줄·생략)
    spec_lay = nexus_spectrum_layout(width, height, minimized=minimized,
                                     sys_info=sys_info, sys_minimized=sys_minimized,
                                     chat_height=chat_height)
    spec_out = ""
    if spec_lay is not None and resolved_bands:
        spec_out = render_spectrum_bars(resolved_bands, spec_lay["width"],
                                        height=spec_lay["height"], palette=pal,
                                        rainbow=bool(pal.get("spectrumRainbow", True)))
    if spec_out:
        spec_lines = spec_out.split("\n")
        for idx, spec_row in enumerate(spec_lay["rows"]):
            if idx >= len(spec_lines) or not (0 <= spec_row < len(top_lines)):
                continue
            line = spec_lines[idx]
            if not color_on:
                line = ANSI_RE.sub("", line)
            pad = max(0, spec_lay["width"] - _disp_width(line))
            line = line + " " * pad
            base = top_lines[spec_row]
            need = spec_lay["col"] + spec_lay["width"]
            if _disp_width(base) < need:
                base += " " * (need - _disp_width(base))
            top_lines[spec_row] = _overlay_ansi(base, spec_lay["col"], spec_lay["width"], line)
    # 캡션은 스펙트럼·SYS 위에 마지막으로 얹어 다른 오버레이에 지워지지 않게 한다
    caption = core.voice_caption()
    cap_lay = nexus_caption_layout(width, height, minimized=minimized, sys_info=sys_info,
                                   sys_minimized=sys_minimized, chat_height=chat_height)
    if caption and cap_lay is not None:
        cap = _clip(caption, max(0, cap_lay["width"] - 4))
        if cap:
            col = cap_lay["col"] + max(1, (cap_lay["width"] - _disp_width(cap)) // 2)
            r = cap_lay["row"]
            if 0 <= r < len(top_lines):
                top_lines[r] = _overlay_ansi(top_lines[r], col, _disp_width(cap), cap)
    top = "\n".join(top_lines)
    inner = width - 2
    border = _fg_code(pal["border_bright"])  # 테마 경계색 (crt-green: 오브 몸통과 동일)
    head_l, label, head_r = _nexus_title_parts(lay, minimized, pal.get("headerTag") or "")
    title_colored = (_c(head_l, border, color_on)
                     + _c(label, "1;" + border, color_on)
                     + _c(head_r, border, color_on))
    if minimized:
        return top + "\n" + title_colored
    lines = [head_l + label + head_r]
    log = list(chat_log or [])
    body_h = chat_h - 3
    for entry in log[-body_h:]:
        lines.append("│" + _pad(_clip(entry, inner), inner) + "│")
    while len(lines) < chat_h - 2:
        lines.append("│" + " " * inner + "│")
    cursor = "_" if (frame_no // 10) % 2 == 0 else " "  # 20fps 기준 0.5초 깜빡임
    lines.append("│" + _pad(_clip("silent> " + chat_input + cursor, inner), inner) + "│")
    if not focused:
        left = "silent> " + chat_input
        gap = inner - _disp_width(left) - _disp_width(NEXUS_BLUR_HINT)
        plain_input = left + (" " * gap + NEXUS_BLUR_HINT if gap >= 1 else "")
        lines[-1] = "│" + _pad(_clip(plain_input, inner), inner) + "│"
    lines.append("└" + "─" * inner + "┘")
    colored = []
    for idx, ln in enumerate(lines[:chat_h]):
        if idx == 0:
            colored.append(title_colored)
        elif ln.startswith(("┌", "└")):
            colored.append(_c(ln, border, color_on))
        elif ln.startswith("│") and ln.endswith("│"):
            colored.append(_c("│", border, color_on) + ln[1:-1] + _c("│", border, color_on))
        else:
            colored.append(ln)
    chat = "\n".join(colored)
    return top + "\n" + chat


def render_voice_frame(
    width=78,
    height=24,
    frame_no=0,
    state="PROCESSING",
    app_name=None,
    color=None,
    fps=None,
    theme=None,
):
    """Render a neural voice HUD using pure ASCII + ANSI RGB."""
    pal = _theme_palette(theme)
    color_on = _use_color(color)
    width, height = _clamp_size(width, height)
    title = " · ".join(list((app_name or core.APP_NAME).upper()))
    cx = width / 2.0
    cy = (height - 6) / 2.0 + 1.5
    aspect = SS_ASPECT  # terminal chars are taller than wide

    speed = SS_SPEED.get(state, VOICE_SPEED_DEFAULT)
    pulse_amp = VOICE_PULSE_AMP.get(state, VOICE_PULSE_AMP["default"])
    pulse = 1.0 + pulse_amp * math.sin(frame_no * speed)
    t = frame_no * speed

    # Palette shifts subtly by state while staying in the glowing red-amber neural aesthetic
    palette = pal["voice_states"].get(state) or pal["voice_states"]["default"]
    core_rgb, mid_rgb, ring_rgb = palette["core"], palette["mid"], palette["ring"]

    canvas = [[" " for _ in range(width)] for _ in range(max(4, height - 5))]
    orb_h = len(canvas)
    max_r = min((width / aspect) * VOICE_ORB["max_r_w"], orb_h * VOICE_ORB["max_r_h"])
    outer_r = max_r * VOICE_ORB["outer_r"]
    inner_r = max_r * VOICE_ORB["inner_r"]
    core_r = max_r * VOICE_ORB["core_r"] * pulse

    for y in range(orb_h):
        for x in range(width):
            dx = (x - cx) / aspect
            dy = y - cy
            dist = math.hypot(dx, dy)
            ang = math.atan2(dy, dx)

            # Organic swirling neural core using layered trigonometric waves
            wobble = (
                VOICE_FORMULA["wobble1"] * math.sin(ang * VOICE_FORMULA["wobble_ang1"] + t * VOICE_FORMULA["wobble_t1"])
                + VOICE_FORMULA["wobble2"] * math.cos(ang * VOICE_FORMULA["wobble_ang2"] - t * VOICE_FORMULA["wobble_t2"])
                + VOICE_FORMULA["wobble3"] * math.sin(dist * VOICE_FORMULA["wobble_dist"] - t * VOICE_FORMULA["wobble_t3"])
            )
            eff_r = dist - wobble * (max_r * VOICE_ORB["wobble_scale"])

            if eff_r < core_r * VOICE_ORB["core_inner"]:
                ch = SS_GLYPHS["core_a"] if (x + y + frame_no) % 2 == 0 else SS_GLYPHS["core_b"]
                canvas[y][x] = _rgb(ch, *core_rgb, color_on, bold=True)
            elif eff_r < core_r * VOICE_ORB["core_mid"]:
                shade = math.sin(ang * VOICE_FORMULA["shade_ang"] + dist * VOICE_FORMULA["shade_dist"] - t * VOICE_FORMULA["shade_t"])
                ch = (SS_GLYPHS["body_hi"] if shade > VOICE_FORMULA["shade_hi"]
                      else (SS_GLYPHS["body_mid"] if shade > VOICE_FORMULA["shade_lo"] else SS_GLYPHS["body_lo"]))
                canvas[y][x] = _rgb(ch, *mid_rgb, color_on, bold=shade > VOICE_FORMULA["shade_bold"])
            elif eff_r < core_r * VOICE_ORB["core_outer"]:
                ch = "." if (math.sin(ang * VOICE_FORMULA["speckle_ang"] + t * VOICE_FORMULA["speckle_t"]) > VOICE_FORMULA["speckle_min"]) else ":"
                canvas[y][x] = _rgb(ch, *ring_rgb, color_on)
            elif abs(dist - inner_r) < VOICE_ORB["inner_width"]:
                tick = math.sin(ang * VOICE_FORMULA["tick_ang"] + t * VOICE_FORMULA["tick_t"])
                ch = "-" if abs(dy) < abs(dx) * 0.5 else "|"
                if tick > VOICE_FORMULA["tick_hi"]:
                    canvas[y][x] = _rgb("+", *mid_rgb, color_on)
                elif tick > VOICE_FORMULA["tick_lo"]:
                    canvas[y][x] = _rgb(ch, *ring_rgb, color_on)
            elif abs(dist - outer_r) < VOICE_ORB["outer_width"]:
                # 4 cardinal compass ticks + fine outer ring
                if abs(dx) < VOICE_FORMULA["cross_dx"] or abs(dy) < VOICE_FORMULA["cross_dy"]:
                    canvas[y][x] = _rgb(SS_GLYPHS["ring_cross"], *mid_rgb, color_on, bold=True)
                elif (int((ang + math.pi) * VOICE_FORMULA["ring_segments"]) + frame_no // 2) % 3 != 0:
                    canvas[y][x] = _rgb(SS_GLYPHS["ring_dot"], *ring_rgb, color_on)

    # Top HUD title line
    header_plain = _overlay_right("  " + _clip(title, max(8, width - 2)), _fps_tag(fps), width)
    header = _rgb(header_plain, *pal["voice_header"], color_on, bold=True)
    sub = f"  {_rgb(_clip(VOICE_SUBTITLE, max(8, width - 2)), *pal['voice_sub'], color_on)}"
    lines = [header, sub]
    for row in canvas:
        lines.append("".join(row))

    # State indicator
    st_text = _clip(f"● {state}", width)
    st_pad = max(0, (width - _disp_width(st_text)) // 2)
    lines.append((" " * st_pad) + _rgb(st_text, *palette["dot"], color_on, bold=True))

    # Bottom command/keybar
    footer = _clip(VOICE_FOOTER, width)
    f_pad = max(0, (width - _disp_width(footer)) // 2)
    lines.append((" " * f_pad) + _rgb(footer, *pal["voice_footer"], color_on))
    return "\n".join(lines)


def _format_fkey_bar(items, inner_w, color_on, palette=None):
    pal = _theme_palette(palette)
    parts = []
    for key, label in items:
        if color_on:
            k_s = f"\x1b[{_bg_fg_code(pal['key_bg'], pal['key_fg'], True)}m {key} \x1b[0m"
            l_s = f"\x1b[{_bg_fg_code(pal['label_bg'], pal['label_fg'])}m {label} \x1b[0m"
            parts.append(k_s + l_s)
        else:
            parts.append(f"[{key}] {label}")
    sep = "" if color_on else " "
    bar = sep.join(parts)
    if color_on:
        pad = max(0, inner_w - _disp_width(bar))
        return bar + f"\x1b[{_bg_code(pal['label_bg'])}m{' ' * pad}\x1b[0m"
    return _pad(bar, inner_w)


def _box_titled_rule(left, right, left_text, right_text, inner_w, color_on, border_code):
    """위·아래 테두리 한 줄에 제목/상태 텍스트를 넣어 정확히 inner_w+4칸으로 닫는다."""
    parts_total = inner_w + 2
    left_text = str(left_text or "")
    right_text = str(right_text or "")
    right_seg = f" {right_text} ─" if right_text else "─"
    if _disp_width(right_seg) > max(1, parts_total - 1):
        keep = max(0, parts_total - 2)
        right_seg = (_clip(" " + right_text, keep) if keep > 0 else "") + "─"
    left_seg = f"─ {left_text} " if left_text else "─"
    fill = parts_total - _disp_width(left_seg) - _disp_width(right_seg)
    if fill < 1:
        keep = max(1, parts_total - _disp_width(right_seg) - 1)
        left_seg = _clip(left_seg, keep) or "─"
        fill = max(0, parts_total - _disp_width(left_seg) - _disp_width(right_seg))
    if _disp_width(left_seg) + fill + _disp_width(right_seg) > parts_total:
        fill = max(0, parts_total - _disp_width(left_seg) - _disp_width(right_seg))
    rule = left + left_seg + ("─" * fill) + right_seg + right
    return _c(rule, border_code, color_on)


def _loading_pulse_wave(frame_no):
    """프레임 번호에 따른 0.0~1.0 사인파(하트비트처럼 부드러운 밝기 변화)."""
    try:
        f = float(frame_no)
    except (TypeError, ValueError):
        f = 0.0
    phase = (f % float(LOADING_PULSE_FRAMES)) / float(LOADING_PULSE_FRAMES)
    return 0.5 + 0.5 * math.sin(2.0 * math.pi * phase)


def _loading_word_rgb(pal, frame_no):
    """LOADING 문자열의 현재 프레임 색. 제한 팔레트는 팔레트 내 단계 전환."""
    wave = _loading_pulse_wave(frame_no)
    if pal.get("restrictedPalette") or pal.get("bannerStyle") == "steps":
        shades = [c for c in (pal.get("off"), pal.get("hint"), pal.get("text_bright")) if c]
        if not shades:
            return (255, 255, 255)
        idx = min(len(shades) - 1, int(wave * len(shades)))
        return shades[idx]
    stops = pal.get("banner") or []
    base = stops[2] if len(stops) > 2 else (pal.get("orb_body") or pal.get("ok") or (96, 255, 144))
    return _scale_rgb(base, 0.35 + 0.65 * wave)


def render_loading_frame(width=78, height=24, frame_no=0, color=None, theme=None, spinner_frame=None):
    """로딩 전용 중앙 화면: SILENT 배너 + 스피너 + 하트비트 LOADING.

    평소 Monitor 화면에는 배너를 두지 않고, 로딩 중에만 이 화면을 보여 준다.
    frame_no가 바뀌면 LOADING 밝기가 사인파(0.35~1.0)로 부드럽게 오르내린다.
    """
    pal = _theme_palette(theme)
    color_on = _use_color(color)
    try:
        w, h = _clamp_size(width, height)
    except (TypeError, ValueError):
        w, h = MIN_TERM_W, MIN_TERM_H
    spin_i = frame_no if spinner_frame is None else spinner_frame
    try:
        spin_i = int(spin_i)
    except (TypeError, ValueError):
        spin_i = 0
    spin = SPINNER_FRAMES[spin_i % len(SPINNER_FRAMES)]
    banner = list(COMPACT_BANNER)
    banner_w = max(_disp_width(b) for b in banner)
    use_banner = (w >= banner_w + 2) and (h >= len(banner) + 3)
    banner_lines = []
    if use_banner:
        for i, ln in enumerate(banner):
            colored = _gradient_line(ln, i, len(banner), color_on, stops=pal["banner"],
                                     discrete=(pal.get("bannerStyle") == "steps"))
            pad = max(0, (w - _disp_width(ln)) // 2)
            rendered = _truncate_ansi(" " * pad + colored, w)
            rendered += " " * max(0, w - _disp_width(rendered))
            banner_lines.append(rendered)
    else:
        logo = "SILENT"
        logo_line = _c(logo, _fg_code(pal.get("accent") or pal["ok"], True), color_on)
        pad = max(0, (w - _disp_width(logo)) // 2)
        rendered = _truncate_ansi(" " * pad + logo_line, w)
        rendered += " " * max(0, w - _disp_width(rendered))
        banner_lines.append(rendered)
    word_plain = f"{spin} LOADING"
    if color_on:
        word_line = (_c(spin, _fg_code(pal.get("accent") or pal["ok"], True), color_on)
                     + " "
                     + _c("LOADING", _fg_code(_loading_word_rgb(pal, frame_no), True), color_on))
    else:
        word_line = word_plain
    pad = max(0, (w - _disp_width(word_plain)) // 2)
    word_line = _truncate_ansi(" " * pad + word_line, w)
    word_line += " " * max(0, w - _disp_width(word_line))
    block = banner_lines + [word_line]
    top = max(0, (h - len(block)) // 2)
    lines = [""] * top + block
    while len(lines) < h:
        lines.append("")
    return "\n".join(lines[:h])


def render_frame(
    status,
    selected=0,
    message="",
    update_info=None,
    color=None,
    query="",
    show_logs=False,
    log_lines=None,
    filtering=False,
    max_width=None,
    max_height=None,
    ime_lang="EN",
    fps=None,
    theme=None,
    loading=False,
    loading_frame=0,
    sys_info=None,
    storage_summary=None,
):
    """미니멀 Monitor 화면: 상단 1줄 요약 · 상태 점 목록 · 하단 1줄 단축키.

    평소 화면에는 SILENT 배너를 넣지 않는다. loading=True일 때만 중앙 배너와
    스피너·하트비트 LOADING을 그린다. max_height가 주어지면 정확히 그 높이만큼
    줄을 채워 앱 셸 본문 아래 빈 줄이 남지 않게 한다.
    """
    if loading:
        lw = max_width if max_width is not None else 78
        lh = max_height if max_height is not None else 24
        return render_loading_frame(lw, lh, frame_no=loading_frame, spinner_frame=loading_frame,
                                    color=color, theme=theme)

    pal = _theme_palette(theme)
    border_code = _fg_code(pal["border"])
    color_on = _use_color(color)
    services = status.get("services") or []
    if query:
        ql = query.lower()
        shown = [s for s in services if ql in s["name"].lower() or ql in str(s.get("port", ""))]
    else:
        shown = list(services)

    ssh = status.get("ssh") or {}
    ver = (status.get("version") or {}).get("label", "unknown")
    app_name = status.get("appName") or core.APP_NAME
    now_full = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    now_short = datetime.datetime.now().strftime("%H:%M:%S")

    ok_cnt = sum(1 for s in services if s["alive"] and (s["port"] <= 0 or s["portOk"]))
    warn_cnt = sum(1 for s in services if s["alive"] and not (s["port"] <= 0 or s["portOk"]))
    down_cnt = sum(1 for s in services if not s["alive"] and not s["expectedOff"])

    if update_info:
        upd_badge = (
            _c("^ UPDATE", _fg_code(pal["warn"], True), color_on)
            if update_info.get("update_available")
            else _c("* UP TO DATE", _fg_code(pal["ok"]), color_on)
        )
    else:
        upd_badge = ""

    ssh_state = ssh.get("state", "none")
    ssh_age = ssh.get("ageSeconds")
    ssh_label = f"SSH: {ssh_state}" + (f" ({ssh_age}s)" if ssh_age is not None else "")

    fkeys = [
        ("j/k", "Move"),
        ("Enter", "Start/Stop"),
        ("r", "Refresh"),
        ("d", "Storage"),
        ("q", "Quit"),
    ]

    devices = ssh.get("devices") or []

    if max_width is not None:
        clamped_w, _ = _clamp_size(max_width, max_height if max_height is not None else MIN_TERM_H)
        inner_w = max(8, clamped_w - 4)
    else:
        clamped_w = None
        inner_w = 74

    eff_max_h = None
    if max_height is not None:
        _, eff_max_h = _clamp_size(max_width if max_width is not None else MIN_TERM_W, max_height)

    narrow = inner_w < NARROW_MONITOR_W
    card_mode = narrow and (eff_max_h is None or eff_max_h >= CARD_MIN_H)
    if not narrow:
        name_w = max(8, min(40, inner_w - 26))
    else:
        name_w = max(6, inner_w - 12)

    left_pad = ""
    if max_width is not None and clamped_w is not None and max_width > clamped_w:
        left_pad = " " * ((max_width - clamped_w) // 2)

    sel_bg = _bg_fg_code(pal["sel_bg"], pal["sel_fg"], True)
    dot_color = {
        "ok": _fg_code(pal["ok"], True),
        "warn": _fg_code(pal["warn"], True),
        "down": _fg_code(pal["down"], True),
        "off": _fg_code(pal["off"]),
    }

    def _svc_dot(svc):
        if svc.get("pending"):
            return "warn"
        if svc["alive"] and (svc["port"] <= 0 or svc["portOk"]):
            return "ok"
        if svc["alive"]:
            return "warn"
        if svc.get("expectedOff"):
            return "off"
        return "down"

    row_blocks = []
    for idx, svc in enumerate(shown):
        is_sel = idx == selected
        pointer = _c(">", _fg_code(pal["accent"], True), color_on) if is_sel else " "
        sel_prefix = ">" if is_sel else " "
        dcls = _svc_dot(svc)
        dot = _c("●", dot_color[dcls], color_on)
        port_s = f":{svc['port']}" if svc["port"] > 0 else "-"
        task_s = "Processing" if svc.get("pending") else (svc["taskState"] or "-")
        if card_mode:
            name_text = _clip(svc["name"], max(4, inner_w - 4))
            raw1 = f"{sel_prefix} ● {name_text}"
            line1 = f"{pointer} {dot} {name_text}"
            detail_plain = f"    {port_s}  {_clip(task_s, 16)}"
            if is_sel and color_on:
                line1 = f"\x1b[{sel_bg}m{_pad(raw1, inner_w)}\x1b[0m"
                detail = f"\x1b[{sel_bg}m{_pad(detail_plain, inner_w)}\x1b[0m"
            else:
                detail = _c(detail_plain, _fg_code(pal["text_dim"]), color_on)
            row_blocks.append([
                _box_line(line1, inner_w, color_on, border_code),
                _box_line(detail, inner_w, color_on, border_code),
            ])
        elif narrow:
            name_text = _clip(svc["name"], max(4, inner_w - 6))
            raw = f"{sel_prefix} ● {name_text}"
            line1 = f"{pointer} {dot} {name_text}"
            if is_sel and color_on:
                line1 = f"\x1b[{sel_bg}m{_pad(raw, inner_w)}\x1b[0m"
            row_blocks.append([_box_line(line1, inner_w, color_on, border_code)])
        else:
            name_text = _pad(_clip(svc["name"], name_w), name_w)
            task_text = _pad(_clip(task_s, 10), 10)
            raw = f"{sel_prefix} ● {_pad(_clip(svc['name'], name_w), name_w)}  {_pad(port_s, 6)}  {task_text}"
            row_plain = f"{pointer} {dot} {name_text}  {_pad(port_s, 6)}  {task_text}"
            if is_sel and color_on:
                row_plain = f"\x1b[{sel_bg}m{_pad(raw, inner_w)}\x1b[0m"
            row_blocks.append([_box_line(row_plain, inner_w, color_on, border_code)])

    # 상단 1줄 요약: 장비 · UP · CPU/RAM · SSH · IME
    host = devices[0]["name"] if devices else "local"
    summary_parts = [host,
                     f"{_c('UP ' + str(ok_cnt), _fg_code(pal['ok'], True), color_on)}/{len(services)}"]
    if warn_cnt:
        summary_parts.append(_c(f"WARN {warn_cnt}", _fg_code(pal["warn"], True), color_on))
    if down_cnt:
        summary_parts.append(_c(f"DOWN {down_cnt}", _fg_code(pal["down"], True), color_on))
    if isinstance(sys_info, dict):
        cpu = sys_info.get("cpu_pct")
        ram = sys_info.get("ram_pct")
        if cpu is not None:
            summary_parts.append(f"CPU {_nexus_fmt_pct(cpu)}")
        if ram is not None:
            summary_parts.append(f"RAM {_nexus_fmt_pct(ram)}")
    summary_parts.append(ssh_label)
    summary_parts.append(f"[{ime_lang}]")
    if upd_badge and inner_w >= 62:
        summary_parts.append(upd_badge)
    if query or filtering:
        summary_parts.append(f"FILTER /{query}{'_' if filtering else ''}")
    summary_line = _clip(" · ".join(summary_parts), inner_w)

    # 선택된 항목만 상세/제어 안내를 한 줄로 보여 준다
    detail_line = ""
    sel_svc = shown[selected] if shown and 0 <= selected < len(shown) else None
    if sel_svc is not None and not (narrow and eff_max_h is not None and eff_max_h < CARD_MIN_H):
        pids = sel_svc.get("pids") or []
        pid_s = (" pid " + ",".join(str(p) for p in pids[:3])) if pids else ""
        port_s = f":{sel_svc['port']}" if sel_svc["port"] > 0 else "-"
        task_s = "Processing" if sel_svc.get("pending") else (sel_svc["taskState"] or "-")
        action_label = "끄기" if sel_svc.get("alive") else "켜기"
        detail_plain = f"{sel_svc['name']} · port {port_s} · task {task_s}{pid_s} · [Enter] {action_label}"
        detail_line = _c(_clip(" " + detail_plain, inner_w), _fg_code(pal["text_dim"]), color_on)

    # 가벼운 Storage 요약 1줄 ([d] 또는 클릭으로 상세 트리 확대)
    if isinstance(storage_summary, dict):
        st_repo = storage_summary.get("repo") or "repo"
        st_total = storage_summary.get("total_text") or storage_summary.get("total_pretty") or "-"
        st_git = storage_summary.get("git_text") or storage_summary.get("git_pretty") or "-"
        st_text = f"{st_repo}  {st_total}  ·  .git {st_git}"
        if storage_summary.get("scanning"):
            st_text += "  ·  scanning…"
        st_text += "  [d] 상세"
    elif isinstance(storage_summary, str) and storage_summary.strip():
        st_text = storage_summary.strip()
        if "[d]" not in st_text:
            st_text += "  [d] 상세"
    else:
        st_text = "[d] 상세 용량"
    storage_line = _clip("Storage  " + st_text, inner_w)
    if color_on:
        storage_line = (_c("Storage", _fg_code(pal["accent"], True), color_on)
                        + _clip(storage_line, inner_w)[len("Storage"):])

    log_block = []
    if show_logs:
        log_block.append(_box_line(_c("Logs", _fg_code(pal["accent"], True), color_on), inner_w, color_on, border_code))
        tail = list(log_lines or [])
        if not tail:
            log_block.append(_box_line(_c("  (표시할 로그 없음)", _fg_code(pal["off"]), color_on), inner_w, color_on, border_code))
        else:
            for ln in tail[-4:]:
                log_block.append(_box_line(_c("  " + _clip(ln, inner_w - 2), _fg_code(pal["text_dim"]), color_on),
                                           inner_w, color_on, border_code))

    # 외곽: 상단 테두리 · 내부 · 하단 테두리 · 단축키 1줄 (+ 선택 메시지)
    app_label = f"{app_name} {pal['headerTag']}".strip() if pal.get("headerTag") else app_name
    title_left = f"{app_label} {ver}".strip()
    now_s = now_full if inner_w >= 46 else now_short
    right_bits = []
    if fps is not None:
        right_bits.append(_fps_tag(fps))
    right_bits.append(now_s)
    short_border = inner_w < 40
    if short_border:
        title_left = ""
    top_rule = _box_titled_rule("╭", "╮", title_left, " ".join(right_bits), inner_w,
                                color_on, border_code)
    bottom_rule = _box_rule("╰", "─", "╯", inner_w, color_on, border_code)

    message_line = ""
    if message:
        message_line = f"  {_rgb('>', *pal['message'], color_on, bold=True)} {_clip(message, max(10, inner_w - 4))}"

    fkey_raw = _format_fkey_bar(fkeys, inner_w, color_on, palette=pal)
    if _disp_width(fkey_raw) > inner_w + 1:
        fkey_raw = _clip(ANSI_RE.sub("", fkey_raw), inner_w)
    footer_line = " " + fkey_raw

    fixed_inside = 1 + 1 + len(log_block)  # summary + storage + logs
    if detail_line:
        fixed_inside += 1
    outer_extra = 2 + 1 + (1 if message else 0)  # top/bottom rules + footer + optional message

    visible_blocks = []
    scroll_note = ""
    total_block_lines = sum(len(b) for b in row_blocks)
    if eff_max_h is not None:
        avail_for_rows = max(1, eff_max_h - outer_extra - fixed_inside)
        if row_blocks and total_block_lines > avail_for_rows:
            avail = max(1, avail_for_rows)
            line_starts = []
            pos = 0
            for blk in row_blocks:
                line_starts.append(pos)
                pos += len(blk)
            sel_idx = min(max(0, selected), len(row_blocks) - 1)
            sel_mid = line_starts[sel_idx] + len(row_blocks[sel_idx]) // 2
            win_start = max(0, min(sel_mid - avail // 2, total_block_lines - avail))
            win_end = win_start + avail
            vis = [i for i, (s, blk) in enumerate(zip(line_starts, row_blocks))
                   if s >= win_start and s + len(blk) <= win_end]
            if sel_idx not in vis:
                vis = [sel_idx]
            visible_blocks = [row_blocks[i] for i in vis]
            if len(vis) < len(row_blocks):
                scroll_note = f"{vis[0] + 1}-{vis[-1] + 1}/{len(row_blocks)}"
        else:
            visible_blocks = row_blocks
    else:
        visible_blocks = row_blocks

    lines = [top_rule]
    lines.append(_box_line(summary_line, inner_w, color_on, border_code))
    if not row_blocks:
        empty_msg = f" (필터 '{query}' 결과 없음)" if query else " (등록된 서비스 없음)"
        lines.append(_box_line(_c(_clip(empty_msg, inner_w), _fg_code(pal["off"]), color_on),
                               inner_w, color_on, border_code))
    for blk in visible_blocks:
        lines.extend(blk)
    # 남는 세로 공간은 목록 아래 여백으로 두고, 하단 정보·단축키는 아래에 고정한다.
    used_inside = sum(len(b) for b in visible_blocks) + (1 if not row_blocks else 0) + fixed_inside
    if eff_max_h is not None:
        spacer = eff_max_h - outer_extra - used_inside
        if spacer > 0:
            for _ in range(spacer):
                lines.append(_box_line("", inner_w, color_on, border_code))
    lines.extend(log_block)
    if detail_line:
        lines.append(_box_line(detail_line, inner_w, color_on, border_code))
    lines.append(_box_line(storage_line, inner_w, color_on, border_code))
    lines.append(bottom_rule)
    if scroll_note and _disp_width(footer_line) + _disp_width(scroll_note) + 2 <= inner_w:
        footer_line = footer_line.rstrip() + "  " + scroll_note
    lines.append(footer_line)
    if message_line:
        lines.append(message_line)

    if eff_max_h is not None:
        if len(lines) > eff_max_h:
            # 최소 높이에서도 상태바·하단 테두리가 사라지지 않게 상단부터 자른다
            lines = lines[:eff_max_h]
        elif len(lines) < eff_max_h:
            lines.extend([""] * (eff_max_h - len(lines)))
    if left_pad:
        lines = [left_pad + ln for ln in lines]
    return "\n".join(lines)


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
}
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
    """INPUT_RECORD 하나를 해석한다. 키/클릭이면 키 문자열, 무시할 이벤트면 None."""
    if record.EventType == WIN_KEY_EVENT:
        key_event = record.Event.KeyEvent
        if not key_event.bKeyDown:
            return None  # 키 뗌
        vk = key_event.wVirtualKeyCode
        if vk in WIN_VK_TO_KEY:
            return WIN_VK_TO_KEY[vk]
        ch = key_event.uChar
        if ch and ch != "\x00":
            return ch  # 한글·영문·기호·Ctrl+C(0x03) 등
        return None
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
                    elif len(seq) >= 2:
                        break
                if seq.startswith("[<"):
                    return _parse_sgr_mouse(seq)
                if not seq:
                    return "esc"
                return {"[A": "up", "[B": "down", "[D": "left", "[C": "right"}.get(seq, "")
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
    ready, _, _ = select.select([fd], [], [], timeout)
    if not ready:
        return ""
    ch = sys.stdin.read(1)
    if ch == "\x1b":
        seq = ""
        while len(seq) < 32:
            more, _, _ = select.select([fd], [], [], 0.05 if not seq else 0.005)
            if not more:
                break
            chunk = sys.stdin.read(1)
            if not chunk:  # EOF
                break
            seq += chunk
            if seq.startswith("[<"):
                if seq[-1] in "Mm":
                    break
            elif len(seq) >= 2:
                break
        if seq.startswith("[<"):
            return _parse_sgr_mouse(seq)
        if not seq:
            return "esc"
        return {"[A": "up", "[B": "down", "[D": "left", "[C": "right"}.get(seq, "")
    if ch == "\t":
        return "tab"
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


def _load_repo_size_module():
    """Load sibling repo-size.py dynamically without duplicating scan/fmt logic."""
    import importlib.util
    path = Path(__file__).resolve().parent / "repo-size.py"
    spec = importlib.util.spec_from_file_location("silent_tray_repo_size", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def repo_size_root():
    """Repository root scanned by the repo-size view (TUI·Nexus·web single source)."""
    return Path(__file__).resolve().parents[2]


def _repo_node_at(tree, rel_parts):
    """Return (total_bytes, children_dict) at rel_parts inside scan() tree."""
    total, children = tree
    for part in rel_parts:
        entry = children.get(part)
        if not entry:
            return 0, {}
        total, children = entry
    return total, children


def repo_size_listing(tree, rel_parts=(), include_git=False, sort_by="size"):
    """Drilldown listing shared by the TUI frame, TUI key navigation and web API.

    Returns (display_total, cur_total, items, git_size). items are
    (name, size, is_dir) tuples in the requested order; .git is hidden at the
    root unless include_git is set.
    """
    root_total, root_children = tree if tree else (0, {})
    git_size = root_children.get(".git", (0, {}))[0]
    display_total = root_total if include_git else max(0, root_total - git_size)
    cur_total, cur_children = _repo_node_at((root_total, root_children), rel_parts)
    if not rel_parts and not include_git:
        cur_total = display_total
    items = []
    for name, (sz, sub) in cur_children.items():
        if not rel_parts and not include_git and name == ".git":
            continue
        items.append((name, sz, bool(sub)))
    if sort_by == "name":
        items.sort(key=lambda it: it[0].lower())
    else:
        items.sort(key=lambda it: (-it[1], it[0].lower()))
    return display_total, cur_total, items, git_size


def repo_size_summary(tree, fmt_fn=None, repo_name="repo", scanning=False):
    """Monitor 안 Storage 요약 1줄용 데이터(TUI·웹 공통 단일 정본)."""
    if fmt_fn is None:
        fmt_fn = lambda n: f"{n}B"
    display_total, cur_total, items, git_size = repo_size_listing(
        tree, rel_parts=(), include_git=False, sort_by="size")
    top = [{"name": name, "size": size, "text": fmt_fn(size)}
           for name, size, _is_dir in items[:3]]
    return {
        "repo": repo_name,
        "total": display_total,
        "total_text": fmt_fn(display_total),
        "git": git_size,
        "git_text": fmt_fn(git_size),
        "top": top,
        "scanning": bool(scanning),
    }


def render_repo_size_frame(
    tree,
    rel_parts=(),
    selected=0,
    include_git=False,
    sort_by="size",
    scanning=False,
    error="",
    repo_name="repo",
    fmt_fn=None,
    width=78,
    height=24,
):
    """Render an ncdu-style drilldown frame for repository size."""
    if fmt_fn is None:
        fmt_fn = lambda n: f"{n}B"
    width, height = _clamp_size(width, height)
    inner_w = max(40, width - 2)
    display_total, cur_total, items, git_size = repo_size_listing(
        tree, rel_parts=rel_parts, include_git=include_git, sort_by=sort_by)

    if items:
        selected = max(0, min(selected, len(items) - 1))
    else:
        selected = 0

    lines = []
    git_note = f".git {fmt_fn(git_size)} 포함" if include_git else f".git {fmt_fn(git_size)} 별도"
    title = f" silent-tray · Storage   {repo_name} ({fmt_fn(display_total)} · {git_note})"
    lines.append(_clip(title, inner_w))
    lines.append("─" * inner_w)

    path_str = "/".join(rel_parts) if rel_parts else "/"
    status_str = "Scanning..." if scanning else (f"ERR: {error}" if error else f"sort:{sort_by}")
    lines.append(_clip(f" Path: {path_str}   [{status_str}]", inner_w))

    body_h = max(3, height - 5)
    start = 0
    if selected >= body_h:
        start = selected - body_h + 1
    visible = items[start:start + body_h]

    bar_w = max(8, min(16, inner_w - 44))
    name_w = max(12, inner_w - bar_w - 22)
    denom = cur_total if cur_total > 0 else 1

    if not visible:
        empty_msg = "  (스캔 중...)" if scanning else "  (표시할 항목 없음)"
        lines.append(_clip(empty_msg, inner_w))
    else:
        for idx, (name, sz, is_dir) in enumerate(visible, start=start):
            ratio = (sz / denom * 100.0) if denom else 0.0
            filled = int(round(bar_w * min(1.0, sz / denom)))
            bar = "█" * filled + "░" * (bar_w - filled)
            marker = "▸" if idx == selected else " "
            label = f"{name}/" if is_dir and name != "(files)" else name
            row = f"{marker} {label:<{name_w}} {bar} {fmt_fn(sz):>7} {ratio:5.1f}%"
            lines.append(_clip(row, inner_w))

    while len(lines) < height - 2:
        lines.append("")
    lines.append("─" * inner_w)
    lines.append(_clip(" [↑↓/jk] 이동  [Enter/l] 열기  [Bksp/h] 상위  [←→] 화면  [g] .git  [t] 정렬  [r] 스캔  [d/q] 복귀", inner_w))
    return "\n".join(lines)


# --- M11 탭 (읽기 전용 듀얼 패널): 웹 M11 탭과 같은 tui_page.m11_listing() 목록을 쓴다 ---
M11_TUI_SORTS = ("name", "ext", "size", "date", "none")
M11_TUI_SORT_LABELS = {"name": "Name", "ext": "Ext", "size": "Size", "date": "Date", "none": "None"}


def _load_tui_page_module():
    """web/tui_page.py를 늦게 불러온다(tui_page가 tui를 import하므로 순환 import 방지)."""
    base = str(Path(__file__).resolve().parent)
    if base not in sys.path:
        sys.path.insert(0, base)
    try:
        from web import tui_page as mod  # type: ignore
        return mod
    except Exception:
        import tui_page as mod  # type: ignore
        return mod


def find_m11_launcher(root=None):
    """터미널에서 실행할 외부 m11을 찾는다: m11-opentui(bun) → tools/m11 Go 바이너리/스크립트."""
    root_path = Path(root) if root is not None else repo_size_root()
    open_dir = root_path / "tools" / "m11-opentui"
    if (open_dir / "package.json").is_file():
        bun = shutil.which("bun")
        if bun:
            return {"kind": "m11-opentui", "cmd": [bun, "run", "start"], "cwd": str(open_dir)}
    m11_dir = root_path / "tools" / "m11"
    for rel in ("m11.exe", "m11", "m.exe", "m", "bin/m11.exe", "bin/m11", "bin/m.exe", "bin/m"):
        cand = m11_dir / rel
        if cand.is_file():
            return {"kind": "m11-go", "cmd": [str(cand)], "cwd": str(root_path)}
    for rel in ("run.ps1", "m11.ps1"):
        cand = m11_dir / rel
        if cand.is_file():
            return {"kind": "m11-script", "cmd": ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(cand)], "cwd": str(root_path)}
    for rel in ("run.sh", "m11.sh"):
        cand = m11_dir / rel
        if cand.is_file():
            return {"kind": "m11-script", "cmd": ["sh", str(cand)], "cwd": str(root_path)}
    return None


def launch_m11(root=None, *, run=False):
    """M11 탭에서 외부 m11을 실행한다. 없으면 None을 돌려주고 내장 읽기 전용 화면으로 폴백한다."""
    spec = find_m11_launcher(root)
    if spec is None:
        return None
    if run:
        try:
            subprocess.call(spec["cmd"], cwd=spec.get("cwd"))
        except OSError:
            return None
        spec = dict(spec)
        spec["launched"] = True
    return spec


def _m11_left_pad(text, width):
    return (" " * max(0, width - _disp_width(text))) + text


def _m11_panel_side(lines, entries, *, panel_w, cursor, selected, show_cursor, title_text, error=""):
    """M11 듀얼 패널 한 쪽(테두리 포함 panel_w칸)을 lines에 채운다."""
    inner = max(4, panel_w - 2)
    left_part = _clip(f"═ {title_text} ", inner)
    rest = max(0, inner - _disp_width(left_part))
    top = _clip("╔" + left_part + "═" * rest + "╗", panel_w)
    bottom = _clip("╚" + "═" * inner + "╝", panel_w)
    name_w = max(6, inner - 32)
    head = (" " + _pad(_clip("Name", name_w), name_w) + " " + _pad("Ext", 4) + " "
            + _m11_left_pad("Size", 10) + " " + _pad("Modified", 14))
    border = "║"
    lines.append(top)
    lines.append(_clip(border + _pad(_clip(head, inner), inner) + border, panel_w))
    if error and not entries:
        msg = _clip("  오류: " + str(error), inner)
        lines.append(_clip(border + _pad(msg, inner) + border, panel_w))
    for entry in entries:
        mark = "▸" if show_cursor else " "
        if selected and entry.get("rel") in selected:
            mark = "*"
        name = ".." if entry.get("is_up") else str(entry.get("name") or "")
        ext = "" if entry.get("is_up") else str(entry.get("ext") or "")
        size_text = str(entry.get("size_text") or "")
        time_text = str(entry.get("time") or "")
        row = (mark + _pad(_clip(name, name_w), name_w) + " " + _pad(_clip(ext, 4), 4)
               + " " + _m11_left_pad(_clip(size_text, 10), 10)
               + " " + _pad(_clip(time_text, 14), 14))
        lines.append(_clip(border + _pad(_clip(row, inner), inner) + border, panel_w))
    lines.append(bottom)


def render_m11_frame(listing, *, width=78, height=24, cursor=0, selected=None,
                     error="", active_panel=0):
    """M11 탭 터미널 본문: tui_page.m11_listing() 결과를 읽기 전용 듀얼 패널로 그린다.

    반환값은 width칸·height줄 안에 맞춘 본문 문자열(앱 쉘 본문 높이에 맞춤).
    """
    width, height = max(20, int(width)), max(10, int(height))
    selected = set(selected or ())
    listing = listing if isinstance(listing, dict) else None
    counts = (listing or {}).get("counts") or {}
    entries = list((listing or {}).get("entries") or [])
    if not error and listing is None:
        error = "목록을 불러오지 못했습니다."
    if entries:
        cursor = max(0, min(int(cursor), len(entries) - 1))
    else:
        cursor = 0

    top_left = " M11 · READ-ONLY  " + str((listing or {}).get("display_path") or "")
    top_right = str((listing or {}).get("volume") or "")
    rw = _disp_width(top_right)
    if rw and _disp_width(top_left) + rw + 1 <= width:
        top_line = _pad(top_left, width - rw) + top_right
    else:
        top_line = top_left
    top_line = _pad(_clip(top_line, width), width)

    sort_name = str((listing or {}).get("sort") or "name")
    status = (f" {counts.get('files', 0)} File  {counts.get('dirs', 0)} Dir  {counts.get('bytes_text', '0')} Byte"
              f"  {counts.get('free_text', '0')} Free  Sel:{len(selected)}  Sort:{M11_TUI_SORT_LABELS.get(sort_name, sort_name)}")
    if (listing or {}).get("show_hidden"):
        status += "  Hidden"
    if error:
        status = " 오류: " + str(error)
    status_line = _pad(_clip(status, width), width)
    menu_line = _pad(_clip(
        " Enter/l=열기  Bksp/h=상위  ↑↓/jk=이동  Space=선택  t=정렬  x=숨김  r=새로고침  b=터미널 m11  Esc/q=복귀",
        width), width)

    panel_area_h = max(3, height - 3)  # 위 경로줄 · 아래 상태줄·키안내줄을 뺀 패널 영역
    dual = width >= 76
    gap = 3 if dual else 0
    panel_w = (width - gap) // 2 if dual else width
    border_h = 3  # 위 테두리 + 머리글 줄 + 아래 테두리
    row_count = max(1, panel_area_h - border_h)
    start = 0
    if cursor >= row_count:
        start = cursor - row_count + 1
    visible = entries[start:start + row_count]

    path_text = str((listing or {}).get("path") or "")
    base_title = path_text or "/"

    def side_block(show_cursor, side_title):
        out = []
        _m11_panel_side(out, visible, panel_w=panel_w, cursor=cursor, selected=selected,
                        show_cursor=show_cursor, title_text=side_title, error=error)
        blank = _clip("║" + " " * max(0, panel_w - 2) + "║", panel_w)
        while len(out) < border_h + row_count:
            out.insert(len(out) - 1, blank)
        return out[:border_h + row_count]

    if dual:
        left = side_block(active_panel % 2 == 0, "Left  " + base_title)
        right = side_block(active_panel % 2 == 1, "Right " + base_title)
        panel_lines = [_clip(l + " │ " + r, width) for l, r in zip(left, right)]
    else:
        panel_lines = side_block(True, "M11  " + base_title)

    out = [top_line] + panel_lines + [status_line, menu_line]
    if len(out) > height:
        out = out[:height - 2] + [status_line, menu_line]
    while len(out) < height:
        out.insert(len(out) - 2, " " * width)
    return "\n".join(_pad(_clip(line, width), width) for line in out)


# --- 공통 앱 쉘 (3단: 탭바·본문·상태바 / 확장형 4단: 메뉴바·탭바·본문·상태바) ---
def render_settings_frame(width=78, height=24, *, theme=None, theme_name="crt-green",
                          rain=True, voice_backend="", keybindings=None, color=None):
    """TUI Settings 탭: 현재 설정을 읽기 전용으로 요약하고 변경은 웹에 안내한다."""
    pal = _theme_palette(theme)
    color_on = _use_color(color)
    border_code = _fg_code(pal["border"])
    width, height = _clamp_size(width, height)
    inner_w = max(8, width - 4)
    kb = keybindings if isinstance(keybindings, dict) else core.DEFAULT_TUI_KEYBINDINGS
    rows = [
        f"Theme       {theme_name}",
        f"Code rain   {'ON' if rain else 'OFF'}",
        f"Voice       {voice_backend or '-'}",
        f"Keys        prev {kb.get('prevView')} / next {kb.get('nextView')}",
        "",
        "웹 Settings 탭에서 변경할 수 있습니다.",
    ]
    lines = [_box_rule("╭", "─", "╮", inner_w, color_on, border_code)]
    for row in rows:
        lines.append(_box_line(_clip(row, inner_w), inner_w, color_on, border_code))
    while len(lines) < height - 1:
        lines.append(_box_line("", inner_w, color_on, border_code))
    lines.append(_box_rule("╰", "─", "╯", inner_w, color_on, border_code))
    return "\n".join(lines[:height])


# 좌표·탭 히트박스는 app_shell_layout() 한 곳에서만 계산하고 render_app_shell()과
# app_shell_click_tab()이 그 결과를 그대로 쓴다. tray-config.json tui.shell.menuBar로
# 4단(True, 기본)과 3단(False)을 전환하며, menuBar 슬롯은 좌표에 이미 포함돼 있다.
APP_SHELL_TABS = (
    {"view": "nexus", "label": "Nexus", "short": "Nx"},
    {"view": "monitor", "label": "Monitor", "short": "Mon"},
    {"view": "m11", "label": "M11", "short": "M11"},
    {"view": "settings", "label": "Settings", "short": "Set"},
)
# Storage는 Monitor 안의 하위 뷰(d/클릭)라 별도 탭이 없다. 옛 이름은 Monitor로 별칭 처리한다.
APP_SHELL_VIEW_ALIASES = {"main": "monitor", "repo": "monitor", "repo_size": "monitor"}
APP_SHELL_MENU_ITEMS = ("File", "View", "Theme", "Voice", "Help")


def _app_shell_tab_geometry(width):
    """탭 바 한 줄의 히트박스(0-based 열)를 계산한다. 활성 탭과 무관하게 좌표가 고정된다.

    각 탭은 활성 `[label]` / 비활성 ` label ` 어느 쪽이든 같은 폭(label+2)을 쓰고
    탭 사이는 `│` 한 칸이다. 폭이 모자라면 짧은 라벨로 축약하고, 그래도 넘치면
    왼쪽부터 들어가는 탭만 남긴다(오버플로 0건).
    """
    width = max(0, int(width))
    chosen = None
    for key in ("label", "short"):
        slots = [(t["view"], t[key]) for t in APP_SHELL_TABS]
        total = sum(_disp_width(lbl) + 2 for _, lbl in slots) + max(0, len(slots) - 1)
        if total <= width:
            chosen = slots
            break
    if chosen is None:
        chosen = []
        used = 0
        for tab in APP_SHELL_TABS:
            w = _disp_width(tab["short"]) + 2
            need = w + (1 if chosen else 0)
            if used + need > width:
                break
            chosen.append((tab["view"], tab["short"]))
            used += need
    tabs = []
    col = 0
    for i, (view, label) in enumerate(chosen):
        if i:
            col += 1  # separator │
        x0 = col
        x1 = x0 + _disp_width(label) + 2 - 1
        tabs.append({"view": view, "label": label, "x0": x0, "x1": x1})
        col = x1 + 1
    return tabs


def app_shell_layout(width, height, *, show_menu_bar=False, show_tab_bar=True, show_status_bar=True):
    """공통 앱 쉘의 3단/4단 좌표 정본(0-based 행·열).

    반환: width, height, menu_row(None|0), tab_row(None|0|1), content_top,
    content_height, status_row(None|height-1), tabs([{view, label, x0, x1}]).
    """
    width = max(1, int(width))
    height = max(1, int(height))
    menu_row = 0 if show_menu_bar else None
    row = 1 if menu_row is not None else 0
    tab_row = row if show_tab_bar else None
    if tab_row is not None:
        row += 1
    content_top = row
    status_row = height - 1 if (show_status_bar and height - 1 >= content_top) else None
    content_bottom = status_row if status_row is not None else height
    content_height = max(0, content_bottom - content_top)
    tabs = _app_shell_tab_geometry(width) if tab_row is not None else []
    return {
        "width": width,
        "height": height,
        "menu_row": menu_row,
        "tab_row": tab_row,
        "content_top": content_top,
        "content_height": content_height,
        "status_row": status_row,
        "tabs": tabs,
        "show_menu_bar": bool(show_menu_bar),
        "show_tab_bar": bool(show_tab_bar),
        "show_status_bar": bool(show_status_bar),
    }


def app_shell_click_tab(col, row, layout):
    """탭 바 클릭(0-based 열·행)이 히트박스 안이면 해당 tab view, 아니면 None."""
    if not isinstance(layout, dict):
        return None
    try:
        col = int(col)
        row = int(row)
    except (TypeError, ValueError):
        return None
    tab_row = layout.get("tab_row")
    if tab_row is None or row != tab_row:
        return None
    for tab in layout.get("tabs") or []:
        if int(tab["x0"]) <= col <= int(tab["x1"]):
            return tab["view"]
    return None


def _app_shell_theme_name(theme):
    if isinstance(theme, str) and theme.strip():
        return theme.strip().lower()
    if isinstance(theme, dict):
        return str(theme.get("label") or "custom").lower()
    return core.DEFAULT_TUI_THEME


def render_app_shell(
    width,
    height,
    *,
    active_view,
    body_lines,
    version="",
    state="IDLE",
    theme=None,
    voice_backend="",
    hint="",
    show_menu_bar=False,
    show_tab_bar=True,
    show_status_bar=True,
    color=None,
):
    """메뉴바(선택, 1줄)·탭 바(1줄)·본문·상태표시줄(1줄)을 합쳐 정확히 height줄을 만든다.

    모든 줄은 width칸을 넘지 않는다. 활성 탭은 `[label]`로 강조하고 비활성 탭은
    같은 폭의 ` label `로 자리를 유지해 탭 히트박스가 활성 탭에 따라 움직이지 않는다.
    버전은 탭 오른쪽 빈 자리에 들어갈 때만 표시한다.
    """
    pal = _theme_palette(theme)
    color_on = _use_color(color)
    lay = app_shell_layout(width, height, show_menu_bar=show_menu_bar,
                           show_tab_bar=show_tab_bar, show_status_bar=show_status_bar)
    width, height = lay["width"], lay["height"]
    active = str(active_view or "").strip().lower()
    active = APP_SHELL_VIEW_ALIASES.get(active, active)
    out = [None] * height

    if lay["menu_row"] is not None:
        menu_text = " " + "  ".join(APP_SHELL_MENU_ITEMS)
        menu_line = _pad(_clip(menu_text, width), width)
        if color_on:
            menu_line = f"\x1b[{_bg_fg_code(pal['top_bg'], pal['text_bright'], True)}m{menu_line}\x1b[0m"
        out[lay["menu_row"]] = menu_line

    if lay["tab_row"] is not None:
        tabs = lay["tabs"]
        parts = []
        for i, tab in enumerate(tabs):
            if i:
                parts.append(_c("│", _fg_code(pal["border"]), color_on))
            label = tab["label"]
            if tab["view"] == active:
                parts.append(_c(f"[{label}]", _bg_fg_code(pal["sel_bg"], pal["sel_fg"], True), color_on))
            else:
                parts.append(_c(f" {label} ", _fg_code(pal["text_dim"]), color_on))
        prefix = "".join(parts)
        used = tabs[-1]["x1"] + 1 if tabs else 0
        remaining = max(0, width - used)
        ver_tag = _clip(_version_tag(version), width)
        if ver_tag and remaining - _disp_width(ver_tag) >= 1:
            tab_line = (prefix + (" " * (remaining - _disp_width(ver_tag)))
                        + _c(ver_tag, _fg_code(pal["accent"], True), color_on))
        else:
            tab_line = prefix + (" " * remaining)
        out[lay["tab_row"]] = tab_line

    if lay["status_row"] is not None:
        now_hm = datetime.datetime.now().strftime("%H:%M")
        state_s = str(state or "IDLE")
        voice_s = str(voice_backend or "-")
        status_text = f"◀/▶ 전환 · 1-4 탭 · {state_s} · {_app_shell_theme_name(theme)} · {voice_s} · {now_hm}"
        if hint:
            status_text += f" · {hint}"
        status_text = _pad(_clip(" " + status_text, width), width)
        if color_on:
            status_text = f"\x1b[{_bg_fg_code(pal['label_bg'], pal['label_fg'])}m{status_text}\x1b[0m"
        out[lay["status_row"]] = status_text

    if isinstance(body_lines, str):
        body_lines = body_lines.split("\n")
    body = list(body_lines or [])
    for i in range(lay["content_height"]):
        raw = body[i] if i < len(body) else ""
        out[lay["content_top"] + i] = _truncate_ansi(str(raw), width)
    return "\n".join("" if line is None else line for line in out)


def run_tui(config_path, screensaver_img=None):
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
    ss_img = screensaver_img
    if not ss_img:
        try:
            with open(config_path, encoding="utf-8-sig") as fh:
                ss_img = (core.json.load(fh) or {}).get("screensaverImage")
        except Exception:
            ss_img = None

    selected = 0
    message = ""
    query = ""
    filtering = False
    show_logs = False
    screensaver = False
    nexus = True  # 첫 화면은 Nexus
    settings_view = False
    refreshing = False
    repo_size_view = False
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
    # M11 탭(터미널 읽기 전용 듀얼 패널): 웹 M11 탭과 같은 tui_page.m11_listing()을 쓴다
    m11_view = False
    m11_path = ""
    m11_sort = "name"
    m11_reverse = False
    m11_hidden = False
    m11_cursor = 0
    m11_selected = set()
    m11_listing_data = None
    m11_error = ""
    m11_active_panel = 0

    def load_m11_listing(path=None):
        nonlocal m11_listing_data, m11_error, m11_cursor
        target = m11_path if path is None else path
        try:
            page_mod = _load_tui_page_module()
            data = page_mod.m11_listing(target, root=str(repo_root), sort=m11_sort,
                                        reverse=m11_reverse, show_hidden=m11_hidden)
        except Exception as err:
            m11_error = str(getattr(err, "message", "") or err)
            m11_listing_data = None
            m11_cursor = 0
            return None
        m11_error = ""
        m11_listing_data = data
        entries = data.get("entries") or []
        m11_cursor = max(0, min(m11_cursor, len(entries) - 1)) if entries else 0
        return data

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
            except Exception as err:
                with repo_lock:
                    repo_error = str(err)
            finally:
                with repo_lock:
                    repo_scanning = False
        threading.Thread(target=work, daemon=True).start()
    chat_log = ["[sys] agent-bridge 채팅에 연결됩니다. (/monitor로 모니터 이동)"]
    chat_results = []  # background agent-bridge replies waiting to append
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
                except Exception:
                    info = None
                if info is not None:
                    with sys_lock:
                        sys_cache["info"] = info
                time.sleep(NEXUS_SYS_POLL_SECONDS)
        threading.Thread(target=work, daemon=True).start()

    _start_sys_poller()
    ss_show_orb = True
    ss_show_rain = core.get_tui_rain(config_path=config_path, base_dir=base_dir)  # 코드레인 기본값(tray-config.json tui.rain) · r 키·/rain 토글
    voice_state_idx = 0  # start in IDLE
    voice_state_manual = False  # screensaver space key overrides server state briefly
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
                                      color=True, theme=active_theme)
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
    differ = _FrameDiffer()
    status_polling = False
    status_poll_lock = threading.Lock()
    last_status_poll = time.monotonic()
    last_ime_check = 0.0
    last_view = None
    results = []  # (message, new_status or None, new_update_info or None)
    results_lock = threading.Lock()

    def run_bg(fn):
        def work():
            try:
                msg, new_status, new_update = fn()
            except Exception as err:
                msg, new_status, new_update = f"failed: {err}", None, None
            with results_lock:
                results.append((msg, new_status, new_update))
        threading.Thread(target=work, daemon=True).start()

    def send_chat(text):
        def work():
            try:
                res = core.send_agent_chat(text, base_dir=base_dir)
                entry = f"[{res['model']}] {res['reply']}"
            except Exception as err:
                entry = f"[err] {err}"
            with results_lock:
                chat_results.append(entry)
        threading.Thread(target=work, daemon=True).start()

    def service_action(action, svc_name):
        def fn():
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
        run_bg(fn)

    def apply_view(view_name):
        """4탭(nexus·monitor·m11·settings)과 내부 저장소 뷰로 TUI 화면 상태를 전환한다."""
        nonlocal nexus, screensaver, repo_size_view, m11_view, settings_view
        nonlocal m11_cursor, ss_frame, nexus_minimized, nexus_focused, chat_drag_active
        chat_drag_active = False
        view_name = APP_SHELL_VIEW_ALIASES.get(view_name, view_name)
        nexus = view_name == "nexus"
        screensaver = view_name == "screensaver"
        settings_view = view_name == "settings"
        repo_size_view = view_name in ("repo_size", "repo")
        m11_view = view_name == "m11"
        if nexus:
            # 전환키로 Nexus에 들어오면 포커스가 없어 채팅창이 1줄 바(최소화)로 접힌다
            nexus_minimized = True
            nexus_focused = False
            ss_frame = 0
        elif screensaver:
            ss_frame = 0
        elif view_name == "monitor" and repo_tree is None:
            start_repo_scan()
        elif repo_size_view and repo_tree is None:
            start_repo_scan()
        elif m11_view:
            m11_selected.clear()
            m11_cursor = 0
            load_m11_listing(m11_path)

    def _shell_flags():
        return {
            "show_menu_bar": bool(shell_cfg.get("menuBar", core.DEFAULT_TUI_SHELL["menuBar"])),
            "show_tab_bar": bool(shell_cfg.get("tabBar", core.DEFAULT_TUI_SHELL["tabBar"])),
            "show_status_bar": bool(shell_cfg.get("statusBar", core.DEFAULT_TUI_SHELL["statusBar"])),
        }

    def _shell_layout(width, height):
        return app_shell_layout(width, height, **_shell_flags())

    def _wrap_shell(active_view, body_frame, width, height, state):
        return render_app_shell(
            width, height,
            active_view=active_view,
            body_lines=body_frame.split("\n"),
            version=version_tag,
            state=state,
            theme=active_theme,
            voice_backend=voice_backend,
            **_shell_flags(),
        )

    def _tab_click_view(x, y, layout):
        # last_mouse_position()은 1-based, app_shell_click_tab은 0-based 좌표
        return app_shell_click_tab(int(x) - 1, int(y) - 1, layout)

    def _monitor_storage_summary():
        with repo_lock:
            r_tree, r_scan, r_mod = repo_tree, repo_scanning, repo_mod
        if r_tree is None:
            return {"repo": repo_root.name, "scanning": True}
        try:
            return repo_size_summary(r_tree, r_mod.fmt if r_mod else None,
                                     repo_root.name, scanning=r_scan)
        except Exception:
            return None

    def _switch_tab_view(view_name):
        """탭 바 클릭 결과를 TUI 뷰로 전환한다. M11은 터미널 읽기 전용 듀얼 패널로 연다."""
        nonlocal message
        if view_name in ("nexus", "monitor", "repo_size", "m11", "settings"):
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

        def _poll_status_bg():
            nonlocal status_polling, last_status_poll
            with status_poll_lock:
                if status_polling:
                    return
                status_polling = True
                last_status_poll = time.monotonic()
            def work():
                nonlocal status_polling
                try:
                    ns = core.build_status(config_path, force=False, base_dir=base_dir, include_overview=False)
                    with results_lock:
                        results.append(("", ns, None))
                except Exception:
                    pass
                finally:
                    with status_poll_lock:
                        status_polling = False
            threading.Thread(target=work, daemon=True).start()

        sys.stdout.write("\x1b[?25l")
        sys.stdout.flush()
        while True:
            try:
                _st = core.read_voice_state(base_dir=base_dir, max_age=30.0)
                if _st != "IDLE" or not screensaver:
                    voice_state_manual = False
                if not (screensaver and voice_state_manual):
                    voice_state_idx = VOICE_STATES.index(_st)
            except Exception:
                pass
            with results_lock:
                done, results[:] = results[:], []
                chat_done, chat_results[:] = chat_results[:], []
            if chat_done:
                chat_log.extend(chat_done)
                del chat_log[:-100]
            for msg, new_status, new_update in done:
                if msg:
                    message = msg
                if new_status is not None:
                    status = new_status
                if new_update is not None:
                    update_info = new_update
                if refreshing and (new_status is not None or (msg and msg.startswith("failed:"))):
                    refreshing = False
                for name in list(pending):
                    if msg.startswith(name + ":") or msg.startswith("failed:"):
                        pending.pop(name, None)
            for svc in status.get("services") or []:
                svc["pending"] = svc["name"] in pending
            fps_count += 1
            fps_elapsed = time.monotonic() - fps_window_start
            if fps_elapsed >= 1.0:
                fps_value = fps_count / fps_elapsed
                fps_count = 0
                fps_window_start = time.monotonic()
            all_services = status.get("services") or []
            if query:
                ql = query.lower()
                services = [s for s in all_services if ql in s["name"].lower() or ql in str(s.get("port", ""))]
            else:
                services = all_services
            if services:
                selected = max(0, min(selected, len(services) - 1))
            else:
                selected = 0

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
                            chat_log.append(f"[sys] 채팅창 높이 저장 실패: {err}")
                names = [s["name"] for s in all_services if s.get("alive")]
                # VUI 화면과 같은 커스텀 아트를 Nexus VUI에도 넣는다(최소화 시 동일 화면)
                custom_art = load_screensaver_art(ss_img, target_width=max(24, min(sw - 6, 56))) if ss_img else None
                with sys_lock:
                    sys_info = dict(sys_cache["info"]) if sys_cache["info"] else None
                voice_level, voice_bands, _voice_src = core.resolve_voice_energy(
                    VOICE_STATES[voice_state_idx], ss_frame, base_dir=base_dir)
                nexus_body = render_nexus_frame(width=sw, height=nexus_body_h, frame_no=ss_frame,
                                                names=names, voice_state=VOICE_STATES[voice_state_idx],
                                                show_orb=ss_show_orb, show_rain=ss_show_rain, fps=fps_value,
                                                sys_info=sys_info, sys_minimized=nexus_sys_minimized,
                                                chat_height=chat_height,
                                                voice_level=voice_level, voice_bands=voice_bands,
                                                chat_log=chat_log, chat_input=chat_input,
                                                minimized=nexus_minimized, focused=nexus_focused,
                                                version=version_tag, art_lines=custom_art, theme=active_theme)
                frame = _wrap_shell("nexus", nexus_body, sw, sh, VOICE_STATES[voice_state_idx])
                ss_frame += 1
                _write_frame(frame, "nexus", (sw, sh))
                next_frame_at += SS_FRAME_INTERVAL
                key = _read_key(timeout=max(0.0, next_frame_at - time.monotonic()))
                if next_frame_at < time.monotonic() - SS_FRAME_INTERVAL:
                    next_frame_at = time.monotonic()
                if key:
                    last_input = time.monotonic()
                    step = None
                    if nexus_allows_view_switch(nexus_focused, nexus_minimized):
                        step = view_switch_step(key, keybindings)
                    if step is not None:
                        apply_view(core.step_view("nexus", step))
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
                        chat_log.extend(r["append"])
                    if r.get("send"):
                        send_chat(r["send"])
                    if r["command"] == "exit":
                        nexus = False
                    elif r["command"] == "monitor":
                        nexus = False  # 모니터 화면(TUI Monitor)으로 바로가기
                    elif r["command"] == "rain":
                        ss_show_rain = not ss_show_rain
                        chat_log.append(f"[sys] 코드레인 {'ON' if ss_show_rain else 'OFF'}")
                    elif r["command"] == "sys":
                        nexus_sys_minimized = not nexus_sys_minimized
                        chat_log.append(f"[sys] SYS 패널 {'접힘' if nexus_sys_minimized else '펼침'}")
                    elif r["command"] == "repo_size":
                        nexus = False
                        repo_size_view = True
                        if repo_tree is None:
                            start_repo_scan()
                    elif r["command"] == "theme":
                        action, arg = r.get("theme_action"), r.get("theme")
                        if action == "set" and arg in core.THEMES:
                            try:
                                active_theme = core.set_tui_theme(arg, config_path=config_path, base_dir=base_dir)
                                chat_log.append(f"[sys] 테마 전환: {active_theme}")
                            except (ValueError, OSError) as err:
                                chat_log.append(f"[sys] 테마 저장 실패: {err}")
                        elif action == "set" and arg:
                            chat_log.append(f"[sys] 알 수 없는 테마: {arg} (사용 가능: {', '.join(core.THEME_NAMES)})")
                        else:
                            chat_log.append(f"[sys] 테마: {', '.join(core.THEME_NAMES)} (현재: {active_theme}) · /theme <이름>")
                    elif r["command"] == "height":
                        hv = r.get("height")
                        if hv == "invalid":
                            chat_log.append(f"[sys] 사용법: /height <{NEXUS_CHAT_MIN_HEIGHT} 이상 정수> · /height auto")
                        elif hv is None:
                            chat_height = None
                            try:
                                core.save_tui_chat_height(None, config_path=config_path)
                                chat_log.append("[sys] 채팅창 높이: 자동")
                            except (OSError, ValueError) as err:
                                chat_log.append(f"[sys] 채팅창 높이 저장 실패: {err}")
                        else:
                            chat_height = clamp_nexus_chat_height(hv, nexus_body_h)
                            try:
                                core.save_tui_chat_height(chat_height, config_path=config_path)
                                chat_log.append(f"[sys] 채팅창 높이: {chat_height}줄")
                            except (OSError, ValueError) as err:
                                chat_log.append(f"[sys] 채팅창 높이 저장 실패: {err}")
                continue

            if screensaver:
                ts = shutil.get_terminal_size((78, 24))
                sw, sh = _viewport_size(ts)
                names = [s["name"] for s in all_services if s.get("alive")]
                custom_art = load_screensaver_art(ss_img, target_width=max(24, min(sw - 6, 56))) if ss_img else None
                voice_level, voice_bands, _voice_src = core.resolve_voice_energy(
                    VOICE_STATES[voice_state_idx], ss_frame, base_dir=base_dir)
                frame = render_screensaver_frame(
                    width=sw,
                    height=sh,
                    frame_no=ss_frame,
                    names=names,
                    art_lines=custom_art,
                    voice_state=VOICE_STATES[voice_state_idx],
                    show_orb=ss_show_orb,
                    show_rain=ss_show_rain,
                    fps=fps_value,
                    version=version_tag,
                    theme=active_theme,
                    voice_level=voice_level,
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
                    if key in (" ", "enter"):
                        voice_state_idx = (voice_state_idx + 1) % len(VOICE_STATES)
                        voice_state_manual = True
                    elif kl == "a" or key == "click":
                        ss_show_orb = not ss_show_orb
                    elif kl == "r":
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
            if repo_size_view:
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
                )
                main_view = "monitor"  # Storage는 Monitor 안 하위 뷰므로 Monitor 탭이 활성
            elif settings_view:
                body = render_settings_frame(
                    width=vw,
                    height=main_body_h,
                    theme=active_theme,
                    theme_name=active_theme,
                    rain=ss_show_rain,
                    voice_backend=voice_backend,
                    keybindings=keybindings,
                )
                main_view = "settings"
            elif m11_view:
                if m11_listing_data is None and not m11_error:
                    load_m11_listing(m11_path)
                body = render_m11_frame(
                    m11_listing_data,
                    width=vw,
                    height=main_body_h,
                    cursor=m11_cursor,
                    selected=m11_selected,
                    error=m11_error,
                    active_panel=m11_active_panel,
                )
                main_view = "m11"
            else:
                with sys_lock:
                    sys_info = dict(sys_cache["info"]) if sys_cache["info"] else None
                body = render_frame(
                    status,
                    selected=selected,
                    message=message,
                    update_info=update_info,
                    query=query,
                    show_logs=show_logs,
                    log_lines=logs,
                    filtering=filtering,
                    max_width=vw,
                    max_height=main_body_h,
                    ime_lang=ime_lang,
                    fps=fps_value,
                    theme=active_theme,
                    loading=refreshing,
                    loading_frame=int(time.monotonic() * 12.5),
                    sys_info=sys_info,
                    storage_summary=_monitor_storage_summary(),
                )
                main_view = "monitor"
            frame = _wrap_shell(main_view, body, vw, vh, VOICE_STATES[voice_state_idx])
            _write_frame(frame, main_view, (vw, vh))

            key = _read_key(timeout=0.08 if (pending or refreshing) else 0.5)  # 로딩 펄스·시계 갱신
            if not key:
                if time.monotonic() - last_input >= idle_seconds:
                    screensaver = True
                    ss_frame = 0
                    continue
                if time.monotonic() - last_status_poll >= 1.5:
                    _poll_status_bg()
                continue
            last_input = time.monotonic()

            if filtering:
                if key == "esc":
                    query = ""
                    filtering = False
                    message = "필터 해제"
                elif key == "enter":
                    filtering = False
                    message = f"필터 적용: '{query}'" if query else "필터 해제"
                elif key == "backspace":
                    query = query[:-1]
                elif len(key) == 1 and key.isprintable():
                    query += key
                continue

            if key in KO_TO_EN_KEY:
                ime_lang = "한"
            elif len(key) == 1 and key.isascii() and key.isalpha():
                ime_lang = "EN"
            kl = normalize_hotkey(key)
            step = view_switch_step(key, keybindings)
            if step is not None:
                cur_view = ("settings" if settings_view else "m11" if m11_view else "monitor")
                apply_view(core.step_view(cur_view, step))
                continue
            if key == "click":
                mx, my = last_mouse_position()
                tab_view = _tab_click_view(mx, my, main_lay)
                if tab_view:
                    _switch_tab_view(tab_view)
                    continue
                # Monitor 안 Storage 요약 줄 클릭 → 상세 용량 트리로 확대 (d 키와 같은 동작)
                if not (repo_size_view or m11_view or settings_view):
                    row_rel = (int(my) - 1) - main_lay["content_top"]
                    body_rows = body.split("\n") if isinstance(body, str) else []
                    if 0 <= row_rel < len(body_rows):
                        plain_row = ANSI_RE.sub("", body_rows[row_rel])
                        if "Storage" in plain_row and "[d]" in plain_row:
                            repo_size_view = True
                            if repo_tree is None:
                                start_repo_scan()
                            continue
            if settings_view:
                if key == "esc" or kl == "q":
                    apply_view("monitor")
                continue
            if repo_size_view:
                if kl in ("q", "d") or key == "esc":
                    repo_size_view = False
                    continue
                if kl == "r":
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
                    if kl == "j" or key == "down":
                        if entries:
                            repo_selected = (repo_selected + 1) % len(entries)
                    elif kl == "k" or key == "up":
                        if entries:
                            repo_selected = (repo_selected - 1) % len(entries)
                    elif kl in ("enter", "l") and entries:
                        repo_selected = max(0, min(repo_selected, len(entries) - 1))
                        name, _, is_dir = entries[repo_selected]
                        if is_dir and name != "(files)":
                            repo_path_parts.append(name)
                            repo_selected = 0
                    elif kl in ("h", "backspace") and repo_path_parts:
                        repo_path_parts.pop()
                        repo_selected = 0
                continue
            if m11_view:
                entries = (m11_listing_data or {}).get("entries") or []
                if key == "esc" or kl == "q":
                    m11_view = False
                    continue
                if key == "tab":
                    m11_active_panel = (m11_active_panel + 1) % 2
                    continue
                if kl == "j" or key == "down":
                    if entries:
                        m11_cursor = (m11_cursor + 1) % len(entries)
                    continue
                if kl == "k" or key == "up":
                    if entries:
                        m11_cursor = (m11_cursor - 1) % len(entries)
                    continue
                if kl in ("enter", "l") and entries:
                    entry = entries[m11_cursor]
                    if entry.get("is_dir"):
                        if entry.get("is_up"):
                            parent = (m11_listing_data or {}).get("parent")
                            if parent is not None:
                                m11_path = parent
                                m11_cursor = 0
                                load_m11_listing(m11_path)
                        else:
                            m11_path = str(entry.get("rel") or "")
                            m11_cursor = 0
                            load_m11_listing(m11_path)
                    else:
                        message = "M11 읽기 전용: 파일 실행은 터미널 m11(b 키)에서 합니다."
                    continue
                if kl in ("h", "backspace"):
                    parent = (m11_listing_data or {}).get("parent")
                    if parent is not None:
                        m11_path = parent
                        m11_cursor = 0
                        load_m11_listing(m11_path)
                    continue
                if key == " ":
                    if entries:
                        entry = entries[m11_cursor]
                        if not entry.get("is_up"):
                            rel = str(entry.get("rel") or entry.get("name") or "")
                            if rel in m11_selected:
                                m11_selected.discard(rel)
                            else:
                                m11_selected.add(rel)
                            if m11_cursor < len(entries) - 1:
                                m11_cursor += 1
                    continue
                if kl == "t":
                    idx = M11_TUI_SORTS.index(m11_sort) if m11_sort in M11_TUI_SORTS else 0
                    m11_sort = M11_TUI_SORTS[(idx + 1) % len(M11_TUI_SORTS)]
                    m11_cursor = 0
                    load_m11_listing(m11_path)
                    continue
                if kl == "x":
                    m11_hidden = not m11_hidden
                    m11_cursor = 0
                    load_m11_listing(m11_path)
                    continue
                if kl == "r":
                    load_m11_listing(m11_path)
                    continue
                if kl == "b":
                    spec = find_m11_launcher(repo_root)
                    if not spec:
                        message = "외부 m11을 찾을 수 없습니다(bun 또는 tools/m11 바이너리 없음)"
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
                            sys.stdout.write("\x1b[?25l")
                            sys.stdout.flush()
                            differ.reset()
                    continue
                continue
            if kl == "q" or key == "esc":
                break
            if key == "click":
                ss_show_orb = not ss_show_orb
                continue
            if kl == "w":
                webbrowser.open("http://127.0.0.1:8777/tui?view=nexus")
                continue
            if kl == "d":
                repo_size_view = True
                if repo_tree is None:
                    start_repo_scan()
                continue
            if kl == "n":
                nexus = True
                nexus_minimized = False
                nexus_focused = True
                ss_frame = 0
                continue
            if kl == "m" or key == " ":
                screensaver = True
                ss_frame = 0
                continue
            if key == "/":
                filtering = True
                message = "필터 입력 중 (Enter 확정 / Esc 해제)"
                continue
            if kl == "l":
                show_logs = not show_logs
                message = "로그 패널 표시" if show_logs else "로그 패널 숨김"
                continue
            if kl == "j" or key == "down":
                if services:
                    selected = (selected + 1) % len(services)
                continue
            if kl == "k" or key == "up":
                if services:
                    selected = (selected - 1) % len(services)
                continue
            if kl == "r":
                message = ""
                refreshing = True
                run_bg(lambda: ("Refreshed",
                                core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False),
                                None))
                continue
            if kl == "u":
                message = "Checking update..."
                def _update():
                    info = core.check_update(base_dir, fetch=True)
                    if info["fetch_error"]:
                        msg = f"fetch failed: {info['fetch_error']}"
                    elif info["update_available"]:
                        msg = f"update available: {info['remote']['label']}"
                    else:
                        msg = f"up to date: {info['running']['label']}"
                    return msg, None, info
                run_bg(_update)
                continue
            if key == "enter" and services:
                svc = services[selected]
                if svc["name"] not in pending:
                    service_action("stop" if svc.get("alive") else "start", svc["name"])
                    message = f"{svc['name']}: Processing..."
                continue
            if kl == "s" and services:
                svc = services[selected]
                if svc["name"] not in pending:
                    service_action("start", svc["name"])
                    message = f"{svc['name']}: Processing..."
                continue
            if kl == "x" and services:
                svc = services[selected]
                if svc["name"] not in pending:
                    service_action("stop", svc["name"])
                    message = f"{svc['name']}: Processing..."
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


def main(argv=None):
    parser = argparse.ArgumentParser(description="Lightweight TUI over tools/silent-tray/core.py")
    parser.add_argument("--config", default=core.DEFAULT_CONFIG_PATH, help="Path to tray-config.json")
    parser.add_argument("--once", action="store_true", help="Print one rendered frame and exit")
    parser.add_argument("--screensaver-once", action="store_true", help="Print one code-rain screensaver frame and exit")
    parser.add_argument("--screensaver-img", default=None, help="Local image or .txt art file for screensaver (uses ascii-image-converter)")
    parser.add_argument("--voice-once", action="store_true", help="Print one neural voice HUD frame and exit")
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
        custom_art = load_screensaver_art(args.screensaver_img, target_width=44) if args.screensaver_img else None
        print(render_screensaver_frame(names=names, color=True if args.color else None, art_lines=custom_art,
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
    return run_tui(args.config, screensaver_img=args.screensaver_img)


if __name__ == "__main__":
    raise SystemExit(main())
