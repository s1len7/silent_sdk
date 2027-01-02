# TUI 키보드 입력 규칙: 두벌식 한글 자모 ↔ 물리 키 매핑, 화면 전환키 판정.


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


# 목록 이동 공통 규칙: WASD·방향키·한글 자모(ㅈㅁㄴㅇ)를 같은 방향으로 본다.
_NAV_KEYS = {"w": "up", "a": "left", "s": "down", "d": "right",
             "up": "up", "down": "down", "left": "left", "right": "right"}


def nav_direction(key):
    """키 입력이 목록 이동이면 up/down/left/right, 아니면 None."""
    return _NAV_KEYS.get(_canonical_key(key))


def list_step(key):
    """목록 선택 이동량: 위 -1, 아래 +1, 그 외 0. (W/S·방향키·ㅈ/ㄴ 공통)"""
    direction = nav_direction(key)
    return -1 if direction == "up" else 1 if direction == "down" else 0
