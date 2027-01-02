# TUI 키보드 입력 규칙: 두벌식 한글 자모 ↔ 물리 키 매핑, 공통 제어키 정본 판정.


from __future__ import annotations

import re

import core
from tui_style import _disp_width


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
        bound_key = _canonical_key(bound)
        if pressed == bound_key:
            return step
        # 화면 전환키가 화살표면 Shift+화살표도 같은 방향의 전환키로 받아 준다(호환).
        # M11의 ←/→는 Shell 포커스에서 같은 전환키이고 Inner 포커스에서는 blocked로 막힌다.
        if bound_key in ("left", "right") and pressed == "shift+" + bound_key:
            return step
    return None


def nexus_allows_view_switch(focused, minimized):
    """Nexus 채팅 입력란 포커스 중에는 방향키를 화면 전환에 빼앗지 않는다."""
    return not (focused and not minimized)


def tab_view_step(key):
    """Tab/Shift+Tab은 상위 탭 전환(+1/-1) 키다. 그 밖의 키는 None."""
    pressed = _canonical_key(key)
    if pressed == "tab":
        return 1
    if pressed == "shift+tab":
        return -1
    return None


# 목록 이동 공통 규칙: WASD·방향키·j/k·한글 자모(ㅈㅁㄴㅇ·ㅓㅏ)를 같은 방향으로 본다.
_NAV_KEYS = {"w": "up", "a": "left", "s": "down", "d": "right",
             "j": "down", "k": "up",
             "up": "up", "down": "down", "left": "left", "right": "right"}


def nav_direction(key):
    """키 입력이 목록 이동이면 up/down/left/right, 아니면 None."""
    return _NAV_KEYS.get(_canonical_key(key))


def list_step(key):
    """목록 선택 이동량: 위 -1, 아래 +1, 그 외 0. (W/S·↑/↓·j/k·방향키·ㅈ/ㄴ·ㅓ/ㅏ 공통)"""
    direction = nav_direction(key)
    return -1 if direction == "up" else 1 if direction == "down" else 0


# 공통 제어키 정본 표. 모든 탭이 같은 뜻으로 쓰는 키를 한 곳에 모은다(값은 _canonical_key 기준).
# 이동은 nav_direction/list_step, 탭 전환은 view_switch_step/tab_view_step/tab_digit_index,
# 실행·새로고침·뒤로·종료·검색은 control_action/is_control_key가 이 표를 읽는다.
CONTROL_KEYS = {
    "up": ("w", "k", "up"),
    "down": ("s", "j", "down"),
    "enter": ("enter",),
    "refresh": ("r",),
    "back": ("esc",),
    "quit": ("q",),
    "search": ("/",),
}


def control_action(key):
    """공통 제어키 하나를 논리 동작으로 판정한다.

    반환: "up" | "down" | "enter" | "refresh" | "back" | "quit" | "search" | None.
    """
    pressed = _canonical_key(key)
    if not pressed:
        return None
    step = list_step(key)
    if step:
        return "up" if step < 0 else "down"
    for action in ("enter", "refresh", "back", "quit", "search"):
        if pressed in CONTROL_KEYS[action]:
            return action
    return None


def is_control_key(key, action):
    """키가 공통 제어키 정본 표의 action(enter·refresh·back·quit·search)인지 판정한다."""
    pressed = _canonical_key(key)
    return bool(pressed) and pressed in CONTROL_KEYS.get(action, ())


def is_back_or_quit(key):
    """뒤로/종료 공통 키(Esc 또는 q, 두벌식 ㅂ 포함)인지 판정한다."""
    return control_action(key) in ("back", "quit")


def tab_digit_index(key, count=None):
    """숫자키 1~9를 0-based 탭 인덱스로 바꾼다. count를 주면 범위 밖은 None."""
    if not (isinstance(key, str) and len(key) == 1 and key in "123456789"):
        return None
    idx = int(key) - 1
    if count is not None and idx >= count:
        return None
    return idx


def common_view_target(key, keybindings=None, current=None, *, blocked=False):
    """탭 전환 공통 제어키(화면 전환키·Tab/Shift+Tab·숫자 1~9)를 한 곳에서 판정한다.

    반환: 전환할 view 이름 | None. Shell 포커스에서는 모든 탭에서 똑같이 동작한다
    (M11도 예외 없음). Inner 포커스·텍스트 입력·모달·페어링 입력 상태에서는
    blocked=True로 어떤 탭 전환키도 가로채지 않는다. current가 없고 전환 스텝이면 None.
    """
    if blocked:
        return None
    step = view_switch_step(key, keybindings)
    if step is None:
        tab_step = tab_view_step(key)
        if tab_step is not None:
            step = tab_step
    if step is not None:
        return core.step_view(current, step) if current is not None else None
    idx = tab_digit_index(key, len(core.VIEW_ORDER))
    if idx is not None:
        return core.VIEW_ORDER[idx]
    return None


# --- 키 힌트 정본 ---
# 모든 탭의 하단 키 안내는 CONTROL_KEYS(공통) + TAB_EXTRA_KEYS(탭별)에서 format_key_hints()로
# 만든다. 항목은 `[Key] Label` 꼴로 통일하고, 폭이 모자라면 낮은 우선순위 항목부터
# 압축(compact)·제거해 도움말 표시(?/F1)로 넘긴다(단어 중간에서 잘리지 않는다).
HINT_SEP = " "
HINT_HELP_LABEL = "도움말"

_NAMED_HINT_KEYS = {
    "up": "↑", "down": "↓", "left": "←", "right": "→",
    "enter": "Enter", "esc": "Esc", "tab": "Tab", "shift+tab": "Shift+Tab",
    "space": "Space", "backspace": "Bksp", "pageup": "PgUp", "pagedown": "PgDn",
}


def _key_display(token):
    """정본 키 토큰을 화면 표시 이름으로 바꾼다(단일 문자는 대문자, 이름 키는 표기 이름)."""
    token = str(token or "")
    if token in _NAMED_HINT_KEYS:
        return _NAMED_HINT_KEYS[token]
    return token.upper() if len(token) == 1 else token


def _vertical_nav_label():
    """CONTROL_KEYS의 up/down 표에서 목록 이동 키 표기를 만든다(W/S·↑/↓·j/k)."""
    up = CONTROL_KEYS["up"]
    down = CONTROL_KEYS["down"]
    parts = [f"{_key_display(up[0])}/{_key_display(down[0])}"]
    if "up" in up and "down" in down:
        parts.append("↑/↓")
    if len(up) > 1 and len(down) > 1:
        parts.append(f"{down[1]}/{up[1]}")
    return "·".join(parts)


# 공통 제어키(CONTROL_KEYS)의 힌트 항목. 모든 탭이 기본으로 이 표를 쓰고,
# 탭별 차이는 TAB_EXTRA_KEYS의 common 덮어쓰기로만 낸다.
COMMON_HINT_ITEMS = {
    "select": {"id": "select", "keys": _vertical_nav_label(), "compact": "W/S",
               "label": "선택", "priority": 95},
    "enter": {"id": "enter", "keys": _key_display(CONTROL_KEYS["enter"][0]),
              "label": "실행", "priority": 100},
    "refresh": {"id": "refresh", "keys": _key_display(CONTROL_KEYS["refresh"][0]),
                "label": "새로고침", "priority": 70},
    "search": {"id": "search", "keys": _key_display(CONTROL_KEYS["search"][0]),
               "label": "찾기", "priority": 80},
    "back": {"id": "back",
             "keys": f"{_key_display(CONTROL_KEYS['back'][0])}/{CONTROL_KEYS['quit'][0]}",
             "label": "복귀", "priority": 50},
}
_COMMON_HINT_ORDER = ("select", "enter", "refresh", "back")
_WEB_COMMON_HINT_ORDER = ("select", "enter")

# 허브(Shell) 전환 키 힌트. 모든 탭에서 똑같이 동작한다.
HUB_HINT_TOKENS = ("left", "right", "tab", "shift+tab") + tuple("123456789")
HUB_HINT_ITEM = {"id": "hub", "keys": "←/→", "label": "탭", "priority": 95, "hub": True}

# 탭별 추가 키·재정의 표(단일 정본).
#   tab → mode("shell" | "inner") → {
#       "common": {공통 항목 id: 덮어쓸 필드, 또는 False(숨김)},
#       "omit": (공통 항목 id, ...),
#       "extra": ({키 힌트 항목, ...}, "use": 공통 id로 공통 항목 재사용 가능),
#       "web_common": 웹에서 쓰는 공통 항목 순서(기본 select·enter),
#       "only_extra": True면 공통 항목 없이 extra만 표시,
#       "help": 폭 초과 시 도움말 표시 키(None이면 표시 안 함),
#   }
# 항목 필드: keys, label, priority(높을수록 좁은 폭에서 먼저 남는다), compact(좁은 폭 표기),
#             web(False면 웹 힌트에서 숨김), hub(허브 전환 키 광고), override(공통·허브 키 재정의 선언),
#             help(도움말 항목).
TAB_EXTRA_KEYS = {
    "services": {
        "shell": {
            "common": {
                "select": {"compact": "W/S"},
                "back": {"keys": "Esc/Q", "label": "종료", "priority": 45, "web": False},
            },
            "extra": (
                {"use": "search", "label": "필터", "priority": 85, "web": False},
                {"keys": "L", "label": "로그", "priority": 80},
                {"keys": "U", "label": "업데이트", "priority": 65, "web": False},
                {"keys": "D", "label": "Storage", "priority": 75},
            ),
        },
    },
    "scrcpy": {
        "shell": {
            "common": {
                "select": {"keys": "Space", "label": "선택", "priority": 95},
                "enter": {"keys": "Enter", "label": "연결", "priority": 100},
            },
            "omit": ("back",),
            "web_common": ("select", "enter", "refresh"),
            "extra": (
                {"keys": "A", "label": "전체 연결", "priority": 85},
                {"keys": "P", "label": "페어링", "priority": 80},
            ),
        },
    },
    "storage": {
        "shell": {
            "common": {
                "select": {"label": "이동", "priority": 95},
                "enter": {"keys": "Enter/L", "label": "열기", "priority": 90},
                "refresh": {"label": "스캔", "priority": 70},
                "back": {"label": "Services", "priority": 75},
            },
            "extra": (
                {"keys": "Bksp/H", "label": "상위", "priority": 85},
                {"keys": "G", "label": ".git", "priority": 55},
                {"keys": "T", "label": "정렬", "priority": 60},
            ),
        },
    },
    "macros": {
        "shell": {
            "common": {"enter": {"label": "미리보기", "priority": 100}},
            "extra": (
                {"keys": "A", "label": "실행 (y 확인)", "priority": 90},
            ),
        },
    },
    "settings": {
        "shell": {
            "common": {
                "enter": {"keys": "Enter/Space", "label": "변경", "priority": 100},
                "back": {"label": "Services", "priority": 50},
            },
        },
    },
    "m11": {
        "shell": {
            "only_extra": True,
            "help": None,
            "extra": (
                {"id": "hub", "keys": "←/→", "label": "탭", "priority": 95, "hub": True},
                {"keys": "Tab/Shift+Tab", "label": "탭", "priority": 80, "hub": True},
                {"keys": "1-9", "label": "탭", "priority": 75, "hub": True},
                {"keys": "Enter", "label": "조작 진입", "priority": 100, "override": True},
                {"keys": "Esc/q", "label": "Services", "priority": 70, "override": True},
            ),
        },
        "inner": {
            "only_extra": True,
            "help": "F1",
            "extra": (
                {"keys": "F1", "label": HINT_HELP_LABEL, "priority": 100, "help": True},
                {"keys": "Esc", "label": "허브로", "priority": 98, "override": True},
                {"keys": "F10", "label": "MCD", "priority": 90},
                {"keys": "F11", "label": "QCD", "priority": 88},
                {"keys": "F12", "label": "메뉴", "priority": 86},
                {"keys": "Alt+X", "label": "나가기", "priority": 84},
                {"keys": "←/→", "label": "그리드", "priority": 60, "override": True},
                {"keys": "Enter/L", "label": "열기", "priority": 55},
                {"keys": "Space", "label": "선택", "priority": 50},
                {"keys": "Bksp/H", "label": "상위", "priority": 45},
                {"keys": "R", "label": "새로고침", "priority": 40},
                {"keys": "/", "label": "찾기", "priority": 35},
            ),
        },
    },
}

# 두 단계 포커스 모델: 리치 키맵 탭(지금은 M11)은 Shell(허브) ↔ Inner(탭 내부) 포커스로 나뉜다.
# Shell에서는 ←/→·Tab/Shift+Tab·1-9가 어느 탭에서나 똑같이 탭을 바꾸고, Enter로 Inner에 들어간다.
# Inner에서는 탭이 키보드를 소유하고 Esc로 Shell로 돌아온다(모달이 열려 있으면 Esc가 먼저 닫는다).
INNER_FOCUS_TABS = ("m11",)
_FOCUS_LABELS = {"m11": "M11"}
HINT_HELP_KEYS = {"m11": "F1"}


def tab_supports_inner_focus(tab):
    """탭이 Shell/Inner 2단 포커스 모델을 쓰는지 여부."""
    return str(tab or "").strip().lower() in INNER_FOCUS_TABS


def focus_badge(tab, mode="shell"):
    """포커스 모드 표시 문구. shell은 조작 진입 안내, inner는 탭 이름과 허브 복귀 안내."""
    tab = str(tab or "").strip().lower()
    if str(mode or "").strip().lower() == "inner":
        label = _FOCUS_LABELS.get(tab, tab.upper() or tab)
        return f"{label} · [Esc] 허브로"
    return "SHELL · [Enter] 조작 진입"


def _help_key_for(tab, mode):
    cfg = (TAB_EXTRA_KEYS.get(tab) or {}).get(mode) or {}
    if "help" in cfg:
        return cfg.get("help")
    return HINT_HELP_KEYS.get(tab, "?")


def hint_items(tab, mode="shell", *, web=False):
    """탭·모드의 키 힌트 항목 목록을 정본 표에서 조립한다(화면 표시 순서)."""
    tab = str(tab or "").strip().lower() or "services"
    mode = "inner" if str(mode or "").strip().lower() == "inner" else "shell"
    cfg = (TAB_EXTRA_KEYS.get(tab) or {}).get(mode) or {}
    overrides = cfg.get("common") or {}
    omit = set(cfg.get("omit") or ())
    if cfg.get("only_extra"):
        common_ids = ()
    elif web:
        common_ids = tuple(cfg.get("web_common") or _WEB_COMMON_HINT_ORDER)
    else:
        common_ids = _COMMON_HINT_ORDER
    items = []
    tail = []
    for cid in common_ids:
        if cid in omit:
            continue
        base = COMMON_HINT_ITEMS.get(cid)
        if base is None:
            continue
        ov = overrides.get(cid)
        if ov is False:
            continue
        item = dict(base)
        if isinstance(ov, dict):
            item.update(ov)
        if web and item.get("web") is False:
            continue
        if cid == "back":
            tail.append(item)
        else:
            items.append(item)
    for raw in cfg.get("extra") or ():
        item = dict(raw)
        if "use" in item:
            base = COMMON_HINT_ITEMS.get(item.pop("use"))
            if base is None:
                continue
            merged = dict(base)
            merged.update(item)
            item = merged
        if web and item.get("web") is False:
            continue
        if item.get("web_only") and not web:
            continue
        item["_extra"] = True
        items.append(item)
    items.extend(tail)
    return items


def _hint_text(item):
    return f"[{item.get('keys', '')}] {item.get('label', '')}"


def _hint_join(items):
    return HINT_SEP.join(_hint_text(it) for it in items)


def _hint_help_text(work, help_key):
    if not help_key or any(it.get("help") for it in work):
        return ""
    return f"[{help_key}] {HINT_HELP_LABEL}"


def fit_hint_items(items, width, help_key=None):
    """힌트 항목을 표시 폭 width에 맞춘다. (남긴 항목 목록, 떨어뜨린 수) 반환.

    1) compact 표기가 있는 항목을 낮은 우선순위부터 압축한다.
    2) 그래도 넘치면 우선순위가 낮은 항목부터 떨어뜨린다.
    3) 탭 전용 항목이 떨어졌고 도움말 키가 있으면 도움말 표시([?] 도움말/[F1] 도움말)를 붙인다.
    """
    work = [dict(it) for it in items]
    if width is None:
        return work, 0
    if _disp_width(_hint_join(work)) <= width:
        return work, 0
    for it in sorted([w for w in work if w.get("compact") and w["compact"] != w.get("keys")],
                     key=lambda w: (w.get("priority", 0), str(w.get("keys", "")))):
        if _disp_width(_hint_join(work)) <= width:
            break
        it["keys"] = it["compact"]
    if _disp_width(_hint_join(work)) <= width:
        return work, 0
    dropped = []
    while work and _disp_width(_hint_join(work)) > width:
        victim = min(range(len(work)), key=lambda i: (work[i].get("priority", 0), -i))
        dropped.append(work.pop(victim))
    # 공통 제어키만 떨어졌으면(? 예: Esc/Q 종료) 도움말 표시를 붙이지 않는다.
    # 탭 전용 키 안내가 사라졌을 때만 도움말로 안내한다.
    dropped_extra = any(it.get("_extra") for it in dropped)
    if dropped_extra:
        h = _hint_help_text(work, help_key)
        while work and h:
            candidate = (_hint_join(work) + HINT_SEP + h) if _hint_join(work) else h
            if _disp_width(candidate) <= width:
                break
            victim = min(range(len(work)), key=lambda i: (work[i].get("priority", 0), -i))
            work.pop(victim)
            h = _hint_help_text(work, help_key)
        if h:
            work.append({"keys": help_key, "label": HINT_HELP_LABEL, "priority": 0, "help": True})
    return work, len(dropped)


def render_hint_items(items, width=None, help_key=None, *, full=False):
    """힌트 항목 목록을 폭에 맞는 한 줄 문자열로 만든다(단어 중간 잘림 없음)."""
    if full or width is None:
        return _hint_join(items)
    kept, _ = fit_hint_items(items, width, help_key=help_key)
    return _hint_join(kept)


def format_key_hints(tab, mode="shell", width=None, *, web=False, full=False):
    """탭·모드의 하단 키 안내 한 줄을 정본 표(CONTROL_KEYS + TAB_EXTRA_KEYS)에서 만든다.

    - 모든 항목은 `[Key] Label` 꼴로 통일한다.
    - width를 주면 그 폭을 넘지 않게 낮은 우선순위 항목부터 압축·제거하고, 탭 전용 키가
      떨어지면 도움말 표시([?] 도움말, M11은 [F1] 도움말)를 덧붙인다.
    - full=True거나 width=None이면 전체 항목을 그대로 보여 준다(?/F1 도움말 오버레이).
    - format_key_hints(tab, width) 꼴(두 번째 인자가 숫자)도 받아 준다.
    """
    if isinstance(mode, (int, float)) and width is None:
        width, mode = int(mode), "shell"
    items = hint_items(tab, mode, web=web)
    return render_hint_items(items, width, help_key=_help_key_for(tab, str(mode).lower()),
                             full=full)


def hint_help_lines(tab, mode="shell", width=None, *, web=False):
    """? 도움말 오버레이에 넣을 전체 키 안내 줄(폭에 맞춰 항목 단위로 줄바꿈)."""
    items = hint_items(tab, mode, web=web)
    if width is None:
        return [_hint_join(items)] if items else []
    width = max(8, int(width))
    lines, cur = [], ""
    for item in items:
        part = _hint_text(item)
        if cur and _disp_width(cur + HINT_SEP + part) > width:
            lines.append(cur)
            cur = part
        else:
            cur = f"{cur}{HINT_SEP}{part}" if cur else part
    if cur:
        lines.append(cur)
    return lines


_HINT_KEY_ALIASES = {
    "↑": "up", "↓": "down", "←": "left", "→": "right",
    "Esc": "esc", "Enter": "enter", "Tab": "tab", "Shift+Tab": "shift+tab",
    "Space": "space", "Bksp": "backspace", "PgUp": "pageup", "PgDn": "pagedown",
}
_COMMON_CONTROL_TOKENS = frozenset(
    token for tokens in CONTROL_KEYS.values() for token in tokens)


def hint_key_tokens(keys_label):
    """힌트 키 표기(`W/S·↑/↓·j/k`, `Enter/L` 등)를 키 토큰 목록으로 바꾼다."""
    text = str(keys_label or "").strip()
    if not text:
        return ()
    if text == "/":
        return ("/",)
    out = []
    for group in re.split(r"[·\s]+", text):
        if not group:
            continue
        for part in group.split("/"):
            if not part:
                continue
            if part == "1-9":
                out.extend(list("123456789"))
                continue
            alias = _HINT_KEY_ALIASES.get(part)
            out.append(alias if alias else part.lower())
    return tuple(out)


def detect_hint_collisions(table=None):
    """공통·허브 키와 탭 전용 힌트 키의 충돌 목록을 돌려준다.

    - shell 모드: 허브 전환키(←/→·Tab/Shift+Tab·1-9)와 겹치는 탭 전용 항목은 hub/override 선언이,
      공통 제어키(CONTROL_KEYS)와 겹치는 항목은 override 선언이 있어야 한다.
    - inner 모드: 탭이 키보드를 소유하지만 허브 전환키를 쓰는 항목은 override 선언이 있어야 한다.
    """
    table = TAB_EXTRA_KEYS if table is None else table
    conflicts = []
    for tab, modes in (table or {}).items():
        if not isinstance(modes, dict):
            continue
        for mode, cfg in modes.items():
            if not isinstance(cfg, dict):
                continue
            for item in cfg.get("extra") or ():
                if not isinstance(item, dict) or "use" in item:
                    continue
                tokens = hint_key_tokens(item.get("keys"))
                hub_hits = [t for t in tokens if t in HUB_HINT_TOKENS]
                common_hits = [t for t in tokens if t in _COMMON_CONTROL_TOKENS]
                if mode == "shell":
                    if hub_hits and not (item.get("hub") or item.get("override")):
                        conflicts.append((tab, mode, item.get("keys"), "hub"))
                    if common_hits and not item.get("override"):
                        conflicts.append((tab, mode, item.get("keys"), "common"))
                elif hub_hits and not item.get("override"):
                    conflicts.append((tab, mode, item.get("keys"), "hub"))
    return conflicts
