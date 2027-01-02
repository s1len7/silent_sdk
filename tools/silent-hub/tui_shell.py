# 공통 앱 쉘(탭 바·메뉴 바·상태표시줄)과 Settings 탭 렌더링.
# 좌표·탭 히트박스는 app_shell_layout() 한 곳에서만 계산한다.


from __future__ import annotations

import datetime

import core

from tui_keys import format_key_hints
from tui_style import (
    _bg_fg_code,
    _box_line,
    _box_rule,
    _c,
    _clamp_size,
    _clip,
    _clip_ellipsis,
    _disp_width,
    _fg_code,
    _pad,
    _theme_palette,
    _truncate_ansi,
    _use_color,
    _version_tag,
)


# --- Settings 탭 ---
SETTINGS_ROWS = ("theme", "rain", "voice", "prevView", "nextView")


def render_settings_frame(width=78, height=24, *, theme=None, theme_name=None,
                          rain=True, voice_backend="", keybindings=None, color=None,
                          selected=0, capture=None, message="", help_lines=None):
    """TUI Settings 탭: W/S·↑/↓·j/k 선택, Enter/Space 변경, r 새로고침, Esc/q Services.

    message가 있으면 값 목록 아래 안내 줄로 보여 준다(변경·실패 알림).
    """
    pal = _theme_palette(theme)
    color_on = _use_color(color)
    border_code = _fg_code(pal["border"])
    width, height = _clamp_size(width, height)
    inner_w = max(8, width - 4)
    kb = keybindings if isinstance(keybindings, dict) else core.DEFAULT_TUI_KEYBINDINGS
    values = [
        f"Theme       {theme_name}",
        f"Code rain   {'ON' if rain else 'OFF'}",
        f"Voice       {voice_backend or '-'}",
        f"Prev key    {kb.get('prevView')}",
        f"Next key    {kb.get('nextView')}",
    ]
    rows = [("> " if i == selected else "  ") + v for i, v in enumerate(values)]
    rows += [""]
    if help_lines is not None:
        # ? 도움말 오버레이: 정본 표의 전체 키 안내를 폭에 맞춰 보여 준다.
        rows.append("전체 키 안내 — [?] 또는 Esc 닫기")
        rows += [str(ln) for ln in help_lines]
    else:
        if message:
            rows.append(str(message))
        hint = format_key_hints("settings", "shell", width=inner_w)
        rows.append(hint + (" · 새 키를 누르세요" if capture else ""))
    lines = [_box_rule("╭", "─", "╮", inner_w, color_on, border_code)]
    for row in rows:
        lines.append(_box_line(_clip_ellipsis(row, inner_w), inner_w, color_on, border_code))
    while len(lines) < height - 1:
        lines.append(_box_line("", inner_w, color_on, border_code))
    lines.append(_box_rule("╰", "─", "╯", inner_w, color_on, border_code))
    return "\n".join(lines[:height])


# --- 공통 앱 쉘 (3단: 탭바·본문·상태바 / 확장형 4단: 메뉴바·탭바·본문·상태바) ---
# 좌표·탭 히트박스는 app_shell_layout() 한 곳에서만 계산하고 render_app_shell()과
# app_shell_click_tab()이 그 결과를 그대로 쓴다. tray-config.json tui.shell.menuBar로
# 4단(True, 기본)과 3단(False)을 전환하며, menuBar 슬롯은 좌표에 이미 포함돼 있다.
_TAB_LABELS = {
    "nexus": ("Nexus", "Nx"),
    "services": ("Services", "Svc"), "storage": ("Storage", "Stg"),
    "ssh": ("SSH", "SSH"),
    "tasks": ("Tasks", "Tsk"), "agents": ("Agents", "Agt"),
    "reason": ("Reason", "Rsn"),
    "scrcpy": ("Phones", "Phn"),
    "m11": ("M11", "M11"), "macros": ("Macros", "Mac"), "settings": ("Settings", "Set"),
}
# 순서는 core.VIEW_ORDER 정본 하나만 쓴다 (표시·클릭·방향키·웹·숫자키 공통)
APP_SHELL_TABS = tuple(
    {"view": v, "label": _TAB_LABELS[v][0], "short": _TAB_LABELS[v][1]}
    for v in core.VIEW_ORDER
)
# 전환 호환 별칭: 구 Monitor 탭(main·monitor) → Services, 구 Storage 하위 뷰(repo·repo_size) → Storage.
APP_SHELL_VIEW_ALIASES = dict(core.VIEW_ALIASES)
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


def _app_shell_header_line(menu_text, version, width, now=None):
    """상위 메뉴바(헤더) 한 줄: 왼쪽 메뉴 + 오른쪽 버전·현재 일시(YYYY-MM-DD HH:MM).

    좁은 창에서는 핵심인 일시를 먼저 지키고, 자리가 모자라면 버전을 빼고 그다음에 일시를 자른다.
    반환값은 항상 정확히 width칸이다.
    """
    width = max(0, int(width))
    menu = _clip(str(menu_text or ""), width)
    now_text = (now or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M")
    ver_tag = _version_tag(version)
    avail = width - _disp_width(menu) - 1
    right = ""
    if avail >= 1:
        if ver_tag and _disp_width(f"{ver_tag}  {now_text}") <= avail:
            right = f"{ver_tag}  {now_text}"
        elif _disp_width(now_text) <= avail:
            right = now_text
        else:
            right = _clip(now_text, avail)
    if not right:
        return _pad(menu, width)
    gap = max(1, width - _disp_width(menu) - _disp_width(right))
    return _pad(_clip(menu + " " * gap + right, width), width)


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
    errors=None,
    show_menu_bar=False,
    show_tab_bar=True,
    show_status_bar=True,
    color=None,
):
    """메뉴바(선택, 1줄)·탭 바(1줄)·본문·상태표시줄(1줄)을 합쳐 정확히 height줄을 만든다.

    모든 줄은 width칸을 넘지 않는다. 활성 탭은 `[label]`로 강조하고 비활성 탭은
    같은 폭의 ` label `로 자리를 유지해 탭 히트박스가 활성 탭에 따라 움직이지 않는다.
    버전과 현재 일시는 상위 메뉴바(헤더) 오른쪽에 표시한다(개별 탭 안에는 표시하지 않는다).
    errors는 core_errors 상태 정본(build_status의 errors) 목록이며, 비어 있지 않으면
    상태표시줄 앞쪽에 `! 오류 N (최근 source)`를 보여 준다(팝업 금지·로그와 같은 정본).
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
        menu_line = _app_shell_header_line(menu_text, version, width)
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
        tab_line = prefix + (" " * remaining)
        out[lay["tab_row"]] = tab_line

    if lay["status_row"] is not None:
        now_hm = datetime.datetime.now().strftime("%H:%M")
        state_s = str(state or "IDLE")
        voice_s = str(voice_backend or "-")
        # 숫자키 바로 가기는 TUI에서 1~9만 동작한다(10·11 탭은 ←/→·Shift+→·탭 클릭).
        # 웹은 VIEWS 길이만큼 1~11 숫자키가 있지만 render_app_shell은 콘솔 TUI 전용이다.
        num_tabs = min(9, len(APP_SHELL_TABS))
        status_text = f"◀/▶ 전환 · 1-{num_tabs} 탭"
        err_items = [e for e in (errors or []) if isinstance(e, dict)] if isinstance(errors, (list, tuple)) else []
        if err_items:
            latest_source = str(err_items[-1].get("source") or "").strip()
            status_text += f" · ! 오류 {len(err_items)}" + (f" ({latest_source})" if latest_source else "")
        status_text += f" · {state_s} · {_app_shell_theme_name(theme)} · {voice_s} · {now_hm}"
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
