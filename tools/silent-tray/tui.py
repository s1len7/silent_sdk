# Lightweight zero-dependency TUI MVP over tools/silent-tray/core.py.
# Python standard library only. Uses ANSI escape sequences with msvcrt
# (Windows) or termios/tty (POSIX) for single-key navigation.
import argparse
import os
import re
import sys
import time
import unicodedata

import core

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def _use_color(color=None):
    if color is not None:
        return bool(color)
    if os.environ.get("NO_COLOR"):
        return False
    return sys.stdout.isatty()


def _c(text, code, enabled):
    return f"\x1b[{code}m{text}\x1b[0m" if enabled else text


def _disp_width(text):
    """Terminal cell width ignoring ANSI codes and counting East Asian wide chars as 2."""
    plain = ANSI_RE.sub("", text)
    width = 0
    for ch in plain:
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def _pad(text, width):
    gap = width - _disp_width(text)
    return text + (" " * max(0, gap))


def _box_line(content, inner_w, color_on):
    bar = _c("│", "90", color_on)
    return f"{bar} {_pad(content, inner_w)} {bar}"


def _box_rule(left, mid, right, inner_w, color_on):
    return _c(left + (mid * (inner_w + 2)) + right, "90", color_on)


if os.name == "nt":
    import msvcrt
else:
    import select
    import termios
    import tty


def _status_badge(svc, color_on=False):
    if svc["alive"] and (svc["port"] <= 0 or svc["portOk"]):
        return _c("● OK  ", "32", color_on)
    if svc["alive"]:
        return _c("◐ WARN", "33", color_on)
    if svc["expectedOff"]:
        return _c("○ OFF ", "90", color_on)
    return _c("✖ DOWN", "31", color_on)


def render_frame(status, selected=0, message="", update_info=None, color=None):
    """Render a rounded-box dashboard frame with optional ANSI colors."""
    color_on = _use_color(color)
    services = status.get("services") or []
    ssh = status.get("ssh") or {}
    ver = (status.get("version") or {}).get("label", "unknown")
    app_name = status.get("appName") or core.APP_NAME

    ok_cnt = sum(1 for s in services if s["alive"] and (s["port"] <= 0 or s["portOk"]))
    down_cnt = sum(1 for s in services if not s["alive"] and not s["expectedOff"])

    if update_info:
        if update_info.get("update_available"):
            upd_badge = _c("▲ UPDATE AVAILABLE", "33;1", color_on)
        else:
            upd_badge = _c("● UP TO DATE", "32", color_on)
    else:
        upd_badge = ""

    ssh_state = ssh.get("state", "none")
    ssh_age = ssh.get("ageSeconds")
    ssh_label = f"SSH: {ssh_state}" + (f" ({ssh_age}s)" if ssh_age is not None else "")
    ssh_color = "32" if ssh_state == "fresh" else ("33" if ssh_state == "stale" else "90")
    summary_parts = [
        _c(ssh_label, ssh_color, color_on),
        f"UP {_c(str(ok_cnt), '32;1', color_on)}/{len(services)}",
    ]
    if down_cnt:
        summary_parts.append(f"DOWN {_c(str(down_cnt), '31;1', color_on)}")

    header_left = f"{_c(app_name, '36;1', color_on)}  {_c(ver, '90', color_on)}"
    header_line = f"{header_left}   {upd_badge}".rstrip() if upd_badge else header_left
    meta_line = "  ·  ".join(summary_parts)

    devices = ssh.get("devices") or []
    dev_line = ""
    if devices:
        dev_items = [
            f"{d['name']} {_c('●', '32', color_on) if d['ok'] else _c('✖', '31', color_on)}"
            for d in devices
        ]
        dev_line = f"{_c('Devices', '90', color_on)}  " + "   ".join(dev_items)

    help_bar = "[j/k or ↑/↓] 이동  [s] 시작  [x] 정지  [r] 새로고침  [u] 업데이트  [q] 종료"
    name_w = max((_disp_width(s["name"]) for s in services), default=12)
    name_w = max(24, min(name_w, 34))

    rows = []
    for idx, svc in enumerate(services):
        is_sel = idx == selected
        pointer = _c("▸", "36;1", color_on) if is_sel else " "
        badge = _status_badge(svc, color_on=color_on)
        port_s = f":{svc['port']}" if svc["port"] > 0 else "-"
        task_s = svc["taskState"] or "-"
        name_text = _pad(svc["name"], name_w)
        if is_sel and color_on:
            name_text = _c(name_text, "1;97", True)
        row = f"{pointer} {badge}  {name_text}  {_pad(port_s, 6)}  task={task_s}"
        rows.append(row)

    inner_w = max(
        68,
        _disp_width(header_line),
        _disp_width(meta_line),
        _disp_width(dev_line),
        _disp_width(help_bar),
        *(_disp_width(r) for r in rows),
    )

    lines = [
        _box_rule("╭", "─", "╮", inner_w, color_on),
        _box_line(header_line, inner_w, color_on),
        _box_line(meta_line, inner_w, color_on),
        _box_rule("├", "─", "┤", inner_w, color_on),
    ]

    if not rows:
        lines.append(_box_line(_c("  (등록된 서비스 없음)", "90", color_on), inner_w, color_on))
    else:
        col_head = f"  {_pad('STATE', 6)}  {_pad('SERVICE', name_w)}  {_pad('PORT', 6)}  TASK"
        lines.append(_box_line(_c(col_head, "90", color_on), inner_w, color_on))
        for row in rows:
            lines.append(_box_line(row, inner_w, color_on))

    if dev_line:
        lines.append(_box_rule("├", "─", "┤", inner_w, color_on))
        lines.append(_box_line(dev_line, inner_w, color_on))

    lines.append(_box_rule("├", "─", "┤", inner_w, color_on))
    lines.append(_box_line(_c(help_bar, "90", color_on), inner_w, color_on))
    lines.append(_box_rule("╰", "─", "╯", inner_w, color_on))

    if message:
        lines.append(f"  {_c('›', '36;1', color_on)} {message}")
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
                loading = render_frame(
                    status,
                    selected=selected,
                    message="원격 저장소에서 업데이트 확인 중...",
                    update_info=update_info,
                )
                sys.stdout.write("\x1b[2J\x1b[H" + loading + "\n")
                sys.stdout.flush()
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
