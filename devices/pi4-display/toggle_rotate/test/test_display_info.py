import sys
from pathlib import Path

# silent_log.py 복사본은 부모 폴더(toggle_rotate)에 있다. 없으면 print로 계속한다.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    import silent_log
    silent_log.configure(module="test_display_info", file="")
except ImportError:
    silent_log = None


def log(level, msg):
    if silent_log is not None:
        silent_log.log(level, msg)
    else:
        print(msg)


TARGET_PANELS = [
    b"raspberrypi,7inch-dsi",
    b"simple-panel",
]


def get_panel_info() -> bytes:
    panel_path = Path(
        "/proc/device-tree/panel_disp@1/compatible"
    )

    try:
        return panel_path.read_bytes()
    except Exception as exc:
        log("error", f"패널 정보 읽기 실패: {exc}")
        return b""


def is_target_display() -> bool:
    try:
        panel_type = Path(
            "/proc/device-tree/panel_disp@1/compatible"
        ).read_bytes()

        return any(
            panel in panel_type
            for panel in TARGET_PANELS
        )

    except Exception:
        return False


if __name__ == "__main__":
    panel_info = get_panel_info()

    print(f"Raw panel info: {panel_info}")

    if is_target_display():
        log("info", "지원하는 디스플레이: raspberrypi 7inch DSI")
    else:
        log("warn", "지원하지 않는 디스플레이")