# silent-log-exception: 트레이 런처 안내·오류 출력은 print 사용
"""pystray 기반 크로스플랫폼 트레이 런처 (tools/silent-tray).

기능은 여기서 다시 구현하지 않고 `core.py` 헬퍼를 직접 호출한다.
- 서비스 목록·상태: `core.build_status`, `core.find_service`
- 시작/중지: `core.start_service`, `core.stop_service`
- 음성 백엔드 배타 전환: `core.get_voice_backend`, `core.switch_voice_backend`
- 테마 전환: `core.get_tui_theme`/`core.set_tui_theme`가 있으면 연결, 없으면 비활성 안내
- Nexus 웹 열기: `webbrowser.open(NEXUS_URL)`
- 종료: 아이콘 `stop()`

`pystray`·`Pillow`가 없으면 설치 안내를 출력하고 0이 아닌 코드로 끝난다.
Windows 네이티브 트레이(`platform-windows/tray-status.ps1`)는 실기 전환이 확인될
때까지 그대로 보존한다.
"""
import argparse
import os
import sys
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import core  # noqa: E402

import core as _core
NEXUS_URL = f"http://127.0.0.1:{_core.MONITOR_PORT}/tui?view=nexus"
INSTALL_HINT = "pip install -r tools/silent-tray/requirements-tray.txt"
# core에 THEME_NAMES가 아직 없을 때 메뉴에 보여 줄 예정 테마 이름(병렬 작업 반영 시 core 값 우선)
DEFAULT_THEME_NAMES = _core.THEME_NAMES
VOICE_LABELS = {"builtin": "내장 음성 (builtin)", "glassist": "GLaSSIST (glassist)"}


def load_pystray():
    """pystray와 Pillow를 불러온다. 없으면 ImportError가 그대로 올라온다."""
    import pystray  # type: ignore
    from PIL import Image, ImageDraw  # type: ignore
    return pystray, Image, ImageDraw


def theme_api():
    """core의 테마 조회·저장 함수가 있으면 (get, set), 없으면 (None, None)."""
    getter = getattr(core, "get_tui_theme", None)
    setter = getattr(core, "set_tui_theme", None)
    if callable(getter) and callable(setter):
        return getter, setter
    return None, None


def theme_names():
    """메뉴에 보여 줄 테마 이름 목록 (core.THEME_NAMES가 있으면 우선)."""
    names = getattr(core, "THEME_NAMES", None)
    if names:
        return tuple(str(name) for name in names)
    return DEFAULT_THEME_NAMES


def _refresh(icon):
    """메뉴 체크·상태 표시를 다시 그린다."""
    updater = getattr(icon, "update_menu", None)
    if callable(updater):
        try:
            updater()
        except Exception as exc:  # 새로고침 실패가 트레이를 죽이면 안 된다
            print(f"[tray] menu refresh failed: {exc}", file=sys.stderr)


def _guarded(fn):
    """메뉴 동작을 감싸 예외를 stderr로 남기고 메뉴를 새로고침한다."""
    def action(icon, item):
        try:
            fn()
        except Exception as exc:
            print(f"[tray] action failed: {exc}", file=sys.stderr)
        finally:
            _refresh(icon)
    return action


def _service_dot(svc):
    """서비스 상태 점: 정상 ●, 살아 있지만 포트 응답 없음 ◐, 꺼짐 ○."""
    alive = bool(svc.get("alive"))
    port = int(svc.get("port") or 0)
    port_ok = svc.get("portOk", True)
    if alive and (port <= 0 or port_ok):
        return "●"
    if alive:
        return "◐"
    return "○"


def _service_menu(pystray, config_path, svc):
    name = str(svc.get("name") or "")
    alive = bool(svc.get("alive"))
    if alive:
        state_text = "running"
    elif svc.get("expectedOff"):
        state_text = "stopped (expected off)"
    else:
        state_text = "stopped"

    def do_start():
        target = core.find_service(config_path, name)
        if target is None:
            raise RuntimeError(f"service not found: {name}")
        return core.start_service(target)

    def do_stop():
        target = core.find_service(config_path, name)
        if target is None:
            raise RuntimeError(f"service not found: {name}")
        return core.stop_service(config_path, target)

    children = [
        pystray.MenuItem(f"상태: {state_text}", None, enabled=False),
        pystray.MenuItem("시작", _guarded(do_start), enabled=not alive),
        pystray.MenuItem("중지", _guarded(do_stop), enabled=alive),
    ]
    return pystray.MenuItem(f"{_service_dot(svc)} {name}", pystray.Menu(*children))


def _voice_menu(pystray, config_path):
    children = []
    for backend in core.VOICE_BACKENDS:
        label = VOICE_LABELS.get(backend, backend)
        children.append(pystray.MenuItem(
            label,
            _guarded(lambda target=backend: core.switch_voice_backend(config_path, target)),
            checked=_checked_callable(lambda target=backend: core.get_voice_backend(config_path) == target),
            radio=True,
        ))
    return pystray.MenuItem("🎤 음성 백엔드", pystray.Menu(*children))


def _checked_callable(fn):
    """pystray checked 콜백(item)으로 쓰도록 예외를 False로 바꾼다."""
    def checked(item=None):
        try:
            return bool(fn())
        except Exception:
            return False
    return checked


def _theme_menu(pystray, config_path):
    getter, setter = theme_api()
    if getter is None or setter is None:
        # core에 테마 API가 아직 없으면(병렬 작업 반영 전) 메뉴를 비활성으로 표시한다
        return pystray.MenuItem("🎨 테마 (core 테마 지원 없음)", None, enabled=False)
    children = []
    for theme in theme_names():
        children.append(pystray.MenuItem(
            theme,
            _guarded(lambda target=theme: setter(target, config_path=config_path)),
            checked=_checked_callable(lambda target=theme: getter(config_path=config_path) == target),
            radio=True,
        ))
    return pystray.MenuItem("🎨 테마", pystray.Menu(*children))


def _exit_action(on_exit):
    def action(icon, item):
        if on_exit is not None:
            on_exit()
        elif icon is not None and hasattr(icon, "stop"):
            icon.stop()
    return action


def build_menu(pystray, config_path, *, on_exit=None):
    """pystray.Menu를 만든다. 동작은 모두 core.py 헬퍼를 직접 호출한다."""
    config_path = os.path.abspath(config_path)
    base_dir = os.path.dirname(config_path)
    meta = core.load_meta(config_path)
    app_name = meta.get("appName") or "silent-tray"
    try:
        version_label = core.get_version(base_dir).get("label") or ""
    except Exception:
        version_label = ""

    items = [pystray.MenuItem(f"{app_name} {version_label}".strip(), None, enabled=False),
             pystray.Menu.SEPARATOR]
    try:
        status = core.build_status(config_path, base_dir=base_dir, include_overview=False)
        services = status.get("services") or []
    except Exception as exc:
        services = []
        items.append(pystray.MenuItem(f"상태 조회 실패: {exc}", None, enabled=False))
    for svc in services:
        items.append(_service_menu(pystray, config_path, svc))
    if services:
        items.append(pystray.Menu.SEPARATOR)

    items.append(_voice_menu(pystray, config_path))
    items.append(_theme_menu(pystray, config_path))
    items.append(pystray.MenuItem(
        "🌐 Nexus 웹 열기", _guarded(lambda: webbrowser.open(NEXUS_URL))))
    items.append(pystray.Menu.SEPARATOR)
    items.append(pystray.MenuItem("종료", _exit_action(on_exit)))
    return pystray.Menu(*items)


def make_icon_image(Image, ImageDraw, size=64):
    """트레이 아이콘 이미지(초록 원 + 밝은 가운데 점)를 만든다."""
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    pad = size // 8
    draw.ellipse((pad, pad, size - pad, size - pad), fill=(38, 166, 91, 255))
    inner = size // 3
    draw.ellipse((inner, inner, size - inner, size - inner), fill=(220, 255, 230, 255))
    return image


def build_icon(pystray, Image, ImageDraw, config_path, *, on_exit=None):
    """pystray.Icon을 만든다."""
    meta = core.load_meta(config_path)
    app_name = meta.get("appName") or "silent-tray"
    image = make_icon_image(Image, ImageDraw)
    menu = build_menu(pystray, config_path, on_exit=on_exit)
    return pystray.Icon(app_name, image, app_name, menu)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Cross-platform tray launcher (pystray) for tools/silent-tray")
    parser.add_argument("--config", default=core.DEFAULT_CONFIG_PATH,
                        help="Path to tray-config.json")
    args = parser.parse_args(argv)
    try:
        pystray, Image, ImageDraw = load_pystray()
    except ImportError as exc:
        print(f"tray.py needs pystray and Pillow ({exc}).", file=sys.stderr)
        print(f"Install them first: {INSTALL_HINT}", file=sys.stderr)
        return 2
    icon = build_icon(pystray, Image, ImageDraw, os.path.abspath(args.config))
    icon.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
