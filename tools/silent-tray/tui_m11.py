# M11 탭(읽기 전용 듀얼 패널): 웹 M11 탭과 같은 web/tui_page.m11_listing() 목록을 그린다.
# 크롬·테두리·머리글·상태줄·단축키줄은 활성 테마 팔레트(core.THEMES)를 따르고,
# 파일명 확장자색은 오리지날 Mdir III 색(tui_page.M11_EXT_COLORS, theme.ts 정본)을 그대로 쓴다.


from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys

from tui_repo import repo_size_root
from tui_style import (
    _bg_code,
    _bg_fg_code,
    _c,
    _clip,
    _disp_width,
    _pad,
    _theme_palette,
    _use_color,
)


M11_TUI_SORTS = ("name", "ext", "size", "date", "none")
M11_TUI_SORT_LABELS = {"name": "Name", "ext": "Ext", "size": "Size", "date": "Date", "none": "None"}
M11_MENU_ITEMS = (
    ("Enter/l", "열기"), ("Bksp/h", "상위"), ("↑↓/jk", "이동"), ("Space", "선택"),
    ("t", "정렬"), ("x", "숨김"), ("r", "새로고침"), ("b", "터미널 m11"), ("Esc/q", "복귀"),
)
M11_FALLBACK_FILE_RGB = (170, 170, 170)  # theme.ts gray (#AAAAAA) — listing.color가 없을 때만
M11_FALLBACK_DIR_RGB = (170, 85, 0)      # theme.ts brown (#AA5500)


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


def _m11_hex_rgb(value, fallback):
    """'#RRGGBB' 색 문자열을 RGB 튜플로 바꾼다. 형식이 다르면 fallback."""
    text = str(value or "")
    if len(text) == 7 and text.startswith("#"):
        try:
            return (int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16))
        except ValueError:
            return fallback
    return fallback


def _m11_paint(text, bg, fg, color_on, bold=False):
    if not color_on:
        return text
    return _c(text, _bg_fg_code(bg, fg, bold), True)


def _m11_bg_fill(count, bg, color_on):
    if count <= 0:
        return ""
    return _c(" " * count, _bg_code(bg), True) if color_on else " " * count


def _m11_fit(content, width, bg, color_on):
    """ANSI가 섞인 content를 width칸에 맞추고 남는 칸을 패널 배경색으로 채운다."""
    clipped = _clip(content, width)
    gap = max(0, width - _disp_width(clipped))
    return clipped + _m11_bg_fill(gap, bg, color_on)


def _m11_panel_side(lines, entries, *, panel_w, cursor, selected, show_cursor, title_text,
                    error="", pal=None, color_on=False, active=False,
                    default_file_rgb=M11_FALLBACK_FILE_RGB, default_dir_rgb=M11_FALLBACK_DIR_RGB,
                    start=0):
    """M11 듀얼 패널 한 쪽(테두리 포함 panel_w칸)을 테마 색으로 채운다."""
    pal = pal or _theme_palette(None)
    bg = pal["bg"]
    border_rgb = pal["border_bright"] if active else pal["border"]
    inner = max(4, panel_w - 2)
    left_part = _clip(f"═ {title_text} ", inner)
    rest = max(0, inner - _disp_width(left_part))
    top = _pad(_clip("╔" + left_part + "═" * rest + "╗", panel_w), panel_w)
    bottom = _pad(_clip("╚" + "═" * inner + "╝", panel_w), panel_w)
    name_w = max(6, inner - 32)
    head = (" " + _pad(_clip("Name", name_w), name_w) + " " + _pad("Ext", 4) + " "
            + _m11_left_pad("Size", 10) + " " + _pad("Modified", 14))

    def box_row(content):
        bar = _m11_paint("║", bg, border_rgb, color_on, active)
        return bar + _m11_fit(content, inner, bg, color_on) + bar

    lines.append(_m11_paint(top, bg, border_rgb, color_on, active))
    lines.append(box_row(_m11_paint(_pad(_clip(head, inner), inner), bg, pal["accent"], color_on, True)))
    if error and not entries:
        msg = _pad(_clip("  오류: " + str(error), inner), inner)
        lines.append(box_row(_m11_paint(msg, bg, pal["down"], color_on, True)))
    for offset, entry in enumerate(entries):
        is_cursor = bool(show_cursor) and (start + offset) == cursor
        mark = "▸" if is_cursor else " "
        is_selected = bool(selected) and entry.get("rel") in selected
        if is_selected:
            mark = "*"
        name = ".." if entry.get("is_up") else str(entry.get("name") or "")
        ext = "" if entry.get("is_up") else str(entry.get("ext") or "")
        size_text = str(entry.get("size_text") or "")
        time_text = str(entry.get("time") or "")
        name_area = (mark + _pad(_clip(name, name_w), name_w) + " "
                     + _pad(_clip(ext, 4), 4))
        meta_area = (" " + _m11_left_pad(_clip(size_text, 10), 10)
                     + " " + _pad(_clip(time_text, 14), 14))
        entry_fallback = default_dir_rgb if (entry.get("is_dir") or entry.get("is_up")) else default_file_rgb
        entry_rgb = _m11_hex_rgb(entry.get("color"), entry_fallback)
        if is_cursor:
            # 현재 커서 행만 테마 선택 막대 색으로 강조한다(다른 행까지 칠하지 않는다)
            row = _m11_paint(name_area + meta_area, pal["sel_bg"], pal["sel_fg"], color_on, True)
        elif is_selected:
            row = (_m11_paint(name_area, bg, entry_rgb, color_on, True)
                   + _m11_paint(meta_area, bg, pal["text_bright"], color_on, True))
        else:
            row = (_m11_paint(name_area, bg, entry_rgb, color_on)
                   + _m11_paint(meta_area, bg, pal["text_dim"], color_on))
        lines.append(box_row(row))
    lines.append(_m11_paint(bottom, bg, border_rgb, color_on, active))


def _m11_menu_line(pal, color_on):
    """하단 단축키 안내줄을 그린다. 키 이름은 강조색, 설명은 메뉴 배경색."""
    if not color_on:
        return " " + "  ".join(f"{key}={label}" for key, label in M11_MENU_ITEMS)
    parts = [_m11_paint(" ", pal["label_bg"], pal["label_fg"], True)]
    for index, (key, label) in enumerate(M11_MENU_ITEMS):
        if index:
            parts.append(_m11_paint("  ", pal["label_bg"], pal["label_fg"], True))
        parts.append(_m11_paint(key, pal["label_bg"], pal["accent"], True, True))
        parts.append(_m11_paint("=" + label, pal["label_bg"], pal["label_fg"], True))
    return "".join(parts)


def render_m11_frame(listing, *, width=78, height=24, cursor=0, selected=None,
                     error="", active_panel=0, theme=None, color=None):
    """M11 탭 터미널 본문: tui_page.m11_listing() 결과를 읽기 전용 듀얼 패널로 그린다.

    크롬·테두리·머리글·상태줄·단축키줄은 theme(기본 crt-green) 팔레트를 따르고,
    파일명 확장자색은 entry['color'](오리지널 Mdir III 색)를 그대로 쓴다.
    반환값은 width칸·height줄 안에 맞춘 본문 문자열(앱 쉘 본문 높이에 맞춤).
    """
    width, height = max(20, int(width)), max(10, int(height))
    selected = set(selected or ())
    listing = listing if isinstance(listing, dict) else None
    pal = _theme_palette(theme)
    color_on = _use_color(color)
    try:
        page_mod = _load_tui_page_module()
        default_file_rgb = _m11_hex_rgb(page_mod.M11_DEFAULT_FILE_COLOR, M11_FALLBACK_FILE_RGB)
        default_dir_rgb = _m11_hex_rgb(page_mod.M11_DIR_COLOR, M11_FALLBACK_DIR_RGB)
    except Exception:  # tui_page를 못 읽어도 기본 Mdir III 색으로 계속 그린다
        default_file_rgb, default_dir_rgb = M11_FALLBACK_FILE_RGB, M11_FALLBACK_DIR_RGB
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
    top_line = _m11_paint(_pad(_clip(top_line, width), width), pal["top_bg"], pal["text_bright"], color_on, True)

    sort_name = str((listing or {}).get("sort") or "name")
    status = (f" {counts.get('files', 0)} File  {counts.get('dirs', 0)} Dir  {counts.get('bytes_text', '0')} Byte"
              f"  {counts.get('free_text', '0')} Free  Sel:{len(selected)}  Sort:{M11_TUI_SORT_LABELS.get(sort_name, sort_name)}")
    if (listing or {}).get("show_hidden"):
        status += "  Hidden"
    if error:
        status = " 오류: " + str(error)
    status_fg = pal["down"] if error else pal["sel_fg"]
    status_line = _m11_paint(_pad(_clip(status, width), width), pal["sel_bg"], status_fg, color_on, True)
    menu_line = _m11_fit(_m11_menu_line(pal, color_on), width, pal["label_bg"], color_on)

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
                        show_cursor=show_cursor, title_text=side_title, error=error,
                        pal=pal, color_on=color_on, active=show_cursor,
                        default_file_rgb=default_file_rgb, default_dir_rgb=default_dir_rgb,
                        start=start)
        while len(out) < border_h + row_count:
            out.insert(len(out) - 1, "")
        return out[:border_h + row_count]

    bg = pal["bg"]

    def blank_row(border_rgb=None):
        bar = _m11_paint("║", bg, border_rgb or pal["border_bright"], color_on)
        return bar + _m11_bg_fill(panel_w - 2, bg, color_on) + bar

    if dual:
        left = side_block(active_panel % 2 == 0, "Left  " + base_title)
        right = side_block(active_panel % 2 == 1, "Right " + base_title)
        left_border = pal["border_bright"] if active_panel % 2 == 0 else pal["border"]
        right_border = pal["border_bright"] if active_panel % 2 == 1 else pal["border"]
        blank_left = _m11_paint("║", bg, left_border, color_on) + _m11_bg_fill(panel_w - 2, bg, color_on) + _m11_paint("║", bg, left_border, color_on)
        blank_right = _m11_paint("║", bg, right_border, color_on) + _m11_bg_fill(panel_w - 2, bg, color_on) + _m11_paint("║", bg, right_border, color_on)
        sep = _m11_paint(" │ ", bg, pal["border"], color_on)
        panel_lines = []
        for l_line, r_line in zip(left, right):
            l_text = blank_left if l_line == "" else l_line
            r_text = blank_right if r_line == "" else r_line
            panel_lines.append(_clip(l_text + sep + r_text, width))
    else:
        panel_lines = [blank_row() if line == "" else line for line in side_block(True, "M11  " + base_title)]

    out = [top_line] + panel_lines + [status_line, menu_line]
    if len(out) > height:
        out = out[:height - 2] + [status_line, menu_line]
    blank_full = _m11_bg_fill(width, bg, color_on)
    while len(out) < height:
        out.insert(len(out) - 2, blank_full)
    return "\n".join(_pad(_clip(line, width), width) for line in out)
