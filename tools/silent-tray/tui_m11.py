# M11 탭(읽기 전용 듀얼 패널): 웹 M11 탭과 같은 web/tui_page.m11_listing() 목록을 그린다.


from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys

from tui_repo import repo_size_root
from tui_style import _clip, _disp_width, _pad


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
