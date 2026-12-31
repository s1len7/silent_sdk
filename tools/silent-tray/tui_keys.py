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
        if pressed == _canonical_key(bound):
            return step
    return None


def nexus_allows_view_switch(focused, minimized):
    """Nexus 채팅 입력란 포커스 중에는 방향키를 화면 전환에 빼앗지 않는다."""
    return not (focused and not minimized)
