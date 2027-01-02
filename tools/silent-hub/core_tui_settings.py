# 공용 코어 TUI·웹 설정 정본 — 테마 팔레트(THEMES), 화면 전환키, 앱 쉘, 코드레인,
# 채팅창 높이와 Settings 읽기/저장 단일 정본.
# 기본값은 추적 설정 tray-config.json의 tui.*에서 읽고, 실행 중 바꾸는 값(theme·rain·
# keybindings·chatHeight)은 git이 추적하지 않는 tmp/tui-state.json에 덮어쓴다.
# (실행 중 추적 파일을 고치면 작업 트리가 더러워져 자동 pull이 건너뛰어진다)
# Python standard library only. core.py가 모든 공개/비공개 이름을 재수출한다.
import os
from pathlib import Path

from core_config import _log_core_failure


def _core():
    """core 진입점(facade)을 호출 시점에 읽는다 — core.HERE 패치와 순환 import를 피한다."""
    import core  # noqa: PLC0415
    return core


# --- TUI·웹 공통 화면 전환 설정 (tray-config.json tui.keybindings 단일 정본) ---
DEFAULT_TUI_KEYBINDINGS = {"prevView": "left", "nextView": "right"}


def load_tui_keybindings(config_path=None, base_dir=None):
    """tray-config.json의 tui.keybindings(기본값) 위에 tmp/tui-state.json의 keybindings를 병합한다.

    설정이 없거나 잘못됐으면 안전하게 기본값(left/right)으로 폴백한다.
    """
    merged = dict(DEFAULT_TUI_KEYBINDINGS)
    path = config_path
    if not path:
        base = base_dir if base_dir is not None else _core().HERE
        path = os.path.join(str(base), "tray-config.json")
    try:
        cfg = _core()._load_raw_config(path)
    except Exception:  # 설정이 없거나 깨지면 기본 전환키로 폴백(화면 이동을 막지 않는다)
        cfg = {}
    tui_cfg = cfg.get("tui") if isinstance(cfg, dict) else None
    kb = tui_cfg.get("keybindings") if isinstance(tui_cfg, dict) else None
    if isinstance(kb, dict):
        for name in DEFAULT_TUI_KEYBINDINGS:
            val = kb.get(name)
            if isinstance(val, str) and val.strip():
                merged[name] = val.strip()
    state = _read_tui_state(config_path, base_dir)
    kb_state = state.get("keybindings") if isinstance(state, dict) else None
    if isinstance(kb_state, dict):
        for name in DEFAULT_TUI_KEYBINDINGS:
            val = kb_state.get(name)
            if isinstance(val, str) and val.strip():
                merged[name] = val.strip()
    return merged


# 전환 호환: 구 Monitor 탭은 Services로 흡수됐고, 구 Storage 하위 뷰(repo_size)는 독립 탭이다.
# 옛 화면 이름·웹 URL(?view=main/repo)·API(/api/frame?view=monitor)가 모두 같은 탭으로 이어진다.
VIEW_ALIASES = {
    "main": "services",
    "monitor": "services",
    "repo": "storage",
    "repo_size": "storage",
}


def normalize_view(view, order=None):
    """옛 화면 이름(별칭)을 현재 VIEW_ORDER 이름으로 바꾼다(모르는 이름은 그대로)."""
    name = str(view or "")
    return VIEW_ALIASES.get(name, name)


def step_view(view, step, order=None):
    """VIEW_ORDER에서 step만큼 이동한 화면 이름을 반환한다(끝→처음 순환)."""
    seq = tuple(order) if order else _core().VIEW_ORDER
    if not seq:
        return view
    view = normalize_view(view)
    if view not in seq:
        return seq[0]
    return seq[(seq.index(view) + int(step)) % len(seq)]


# --- TUI·웹·CLI 공통 테마 (tray-config.json tui.theme 단일 정본) ---
# roles: RGB (r,g,b) 튜플 또는 RGB 튜플 목록. tui.py가 ANSI 24bit 코드로 바꿔 쓴다.
DEFAULT_TUI_THEME = "crt-green"
# 정통 IBM EGA 16색 (RGB). EGA 테마 팔레트는 이 집합 밖의 색을 쓰지 않는다.
EGA_16 = (
    (0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170),
    (170, 0, 0), (170, 0, 170), (170, 85, 0), (170, 170, 170),
    (85, 85, 85), (85, 85, 255), (85, 255, 85), (85, 255, 255),
    (255, 85, 85), (255, 85, 255), (255, 255, 85), (255, 255, 255),
)

THEMES = {
    # 기존 tui.py의 초록 CRT/레인/오브/모니터 팔레트를 그대로 승격 (기본 테마)
    "crt-green": {
        "label": "CRT GREEN",
        # 스펙트럼 기본은 레인보우가 아니라 현재 테마 팔레트 추종
        "spectrumRainbow": False,
        # 모니터(TUI Monitor) 공통
        "bg": (3, 8, 5),
        "border": (35, 133, 64),
        "border_bright": (64, 232, 112),
        "accent": (96, 255, 144),
        "ok": (94, 229, 148),
        "warn": (255, 196, 92),
        "off": (110, 150, 120),
        "down": (255, 104, 107),
        "text": (225, 255, 225),
        "text_dim": (170, 210, 180),
        "text_bright": (240, 255, 240),
        "top_bg": (9, 48, 22),
        "sel_bg": (14, 73, 33),
        "sel_fg": (240, 255, 240),
        "key_bg": (35, 133, 64),
        "key_fg": (240, 255, 240),
        "label_bg": (10, 28, 18),
        "label_fg": (200, 245, 210),
        "subtitle": (110, 190, 125),
        "message": (112, 214, 255),
        "banner": [(22, 92, 44), (35, 133, 64), (96, 255, 144), (225, 255, 225)],
        # 스크린세이버·VUI(오브 + 코드레인)
        "orb_core": (240, 255, 240),
        "orb_body": (96, 255, 144),
        "orb_body_idle": (44, 162, 78),
        "orb_ring": (56, 214, 104),
        "orb_ring_idle": (22, 118, 54),
        "orb_shades": [(22, 118, 54), (35, 160, 76), (56, 214, 104), (96, 255, 144), (180, 255, 200)],
        "orb_shades_idle": [(14, 73, 33), (22, 102, 48), (35, 133, 64), (44, 162, 78), (72, 190, 104)],
        "rain_head": (72, 138, 88),
        "rain_body": (22, 92, 44),
        "rain_tail": (9, 48, 22),
        "sil_eye": (210, 255, 215),
        "sil_body": (64, 232, 112),
        "clock": (165, 255, 190),
        "hint": (120, 245, 155),
        # 음성 HUD
        "voice_states": {
            "LISTENING": {"core": (255, 225, 195), "mid": (255, 115, 70),
                          "ring": (180, 62, 42), "dot": (255, 120, 70)},
            "IDLE": {"core": (255, 180, 160), "mid": (185, 62, 55),
                     "ring": (98, 36, 36), "dot": (185, 95, 90)},
            "default": {"core": (255, 240, 225), "mid": (255, 68, 52),
                        "ring": (140, 32, 30), "dot": (255, 64, 52)},
        },
        "voice_header": (255, 78, 60),
        "voice_sub": (175, 105, 105),
        "voice_footer": (165, 120, 120),
    },
    # 정통 IBM EGA 16색 — 모든 RGB 값이 EGA_16 안에 있어야 한다
    "ega": {
        "label": "EGA 16",
        # IBM EGA 16색 밖의 색을 쓰지 않는 테마 표시(오브 밝기·스펙트럼도 팔레트 색만 쓴다)
        "restrictedPalette": True,
        "spectrumRainbow": False,
        "bannerStyle": "steps",
        "bg": (0, 0, 0),
        "border": (0, 170, 170),
        "border_bright": (85, 255, 255),
        "accent": (255, 255, 85),
        "ok": (85, 255, 85),
        "warn": (255, 255, 85),
        "off": (170, 170, 170),
        "down": (255, 85, 85),
        "text": (255, 255, 255),
        "text_dim": (170, 170, 170),
        "text_bright": (255, 255, 255),
        "top_bg": (0, 0, 170),
        "sel_bg": (0, 0, 170),
        "sel_fg": (255, 255, 255),
        "key_bg": (0, 170, 170),
        "key_fg": (0, 0, 0),
        "label_bg": (85, 85, 85),
        "label_fg": (255, 255, 255),
        "subtitle": (170, 170, 170),
        "message": (85, 255, 255),
        "banner": [(0, 0, 170), (0, 170, 170), (85, 255, 255), (255, 255, 255)],
        "orb_core": (255, 255, 255),
        "orb_body": (85, 255, 85),
        "orb_body_idle": (0, 170, 0),
        "orb_ring": (85, 255, 255),
        "orb_ring_idle": (0, 170, 170),
        "orb_shades": [(0, 170, 0), (0, 170, 0), (85, 255, 85), (85, 255, 85), (255, 255, 255)],
        "orb_shades_idle": [(0, 0, 170), (0, 0, 170), (0, 170, 0), (0, 170, 0), (85, 255, 85)],
        "rain_head": (85, 255, 85),
        "rain_body": (0, 170, 0),
        "rain_tail": (0, 0, 170),
        "sil_eye": (255, 255, 255),
        "sil_body": (85, 255, 85),
        "clock": (85, 255, 255),
        "hint": (255, 255, 85),
        "voice_states": {
            "LISTENING": {"core": (255, 255, 255), "mid": (85, 255, 85),
                          "ring": (0, 170, 0), "dot": (85, 255, 85)},
            "IDLE": {"core": (170, 170, 170), "mid": (170, 0, 0),
                     "ring": (85, 85, 85), "dot": (170, 0, 0)},
            "default": {"core": (255, 255, 255), "mid": (255, 85, 85),
                        "ring": (170, 0, 0), "dot": (255, 85, 85)},
        },
        "voice_header": (255, 85, 85),
        "voice_sub": (170, 170, 170),
        "voice_footer": (170, 170, 170),
    },
    # 딥 청록 무전기 감성 — 민트 인광 와이어프레임 + 앰버/레드 경고
    "codec": {
        "label": "CODEC",
        "freq": "140.85",
        "prefix": "TX",
        "spectrumRainbow": False,
        "bannerStyle": "codec",
        "headerTag": "140.85 · PTT",
        "bg": (5, 19, 19),
        "border": (42, 176, 138),
        "border_bright": (40, 210, 175),
        "accent": (140, 255, 230),
        "ok": (90, 242, 176),
        "warn": (245, 200, 75),
        "off": (18, 120, 108),
        "down": (235, 72, 72),
        "text": (170, 255, 224),
        "text_dim": (42, 176, 138),
        "text_bright": (170, 255, 224),
        "top_bg": (12, 42, 42),
        "sel_bg": (22, 68, 66),
        "sel_fg": (170, 255, 224),
        "key_bg": (42, 176, 138),
        "key_fg": (5, 19, 19),
        "label_bg": (12, 42, 42),
        "label_fg": (170, 255, 224),
        "subtitle": (42, 176, 138),
        "message": (140, 255, 230),
        "banner": [(12, 42, 42), (40, 210, 175), (90, 242, 176), (185, 255, 232)],
        "orb_core": (185, 255, 232),
        "orb_body": (90, 242, 176),
        "orb_body_idle": (18, 120, 108),
        "orb_ring": (140, 255, 230),
        "orb_ring_idle": (18, 120, 108),
        "orb_shades": [(18, 120, 108), (40, 210, 175), (90, 242, 176), (140, 255, 230), (170, 255, 224)],
        "orb_shades_idle": [(12, 42, 42), (18, 120, 108), (18, 120, 108), (40, 210, 175), (40, 210, 175)],
        "rain_head": (90, 242, 176),
        "rain_body": (42, 176, 138),
        "rain_tail": (12, 42, 42),
        "sil_eye": (170, 255, 224),
        "sil_body": (90, 242, 176),
        "clock": (185, 255, 232),
        "hint": (140, 255, 230),
        "voice_states": {
            "LISTENING": {"core": (170, 255, 224), "mid": (140, 255, 230),
                          "ring": (40, 210, 175), "dot": (140, 255, 230)},
            "IDLE": {"core": (42, 176, 138), "mid": (18, 120, 108),
                     "ring": (12, 42, 42), "dot": (42, 176, 138)},
            "default": {"core": (185, 255, 232), "mid": (90, 242, 176),
                        "ring": (40, 210, 175), "dot": (140, 255, 230)},
        },
        "voice_header": (185, 255, 232),
        "voice_sub": (42, 176, 138),
        "voice_footer": (42, 176, 138),
    },
}
THEME_NAMES = tuple(THEMES.keys())


def _theme_config_path(config_path=None, base_dir=None):
    if config_path:
        return config_path
    base = base_dir if base_dir is not None else _core().HERE
    return os.path.join(str(base), "tray-config.json")


def get_tui_theme(config_path=None, base_dir=None):
    """유효 테마 이름: tmp/tui-state.json의 theme → tray-config.json의 tui.theme → crt-green."""
    state = _read_tui_state(config_path, base_dir)
    override = str(state.get("theme") or "").strip().lower() if isinstance(state, dict) else ""
    if override in THEMES:
        return override
    path = _theme_config_path(config_path, base_dir)
    try:
        cfg = _core()._load_raw_config(path)
    except Exception:  # 설정이 없거나 깨지면 기본 테마로 폴백(표시를 막지 않는다)
        return DEFAULT_TUI_THEME
    if not isinstance(cfg, dict):
        return DEFAULT_TUI_THEME
    tui_cfg = cfg.get("tui")
    if not isinstance(tui_cfg, dict):
        return DEFAULT_TUI_THEME
    name = str(tui_cfg.get("theme") or "").strip().lower()
    return name if name in THEMES else DEFAULT_TUI_THEME


def set_tui_theme(theme, config_path=None, base_dir=None):
    """theme을 검증해 tmp/tui-state.json에 저장하고 테마 이름을 반환한다. 틀린 이름은 ValueError.

    추적 설정 tray-config.json은 쓰지 않는다(자동 pull이 실행 중 설정 변경 때문에 건너뛰어지지 않게).
    """
    name = str(theme or "").strip().lower()
    if name not in THEMES:
        raise ValueError(f"unsupported tui.theme: {theme!r} (expected one of {THEME_NAMES})")
    state = _load_tui_state_for_save(config_path, base_dir)
    state["theme"] = name
    _save_tui_state(state, config_path, base_dir)
    return name


def get_theme_palette(theme=None, config_path=None, base_dir=None):
    """테마 팔레트(dict). theme이 없으면 현재 설정 테마, 알 수 없는 값은 crt-green."""
    if isinstance(theme, dict):
        return theme
    if theme:
        name = str(theme).strip().lower()
    else:
        name = _core().get_tui_theme(config_path=config_path, base_dir=base_dir)
    return THEMES.get(name, THEMES[DEFAULT_TUI_THEME])


# --- 저사양 코드레인 기본값·통합 설정 (tray-config.json tui.* 단일 정본) ---
DEFAULT_TUI_RAIN = True


def get_tui_rain(config_path=None, base_dir=None):
    """코드레인 기본값: tmp/tui-state.json의 rain → tray-config.json의 tui.rain → True."""
    state = _read_tui_state(config_path, base_dir)
    if isinstance(state, dict) and isinstance(state.get("rain"), bool):
        return state["rain"]
    path = _theme_config_path(config_path, base_dir)
    try:
        cfg = _core()._load_raw_config(path)
    except Exception:  # 설정이 없거나 깨지면 기본 코드레인 설정으로 폴백
        return DEFAULT_TUI_RAIN
    if not isinstance(cfg, dict):
        return DEFAULT_TUI_RAIN
    tui_cfg = cfg.get("tui")
    if not isinstance(tui_cfg, dict):
        return DEFAULT_TUI_RAIN
    value = tui_cfg.get("rain")
    return value if isinstance(value, bool) else DEFAULT_TUI_RAIN


# --- 공통 앱 쉘 (tray-config.json tui.shell 단일 정본) ---
# menuBar가 True면 4단(메뉴바+탭바+본문+상태바), False면 3단(탭바+본문+상태바).
DEFAULT_TUI_SHELL = {"menuBar": True, "tabBar": True, "statusBar": True}


def get_tui_shell_config(config_path=None, base_dir=None):
    """tray-config.json의 tui.shell을 기본값과 병합해 반환한다.

    없는 키와 불리언이 아닌 값은 기본값(menuBar=True, tabBar=True, statusBar=True)을 쓴다.
    """
    merged = dict(DEFAULT_TUI_SHELL)
    path = _theme_config_path(config_path, base_dir)
    try:
        cfg = _core()._load_raw_config(path)
    except Exception:  # 설정이 없거나 깨지면 기본 앱 쉘로 폴백
        return merged
    if not isinstance(cfg, dict):
        return merged
    tui_cfg = cfg.get("tui")
    if not isinstance(tui_cfg, dict):
        return merged
    shell_cfg = tui_cfg.get("shell")
    if not isinstance(shell_cfg, dict):
        return merged
    for key in DEFAULT_TUI_SHELL:
        value = shell_cfg.get(key)
        if isinstance(value, bool):
            merged[key] = value
    return merged


# --- Nexus 채팅창 높이 (tmp/tui-state.json chatHeight, None이면 자동 높이) ---
# 개인 런타임 상태라 추적 설정(tray-config.json)에 넣지 않는다.
DEFAULT_TUI_CHAT_HEIGHT = None
TUI_CHAT_HEIGHT_MIN = 4


def _is_valid_chat_height(value):
    """채팅창 높이로 저장할 수 있는 값인지: None(자동) 또는 4 이상 정수(bool 제외)."""
    if value is None:
        return True
    return isinstance(value, int) and not isinstance(value, bool) and value >= TUI_CHAT_HEIGHT_MIN


def _tui_state_path(config_path=None, base_dir=None):
    cfg = Path(_theme_config_path(config_path, base_dir))
    if cfg.resolve().parent == Path(__file__).resolve().parent:
        return _core()._runtime_tmp_dir() / "tui-state.json"
    return cfg.parent / "tmp" / "tui-state.json"


def _read_tui_state(config_path=None, base_dir=None):
    """tmp/tui-state.json을 읽는다. 없거나 깨지면 빈 dict(다음 기본값으로 폴백)."""
    try:
        state = _core()._load_raw_config(str(_tui_state_path(config_path, base_dir)))
    except Exception:  # 상태 파일 없음·손상은 기본값으로 폴백한다
        return {}
    return state if isinstance(state, dict) else {}


def _load_tui_state_for_save(config_path=None, base_dir=None):
    """저장 전 상태 파일을 읽는다. 깨진 파일은 빈 상태로 복구하되 원인은 로그로 남긴다."""
    try:
        state = _core()._load_raw_config(str(_tui_state_path(config_path, base_dir)))
    except FileNotFoundError:  # 첫 저장: 상태 파일이 아직 없다
        return {}
    except Exception as exc:  # 깨진 상태 파일은 새 상태로 복구하되 원인은 남긴다
        _log_core_failure("tui state load", exc)
        return {}
    return state if isinstance(state, dict) else {}


def _save_tui_state(state, config_path=None, base_dir=None):
    path = _tui_state_path(config_path, base_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    _core()._save_raw_config(str(path), state)


def get_tui_chat_height(config_path=None, base_dir=None):
    """tmp/tui-state.json의 chatHeight를 반환한다. 없으면 옛 설정값을 읽는다."""
    try:
        state = _core()._load_raw_config(str(_tui_state_path(config_path, base_dir)))
        value = state.get("chatHeight") if isinstance(state, dict) else None
        if _is_valid_chat_height(value) and value is not None:
            return value
        if isinstance(state, dict) and "chatHeight" in state:
            return DEFAULT_TUI_CHAT_HEIGHT
    except Exception:  # 상태 파일이 없거나 깨지면 아래 옛 설정값 폴백으로 넘어간다
        pass
    try:
        cfg = _core()._load_raw_config(_theme_config_path(config_path, base_dir))
        tui_cfg = cfg.get("tui") if isinstance(cfg, dict) else None
        value = tui_cfg.get("chatHeight") if isinstance(tui_cfg, dict) else None
        return value if _is_valid_chat_height(value) and value is not None else DEFAULT_TUI_CHAT_HEIGHT
    except Exception:  # 옛 설정도 읽을 수 없으면 자동 높이로 폴백
        return DEFAULT_TUI_CHAT_HEIGHT


def save_tui_chat_height(height, config_path=None, base_dir=None):
    """chatHeight를 tmp/tui-state.json에 저장한다(추적 설정 tray-config.json은 쓰지 않는다)."""
    if not _is_valid_chat_height(height):
        raise ValueError(
            f"invalid chatHeight: {height!r} (expected null or integer >= {TUI_CHAT_HEIGHT_MIN})")
    state = _load_tui_state_for_save(config_path, base_dir)
    state["chatHeight"] = height
    _save_tui_state(state, config_path, base_dir)
    return height


def get_tui_settings(config_path=None, base_dir=None):
    """Settings 탭이 읽는 tui 설정 묶음(런타임 상태 우선, tray-config.json은 기본값)."""
    path = _theme_config_path(config_path, base_dir)
    theme = _core().get_tui_theme(config_path=path)
    return {
        "theme": theme,
        "themes": list(_core().THEME_NAMES),
        "themeLabels": {name: str(pal.get("label") or name) for name, pal in _core().THEMES.items()},
        "palette": _core().get_theme_palette(theme),
        "keybindings": _core().load_tui_keybindings(config_path=path),
        "rain": _core().get_tui_rain(config_path=path),
        "shell": _core().get_tui_shell_config(config_path=path),
        "chatHeight": _core().get_tui_chat_height(config_path=path),
    }


def save_tui_settings(changes, config_path=None, base_dir=None):
    """tui 설정(theme·keybindings·rain·chatHeight)을 검증해 tmp/tui-state.json에 원자적 저장한다.

    추적 설정 tray-config.json은 쓰지 않는다 — 실행 중 설정 변경이 작업 트리를 더럽히면
    트레이·웹훅 자동 pull이 dirty로 건너뛰어지기 때문이다. 하나라도 잘못되면 파일을
    건드리지 않고 ValueError를 낸다.
    """
    if not isinstance(changes, dict):
        raise ValueError("settings payload must be an object")
    allowed = {"theme", "keybindings", "rain", "chatHeight"}
    unknown = sorted(set(changes) - allowed)
    if unknown:
        raise ValueError("unsupported settings: %s" % ", ".join(unknown))
    if not changes:
        raise ValueError("no settings to update")

    updates = {}
    if "theme" in changes:
        name = str(changes.get("theme") or "").strip().lower()
        if name not in _core().THEMES:
            raise ValueError(f"unsupported tui.theme: {changes.get('theme')!r} (expected one of {_core().THEME_NAMES})")
        updates["theme"] = name
    if "rain" in changes:
        if not isinstance(changes.get("rain"), bool):
            raise ValueError("tui.rain must be a boolean")
        updates["rain"] = changes["rain"]
    if "chatHeight" in changes:
        value = changes.get("chatHeight")
        if not _is_valid_chat_height(value):
            raise ValueError(
                f"invalid tui.chatHeight: {value!r} (expected null or integer >= {TUI_CHAT_HEIGHT_MIN})")
        updates["chatHeight"] = value  # 아래에서 상태 파일로 분리 저장
    path = _theme_config_path(config_path, base_dir)
    if "keybindings" in changes:
        kb_in = changes.get("keybindings")
        if not isinstance(kb_in, dict):
            raise ValueError("tui.keybindings must be an object")
        extra = sorted(set(kb_in) - set(DEFAULT_TUI_KEYBINDINGS))
        if extra:
            raise ValueError("unsupported tui.keybindings: %s" % ", ".join(extra))
        kb = _core().load_tui_keybindings(config_path=path)
        for key in DEFAULT_TUI_KEYBINDINGS:
            if key in kb_in:
                val = kb_in.get(key)
                if not isinstance(val, str) or not val.strip():
                    raise ValueError(f"tui.keybindings.{key} must be a non-empty string")
                kb[key] = val.strip()
        updates["keybindings"] = kb

    state = _load_tui_state_for_save(config_path, base_dir)
    for key, value in updates.items():
        state[key] = value
    _save_tui_state(state, config_path, base_dir)
    return _core().get_tui_settings(config_path=path)
