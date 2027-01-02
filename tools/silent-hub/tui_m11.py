# M11 탭(단일 창 다중 열 그리드): 웹 M11 탭과 같은 web/tui_page.m11_listing() 목록을 그린다.
# 크롬·테두리·상태줄·단축키줄은 활성 테마 팔레트(core.THEMES)를 따르고,
# 파일명 확장자색은 오리지날 Mdir III 색(tui_page.M11_EXT_COLORS, theme.ts 정본)을 그대로 쓴다.
# 2단계 파일 쓰기(복사·이동·폴더 만들기·확인 후 삭제)의 핵심 로직도 이 모듈에 둔다.


from __future__ import annotations

from pathlib import Path
import errno
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error

import core
from tui_keys import TAB_EXTRA_KEYS, fit_hint_items, focus_badge, format_key_hints
from tui_repo import repo_size_root
from tui_style import (
    _bg_code,
    _bg_fg_code,
    _c,
    _clip,
    _clip_ellipsis,
    _disp_width,
    _pad,
    _theme_palette,
    _use_color,
)


M11_TUI_SORTS = ("name", "ext", "size", "date", "none")
M11_TUI_SORT_LABELS = {"name": "Name", "ext": "Ext", "size": "Size", "date": "Date", "none": "None"}
# F1 도움말 오버레이에 싣는 전체 단축키 표(하단 F키 바에는 원작 펑션키만 둔다).
M11_MENU_ITEMS = (
    ("Enter/l", "열기"), ("Bksp/h", "상위"), ("↑↓←→/jk", "이동"), ("Space", "선택"),
    ("c/F5", "복사"), ("m/F6", "이동"), ("K/F7", "폴더"), ("R/F2", "이름"), ("d/F8", "삭제"),
    ("v/F3", "보기"), ("e", "에이전트"), ("g", "결과"), ("[ ]", "드라이브"), ("/·^I/Alt+I", "찾기"),
    ("^L/n", "다음"), ("t", "정렬"), ("o", "방향"), ("x", "숨김"), ("a", "전체"),
    ("*", "반전"), ("r", "새로고침"), ("b", "터미널 m11"),
    ("Esc", "허브로"), ("Alt+X", "나가기"),
)
# 단일 창 그리드 하단의 F키 바(원작 Mdir III 펑션키). tui_keys 정본(내부 포커스 힌트)에서 파생한다.
M11_FOOTER_ITEMS = tuple(
    (it["keys"], it["label"])
    for it in TAB_EXTRA_KEYS["m11"]["inner"]["extra"]
    if str(it.get("keys") or "").startswith("F") or it.get("keys") == "Alt+X"
)
M11_HELP_MENU_ITEMS = (
    ("Esc/F1", "닫기"), ("↑↓/jk", "스크롤"), ("PgUp/PgDn", "페이지"),
)
M11_PREVIEW_MENU_ITEMS = (
    ("v/Esc", "닫기"), ("↑↓/jk", "스크롤"), ("PgUp/PgDn", "페이지"),
)
# 키 입력 디코더가 만든 토큰 → M11 논리 동작(원작 Mdir III 키 체계).
# 파일 찾기(find)는 Ctrl+I(Windows)·Alt+I 전용이다. Tab/Shift+Tab은 상위 탭 전환 키라
# POSIX에서 Ctrl+I가 Tab(0x09)과 같은 바이트여도 Tab을 찾기로 보지 않는다.
M11_KEY_ACTIONS = {
    "f1": "help",
    "f10": "mcd",
    "f11": "qcd",
    "f12": "menu",
    "alt+x": "quit",
    "alt+c": "copy",
    "alt+m": "move",
    "alt+r": "rename",
    "alt+k": "mkdir",
    "alt+d": "delete",
    "alt+v": "view",
    "alt+i": "find",
    "ctrl+i": "find",
    "ctrl+z": "attrs",
    "/": "command_line",
}
# 단일 창 다중 열 그리드: 최대 6열, 5~6열은 크기 열을 생략한다.
M11_GRID_MAX_COLS = 6
M11_GRID_MIN_CELL_W = 34       # 1~4열: mark+이름6+ext4+size8+time12
M11_GRID_MIN_CELL_W_NOSIZE = 21  # 5~6열: mark+이름6+ext4+time8 (크기 열 생략)
# 한 열의 행 수 상한. 창을 최대화해 세로가 길어져도 한 열이 무한정 길어지지 않게 하고
# 늘어난 가로 폭에 맞춰 열 수가 자연스럽게 늘어나게 한다(최대화 시 2~6열).
M11_GRID_MAX_ROWS_PER_COL = 15
M11_OP_MENU_ITEMS = (("Enter", "실행"), ("Esc", "취소"), ("Bksp", "지우기"))
M11_DELETE_MENU_ITEMS = (("y", "삭제 확인"), ("그 외", "취소"))
M11_AGENT_MENU_ITEMS = (("Esc", "닫기"), ("↑↓/jk", "스크롤"), ("PgUp/PgDn", "페이지"))
M11_AGENT_OP_MENU_ITEMS = (("Enter", "실행"), ("Tab", "에이전트"), ("Esc", "취소"))
# 2단계 파일 쓰기: 허용 루트 경계 안에서만 복사·이동·이름 변경·폴더 만들기·삭제를 한다.
M11_WRITE_OPS = ("copy", "move", "rename", "mkdir", "delete")
# 3단계 CLI 에이전트 연동: 새 셸 실행기를 만들지 않고 agent-bridge(/v1/chat/completions)만 쓴다.
M11_AGENT_MAX_PATHS = 20
M11_AGENT_PROMPT_MAX = 2000
M11_AGENT_MESSAGE_MAX_BYTES = 8 * 1024
M11_AGENT_REPLY_MAX_BYTES = 32 * 1024
M11_AGENT_REPLY_MAX_LINES = 200
M11_AGENT_TIMEOUT = 120
M11_AGENT_ALIAS_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
# 서버 프로세스 전역 실행 락: 동시에 1건만 실행하고 점유 중이면 409.
M11_AGENT_LOCK = threading.Lock()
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
    script_groups = (("run.ps1", "m11.ps1"), ("run.sh", "m11.sh"))
    if os.name != "nt":
        script_groups = (("run.sh", "m11.sh"), ("run.ps1", "m11.ps1"))
    for group in script_groups:
        for rel in group:
            cand = m11_dir / rel
            if not cand.is_file():
                continue
            if rel.endswith(".ps1"):
                cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(cand)]
            else:
                cmd = ["sh", str(cand)]
            return {"kind": "m11-script", "cmd": cmd, "cwd": str(root_path)}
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


def m11_quick_indices(entries, query):
    """이름에 query가 부분일치(대소문자 무시)하는 항목 인덱스. '..' 상위·드라이브 항목은 제외."""
    needle = str(query or "").strip().lower()
    if not needle:
        return []
    out = []
    for idx, entry in enumerate(entries or []):
        if not isinstance(entry, dict) or entry.get("is_up") or entry.get("is_drive"):
            continue
        if needle in str(entry.get("name") or "").lower():
            out.append(idx)
    return out


def m11_quick_jump(entries, query, start=0):
    """start(포함)부터 순환하며 query와 맞는 첫 항목 인덱스. 없으면 -1."""
    hits = m11_quick_indices(entries, query)
    if not hits or not entries:
        return -1
    hit_set = set(hits)
    total = len(entries)
    start = int(start) % total
    for offset in range(total):
        idx = (start + offset) % total
        if idx in hit_set:
            return idx
    return -1


def _m11_selectable_rels(entries):
    out = []
    for entry in entries or []:
        if not isinstance(entry, dict) or entry.get("is_up") or entry.get("is_drive"):
            continue
        rel = str(entry.get("rel") or entry.get("name") or "")
        if rel:
            out.append(rel)
    return out


def m11_select_all(entries, selected):
    """전체 선택/해제 토글('..' 제외). 모두 선택돼 있으면 해제, 아니면 전체 선택."""
    picked = set(selected or ())
    rels = _m11_selectable_rels(entries)
    if rels and all(rel in picked for rel in rels):
        for rel in rels:
            picked.discard(rel)
    else:
        for rel in rels:
            picked.add(rel)
    return picked


def m11_invert_selection(entries, selected):
    """선택 반전('..' 제외)."""
    picked = set(selected or ())
    for rel in _m11_selectable_rels(entries):
        if rel in picked:
            picked.discard(rel)
        else:
            picked.add(rel)
    return picked


def m11_toggle_reverse(reverse):
    """정렬 오름/내림차순 전환."""
    return not bool(reverse)


def m11_sort_indicator(sort, reverse):
    """상태줄 정렬 표시(예: 'Name ↓')."""
    label = M11_TUI_SORT_LABELS.get(str(sort or "name"), str(sort or "name"))
    return label + (" ↓" if reverse else " ↑")


def m11_op_targets(entries, cursor, selected):
    """파일 작업 대상 rel 목록: 선택 항목이 있으면 선택, 없으면 커서 항목('..' 제외)."""
    entries = list(entries or [])
    valid = {str(e.get("rel") or "") for e in entries
             if isinstance(e, dict) and not e.get("is_up") and not e.get("is_drive")}
    valid.discard("")
    picked = [str(r) for r in (selected or ()) if str(r) in valid]
    if picked:
        return picked
    try:
        idx = int(cursor)
    except (TypeError, ValueError):
        idx = -1
    if 0 <= idx < len(entries):
        entry = entries[idx]
        if isinstance(entry, dict) and not entry.get("is_up") and not entry.get("is_drive"):
            rel = str(entry.get("rel") or "")
            if rel in valid:
                return [rel]
    return []


def m11_dir_input(panel_path=""):
    """복사·이동·폴더 만들기 입력칸 기본값: 현재 패널 경로(끝에 '/')."""
    text = str(panel_path or "").replace("\\", "/").strip("/")
    return (text + "/") if text else "./"


def m11_rename_target(rel, new_name):
    """같은 폴더 안에서 이름만 바꾼 대상 rel 경로. 이름에 경로 구분자는 허용하지 않는다."""
    name = str(new_name or "").strip()
    if (not name or name in (".", "..") or "/" in name or "\\" in name
            or ":" in name or "\0" in name):
        raise _m11_error(400, "invalid name")
    base = str(rel or "").replace("\\", "/").strip("/")
    if "/" in base:
        return base.rsplit("/", 1)[0] + "/" + name
    return name


def m11_cycle_root(roots, current, step):
    """roots 목록에서 current의 앞/뒤 루트로 순환한다. 반환은 (index, root)."""
    items = list(roots or [])
    if not items:
        return 0, current
    try:
        idx = items.index(current)
    except ValueError:
        idx = 0
    idx = (idx + (1 if int(step) >= 0 else -1)) % len(items)
    return idx, items[idx]


def m11_roots_match(a, b):
    """두 루트 경로가 같은 곳을 가리키는지(대소문자·경로 구분자 정규화)."""
    if a is None or b is None or str(a) == "" or str(b) == "":
        return False
    return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


def m11_drive_letter(root_path, index=0):
    """드라이브 버튼 문자: Windows 드라이브는 드라이브 문자, POSIX 루트는 A부터 순서대로."""
    text = str(root_path or "")
    if len(text) >= 2 and text[1] == ":" and text[0].isalpha():
        return text[0].upper()
    return chr(ord("A") + (int(index) % 26))


def m11_drive_label(root_path):
    """드라이브 버튼에 붙일 짧은 라벨(드라이브 문자·루트의 마지막 폴더명)."""
    text = str(root_path or "")
    if len(text) >= 2 and text[1] == ":":
        return text[:2]
    stripped = text.rstrip("/\\")
    if not stripped:
        return "/"
    return stripped.replace("\\", "/").rsplit("/", 1)[-1] or stripped


def m11_display_items(entries, roots=None, current_root=None):
    """목록 항목 뒤에 [-A-] 드라이브 버튼 항목을 붙인 표시용 배열을 돌려준다.

    드라이브 항목은 is_drive=True·is_dir=True이고 name='[-A-]'·display_name='[-A-] label'이다.
    선택·파일 작업·빠른 찾기 대상에서는 제외된다.
    """
    items = list(entries or [])
    for index, root in enumerate(roots or []):
        root_text = str(root)
        letter = m11_drive_letter(root_text, index)
        label = m11_drive_label(root_text)
        items.append({
            "is_drive": True, "is_up": False, "is_dir": True, "is_symlink": False,
            "hidden": False, "name": "[-%s-]" % letter, "label": label,
            "display_name": "[-%s-] %s" % (letter, label),
            "root_path": root_text, "rel": "",
            "current": m11_roots_match(root_text, current_root),
        })
    return items


def m11_drive_step(display_items, cursor, step):
    """'['·']' : 선택막대를 드라이브 항목 사이로 이동한다(드라이브가 없으면 그대로)."""
    items = list(display_items or [])
    drives = [i for i, it in enumerate(items) if isinstance(it, dict) and it.get("is_drive")]
    if not drives:
        try:
            return max(0, int(cursor or 0))
        except (TypeError, ValueError):
            return 0
    try:
        cur = int(cursor or 0)
    except (TypeError, ValueError):
        cur = 0
    before = [d for d in drives if d <= cur]
    if not before:
        # 커서가 드라이브 앞(파일 목록)에 있으면 ]는 첫 드라이브, [는 마지막 드라이브로 간다
        return drives[0] if int(step) >= 0 else drives[-1]
    pos = drives.index(before[-1])
    nxt = (pos + (1 if int(step) >= 0 else -1)) % len(drives)
    return drives[nxt]


def m11_grid_columns(entry_count, width, height):
    """그리드 열 수(1~6): 화면 폭이 허용하는 최대 ∩ 항목 수에 맞는 필요한 열 수.

    열 우선 배치에서 한 화면에 rows*cols개가 들어간다. rows = min(height - 5, 15)로
    한 열 길이를 상한(15행)으로 묶어, 창을 최대화해 세로가 길어져도 1열로 줄지 않고
    넓어진 가로 폭을 따라 2~6열로 늘어난다. 5~6열은 크기 열을 생략한 좁은 칸을 허용한다.
    """
    width, height = max(20, int(width)), max(10, int(height))
    rows = max(1, min(height - 5, M11_GRID_MAX_ROWS_PER_COL))
    count = max(1, int(entry_count or 0))
    inner = max(2, width - 2)
    max_by_width = 1
    for cols in range(1, M11_GRID_MAX_COLS + 1):
        min_cell = M11_GRID_MIN_CELL_W_NOSIZE if cols >= 5 else M11_GRID_MIN_CELL_W
        cell_w = (inner - (cols - 1)) // cols
        if cell_w >= min_cell:
            max_by_width = cols
    needed = (count + rows - 1) // rows
    return max(1, min(M11_GRID_MAX_COLS, max_by_width, needed))


def m11_grid_rows(entry_count, width, height):
    """한 열에 배치하는 행 수(열 우선 배치의 행 간격).

    고른 열 수로 항목을 균등하게 나눈 행 수를 쓰되 가용 행과 상한 15행을 넘지 않는다.
    """
    width, height = max(20, int(width)), max(10, int(height))
    cols = m11_grid_columns(entry_count, width, height)
    rows_avail = max(1, height - 5)
    count = max(1, int(entry_count or 0))
    needed = (count + cols - 1) // cols
    return max(1, min(rows_avail, M11_GRID_MAX_ROWS_PER_COL, needed))


def m11_cell_layout(cols, cell_w):
    """그리드 한 칸의 필드 폭을 정한다(cols>=5면 크기 열 생략, 좁으면 날짜·확장자 순으로 생략)."""
    cols = max(1, min(M11_GRID_MAX_COLS, int(cols)))
    cell_w = max(6, int(cell_w))
    marker_w = 1
    ext_w = 4
    size_w = 0 if cols >= 5 else 8
    time_w = 12 if cols <= 4 else 8

    def _name_w(e, s, t):
        used = marker_w + (1 + e if e else 0) + (1 + s if s else 0) + (1 + t if t else 0)
        return cell_w - used

    if _name_w(ext_w, size_w, time_w) < 6:
        time_w = 0
    if _name_w(ext_w, size_w, time_w) < 6:
        ext_w = 0
    if _name_w(ext_w, size_w, time_w) < 4:
        size_w = 0
    if _name_w(ext_w, size_w, time_w) < 4:
        time_w = 0
    return {"marker_w": marker_w, "name_w": max(1, _name_w(ext_w, size_w, time_w)),
            "ext_w": ext_w, "size_w": size_w, "time_w": time_w}


def m11_grid_pos(index, rows, cols):
    """열 우선 배치의 (row, col) 위치. index는 0부터, col은 페이지 안에서 rows로 나눈 몫이다."""
    rows = max(1, int(rows))
    cols = max(1, int(cols))
    idx = max(0, int(index or 0))
    return idx % rows, (idx // rows) % cols


def m11_grid_index(row, col, rows, cols=None, count=None):
    """열 우선 배치의 (row, col) → 인덱스. 범위를 벗어나면 잘라 쓴다."""
    rows = max(1, int(rows))
    row = max(0, min(int(row), rows - 1))
    col = max(0, int(col))
    if cols is not None:
        col = min(col, max(1, int(cols)) - 1)
    idx = col * rows + row
    if count is not None and int(count) > 0:
        idx = min(idx, int(count) - 1)
    return max(0, idx)


def m11_grid_move(cursor, token, count, width, height):
    """그리드 커서 이동: 좌우는 한 열(±rows), 상하는 ±1, Home/End/PgUp/PgDn(열 우선)."""
    count = int(count or 0)
    if count <= 0:
        return 0
    try:
        cur = max(0, min(int(cursor or 0), count - 1))
    except (TypeError, ValueError):
        cur = 0
    key = str(token or "").lower()
    rows = m11_grid_rows(count, width, height)
    cols = m11_grid_columns(count, width, height)
    if key == "left":
        return max(0, cur - rows)
    if key == "right":
        return min(count - 1, cur + rows)
    if key == "up":
        return max(0, cur - 1)
    if key == "down":
        return min(count - 1, cur + 1)
    if key == "home":
        return 0
    if key == "end":
        return count - 1
    if key == "pageup":
        return max(0, cur - rows * cols)
    if key == "pagedown":
        return min(count - 1, cur + rows * cols)
    return cur


def m11_scroll_thumb(row_count, total, capacity, page):
    """우측 스크롤바의 썸 위치(start)·길이(size). 한 화면에 다 들어가면 (0, 0)."""
    row_count = max(1, int(row_count))
    total = max(0, int(total))
    capacity = max(1, int(capacity))
    if total <= capacity:
        return 0, 0
    pages = (total + capacity - 1) // capacity
    size = max(1, min(row_count, int(round(row_count * capacity / float(total))) or 1))
    max_start = max(0, row_count - size)
    page = max(0, min(int(page or 0), pages - 1))
    start = int(round(max_start * (page / float(pages - 1)))) if pages > 1 else 0
    return start, size


def normalize_m11_key(token):
    """키 토큰을 M11 동작 이름으로 정규화한다(매핑이 없으면 None).

    M11 파일 찾기는 Ctrl+I(Windows)·Alt+I 전용이다. Tab/Shift+Tab은 상위 탭 전환이라
    POSIX에서 Ctrl+I가 Tab(0x09)과 같은 바이트여도 Tab을 찾기로 보지 않는다.
    Windows Ctrl+I는 디코더가 'ctrl+i' 토큰으로 구분한다.
    """
    text = str(token or "").strip().lower()
    if not text:
        return None
    return M11_KEY_ACTIONS.get(text)


def m11_help_lines(width=80, items=None):
    """F1 도움말 오버레이에 넣을 단축키 안내 줄(화면 폭에 맞춰 이어 붙인다)."""
    items = M11_MENU_ITEMS if items is None else items
    width = max(20, int(width))
    parts = ["[%s] %s" % (key, label) for key, label in items]
    lines, cur = [], ""
    for part in parts:
        sep = "   " if cur else ""
        if cur and _disp_width(cur + sep + part) > width:
            lines.append(cur)
            cur = part
        else:
            cur += sep + part
    if cur:
        lines.append(cur)
    return lines


def m11_agent_targets(entries, cursor, selected):
    """에이전트에게 보낼 대상 rel 목록: Phase 2 m11_op_targets와 같은 규칙(선택 우선, 없으면 커서)."""
    return m11_op_targets(entries, cursor, selected)


def _m11_agent_prompt_text(prompt):
    if not isinstance(prompt, str):
        raise _m11_error(400, "prompt must be a string")
    text = prompt.strip()
    if not text:
        raise _m11_error(400, "prompt is required")
    if len(text) > M11_AGENT_PROMPT_MAX:
        raise _m11_error(413, "prompt is too long")
    return text


def _m11_agent_path_items(paths):
    if isinstance(paths, str) or not isinstance(paths, (list, tuple)):
        raise _m11_error(400, "paths must be a list of strings")
    items = list(paths)
    if not items:
        raise _m11_error(400, "paths are required")
    if len(items) > M11_AGENT_MAX_PATHS:
        raise _m11_error(413, "too many paths")
    for value in items:
        if not isinstance(value, str):
            raise _m11_error(400, "paths must be a list of strings")
    return items


def _m11_agent_check_path_text(raw):
    """경로 문자열에 NUL·제어문자·백틱이 있으면 400(원시 문자열을 펜스에 넣지 않는다)."""
    text = str(raw if raw is not None else "")
    if not text.strip():
        raise _m11_error(400, "path is required")
    if "`" in text or any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise _m11_error(400, "invalid path")
    return text


def _m11_agent_paths(paths, root):
    """paths를 1·2단계 경계(_m11_resolve_inside)로 검증해 루트 상대 POSIX 경로로 정규화한다.

    '..' 400, 루트 이탈·심볼릭 링크 탈출 403, 없음 404, 루트 자체·빈 값 400.
    """
    root_path = Path(root) if root is not None else _m11_root_path(None)
    page = _m11_page_mod()
    out = []
    for raw in _m11_agent_path_items(paths):
        text = _m11_agent_check_path_text(raw)
        resolved = page._m11_resolve_inside(text, root_path)
        if resolved == root_path:
            raise _m11_error(400, "repository root cannot be attached")
        rel = _m11_agent_check_path_text(resolved.relative_to(root_path).as_posix())
        if rel not in out:
            out.append(rel)
    return out


def m11_agent_message(prompt, paths):
    """프롬프트와 정규화된 경로 목록으로 최종 메시지를 만든다(경로는 코드 펜스 안에 줄당 하나)."""
    text = _m11_agent_prompt_text(prompt)
    items = [str(p) for p in (paths or [])]
    if not items:
        raise _m11_error(400, "paths are required")
    message = (text + "\n\n"
               + "Attached paths (relative to the allowed root):\n"
               + "```text\n" + "\n".join(items) + "\n```")
    if len(message.encode("utf-8")) > M11_AGENT_MESSAGE_MAX_BYTES:
        raise _m11_error(413, "message is too large")
    return message


def _m11_agent_normalize(raw):
    """agents_fn 결과(문자열·dict 목록)를 {alias, id, label} 목록으로 정규화한다."""
    agents = []
    seen = set()
    for item in raw or []:
        if isinstance(item, str):
            alias, model_id = item.strip(), item.strip()
        elif isinstance(item, dict):
            alias = str(item.get("alias") or item.get("id") or "").strip()
            model_id = str(item.get("id") or alias).strip()
        else:
            continue
        if not alias or alias in seen or not M11_AGENT_ALIAS_RE.fullmatch(alias):
            continue
        seen.add(alias)
        agents.append({"alias": alias, "id": model_id or alias, "label": alias})
    return agents


def _m11_agent_raw_aliases(raw):
    """agents_fn 결과에서 M11 표시용 형식 필터 전의 활성 별칭(=bridge가 실행할 수 있는 별칭)을 모은다."""
    out = []
    for item in raw or []:
        if isinstance(item, str):
            alias = item.strip()
        elif isinstance(item, dict):
            alias = str(item.get("alias") or item.get("id") or "").strip()
        else:
            continue
        if alias and alias not in out:
            out.append(alias)
    return out


def m11_list_agents(base_dir=None, agents_fn=None):
    """agent-bridge /v1/models의 활성 별칭 목록. 브리지가 없으면 bridge:false로 화면을 유지한다."""
    fn = agents_fn or core.list_agent_models
    try:
        raw = fn(base_dir)
    except Exception:  # 설정 없음·연결 실패·인증 실패는 모두 '브리지 없음'으로 안내한다
        return {"bridge": False, "agents": [], "default": "", "active_aliases": [],
                "error": "agent bridge unavailable"}
    if isinstance(raw, dict) and isinstance(raw.get("agents"), list):
        raw_items = raw.get("agents")
        agents = _m11_agent_normalize(raw_items)
        active = raw.get("active_aliases")
        active_aliases = ([str(a).strip() for a in active if str(a).strip()]
                          if isinstance(active, list) else _m11_agent_raw_aliases(raw_items))
        default = str(raw.get("default") or "").strip()
        return {"bridge": bool(raw.get("bridge", True)), "agents": agents,
                "default": default or (agents[0]["alias"] if agents else ""),
                "active_aliases": active_aliases}
    agents = _m11_agent_normalize(raw)
    return {"bridge": True, "agents": agents,
            "default": agents[0]["alias"] if agents else "",
            "active_aliases": _m11_agent_raw_aliases(raw)}


def m11_clip_reply(text):
    """에이전트 답변을 32KB·200줄로 자른다(truncated·line_count·bytes 포함)."""
    raw = "" if text is None else str(text)
    truncated = False
    data = raw.encode("utf-8")
    if len(data) > M11_AGENT_REPLY_MAX_BYTES:
        raw = data[:M11_AGENT_REPLY_MAX_BYTES].decode("utf-8", "ignore")
        truncated = True
    lines = raw.splitlines()
    if len(lines) > M11_AGENT_REPLY_MAX_LINES:
        lines = lines[:M11_AGENT_REPLY_MAX_LINES]
        raw = "\n".join(lines)
        truncated = True
    return {"text": raw, "truncated": truncated,
            "line_count": len(lines), "bytes": len(raw.encode("utf-8"))}


def m11_run_agent(agent, prompt, paths, *, root=None, base_dir=None,
                  timeout=M11_AGENT_TIMEOUT, chat_fn=None, agents_fn=None):
    """허용된 별칭·경로로 agent-bridge에 프롬프트 하나를 보내고 답변을 클램프해 돌려준다.

    실행 경로는 agent-bridge 하나뿐이다(hub는 셸 명령을 만들지 않는다).
    전역 락으로 동시 1건만 실행하며 점유 중이면 409다. 프롬프트·답변 본문은 로그에 남기지 않는다.
    """
    root_path = _m11_root_path(root)
    if not isinstance(agent, str) or not M11_AGENT_ALIAS_RE.fullmatch(agent.strip()):
        raise _m11_error(400, "invalid agent alias")
    agent = agent.strip()
    text = _m11_agent_prompt_text(prompt)
    normalized = _m11_agent_paths(paths, root_path)
    message = m11_agent_message(text, normalized)
    info = m11_list_agents(base_dir=base_dir, agents_fn=agents_fn)
    if not info.get("bridge"):
        raise _m11_error(503, "agent bridge unavailable")
    allowed = {str(a.get("alias") or "") for a in info.get("agents") or []}
    if agent not in allowed:
        raise _m11_error(400, "agent is not available: " + agent)
    # 표시 목록은 M11 형식만 남기지만, fallback 실행 가능 여부는 bridge의 전체 활성 별칭으로 판단한다
    active_aliases = set(info.get("active_aliases") or allowed)
    expected_dirs = core.agent_bridge_working_directories(
        agent, base_dir=base_dir, active_aliases=active_aliases)
    if any(os.path.normcase(d) != os.path.normcase(str(root_path)) for d in expected_dirs):
        raise _m11_error(400, "root does not match the agent working directory")
    fn = chat_fn or core.send_agent_chat
    if not M11_AGENT_LOCK.acquire(blocking=False):
        raise _m11_error(409, "agent is already running")
    started = time.monotonic()
    path_error = _m11_page_mod().M11PathError
    try:
        try:
            res = fn(message, model=agent, base_dir=base_dir, timeout=timeout)
        except path_error:
            raise
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise _m11_error(429, "agent bridge is busy")
            raise _m11_error(502, "agent bridge error (HTTP %d)" % int(exc.code or 502))
        except (TimeoutError, socket.timeout):
            raise _m11_error(504, "agent timed out")
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", None)
            if isinstance(reason, (TimeoutError, socket.timeout)):
                raise _m11_error(504, "agent timed out")
            raise _m11_error(502, "agent bridge unavailable")
        except Exception:
            raise _m11_error(502, "agent failed")
    finally:
        M11_AGENT_LOCK.release()
    elapsed_ms = int(round((time.monotonic() - started) * 1000))
    reply = res.get("reply") if isinstance(res, dict) else res
    if reply is None:
        raise _m11_error(502, "invalid agent reply")
    clipped = m11_clip_reply(reply)
    return {
        "ok": True, "agent": agent, "reply": clipped["text"],
        "truncated": clipped["truncated"], "line_count": clipped["line_count"],
        "bytes": clipped["bytes"], "paths": normalized,
        "elapsed_ms": elapsed_ms, "root": str(root_path),
    }


def _m11_page_mod():
    return _load_tui_page_module()


def _m11_error(status, message):
    return _m11_page_mod().M11PathError(status, message)


def _m11_root_path(root=None):
    return _m11_page_mod().m11_root(root)


def _m11_raw_parts(raw, *, label="path", allow_current=False):
    """쓰기 경로 문자열을 '/' 구분 조각으로 나눈다. '..' 400, 빈 경로 400."""
    text = "" if raw is None else str(raw)
    if not text.strip():
        raise _m11_error(400, "%s is required" % label)
    if "\0" in text:
        raise _m11_error(400, "invalid path")
    text = text.replace("\\", "/")
    parts = [p for p in text.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise _m11_error(400, "parent traversal is not allowed")
    if not parts and not allow_current:
        raise _m11_error(400, "%s is required" % label)
    return text, parts


def _m11_candidate(text, parts, root):
    if text.startswith("/") or (len(text) > 1 and text[1] == ":"):
        return Path(text)
    return root.joinpath(*parts)


def _m11_inside(path, root):
    return path == root or root in path.parents


def _m11_rel_label(path, root):
    try:
        return Path(path).relative_to(root).as_posix()
    except ValueError:
        return Path(path).name


def _m11_source_path(raw, root):
    """쓰기 원본 경로 하나를 검증한다. 반환은 (작업용 경로, 해석된 실제 경로)."""
    page = _m11_page_mod()
    text, parts = _m11_raw_parts(raw)
    lexical = _m11_candidate(text, parts, root)
    if lexical.is_symlink():
        # 끊어진 심볼릭 링크도 링크 자체는 지우거나 이름을 바꿀 수 있다(경계만 검사).
        real = Path(os.path.realpath(str(lexical)))
        if not _m11_inside(real, root):
            raise _m11_error(403, "path escapes repository root")
        return lexical, real
    resolved = page._m11_resolve_inside(raw, root)  # '..' 400, 경계 이탈 403, 없음 404
    if resolved == root:
        raise _m11_error(400, "repository root cannot be modified")
    return lexical, resolved


def _m11_dest_info(raw, root):
    """쓰기 대상 경로(아직 없어도 됨)를 검증한다.

    반환은 (작업용 경로, 이미 존재하는지, 존재하는 디렉터리인지, 끝 슬래시 여부).
    """
    text, parts = _m11_raw_parts(raw, label="destination", allow_current=True)
    trailing = text.endswith("/")
    if not parts:
        # '.' 또는 './'는 현재 루트 디렉터리 자체를 가리킨다. '/' 등은 아래 부모 검사에서 403.
        return (root, True, True, True) if text in (".", "./") else _m11_check_dest(Path(text), root, trailing)
    return _m11_check_dest(_m11_candidate(text, parts, root), root, trailing)


def _m11_check_dest(candidate, root, trailing):
    parent_real = Path(os.path.realpath(str(candidate.parent)))
    if not _m11_inside(parent_real, root):
        raise _m11_error(403, "path escapes repository root")
    if not parent_real.is_dir():
        raise _m11_error(404, "destination directory not found")
    exists = candidate.exists() or candidate.is_symlink()
    if exists and not _m11_inside(Path(os.path.realpath(str(candidate))), root):
        raise _m11_error(403, "path escapes repository root")
    is_dir = bool(exists and candidate.is_dir())
    return candidate, exists, is_dir, trailing


def _m11_src_list(src):
    if isinstance(src, str):
        raw = [src]
    elif isinstance(src, (list, tuple)):
        raw = list(src)
    else:
        raise _m11_error(400, "src is required")
    if not raw:
        raise _m11_error(400, "src is required")
    items = []
    for value in raw:
        if not isinstance(value, str):
            raise _m11_error(400, "src must be a string or list of strings")
        if value not in items:
            items.append(value)
    return items


def _m11_fs_error(exc, action, rel=""):
    """OSError를 HTTP 상태가 있는 M11PathError로 바꾼다."""
    code = getattr(exc, "errno", None)
    label = (" " + rel) if rel else ""
    if isinstance(exc, FileExistsError) or code == errno.EEXIST:
        return _m11_error(409, "destination already exists:" + label)
    if isinstance(exc, PermissionError) or code in (errno.EACCES, errno.EPERM, errno.EROFS):
        return _m11_error(403, "permission denied:" + label)
    if code == errno.ENOTEMPTY:
        return _m11_error(409, "directory is not empty:" + label)
    if code == errno.ENOENT:
        return _m11_error(404, "path not found:" + label)
    if isinstance(exc, (IsADirectoryError, NotADirectoryError)) or code in (
            errno.EISDIR, errno.ENOTDIR, errno.EINVAL, errno.ENAMETOOLONG):
        return _m11_error(400, "%s failed: invalid target" % action + label)
    return _m11_error(500, "%s failed:" % action + label + " " + str(exc)[:160])


def _m11_plan_sources(src, dest_raw, root):
    """copy/move 계획을 검증한다. 덮어쓰기는 하지 않는다(대상이 있으면 409)."""
    items = _m11_src_list(src)
    dest_candidate, dest_exists, dest_is_dir, dest_trailing = _m11_dest_info(dest_raw, root)
    into_dir = bool(dest_exists and dest_is_dir)
    if len(items) > 1 and not into_dir:
        raise _m11_error(400, "destination must be an existing directory for multiple sources")
    if dest_trailing and not into_dir:
        raise _m11_error(404, "destination directory not found")
    plan = []
    seen_targets = set()
    for raw in items:
        src_lex, src_res = _m11_source_path(raw, root)
        target = (dest_candidate / src_lex.name) if into_dir else dest_candidate
        target_rel = _m11_rel_label(target, root)
        target_key = os.path.normcase(os.path.abspath(str(target)))
        if target_key in seen_targets:
            raise _m11_error(409, "duplicate destination: " + target_rel)
        if target.exists() or target.is_symlink():
            raise _m11_error(409, "destination already exists: " + target_rel)
        if src_res.is_dir() and not src_lex.is_symlink():
            target_parent_real = Path(os.path.realpath(str(target.parent)))
            if target_parent_real == src_res or src_res in target_parent_real.parents:
                raise _m11_error(400, "cannot copy or move a directory into itself")
        seen_targets.add(target_key)
        plan.append((src_lex, src_res, target, target_rel))
    return plan


def _m11_copy_file_exclusive(src, target):
    """대상 파일을 O_EXCL로 새로 만들어 복사한다(이미 있으면 FileExistsError)."""
    fd = os.open(str(target), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
    try:
        with os.fdopen(fd, "wb") as dst, open(str(src), "rb") as fsrc:
            shutil.copyfileobj(fsrc, dst)
    except Exception:
        try:
            os.unlink(str(target))
        except OSError:  # cleanup failure must not hide the original copy error
            pass
        raise
    shutil.copystat(str(src), str(target))


def _m11_copy_tree_exclusive(src, target):
    """같은 부모의 임시 폴더에 복사한 뒤 rename해 실패 시 반쪽 대상이 남지 않게 한다."""
    tmp = Path(tempfile.mkdtemp(prefix=".m11copy-", dir=str(target.parent)))
    try:
        shutil.copytree(str(src), str(tmp), symlinks=True, dirs_exist_ok=True)
        os.rename(str(tmp), str(target))
    except Exception:
        shutil.rmtree(str(tmp), ignore_errors=True)
        raise


def m11_copy(src, dest, *, root=None):
    """허용 루트 안에서 파일·폴더를 복사한다(덮어쓰기 없음)."""
    root_path = _m11_root_path(root)
    plan = _m11_plan_sources(src, dest, root_path)
    copied = []
    for src_lex, src_res, target, target_rel in plan:
        try:
            if src_lex.is_symlink():
                os.symlink(os.readlink(str(src_lex)), str(target))
            elif src_res.is_dir():
                _m11_copy_tree_exclusive(src_lex, target)
            else:
                mode = os.stat(str(src_lex)).st_mode
                if not stat.S_ISREG(mode):
                    raise _m11_error(400, "not a regular file: " + target_rel)
                _m11_copy_file_exclusive(src_lex, target)
        except OSError as exc:
            raise _m11_fs_error(exc, "copy", target_rel)
        copied.append(target_rel)
    return {"ok": True, "op": "copy", "copied": copied, "count": len(copied),
            "root": str(root_path)}


def m11_move(src, dest, *, root=None):
    """허용 루트 안에서 파일·폴더를 이동·이름 변경한다(덮어쓰기 없음)."""
    root_path = _m11_root_path(root)
    plan = _m11_plan_sources(src, dest, root_path)
    moved = []
    for src_lex, src_res, target, target_rel in plan:
        try:
            shutil.move(str(src_lex), str(target))
        except OSError as exc:
            raise _m11_fs_error(exc, "move", target_rel)
        except shutil.Error as exc:
            raise _m11_error(400, "move failed: " + str(exc)[:160])
        moved.append(target_rel)
    return {"ok": True, "op": "move", "moved": moved, "count": len(moved),
            "root": str(root_path)}


def m11_rename(src, new_name, *, root=None):
    """같은 폴더 안에서 이름만 바꿔다. 새 이름이 이미 있으면 409(컨테이너 해석 안 함)."""
    if not isinstance(src, str):
        raise _m11_error(400, "src must be a single path")
    root_path = _m11_root_path(root)
    src_lex, src_res = _m11_source_path(src, root_path)
    src_rel = _m11_rel_label(src_lex, root_path)
    dest_rel = m11_rename_target(src_rel, new_name)
    target = root_path.joinpath(*dest_rel.split("/"))
    parent_real = Path(os.path.realpath(str(target.parent)))
    if not _m11_inside(parent_real, root_path):
        raise _m11_error(403, "path escapes repository root")
    if target.exists() or target.is_symlink():
        raise _m11_error(409, "destination already exists: " + dest_rel)
    if src_res.is_dir() and not src_lex.is_symlink():
        if parent_real == src_res or src_res in parent_real.parents:
            raise _m11_error(400, "cannot copy or move a directory into itself")
    try:
        shutil.move(str(src_lex), str(target))
    except OSError as exc:
        raise _m11_fs_error(exc, "rename", dest_rel)
    except shutil.Error as exc:
        raise _m11_error(400, "rename failed: " + str(exc)[:160])
    return {"ok": True, "op": "rename", "from": src_rel, "moved": [dest_rel],
            "count": 1, "root": str(root_path)}


def m11_mkdir(dest, *, root=None):
    """허용 루트 안에 새 폴더 하나를 만든다(부모 폴더는 이미 있어야 한다)."""
    root_path = _m11_root_path(root)
    candidate, exists, _is_dir, _trailing = _m11_dest_info(dest, root_path)
    rel = _m11_rel_label(candidate, root_path)
    if candidate == root_path or exists:
        raise _m11_error(409, "destination already exists: " + (rel or "."))
    try:
        os.mkdir(str(candidate))
    except OSError as exc:
        raise _m11_fs_error(exc, "mkdir", rel)
    return {"ok": True, "op": "mkdir", "path": rel, "root": str(root_path)}


def m11_delete(src, *, root=None, confirm=False, recursive=False):
    """확인(confirm=True)을 받은 뒤에만 삭제한다. 비어 있지 않은 폴더는 recursive=True가 필요하다."""
    if confirm is not True:
        raise _m11_error(400, "delete requires explicit confirmation")
    root_path = _m11_root_path(root)
    items = []
    resolved_paths = []
    for raw in _m11_src_list(src):
        src_lex, src_res = _m11_source_path(raw, root_path)
        rel = _m11_rel_label(src_lex, root_path)
        key = Path(os.path.abspath(str(src_lex))) if src_lex.is_symlink() else src_res
        if any(key == other or other in key.parents or key in other.parents
               for other in resolved_paths):
            raise _m11_error(400, "overlapping delete targets")
        resolved_paths.append(key)
        if not src_lex.is_symlink() and src_res.is_dir():
            try:
                non_empty = any(src_lex.iterdir())
            except OSError as exc:
                raise _m11_fs_error(exc, "delete", rel)
            if non_empty and not recursive:
                raise _m11_error(409, "directory is not empty: " + rel)
        items.append((src_lex, rel))
    deleted = []
    for src_lex, rel in items:
        try:
            if src_lex.is_symlink() or not src_lex.is_dir():
                os.unlink(str(src_lex))
            elif recursive:
                shutil.rmtree(str(src_lex))
            else:
                os.rmdir(str(src_lex))
        except OSError as exc:
            raise _m11_fs_error(exc, "delete", rel)
        deleted.append(rel)
    return {"ok": True, "op": "delete", "deleted": deleted, "count": len(deleted),
            "root": str(root_path)}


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


def _m11_grid_cell(entry, layout, *, is_cursor, is_selected, pal, bg, color_on,
                   default_file_rgb, default_dir_rgb):
    """그리드 한 칸(정확히 cell_w칸)에 항목 하나를 그린다. 파일명은 확장자색, 메타는 테마 글자색."""
    name_w = layout["name_w"]
    ext_w = layout["ext_w"]
    size_w = layout["size_w"]
    time_w = layout["time_w"]
    mark = "▸" if is_cursor else " "
    if is_selected:
        mark = "*"
    is_drive = bool(entry.get("is_drive"))
    is_up = bool(entry.get("is_up"))
    if is_up:
        name = ".."
    elif is_drive:
        base = str(entry.get("name") or "[-?-]")
        label = str(entry.get("label") or "")
        full = base + (" " + label if label else "")
        # 좁은 칸에서는 라벨을 포기하고 [-A-] 버튼만 보여 준다
        name = full if _disp_width(full) <= name_w else base
    else:
        name = str(entry.get("name") or "")
    ext = "" if (is_up or is_drive) else str(entry.get("ext") or "")
    size_text = "" if (is_up or is_drive) else str(entry.get("size_text") or "")
    time_text = "" if (is_up or is_drive) else str(entry.get("time") or "")
    name_area = mark + _pad(_clip(name, name_w), name_w)
    if ext_w:
        name_area += " " + _pad(_clip(ext, ext_w), ext_w)
    meta = ""
    if size_w:
        meta += " " + _m11_left_pad(_clip(size_text, size_w), size_w)
    if time_w:
        meta += " " + _pad(_clip(time_text, time_w), time_w)
    fallback = default_dir_rgb if (entry.get("is_dir") or is_up or is_drive) else default_file_rgb
    entry_rgb = _m11_hex_rgb(entry.get("color"), fallback)
    if is_cursor:
        return _m11_paint(name_area + meta, pal["sel_bg"], pal["sel_fg"], color_on, True)
    if is_selected:
        return (_m11_paint(name_area, bg, entry_rgb, color_on, True)
                + _m11_paint(meta, bg, pal["text_bright"], color_on, True))
    return (_m11_paint(name_area, bg, entry_rgb, color_on)
            + _m11_paint(meta, bg, pal["text_dim"], color_on))


def _m11_help_block(body_lines, width, height, offset, pal, color_on):
    """F1 도움말 오버레이를 width칸·height줄로 그린다."""
    bg = pal["bg"]
    border_rgb = pal["border_bright"]
    inner = max(4, width - 2)
    lines_in = [str(line) for line in (body_lines or [])] or ["(도움말 없음)"]
    total = len(lines_in)
    row_count = max(1, height - 2)
    start = max(0, min(int(offset or 0), max(0, total - row_count)))
    title_text = "Help · M11 키 안내 "
    left_part = _clip("═ " + title_text, inner)
    rest = max(0, inner - _disp_width(left_part))
    top = _pad(_clip("╔" + left_part + "═" * rest + "╗", width), width)
    bottom = _pad(_clip("╚" + "═" * inner + "╝", width), width)
    lines = [_m11_paint(top, bg, border_rgb, color_on, True)]
    bar = _m11_paint("║", bg, border_rgb, color_on)
    for i in range(row_count):
        idx = start + i
        if idx < total:
            content = _pad(_clip("  " + lines_in[idx], inner), inner)
            row = bar + _m11_paint(content, bg, pal["text_bright"], color_on) + bar
        else:
            row = bar + _m11_bg_fill(inner, bg, color_on) + bar
        lines.append(row)
    lines.append(_m11_paint(bottom, bg, border_rgb, color_on, True))
    return lines[:height]


def _m11_menu_line(pal, color_on, items=None, width=None):
    """하단 단축키 안내줄을 그린다. `[Key] Label` 꼴로 통일하고 폭에 맞게 뒤에서 졸인다."""
    items = M11_FOOTER_ITEMS if items is None else items
    entries = [{"keys": str(k), "label": str(v), "priority": len(items) - i}
               for i, (k, v) in enumerate(items)]
    if width is not None:
        entries, _ = fit_hint_items(entries, max(1, int(width) - 1))
    if not color_on:
        return " " + " ".join(f"[{e['keys']}] {e['label']}" for e in entries)
    parts = [_m11_paint(" ", pal["label_bg"], pal["label_fg"], True)]
    for index, e in enumerate(entries):
        if index:
            parts.append(_m11_paint(" ", pal["label_bg"], pal["label_fg"], True))
        parts.append(_m11_paint("[" + e["keys"] + "]", pal["label_bg"], pal["accent"], True, True))
        parts.append(_m11_paint(" " + e["label"], pal["label_bg"], pal["label_fg"], True))
    return "".join(parts)


def _m11_hint_line(pal, color_on, text, width):
    """정본 힌트 문자열(format_key_hints)을 M11 하단 바 배경·강조색으로 그린다."""
    text = " " + str(text or "")
    if width > 0 and _disp_width(text) > width:
        text = _clip_ellipsis(text, width).rstrip(" ")
    if not color_on:
        return _pad(text, width)
    parts = []
    pos = 0
    for m in re.finditer(r"\[[^\]]+\]", text):
        if m.start() > pos:
            parts.append(_m11_paint(text[pos:m.start()], pal["label_bg"], pal["label_fg"], True))
        parts.append(_m11_paint(m.group(0), pal["label_bg"], pal["accent"], True, True))
        pos = m.end()
    if pos < len(text):
        parts.append(_m11_paint(text[pos:], pal["label_bg"], pal["label_fg"], True))
    gap = max(0, width - _disp_width(text))
    if gap:
        parts.append(_m11_bg_fill(gap, pal["label_bg"], True))
    return "".join(parts)


def _m11_preview_block(preview, width, height, offset, pal, color_on):
    """파일 미리보기 창을 width칸·height줄로 그린다(테두리 포함)."""
    bg = pal["bg"]
    border_rgb = pal["border_bright"]
    inner = max(4, width - 2)
    name = str(preview.get("name") or preview.get("path") or "")
    if preview.get("error"):
        title_text = "Preview 오류 "
        body_lines = ["  " + str(preview.get("error"))]
        offset = 0
    else:
        title_text = "Preview: %s " % name
        body_lines = [str(line) for line in (preview.get("lines") or [])]
    total = len(body_lines)
    row_count = max(1, height - 2)
    start = max(0, min(int(offset or 0), max(0, total - row_count)))
    left_part = _clip("═ " + title_text, inner)
    rest = max(0, inner - _disp_width(left_part))
    top = _pad(_clip("╔" + left_part + "═" * rest + "╗", width), width)
    bottom = _pad(_clip("╚" + "═" * inner + "╝", width), width)
    lines = [_m11_paint(top, bg, border_rgb, color_on, True)]
    bar = _m11_paint("║", bg, border_rgb, color_on)
    for i in range(row_count):
        idx = start + i
        if idx < total:
            content = "%4d │ %s" % (idx + 1, body_lines[idx])
            content = _clip(content.replace("\t", "    "), inner)
            content = _pad(content, inner)
            row = bar + _m11_paint(content, bg, pal["text_bright"], color_on) + bar
        else:
            row = bar + _m11_bg_fill(inner, bg, color_on) + bar
        lines.append(row)
    lines.append(_m11_paint(bottom, bg, border_rgb, color_on, True))
    return lines[:height]


def _m11_agent_block(agent, width, height, offset, pal, color_on):
    """에이전트 결과 오버레이를 width칸·height줄로 그린다(미리보기와 같은 테두리·줄번호)."""
    bg = pal["bg"]
    border_rgb = pal["border_bright"]
    inner = max(4, width - 2)
    alias = str(agent.get("agent") or "")
    paths = list(agent.get("paths") or [])
    if agent.get("error"):
        title_text = "Agent 오류: %s " % str(agent.get("error"))
        body_lines = []
        offset = 0
    else:
        title_text = "Agent: %s  Paths:%d  %sms%s " % (
            alias, len(paths), agent.get("elapsed_ms", 0),
            "  Truncated" if agent.get("truncated") else "")
        body_lines = str(agent.get("reply") or "").splitlines()
    total = len(body_lines)
    row_count = max(1, height - 2)
    start = max(0, min(int(offset or 0), max(0, total - row_count)))
    left_part = _clip("═ " + title_text, inner)
    rest = max(0, inner - _disp_width(left_part))
    top = _pad(_clip("╔" + left_part + "═" * rest + "╗", width), width)
    bottom = _pad(_clip("╚" + "═" * inner + "╝", width), width)
    lines = [_m11_paint(top, bg, border_rgb, color_on, True)]
    bar = _m11_paint("║", bg, border_rgb, color_on)
    for i in range(row_count):
        idx = start + i
        if idx < total:
            content = "%4d │ %s" % (idx + 1, body_lines[idx])
            content = _clip(content.replace("\t", "    "), inner)
            content = _pad(content, inner)
            row = bar + _m11_paint(content, bg, pal["text_bright"], color_on) + bar
        else:
            row = bar + _m11_bg_fill(inner, bg, color_on) + bar
        lines.append(row)
    lines.append(_m11_paint(bottom, bg, border_rgb, color_on, True))
    return lines[:height]


def render_m11_frame(listing, *, width=78, height=24, cursor=0, selected=None,
                     error="", theme=None, color=None, reverse=False, search="",
                     preview=None, preview_offset=0, root_label="", notice="",
                     prompt=None, menu_items=None, agent=None, agent_offset=0,
                     roots=None, current_root="", help_lines=None, help_offset=0,
                     focus_mode="inner"):
    """M11 탭 터미널 본문: tui_page.m11_listing() 결과를 단일 창 다중 열 그리드로 그린다.

    크롬·테두리·상태줄·단축키줄은 theme(기본 crt-green) 팔레트를 따르고,
    파일명 확장자색은 entry['color'](오리지널 Mdir III 색)를 그대로 쓴다.
    목록 끝에는 [-A-] [-B-] … 드라이브 버튼 항목(roots)이 붙는다.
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
    if roots is None:
        roots = (listing or {}).get("roots") or []
    display = m11_display_items(entries, roots, current_root)
    if not error and listing is None:
        error = "목록을 불러오지 못했습니다."
    if display:
        cursor = max(0, min(int(cursor), len(display) - 1))
    else:
        cursor = 0
    inner_focus = str(focus_mode or "").strip().lower() == "inner"

    top_left = " M11 · WRITE  " + str((listing or {}).get("display_path") or "")
    top_right = str((listing or {}).get("volume") or "")
    rw = _disp_width(top_right)
    if rw and _disp_width(top_left) + rw + 1 <= width:
        top_line = _pad(top_left, width - rw) + top_right
    else:
        top_line = top_left
    top_line = _m11_paint(_pad(_clip(top_line, width), width), pal["top_bg"], pal["text_bright"], color_on, True)

    sort_name = str((listing or {}).get("sort") or "name")
    status = (f" {counts.get('files', 0)} File  {counts.get('dirs', 0)} Dir  {counts.get('bytes_text', '0')} Byte"
              f"  {counts.get('free_text', '0')} Free  Sel:{len(selected)}  "
              f"Sort:{m11_sort_indicator(sort_name, reverse)}")
    if (listing or {}).get("show_hidden"):
        status += "  Hidden"
    if root_label:
        status += "  Root:" + str(root_label)
    if search:
        status += "  Find:" + str(search)
    drive_item = display[cursor] if 0 <= cursor < len(display) else None
    is_drive_cursor = isinstance(drive_item, dict) and bool(drive_item.get("is_drive"))
    if prompt is not None:
        status = " " + str(prompt)
        status_fg = pal["text_bright"]
    elif error:
        status = " 오류: " + str(error)
        status_fg = pal["down"]
    else:
        prefix = ""
        if is_drive_cursor:
            prefix = "Drive %s %s%s (Enter 전환)  " % (
                drive_item.get("name") or "", drive_item.get("label") or "",
                " [현재]" if drive_item.get("current") else "")
        if notice:
            prefix = str(notice) + "  " + prefix
        if prefix:
            status = " " + prefix + status.lstrip()
        status_fg = pal["down"] if str(notice).startswith("오류") else pal["sel_fg"]
    badge = focus_badge("m11", "inner" if inner_focus else "shell")
    status = " " + badge + "  " + status.lstrip()
    status_line = _m11_paint(_pad(_clip_ellipsis(status, width), width), pal["sel_bg"], status_fg, color_on, True)
    if preview is not None:
        menu_line = _m11_fit(_m11_menu_line(pal, color_on, M11_PREVIEW_MENU_ITEMS, width=width),
                             width, pal["label_bg"], color_on)
    elif agent is not None:
        menu_line = _m11_fit(_m11_menu_line(pal, color_on, M11_AGENT_MENU_ITEMS, width=width),
                             width, pal["label_bg"], color_on)
    elif help_lines is not None:
        menu_line = _m11_fit(_m11_menu_line(pal, color_on, M11_HELP_MENU_ITEMS, width=width),
                             width, pal["label_bg"], color_on)
    elif menu_items is not None:
        menu_line = _m11_fit(_m11_menu_line(pal, color_on, menu_items, width=width),
                             width, pal["label_bg"], color_on)
    else:
        hint_text = format_key_hints("m11", "inner" if inner_focus else "shell", width=width)
        menu_line = _m11_hint_line(pal, color_on, hint_text, width)

    panel_area_h = max(3, height - 3)  # 위 경로줄 · 아래 상태줄·키안내줄을 뺀 창 영역
    if preview is not None:
        preview_lines = _m11_preview_block(preview, width, panel_area_h, preview_offset,
                                          pal, color_on)
        if preview.get("error"):
            pv_status = " 미리보기 오류: " + str(preview.get("error"))
            pv_fg = pal["down"]
        else:
            pv_status = (f" Preview: {preview.get('name', '')}  {preview.get('size_text', '')}"
                         f"  Lines:{preview.get('line_count', 0)}")
            if preview.get("truncated"):
                pv_status += "  Truncated"
            pv_fg = pal["sel_fg"]
        pv_status_line = _m11_paint(_pad(_clip_ellipsis(" " + badge + "  " + pv_status.lstrip(), width), width), pal["sel_bg"],
                                    pv_fg, color_on, True)
        out = [top_line] + preview_lines + [pv_status_line, menu_line]
        if len(out) > height:
            out = out[:height - 2] + [pv_status_line, menu_line]
        blank_full = _m11_bg_fill(width, pal["bg"], color_on)
        while len(out) < height:
            out.insert(len(out) - 2, blank_full)
        return "\n".join(_pad(_clip(line, width), width) for line in out)
    if agent is not None:
        agent_lines = _m11_agent_block(agent, width, panel_area_h, agent_offset,
                                       pal, color_on)
        if agent.get("error"):
            ag_status = " Agent 오류: " + str(agent.get("error"))
            ag_fg = pal["down"]
        else:
            ag_status = (" Agent: %s  Paths:%d  %sms  Lines:%s  Bytes:%s" % (
                agent.get("agent", ""), len(agent.get("paths") or []),
                agent.get("elapsed_ms", 0), agent.get("line_count", 0), agent.get("bytes", 0)))
            if agent.get("truncated"):
                ag_status += "  Truncated"
            ag_fg = pal["sel_fg"]
        ag_status_line = _m11_paint(_pad(_clip_ellipsis(" " + badge + "  " + ag_status.lstrip(), width), width), pal["sel_bg"],
                                    ag_fg, color_on, True)
        out = [top_line] + agent_lines + [ag_status_line, menu_line]
        if len(out) > height:
            out = out[:height - 2] + [ag_status_line, menu_line]
        blank_full = _m11_bg_fill(width, pal["bg"], color_on)
        while len(out) < height:
            out.insert(len(out) - 2, blank_full)
        return "\n".join(_pad(_clip(line, width), width) for line in out)
    if help_lines is not None:
        help_block = _m11_help_block(help_lines, width, panel_area_h, help_offset, pal, color_on)
        help_status = " Help · M11 키 안내 — Esc/F1 닫기"
        help_status_line = _m11_paint(_pad(_clip_ellipsis(" " + badge + "  " + help_status.lstrip(), width), width), pal["sel_bg"],
                                      pal["sel_fg"], color_on, True)
        out = [top_line] + help_block + [help_status_line, menu_line]
        if len(out) > height:
            out = out[:height - 2] + [help_status_line, menu_line]
        blank_full = _m11_bg_fill(width, pal["bg"], color_on)
        while len(out) < height:
            out.insert(len(out) - 2, blank_full)
        return "\n".join(_pad(_clip(line, width), width) for line in out)

    # 단일 창 다중 열 그리드: 열 우선(위→아래, 다음 열) 배치 + 우측 스크롤바.
    bg = pal["bg"]
    inner_w = max(4, width - 2)
    inner_h = max(1, panel_area_h - 2)
    count = len(display)
    cols = m11_grid_columns(count or 1, width, height)
    rows = inner_h
    stride = m11_grid_rows(count or 1, width, height)
    capacity = max(1, stride * cols)
    page = cursor // capacity if capacity else 0
    start_idx = page * capacity
    page_items = display[start_idx:start_idx + capacity]
    show_scroll = count > capacity
    grid_w = inner_w - 1 if show_scroll else inner_w
    cell_w = max(1, (grid_w - (cols - 1)) // cols)
    layout = m11_cell_layout(cols, cell_w)
    thumb_start, thumb_size = (m11_scroll_thumb(rows, count, capacity, page)
                               if show_scroll else (0, 0))

    border_rgb = pal["border_bright"] if inner_focus else pal["border"]
    path_text = str((listing or {}).get("path") or "")
    base_title = path_text or "/"
    left_part = _clip("═ M11 · Mdir III  " + base_title + " ", inner_w)
    rest = max(0, inner_w - _disp_width(left_part))
    win_top = _m11_paint(_pad(_clip("╔" + left_part + "═" * rest + "╗", width), width),
                         bg, border_rgb, color_on, True)
    win_bottom = _m11_paint(_pad(_clip("╚" + "═" * inner_w + "╝", width), width),
                            bg, border_rgb, color_on, True)
    side = _m11_paint("║", bg, border_rgb, color_on)
    sep = _m11_paint("│", bg, pal["border"], color_on)

    def _wrap_win(content):
        return side + _m11_fit(content, inner_w, bg, color_on) + side

    grid_lines = []
    if error and not display:
        msg = _pad(_clip("  오류: " + str(error), inner_w), inner_w)
        grid_lines.append(_wrap_win(_m11_paint(msg, bg, pal["down"], color_on, True)))
    for r in range(stride):
        if len(grid_lines) >= rows:
            break
        cells = []
        for c in range(cols):
            local_idx = c * stride + r
            if local_idx < len(page_items):
                entry = page_items[local_idx]
                g_idx = start_idx + local_idx
                is_cursor = g_idx == cursor
                is_selected = (bool(selected) and not entry.get("is_drive")
                               and str(entry.get("rel") or "") in selected)
                cells.append(_m11_grid_cell(
                    entry, layout, is_cursor=is_cursor, is_selected=is_selected,
                    pal=pal, bg=bg, color_on=color_on,
                    default_file_rgb=default_file_rgb, default_dir_rgb=default_dir_rgb))
            else:
                cells.append(_m11_bg_fill(cell_w, bg, color_on))
        row_content = sep.join(cells)
        if show_scroll:
            if thumb_start <= r < thumb_start + thumb_size:
                row_content += _m11_paint("█", bg, pal["accent"], color_on, True)
            else:
                row_content += _m11_paint("│", bg, pal["border"], color_on)
        grid_lines.append(_wrap_win(row_content))
    while len(grid_lines) < rows:
        grid_lines.append(_wrap_win(_m11_bg_fill(inner_w, bg, color_on)))
    window_lines = [win_top] + grid_lines[:rows] + [win_bottom]

    out = [top_line] + window_lines + [status_line, menu_line]
    if len(out) > height:
        out = out[:height - 2] + [status_line, menu_line]
    blank_full = _m11_bg_fill(width, bg, color_on)
    while len(out) < height:
        out.insert(len(out) - 2, blank_full)
    return "\n".join(_pad(_clip(line, width), width) for line in out)
