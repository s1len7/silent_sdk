# Voice HUD 화면(뉴럴 오브 + 상태 표시 + 키바) 렌더링.


from __future__ import annotations

import math

import core

from tui_screensaver import SS_ASPECT, SS_GLYPHS, SS_SPEED
from tui_style import (
    _clamp_size,
    _clip,
    _disp_width,
    _fps_tag,
    _overlay_right,
    _rgb,
    _theme_palette,
    _use_color,
)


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


VOICE_FOOTER = "[Space] 상태전환  [a] 오브  [Esc/아무 키] 복귀"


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
