# TUI 키보드 입력 규칙: 두벌식 한글 자모 ↔ 물리 키 매핑, 공통 제어키 정본 판정.


from __future__ import annotations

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
        # 화면 전환키가 화살표면 Shift+화살표도 같은 방향의 전환키다
        # (M11 탭은 ←/→를 그리드 이동에 쓰므로 탭 전환은 Shift+←/→로 유지한다).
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


def common_view_target(key, keybindings=None, current=None, *, m11_grid=False, blocked=False):
    """탭 전환 공통 제어키(화면 전환키·Tab/Shift+Tab·숫자 1~9)를 한 곳에서 판정한다.

    반환: 전환할 view 이름 | None. blocked=True면 어떤 탭 전환키도 가로채지 않는다
    (텍스트 입력·모달·페어링 입력 상태 보존). current가 없고 전환 스텝이면 None.
    """
    if blocked:
        return None
    step = view_switch_step(key, keybindings)
    if m11_grid and _canonical_key(key) in ("left", "right"):
        # M11 탭에서는 ←/→가 탭 전환보다 그리드 열 이동을 우선한다.
        # 탭 전환은 Shift+←/→, Tab/Shift+Tab 또는 숫자키로 한다.
        step = None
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
