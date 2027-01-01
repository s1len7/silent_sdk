# 코드레인 스크린세이버·VUI(뉴럴 오브 + 코드레인)와 스펙트럼 애널라이저 렌더링.
# SS_*·SPECTRUM_* 상수의 정본이며 웹 캔버스도 이 값을 주입받는다.
# 스크린세이버(render_screensaver_frame)는 코드레인 전용(오브 없음)이고,
# 오브는 Nexus 상단 VUI(render_vui_frame)에만 있다.


from __future__ import annotations

import colorsys
import datetime
import math
import os
import random
import shutil
import subprocess

import core

from tui_style import (
    ANSI_RE,
    MIN_TERM_H,
    _clamp_size,
    _clip,
    _compose_top_line,
    _disp_width,
    _fps_tag,
    _rgb,
    _scale_rgb,
    _theme_palette,
    _truncate_ansi,
    _use_color,
    _version_tag,
)


# Screensaver single source of truth: other renderers (web canvas test) inject
# these values instead of copying them, so console and web cannot drift apart.
SS_TARGET_FPS = 20
SS_FRAME_INTERVAL = 1.0 / SS_TARGET_FPS  # seconds per frame in the console loop
SS_BASE_INTERVAL = 0.16  # animation formulas were tuned at this interval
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
SS_HINT_SUFFIX = "[Space]상태 [r]레인 [Esc]복귀"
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


# --- 스펙트럼 애널라이저 ---
def _rain_head_offset(frame_no):
    return int(frame_no * SS_FRAME_INTERVAL * SS_RAIN_ROWS_PER_SEC)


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


# --- 스크린세이버 아트·VUI 오브 유영 ---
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


# --- VUI(뉴럴 오브 + 코드레인) 프레임 ---
def render_vui_frame(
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
    """Render the Nexus VUI: green code rain with the neural voice orb overlay.

    오브는 이 VUI(뉴럴 오브 + 코드레인)에만 있다. 스크린세이버는 render_screensaver_frame을
    쓰며 오브 없이 코드레인만 그린다.
    """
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


# --- 코드레인 전용 스크린세이버 프레임 ---
def render_screensaver_frame(
    width=78,
    height=24,
    frame_no=0,
    names=None,
    color=None,
    seed=SS_SEED,
    art_lines=None,
    voice_state="PROCESSING",
    show_rain=True,
    fps=None,
    version=None,
    theme=None,
):
    """Render the code-rain-only screensaver frame (no orb, no orb toggle).

    스크린세이버에는 오브가 없다. 오브가 있는 VUI는 render_vui_frame(Nexus 상단)이다.
    show_orb·voice_level 인자를 받지 않는다.
    """
    return render_vui_frame(
        width=width,
        height=height,
        frame_no=frame_no,
        names=names,
        color=color,
        seed=seed,
        art_lines=art_lines,
        voice_state=voice_state,
        show_orb=False,
        show_rain=show_rain,
        fps=fps,
        version=version,
        theme=theme,
    )
