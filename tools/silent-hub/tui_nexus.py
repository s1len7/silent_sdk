# Nexus 화면: VUI + 채팅 패널 + SYS 리소스 패널의 레이아웃·명령·입력 처리·렌더.
# 레이아웃 함수(nexus_chat_layout·nexus_sys_layout 등)가 히트박스와 렌더의 단일 정본이다.


from __future__ import annotations

import math
import sys

import core

from tui_keys import normalize_hotkey
from tui_screensaver import (
    SS_ASPECT,
    SS_DRIFT,
    SS_ORB,
    SS_ORB_LEVEL_SCALE_MAX,
    render_spectrum_bars,
    render_vui_frame,
)
from tui_style import (
    ANSI_RE,
    MIN_TERM_H,
    _c,
    _clamp_size,
    _clip,
    _disp_width,
    _fg_code,
    _overlay_ansi,
    _pad,
    _theme_palette,
    _use_color,
)


# --- Nexus 채팅 패널 문구·슬래시 명령 ---
NEXUS_CHAT_TITLE = " silent-hub chat "
NEXUS_CHAT_TITLE_MIN = " silent-hub chat · 최소화 "
NEXUS_CHAT_TITLE_MIN_HINT = " silent-hub chat · 최소화 ([□] 클릭 복원) "
NEXUS_MIN_BUTTON = "[_]"
NEXUS_RESTORE_BUTTON = "[□]"
NEXUS_MONITOR_COMMANDS = ("/monitor", "/mon", "/모니터")
NEXUS_RAIN_COMMANDS = ("/rain", "/레인")
NEXUS_REPO_COMMANDS = ("/repo", "/disk", "/디스크", "/storage", "/용량")
NEXUS_THEME_COMMANDS = ("/theme", "/테마")
NEXUS_SYS_COMMANDS = ("/sys", "/리소스")
NEXUS_BLUR_HINT = " [클릭] 채팅 포커스 · [m] 모니터 · [r] 레인 "

# --- Nexus SYS 리소스 패널 단일 정본 상수 --- (TUI·웹이 같은 레이아웃 계산을 쓴다)
NEXUS_SYS_TITLE = " SYS "
NEXUS_SYS_WIDE_MIN_WIDTH = 72  # 이 폭 이상이면 상단 우측 박스 배치를 시도한다
NEXUS_SYS_MIN_BOX_W = 13       # 제목줄(`┌─ SYS ─[_]─┐`)과 값 한 칸이 들어가는 최소 폭
NEXUS_SYS_WIDE_BOX_W = 38      # 게이지 10칸 + 상세(11.4/16.0G)까지 들어가는 선호 폭
NEXUS_SYS_WARN_PCT = 75.0
NEXUS_SYS_CRIT_PCT = 90.0
NEXUS_SYS_POLL_SECONDS = 2.0   # 리소스 조회 주기(매 프레임 조회 금지)

# --- Nexus 채팅창 높이 조절 (경계선 드래그·/height·tmp/tui-state.json chatHeight)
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

    render_vui_frame의 max_r·orb_r·유영 진폭 공식을 그대로 써서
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
    포커스가 없으면(최소화 포함) 공통 탭 전환은 호출부가 처리하고, 여기서는 단축키 m(모니터 화면)·r(코드레인 토글)·q(Services 복귀)와 Enter·/(포커스)를 받는다.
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
        if normalize_hotkey(key) == "q":
            # 블러(1줄 바) 상태의 q는 다른 탭과 같은 뒤로/종료 공통 키다(포커스 중에는 채팅 문자 입력).
            res["command"] = "exit"
        elif normalize_hotkey(key) == "m":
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


def _vui_renderer():
    """VUI 상단(뉴럴 오브 + 코드레인)을 그릴 render_vui_frame을 고른다.

    tui.py 진입점이 재수출한 이름을 패치하면(테스트·임베더) 그 함수를 쓰고,
    아니면 이 모듈이 직접 쓰는 함수를 쓴다. 화면 합성의 진입점을 tui.py 하나로 유지한다.
    """
    entry = sys.modules.get("tui")
    if entry is not None and getattr(entry, "render_vui_frame", None) is not None:
        return entry.render_vui_frame
    return render_vui_frame


def render_nexus_frame(width=78, height=24, frame_no=0, names=None, color=None,
                       voice_state="PROCESSING", show_orb=True, show_rain=True, fps=None,
                       chat_log=None, chat_input="", minimized=False, focused=True,
                       version=None, theme=None,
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
    # VUI 하단 힌트(hint="")는 Nexus에서 그리지 않는다: 화면별 키 안내는 채팅 입력줄의
    # NEXUS_BLUR_HINT가 맡고, [Space]상태·[Esc]복귀 같은 스크린세이버 전용 키는 Nexus에서 무동작이다.
    top = _vui_renderer()(width=width, height=vui_h, frame_no=frame_no,
                                   names=names, color=color, voice_state=voice_state,
                                   show_orb=show_orb, show_rain=show_rain, fps=fps, version=version,
                                   theme=pal, voice_level=orb_arg, hint="")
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
        try:
            record = core.read_voice_caption() or {}
        except Exception:  # 캡션 파일을 못 읽어도 문구만이라도 그린다
            record = {}
        stage = str(record.get("stage") or "")
        cap = _clip(caption, max(0, cap_lay["width"] - 6))
        if cap:
            # 신호등 ●: 녹음·MCP 활성/요청 중은 빨강(녹화등), MCP 해제는 회색, 그 밖은 초록
            signal = core.caption_signal(stage)
            if signal == "red":
                dot = _c("●", _fg_code(pal["down"], True), color_on)
            elif signal == "idle":
                dot = _c("●", _fg_code(pal["off"]), color_on)
            else:
                dot = _c("●", _fg_code(pal["ok"], True), color_on)
            rendered_cap = dot + " " + cap
            cap_w = _disp_width("● " + cap)
            col = cap_lay["col"] + max(1, (cap_lay["width"] - cap_w) // 2)
            r = cap_lay["row"]
            if 0 <= r < len(top_lines):
                top_lines[r] = _overlay_ansi(top_lines[r], col, cap_w, rendered_cap)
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
