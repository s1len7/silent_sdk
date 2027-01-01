# TUI 공용 스타일·ANSI·폭 계산·공용 상수.
# 콘솔(tui.py)과 웹(web/tui_page.py)이 같은 값을 쓰도록 상수의 정본을 둔다.


from __future__ import annotations

import os
import re
import shutil
import sys
import unicodedata

import core


# --- 공용 상수 ---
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


# 웹 음성인식 화면 색상 테마. 콘솔 팔레트(tui_screensaver.SS_COLORS)와 같은
# 그린 계열을 한곳에서 관리한다.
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


# --- 상단 줄 태그 ---
def _fps_tag(fps):
    return f"{fps:.0f}fps" if fps is not None else ""


def _overlay_right(line, tag, width):
    # 색상 코드 없는 평문 줄 오른쪽 끝에 태그를 얹는다
    if not tag or width <= len(tag):
        return line
    plain = ANSI_RE.sub("", line)
    return plain[: width - len(tag)].ljust(width - len(tag)) + tag


# --- 화면 크기·ANSI 폭 ---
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


# --- ANSI 색 ---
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


# --- 박스·줄 조립 ---
def _box_line(content, inner_w, color_on, border_code=None):
    if border_code is None:
        border_code = _fg_code(core.THEMES[core.DEFAULT_TUI_THEME]["border"])
    bar = _c("│", border_code, color_on)
    return f"{bar} {_pad(content, inner_w)} {bar}"


def _box_rule(left, mid, right, inner_w, color_on, border_code=None):
    if border_code is None:
        border_code = _fg_code(core.THEMES[core.DEFAULT_TUI_THEME]["border"])
    return _c(left + (mid * (inner_w + 2)) + right, border_code, color_on)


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


# --- 겹쳐 그리기·키 바 ---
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
