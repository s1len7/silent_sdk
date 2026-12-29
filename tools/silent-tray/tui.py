# Rich zero-dependency TUI over tools/silent-tray/core.py.
# Python standard library only: ANSI 24-bit gradient banner, dual-bar
# inspired top/bottom bars, filter (/), log preview toggle (l), and live
# update loading indicator. Works with msvcrt (Windows) or termios (POSIX).
import argparse
import datetime
import math
import os
import random
import re
import shutil
import subprocess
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
        except Exception:
            pass
    return fallback


ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

# Single source of truth for terminal bounds across every view in this TUI.
MIN_TERM_W = 36
MAX_TERM_W = 116
MIN_TERM_H = 12
MAX_TERM_H = 40


def _clamp_size(width, height):
    w = max(MIN_TERM_W, min(int(width), MAX_TERM_W))
    h = max(MIN_TERM_H, min(int(height), MAX_TERM_H))
    return w, h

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
    (255, 118, 92),
    (255, 179, 87),
    (112, 214, 255),
    (138, 168, 255),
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


def _gradient_line(line, row_idx, total_rows, enabled):
    if not enabled or not line:
        return line
    n = max(1, len(line) - 1)
    out = []
    stops = GRADIENT_STOPS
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
    out = []
    cur = 0
    for ch in text:
        w = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if cur + w > width:
            break
        out.append(ch)
        cur += w
    return "".join(out)


def _box_line(content, inner_w, color_on, border_code="38;2;92;110;145"):
    bar = _c("│", border_code, color_on)
    return f"{bar} {_pad(content, inner_w)} {bar}"


def _box_rule(left, mid, right, inner_w, color_on, border_code="38;2;92;110;145"):
    return _c(left + (mid * (inner_w + 2)) + right, border_code, color_on)


def _status_badge(svc, color_on=False):
    # Pure ASCII-width symbols keep every terminal aligned identically.
    if svc["alive"] and (svc["port"] <= 0 or svc["portOk"]):
        return _c("* OK  ", "38;2;94;229;148;1", color_on)
    if svc["alive"]:
        return _c("! WARN", "38;2;255;196;92;1", color_on)
    if svc["expectedOff"]:
        return _c("- OFF ", "38;2;130;138;155", color_on)
    return _c("x DOWN", "38;2;255;104;107;1", color_on)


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


def render_screensaver_frame(
    width=78,
    height=24,
    frame_no=0,
    names=None,
    color=None,
    seed=42,
    art_lines=None,
    voice_state="PROCESSING",
    active_mode="HANDS-FREE",
    show_orb=True,
):
    """Render unified green code-rain screensaver with optional neural voice orb."""
    color_on = _use_color(color)
    width, height = _clamp_size(width, height)
    rng = random.Random(seed + frame_no * 3)
    sil_src = art_lines if art_lines else AGENT_SILHOUETTE
    sil_h = len(sil_src)
    sil_w = max((len(ln) for ln in sil_src), default=1)

    # Burn-in protection: fade out/in and jump to a new random spot every ~5s
    cycle_len = 28  # ~5.0s at 0.18s/frame
    cycle_idx = frame_no // cycle_len
    phase = frame_no % cycle_len
    if phase < 4:
        alpha = (phase + 1) / 4.0
    elif phase >= cycle_len - 4:
        alpha = max(0.0, (cycle_len - 1 - phase) / 4.0)
    else:
        alpha = 1.0

    pos_rng = random.Random(seed + cycle_idx * 97)
    max_y = max(0, height - sil_h - 1)
    max_x = max(0, width - sil_w)
    top_y = pos_rng.randint(0, max_y) if max_y > 0 else 0
    left_x = pos_rng.randint(0, max_x) if max_x > 0 else 0

    active_names = [n for n in (names or []) if n]
    name_tag = f"[{', '.join(active_names[:3])}]" if active_names else "[AGENTS ONLINE]"

    # Neural orb center drifts gently around screen center
    cx = width / 2.0 + math.sin(frame_no * 0.08) * (width * 0.06)
    cy = height / 2.0 + math.cos(frame_no * 0.06) * (height * 0.05)
    aspect = 2.05
    speed = {"IDLE": 0.14, "LISTENING": 0.34, "PROCESSING": 0.55}.get(voice_state, 0.35)
    pulse = 1.0 + (0.12 if voice_state == "IDLE" else 0.2) * math.sin(frame_no * speed)
    t = frame_no * speed
    max_r = min((width / aspect) * 0.38, height * 0.40)
    core_r = max_r * 0.44 * pulse
    ring_r = max_r * 0.88

    # Column heads drift downward deterministically per frame
    col_rng = random.Random(seed)
    heads = [(col_rng.randint(0, height * 2) + frame_no) % (height + 8) for _ in range(width)]

    lines = []
    for y in range(height):
        row = []
        sil_y = y - top_y
        for x in range(width):
            dx = (x - cx) / aspect
            dy = y - cy
            dist_orb = math.hypot(dx, dy)
            ang = math.atan2(dy, dx)
            in_sil = (not show_orb) and 0 <= sil_y < sil_h and left_x <= x < left_x + len(sil_src[sil_y])
            sil_ch = sil_src[sil_y][x - left_x] if in_sil else " "
            dist = heads[x] - y

            orb_ch = None
            orb_rgb = None
            orb_bold = False
            if show_orb and height >= 12:
                wobble = 0.16 * math.sin(ang * 5 + t * 1.4) + 0.12 * math.cos(ang * 7 - t * 1.1)
                eff_r = dist_orb - wobble * (max_r * 0.22)
                if eff_r < core_r * 0.46:
                    orb_ch = "@" if (x + y + frame_no) % 2 == 0 else "*"
                    orb_rgb = (255, 232, 210)
                    orb_bold = True
                elif eff_r < core_r * 0.90:
                    shade = math.sin(ang * 9 + dist_orb * 3.0 - t * 2.0)
                    orb_ch = "#" if shade > 0.2 else ("%" if shade > -0.2 else "~")
                    orb_rgb = (255, 92, 62) if voice_state != "IDLE" else (180, 72, 64)
                    orb_bold = shade > 0.35
                elif abs(dist_orb - ring_r) < 0.38 and (int((ang + math.pi) * 12) + frame_no // 2) % 3 != 0:
                    orb_ch = "+" if (abs(dx) < 0.8 or abs(dy) < 0.5) else "·"
                    orb_rgb = (200, 72, 56) if voice_state != "IDLE" else (110, 52, 48)

            if orb_ch is not None:
                row.append(_rgb(orb_ch, *orb_rgb, color_on, bold=orb_bold))
            elif in_sil and sil_ch != " " and alpha > 0.05:
                if sil_ch in ("▓", "▀", "═"):
                    r, g, b = int(210 * alpha), int(255 * alpha), int(215 * alpha)
                    row.append(_rgb(sil_ch, r, g, b, color_on, bold=alpha > 0.6))
                else:
                    r, g, b = int(64 * alpha), int(232 * alpha), int(112 * alpha)
                    row.append(_rgb(sil_ch, r, g, b, color_on, bold=alpha > 0.6))
            elif dist == 0:
                ch = rng.choice(RAIN_GLYPHS)
                row.append(_c(ch, "38;2;225;255;225;1", color_on))
            elif 0 < dist < 5:
                ch = rng.choice(RAIN_GLYPHS)
                row.append(_c(ch, "38;2;56;214;104", color_on))
            elif 5 <= dist < 11:
                ch = rng.choice(RAIN_GLYPHS)
                row.append(_c(ch, "38;2;22;118;54", color_on))
            else:
                row.append(" ")
        lines.append("".join(row))

    # Overlay date+time clock on top line and unified status/hint on bottom
    if height >= 4:
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        clk = _clip(f" {now_str}  ·  ● {voice_state}  ·  {active_mode} ", width)
        clk_pad = max(0, (width - _disp_width(clk)) // 2)
        lines[0] = _c((" " * clk_pad) + clk, "38;2;165;255;190;1", color_on)
        hint = _clip(f"{name_tag}  [Space]상태 [1/2/3]모드 [a]오브/아트 [Esc]복귀", width)
        pad_x = max(0, (width - _disp_width(hint)) // 2)
        plain_line = (" " * pad_x) + hint
        lines[-1] = _c(plain_line, "38;2;120;245;155;1", color_on)
    return "\n".join(lines)


VOICE_STATES = ("IDLE", "LISTENING", "PROCESSING")
VOICE_MODES = ("HANDS-FREE", "VISION", "PILOT")


def render_voice_frame(
    width=78,
    height=24,
    frame_no=0,
    state="PROCESSING",
    active_mode="HANDS-FREE",
    app_name=None,
    color=None,
):
    """Render a neural voice HUD using pure ASCII + ANSI RGB."""
    color_on = _use_color(color)
    width, height = _clamp_size(width, height)
    title = " · ".join(list((app_name or core.APP_NAME).upper()))
    cx = width / 2.0
    cy = (height - 6) / 2.0 + 1.5
    aspect = 2.05  # terminal chars are taller than wide

    speed = {"IDLE": 0.14, "LISTENING": 0.34, "PROCESSING": 0.55}.get(state, 0.3)
    pulse = 1.0 + (0.08 if state == "IDLE" else (0.16 if state == "LISTENING" else 0.22)) * math.sin(frame_no * speed)
    t = frame_no * speed

    # Palette shifts subtly by state while staying in the glowing red-amber neural aesthetic
    if state == "LISTENING":
        core_rgb = (255, 225, 195)
        mid_rgb = (255, 115, 70)
        ring_rgb = (180, 62, 42)
        dot_code = "38;2;255;120;70;1"
    elif state == "IDLE":
        core_rgb = (255, 180, 160)
        mid_rgb = (185, 62, 55)
        ring_rgb = (98, 36, 36)
        dot_code = "38;2;185;95;90;1"
    else:
        core_rgb = (255, 240, 225)
        mid_rgb = (255, 68, 52)
        ring_rgb = (140, 32, 30)
        dot_code = "38;2;255;64;52;1"

    canvas = [[" " for _ in range(width)] for _ in range(max(4, height - 5))]
    orb_h = len(canvas)
    max_r = min((width / aspect) * 0.44, orb_h * 0.48)
    outer_r = max_r * 0.96
    inner_r = max_r * 0.72
    core_r = max_r * 0.42 * pulse

    for y in range(orb_h):
        for x in range(width):
            dx = (x - cx) / aspect
            dy = y - cy
            dist = math.hypot(dx, dy)
            ang = math.atan2(dy, dx)

            # Organic swirling neural core using layered trigonometric waves
            wobble = (
                0.18 * math.sin(ang * 5 + t * 1.4)
                + 0.14 * math.cos(ang * 7 - t * 1.1)
                + 0.10 * math.sin(dist * 2.2 - t * 1.8)
            )
            eff_r = dist - wobble * (max_r * 0.25)

            if eff_r < core_r * 0.48:
                ch = "@" if (x + y + frame_no) % 2 == 0 else "*"
                canvas[y][x] = _rgb(ch, *core_rgb, color_on, bold=True)
            elif eff_r < core_r * 0.85:
                shade = math.sin(ang * 9 + dist * 3.1 - t * 2.2)
                ch = "#" if shade > 0.25 else ("%" if shade > -0.2 else "~")
                canvas[y][x] = _rgb(ch, *mid_rgb, color_on, bold=shade > 0.35)
            elif eff_r < core_r * 1.15:
                ch = "." if (math.sin(ang * 13 + t * 2.0) > 0.1) else ":"
                canvas[y][x] = _rgb(ch, *ring_rgb, color_on)
            elif abs(dist - inner_r) < 0.38:
                tick = math.sin(ang * 24 + t * 0.5)
                ch = "-" if abs(dy) < abs(dx) * 0.5 else "|"
                if tick > 0.55:
                    canvas[y][x] = _rgb("+", *mid_rgb, color_on)
                elif tick > -0.2:
                    canvas[y][x] = _rgb(ch, *ring_rgb, color_on)
            elif abs(dist - outer_r) < 0.42:
                # 4 cardinal compass ticks + fine outer ring
                if abs(dx) < 0.8 or abs(dy) < 0.5:
                    canvas[y][x] = _rgb("+", *mid_rgb, color_on, bold=True)
                elif (int((ang + math.pi) * 14) + frame_no // 2) % 3 != 0:
                    canvas[y][x] = _rgb("·", *ring_rgb, color_on)

    # Top HUD title line
    header = f"  {_rgb(_clip(title, max(8, width - 2)), 255, 78, 60, color_on, bold=True)}"
    sub = f"  {_rgb(_clip('NEURAL VOICE INTERFACE  ·  PLACEHOLDER HUD', max(8, width - 2)), 175, 105, 105, color_on)}"
    lines = [header, sub]
    for row in canvas:
        lines.append("".join(row))

    # State indicator
    st_text = _clip(f"● {state}", width)
    st_pad = max(0, (width - _disp_width(st_text)) // 2)
    lines.append((" " * st_pad) + _c(st_text, dot_code, color_on))

    # Pill buttons row for active voice modes
    pills = []
    for mode in VOICE_MODES:
        lbl = f" {mode} ON " if mode == active_mode else f" {mode} "
        if color_on and mode == active_mode:
            pills.append(f"\x1b[48;2;230;52;42;38;2;255;255;255;1m{lbl}\x1b[0m")
        elif color_on:
            pills.append(f"\x1b[38;2;215;110;100m[{lbl.strip()}]\x1b[0m")
        else:
            pills.append(f"<{lbl.strip()}>" if mode == active_mode else f"[{lbl.strip()}]")
    pill_line = "   ".join(pills)
    if _disp_width(pill_line) > width:
        pill_line = _clip(ANSI_RE.sub("", pill_line), width)
    p_pad = max(0, (width - _disp_width(pill_line)) // 2)
    lines.append((" " * p_pad) + pill_line)

    # Bottom command/keybar
    footer = _clip("[Space] 상태전환  [1/2/3] 모드  [v/Esc] 복귀  [q] 종료", width)
    f_pad = max(0, (width - _disp_width(footer)) // 2)
    lines.append((" " * f_pad) + _rgb(footer, 165, 120, 120, color_on))
    return "\n".join(lines)


def _format_fkey_bar(items, inner_w, color_on):
    parts = []
    for key, label in items:
        if color_on:
            k_s = f"\x1b[48;2;56;126;214;38;2;255;255;255;1m {key} \x1b[0m"
            l_s = f"\x1b[48;2;28;36;54;38;2;215;224;240m {label} \x1b[0m"
            parts.append(k_s + l_s)
        else:
            parts.append(f"[{key}] {label}")
    sep = "" if color_on else " "
    bar = sep.join(parts)
    if color_on:
        pad = max(0, inner_w - _disp_width(bar))
        return bar + f"\x1b[48;2;28;36;54m{' ' * pad}\x1b[0m"
    return _pad(bar, inner_w)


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
):
    """Render a gradient dual-bar dashboard frame."""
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
            _c("^ UPDATE", "38;2;255;196;92;1", color_on)
            if update_info.get("update_available")
            else _c("* UP TO DATE", "38;2;94;229;148", color_on)
        )
    else:
        upd_badge = ""

    ssh_state = ssh.get("state", "none")
    ssh_age = ssh.get("ageSeconds")
    ssh_label = f"SSH: {ssh_state}" + (f" ({ssh_age}s)" if ssh_age is not None else "")
    ssh_code = (
        "38;2;94;229;148"
        if ssh_state == "fresh"
        else ("38;2;255;196;92" if ssh_state == "stale" else "38;2;130;138;155")
    )

    fkeys = [
        ("j/k", "이동"),
        ("s", "시작"),
        ("x", "정지"),
        ("r", "갱신"),
        ("u", "업데이트"),
        ("/", "필터"),
        ("l", "로그"),
        ("m", "스크린세이버"),
        ("q", "종료"),
    ]

    devices = ssh.get("devices") or []
    dev_line = ""
    if devices:
        dev_items = [
            f"{d['name']} {_c('OK', '38;2;94;229;148', color_on) if d['ok'] else _c('NG', '38;2;255;104;107', color_on)}"
            for d in devices
        ]
        dev_line = _c("DEVICES  ", "38;2;130;138;155", color_on) + "   ".join(dev_items)

    # Fit box inside shared terminal bounds (centered on ultrawide/TV).
    if max_width is not None:
        clamped_w, _ = _clamp_size(max_width, max_height if max_height is not None else MAX_TERM_H)
        inner_w = clamped_w - 4
        name_w = max(10, min(28, inner_w - 28))
    else:
        name_w = max((_disp_width(s["name"]) for s in services), default=14)
        name_w = max(24, min(name_w, 34))
        inner_w = max(
            74,
            *(_disp_width(b) for b in COMPACT_BANNER),
            _disp_width(dev_line),
            _disp_width(_format_fkey_bar(fkeys, 0, False)),
            name_w + 30,
        )

    eff_max_h = None
    if max_height is not None:
        _, eff_max_h = _clamp_size(max_width if max_width is not None else MAX_TERM_W, max_height)

    wide_ok = inner_w >= max(_disp_width(b) for b in COMPACT_BANNER)
    tall_ok = (eff_max_h is None) or (eff_max_h >= 26)
    show_banner = wide_ok and tall_ok
    banner_lines = (
        [_gradient_line(ln, i, len(COMPACT_BANNER), color_on) for i, ln in enumerate(COMPACT_BANNER)]
        if show_banner
        else []
    )

    # Center horizontally on ultrawide/TV terminals
    left_pad = ""
    if max_width is not None and max_width > inner_w + 4:
        left_pad = " " * ((max_width - (inner_w + 4)) // 2)

    rows = []
    for idx, svc in enumerate(shown):
        is_sel = idx == selected
        pointer = _c(">", "38;2;112;214;255;1", color_on) if is_sel else " "
        badge = _status_badge(svc, color_on=color_on)
        port_s = f":{svc['port']}" if svc["port"] > 0 else "-"
        task_s = svc["taskState"] or "-"
        name_text = _pad(_clip(svc["name"], name_w), name_w)
        if inner_w < 54:
            raw = f"{'>' if is_sel else ' '} {_status_badge(svc, color_on=False)} {name_text}"
            row_plain = f"{pointer} {badge} {name_text}"
        else:
            raw = f"{'>' if is_sel else ' '} {_status_badge(svc, color_on=False)}  {name_text}  {_pad(port_s, 6)}  {_pad(_clip(task_s, 8), 8)}"
            row_plain = f"{pointer} {badge}  {name_text}  {_pad(port_s, 6)}  {_pad(_clip(task_s, 8), 8)}"
        if is_sel and color_on:
            row_plain = f"\x1b[48;2;36;58;96;38;2;255;255;255;1m{_pad(raw, inner_w)}\x1b[0m"
        rows.append(row_plain)

    # Top title status bar
    now_s = now_full if inner_w >= 46 else now_short
    top_left = f" {_clip(app_name, max(8, inner_w - 12))}  {_clip(ver, max(0, inner_w - 22))}".rstrip()
    top_right = f"{now_s} "
    top_total = inner_w + 2
    if _disp_width(top_left) + _disp_width(top_right) + 1 > top_total:
        top_left = _clip(f" {app_name}", max(4, top_total - _disp_width(top_right) - 1))
    top_gap = max(1, top_total - _disp_width(top_left) - _disp_width(top_right))
    top_bar = top_left + (" " * top_gap) + top_right
    if color_on:
        top_bar = f"\x1b[48;2;32;74;135;38;2;245;248;255;1m{top_bar}\x1b[0m"

    meta_parts = [
        f"UP {_c(str(ok_cnt), '38;2;94;229;148;1', color_on)}/{len(services)}",
    ]
    if warn_cnt:
        meta_parts.append(f"WARN {_c(str(warn_cnt), '38;2;255;196;92;1', color_on)}")
    if down_cnt:
        meta_parts.append(f"DOWN {_c(str(down_cnt), '38;2;255;104;107;1', color_on)}")
    meta_parts.append(_c(ssh_label, ssh_code, color_on))
    ime_color = "38;2;255;196;92;1" if ime_lang == "한" else "38;2;112;214;255"
    meta_parts.append(_c(f"[{ime_lang}]", ime_color, color_on))
    if upd_badge and inner_w >= 62:
        meta_parts.append(upd_badge)
    if query or filtering:
        q_disp = f"/{query}{'_' if filtering else ''}"
        meta_parts.append(_c(f"FILTER {q_disp}", "38;2;112;214;255;1", color_on))
    meta_line = _clip("  |  ".join(meta_parts), inner_w)

    lines = [
        top_bar,
        _box_rule("╭", "─", "╮", inner_w, color_on),
    ]
    if banner_lines:
        for b in banner_lines:
            lines.append(_box_line(b, inner_w, color_on))
        sub = _rgb("   local control panel  ·  zero-dependency TUI", 160, 174, 198, color_on)
        lines.append(_box_line(sub, inner_w, color_on))
        lines.append(_box_rule("├", "─", "┤", inner_w, color_on))
    lines.append(_box_line(meta_line, inner_w, color_on))
    lines.append(_box_rule("├", "─", "┤", inner_w, color_on))

    if inner_w < 54:
        col_head = f"  {_pad('STATE', 6)} SERVICE"
    else:
        col_head = f"  {_pad('STATE', 6)}  {_pad('SERVICE', name_w)}  {_pad('PORT', 6)}  TASK"
    lines.append(_box_line(_c(col_head, "38;2;130;138;155;1", color_on), inner_w, color_on))

    # Vertical windowing so short terminals never push the header off-screen.
    chrome_lines = 8  # top_bar + top_rule + meta + sep + col_head + bottom_rule + fkey + msg/pad
    if banner_lines:
        chrome_lines += len(banner_lines) + 2
    if dev_line:
        chrome_lines += 2
    if show_logs:
        chrome_lines += 7
    if eff_max_h is not None:
        avail_rows = max(1, eff_max_h - chrome_lines)
    else:
        avail_rows = len(rows)

    scroll_note = ""
    if len(rows) > avail_rows:
        win_start = max(0, min(selected - avail_rows // 2, len(rows) - avail_rows))
        win_end = win_start + avail_rows
        visible_rows = rows[win_start:win_end]
        scroll_note = f"{win_start + 1}-{win_end}/{len(rows)}"
    else:
        visible_rows = rows

    if not visible_rows:
        empty_msg = f"  (필터 '{query}' 결과 없음)" if query else "  (등록된 서비스 없음)"
        lines.append(_box_line(_c(_clip(empty_msg, inner_w), "38;2;130;138;155", color_on), inner_w, color_on))
    else:
        for row in visible_rows:
            lines.append(_box_line(row, inner_w, color_on))

    if scroll_note and (eff_max_h is None or len(lines) + 3 < eff_max_h):
        lines.append(_box_line(_c(f"  ↕ {scroll_note}", "38;2;130;138;155", color_on), inner_w, color_on))

    if dev_line:
        lines.append(_box_rule("├", "─", "┤", inner_w, color_on))
        lines.append(_box_line(_clip(dev_line, inner_w), inner_w, color_on))

    if show_logs:
        lines.append(_box_rule("├", "─", "┤", inner_w, color_on))
        lines.append(_box_line(_c("LOGS (recent)", "38;2;112;214;255;1", color_on), inner_w, color_on))
        tail = log_lines if log_lines is not None else []
        if not tail:
            lines.append(_box_line(_c("  (표시할 로그 없음)", "38;2;130;138;155", color_on), inner_w, color_on))
        else:
            for ln in tail[-5:]:
                lines.append(_box_line(_c("  " + _clip(ln, inner_w - 2), "38;2;180;190;210", color_on), inner_w, color_on))

    lines.append(_box_rule("╰", "─", "╯", inner_w, color_on))
    fkey_raw = _format_fkey_bar(fkeys, inner_w, color_on)
    if _disp_width(fkey_raw) > inner_w + 1:
        fkey_raw = _clip(ANSI_RE.sub("", fkey_raw), inner_w)
    lines.append(" " + fkey_raw)

    if message:
        lines.append(f"  {_rgb('>', 112, 214, 255, color_on, bold=True)} {_clip(message, max(10, inner_w - 4))}")
    if left_pad:
        lines = [left_pad + ln for ln in lines]
    if eff_max_h is not None and len(lines) > eff_max_h:
        lines = lines[:eff_max_h]
    return "\n".join(lines)


def _read_key(timeout=1.0):
    if os.name == "nt":
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch in ("\x00", "\xe0"):
                    ext = msvcrt.getwch()
                    return {"H": "up", "P": "down"}.get(ext, "")
                if ch == "\x08":
                    return "backspace"
                if ch == "\r":
                    return "enter"
                if ch == "\x1b":
                    return "esc"
                return ch
            time.sleep(0.05)
        return ""

    fd = sys.stdin.fileno()
    ready, _, _ = select.select([fd], [], [], timeout)
    if not ready:
        return ""
    ch = sys.stdin.read(1)
    if ch == "\x1b":
        more, _, _ = select.select([fd], [], [], 0.05)
        if more:
            seq = sys.stdin.read(2)
            return {"[A": "up", "[B": "down"}.get(seq, "")
        return "esc"
    if ch in ("\x7f", "\x08"):
        return "backspace"
    if ch in ("\r", "\n"):
        return "enter"
    return ch


def _enable_vt_on_windows():
    if os.name == "nt":
        os.system("")


def run_tui(config_path, screensaver_img=None):
    config_path = os.path.abspath(config_path)
    base_dir = os.path.dirname(config_path)
    _enable_vt_on_windows()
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
    ss_show_orb = True
    voice_state_idx = 2  # start in PROCESSING for visual pop
    voice_mode_idx = 0
    ime_lang = _detect_ime_lang("EN")
    ss_frame = 0
    last_input = time.monotonic()
    idle_seconds = 60.0
    update_info = core.check_update(base_dir, fetch=False)
    status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)

    old_attrs = None
    if os.name != "nt" and sys.stdin.isatty():
        fd = sys.stdin.fileno()
        old_attrs = termios.tcgetattr(fd)
        tty.setcbreak(fd)

    try:
        while True:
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

            if screensaver:
                ts = shutil.get_terminal_size((78, 24))
                sw, sh = _clamp_size(ts.columns, ts.lines - 1)
                names = [s["name"] for s in all_services if s.get("alive")]
                custom_art = load_screensaver_art(ss_img, target_width=max(24, min(sw - 6, 56))) if ss_img else None
                frame = render_screensaver_frame(
                    width=sw,
                    height=sh,
                    frame_no=ss_frame,
                    names=names,
                    art_lines=custom_art,
                    voice_state=VOICE_STATES[voice_state_idx],
                    active_mode=VOICE_MODES[voice_mode_idx],
                    show_orb=ss_show_orb,
                )
                ss_frame += 1
                sys.stdout.write("\x1b[2J\x1b[H" + frame + "\n")
                sys.stdout.flush()
                key = _read_key(timeout=0.16)
                if key:
                    last_input = time.monotonic()
                    if key in KO_TO_EN_KEY:
                        ime_lang = "한"
                    elif len(key) == 1 and key.isascii() and key.isalpha():
                        ime_lang = "EN"
                    kl = normalize_hotkey(key)
                    if key in (" ", "enter"):
                        voice_state_idx = (voice_state_idx + 1) % len(VOICE_STATES)
                    elif key in ("1", "2", "3"):
                        voice_mode_idx = int(key) - 1
                    elif kl == "a":
                        ss_show_orb = not ss_show_orb
                    else:
                        screensaver = False
                        message = "스크린세이버 종료"
                continue

            logs = _read_tail_logs(base_dir, limit=5) if show_logs else None
            ts = shutil.get_terminal_size((80, 24))
            ime_lang = _detect_ime_lang(ime_lang)
            frame = render_frame(
                status,
                selected=selected,
                message=message,
                update_info=update_info,
                query=query,
                show_logs=show_logs,
                log_lines=logs,
                filtering=filtering,
                max_width=ts.columns,
                max_height=max(10, ts.lines - 1),
                ime_lang=ime_lang,
            )
            sys.stdout.write("\x1b[?25l\x1b[2J\x1b[H" + frame + "\n")
            sys.stdout.flush()

            key = _read_key(timeout=1.5)
            if not key:
                if time.monotonic() - last_input >= idle_seconds:
                    screensaver = True
                    ss_frame = 0
                    continue
                status = core.build_status(config_path, force=False, base_dir=base_dir, include_overview=False)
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
            if kl == "q" or key == "esc":
                break
            if kl == "m":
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
                status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)
                message = "새로고침 완료"
                continue
            if kl == "u":
                loading = render_frame(
                    status,
                    selected=selected,
                    message="원격 저장소에서 업데이트 확인 중...",
                    update_info=update_info,
                    query=query,
                    show_logs=show_logs,
                    log_lines=logs,
                )
                sys.stdout.write("\x1b[2J\x1b[H" + loading + "\n")
                sys.stdout.flush()
                update_info = core.check_update(base_dir, fetch=True)
                if update_info["fetch_error"]:
                    message = f"fetch 실패: {update_info['fetch_error']}"
                elif update_info["update_available"]:
                    message = f"업데이트 있음: {update_info['remote']['label']}"
                else:
                    message = f"이미 최신 버전입니다: {update_info['running']['label']}"
                continue
            if kl == "s" and services:
                target = core.find_service(config_path, services[selected]["name"])
                try:
                    res = core.start_service(target)
                    message = f"{target['name']}: {res}"
                except Exception as err:
                    message = f"시작 실패: {err}"
                status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)
                continue
            if kl == "x" and services:
                target = core.find_service(config_path, services[selected]["name"])
                try:
                    pids = core.stop_service(config_path, target)
                    message = f"{target['name']}: stopped pids={pids}"
                except Exception as err:
                    message = f"정지 실패: {err}"
                status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)
                continue
    finally:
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
        meta = core.load_meta(config_path)
        print(render_voice_frame(app_name=meta["appName"], color=True if args.color else None))
        return 0
    if args.screensaver_once:
        config_path = os.path.abspath(args.config)
        base_dir = os.path.dirname(config_path)
        status = core.build_status(config_path, force=False, base_dir=base_dir, include_overview=False)
        names = [s["name"] for s in (status.get("services") or []) if s.get("alive")]
        custom_art = load_screensaver_art(args.screensaver_img, target_width=44) if args.screensaver_img else None
        print(render_screensaver_frame(names=names, color=True if args.color else None, art_lines=custom_art))
        return 0
    if args.once:
        config_path = os.path.abspath(args.config)
        base_dir = os.path.dirname(config_path)
        status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)
        update_info = core.check_update(base_dir, fetch=False)
        print(render_frame(status, selected=0, update_info=update_info, color=True if args.color else None))
        return 0
    return run_tui(args.config, screensaver_img=args.screensaver_img)


if __name__ == "__main__":
    raise SystemExit(main())
