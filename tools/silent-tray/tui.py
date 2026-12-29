# Lightweight zero-dependency TUI MVP over tools/silent-tray/core.py.
# Python standard library only. Uses ANSI escape sequences with msvcrt
# (Windows) or termios/tty (POSIX) for single-key navigation.
import argparse
import os
import sys
import time

import core

if os.name == "nt":
    import msvcrt
else:
    import select
    import termios
    import tty


def _status_badge(svc):
    if svc["alive"] and (svc["port"] <= 0 or svc["portOk"]):
        return "OK  "
    if svc["alive"]:
        return "WARN"
    if svc["expectedOff"]:
        return "OFF "
    return "DOWN"


def render_frame(status, selected=0, message="", update_info=None):
    """Render a plain-text dashboard frame suitable for any terminal."""
    services = status.get("services") or []
    ssh = status.get("ssh") or {}
    ver = (status.get("version") or {}).get("label", "unknown")
    app_name = status.get("appName") or core.APP_NAME

    upd_text = ""
    if update_info:
        upd_text = " | UPDATE AVAILABLE" if update_info.get("update_available") else " | UP TO DATE"

    ssh_state = ssh.get("state", "none")
    ssh_age = ssh.get("ageSeconds")
    ssh_part = f"SSH: {ssh_state}" + (f" ({ssh_age}s)" if ssh_age is not None else "")

    lines = [
        f"=== {app_name} {ver}{upd_text} ===",
        f"{ssh_part}",
        "",
    ]

    if not services:
        lines.append("  (등록된 서비스 없음)")
    else:
        for idx, svc in enumerate(services):
            cursor = ">" if idx == selected else " "
            badge = _status_badge(svc)
            port_s = f":{svc['port']}" if svc["port"] > 0 else "-"
            task_s = svc["taskState"] or "-"
            lines.append(f"{cursor} [{badge}] {svc['name']:<26} {port_s:<6} task={task_s}")

    devices = ssh.get("devices") or []
    if devices:
        dev_summary = "  ".join(
            f"{d['name']}:{'ok' if d['ok'] else 'fail'}" for d in devices
        )
        lines.extend(["", f"Devices: {dev_summary}"])

    lines.extend([
        "",
        "[j/k or ↑/↓] 이동  [s] 시작  [x] 정지  [r] 새로고침  [u] 업데이트 확인  [q] 종료",
    ])
    if message:
        lines.append(f"> {message}")
    return "\n".join(lines)


def _read_key(timeout=1.0):
    if os.name == "nt":
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch in ("\x00", "\xe0"):
                    ext = msvcrt.getwch()
                    return {"H": "up", "P": "down"}.get(ext, "")
                return ch.lower()
            time.sleep(0.05)
        return ""

    fd = sys.stdin.fileno()
    ready, _, _ = select.select([fd], [], [], timeout)
    if not ready:
        return ""
    ch = sys.stdin.read(1)
    if ch == "\x1b":
        more, _, _ = select.select([fd], [], [], 0.05)
        if more:
            seq = sys.stdin.read(2)
            return {"[A": "up", "[B": "down"}.get(seq, "")
        return "q"
    return ch.lower()


def _enable_vt_on_windows():
    if os.name == "nt":
        os.system("")


def run_tui(config_path):
    config_path = os.path.abspath(config_path)
    base_dir = os.path.dirname(config_path)
    _enable_vt_on_windows()

    selected = 0
    message = ""
    update_info = core.check_update(base_dir, fetch=False)
    status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)

    old_attrs = None
    if os.name != "nt" and sys.stdin.isatty():
        fd = sys.stdin.fileno()
        old_attrs = termios.tcgetattr(fd)
        tty.setcbreak(fd)

    try:
        while True:
            services = status.get("services") or []
            if services:
                selected = max(0, min(selected, len(services) - 1))
            frame = render_frame(status, selected=selected, message=message, update_info=update_info)
            sys.stdout.write("\x1b[2J\x1b[H" + frame + "\n")
            sys.stdout.flush()

            key = _read_key(timeout=2.0)
            if not key:
                status = core.build_status(config_path, force=False, base_dir=base_dir, include_overview=False)
                continue
            if key == "q":
                break
            if key in ("j", "down"):
                if services:
                    selected = (selected + 1) % len(services)
                continue
            if key in ("k", "up"):
                if services:
                    selected = (selected - 1) % len(services)
                continue
            if key == "r":
                status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)
                message = "새로고침 완료"
                continue
            if key == "u":
                update_info = core.check_update(base_dir, fetch=True)
                if update_info["fetch_error"]:
                    message = f"fetch 실패: {update_info['fetch_error']}"
                elif update_info["update_available"]:
                    message = f"업데이트 있음: {update_info['remote']['label']}"
                else:
                    message = f"이미 최신 버전입니다: {update_info['running']['label']}"
                continue
            if key == "s" and services:
                target = core.find_service(config_path, services[selected]["name"])
                try:
                    res = core.start_service(target)
                    message = f"{target['name']}: {res}"
                except Exception as err:
                    message = f"시작 실패: {err}"
                status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)
                continue
            if key == "x" and services:
                target = core.find_service(config_path, services[selected]["name"])
                try:
                    pids = core.stop_service(config_path, target)
                    message = f"{target['name']}: stopped pids={pids}"
                except Exception as err:
                    message = f"정지 실패: {err}"
                status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)
                continue
    finally:
        if old_attrs is not None:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, old_attrs)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Lightweight TUI over tools/silent-tray/core.py")
    parser.add_argument("--config", default=core.DEFAULT_CONFIG_PATH, help="Path to tray-config.json")
    parser.add_argument("--once", action="store_true", help="Print one rendered frame and exit")
    args = parser.parse_args(argv)
    if args.once:
        config_path = os.path.abspath(args.config)
        base_dir = os.path.dirname(config_path)
        status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)
        update_info = core.check_update(base_dir, fetch=False)
        print(render_frame(status, selected=0, update_info=update_info))
        return 0
    return run_tui(args.config)


if __name__ == "__main__":
    raise SystemExit(main())
