# Rich zero-dependency TUI over tools/silent-tray/core.py.
# Python standard library only: ANSI 24-bit gradient banner, Mdir III (m11)
# inspired top/bottom bars, filter (/), log preview toggle (l), and live
# update loading indicator. Works with msvcrt (Windows) or termios (POSIX).
import argparse
import datetime
import os
import random
import re
import shutil
import sys
import time
import unicodedata

import core

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

ASCII_BANNER = [
    " ____  _ _            _     ____            _ ",
    "/ ___|(_) | ___ _ __ | |_  / ___| _   _ ___| |_ ___ _ __ ___",
    r"\___ \| | |/ _ \ '_ \| __| \___ \| | | / __| __/ _ \ '_ ` _ \ ",
    " ___) | | |  __/ | | | |_   ___) | |_| \\__ \\ ||  __/ | | | | |",
    "|____/|_|_|\\___|_| |_|\\__| |____/ \\__, |___/\\__\\___|_| |_| |_|",
    "                                  |___/",
]

# Compact 4-line fallback used on narrower screens or inside the main box
COMPACT_BANNER = [
    "  ███████╗██╗██╗     ███████╗███╗   ██╗████████╗",
    "  ██╔════╝██║██║     ██╔════╝████╗  ██║╚══██╔══╝",
    "  ███████╗██║██║     █████╗  ██╔██╗ ██║   ██║   ",
    "  ╚════██║██║██║     ██╔══╝  ██║╚██╗██║   ██║   ",
    "  ███████║██║███████╗███████╗██║ ╚████║   ██║   ",
    "  ╚══════╝╚═╝╚══════╝╚══════╝╚═╝  ╚═══╝   ╚═╝   ",
]

# Claude Code inspired warm coral -> amber -> cyan gradient (24-bit RGB stops)
GRADIENT_STOPS = [
    (255, 118, 92),
    (255, 179, 87),
    (112, 214, 255),
    (138, 168, 255),
]

if os.name == "nt":
    import msvcrt
else:
    import select
    import termios
    import tty


def _use_color(color=None):
    if color is not None:
        return bool(color)
    if os.environ.get("NO_COLOR"):
        return False
    return sys.stdout.isatty()


def _c(text, code, enabled):
    return f"\x1b[{code}m{text}\x1b[0m" if enabled else text


def _rgb(text, r, g, b, enabled, bold=False):
    if not enabled:
        return text
    prefix = "1;" if bold else ""
    return f"\x1b[{prefix}38;2;{r};{g};{b}m{text}\x1b[0m"


def _gradient_line(line, row_idx, total_rows, enabled):
    if not enabled or not line:
        return line
    n = max(1, len(line) - 1)
    out = []
    stops = GRADIENT_STOPS
    segs = len(stops) - 1
    for i, ch in enumerate(line):
        if ch == " ":
            out.append(" ")
            continue
        t = ((i / n) * 0.8 + (row_idx / max(1, total_rows)) * 0.2)
        t = max(0.0, min(1.0, t))
        scaled = t * segs
        idx = min(segs - 1, int(scaled))
        frac = scaled - idx
        c1, c2 = stops[idx], stops[idx + 1]
        r = int(c1[0] + (c2[0] - c1[0]) * frac)
        g = int(c1[1] + (c2[1] - c1[1]) * frac)
        b = int(c1[2] + (c2[2] - c1[2]) * frac)
        out.append(f"\x1b[38;2;{r};{g};{b}m{ch}")
    out.append("\x1b[0m")
    return "".join(out)


def _disp_width(text):
    """Terminal cell width ignoring ANSI codes."""
    plain = ANSI_RE.sub("", text)
    width = 0
    for ch in plain:
        eaw = unicodedata.east_asian_width(ch)
        width += 2 if eaw in ("W", "F") else 1
    return width


def _pad(text, width):
    gap = width - _disp_width(text)
    return text + (" " * max(0, gap))


def _clip(text, width):
    out = []
    cur = 0
    for ch in text:
        w = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if cur + w > width:
            break
        out.append(ch)
        cur += w
    return "".join(out)


def _box_line(content, inner_w, color_on, border_code="38;2;92;110;145"):
    bar = _c("│", border_code, color_on)
    return f"{bar} {_pad(content, inner_w)} {bar}"


def _box_rule(left, mid, right, inner_w, color_on, border_code="38;2;92;110;145"):
    return _c(left + (mid * (inner_w + 2)) + right, border_code, color_on)


def _status_badge(svc, color_on=False):
    # Pure ASCII-width symbols keep every terminal aligned identically.
    if svc["alive"] and (svc["port"] <= 0 or svc["portOk"]):
        return _c("* OK  ", "38;2;94;229;148;1", color_on)
    if svc["alive"]:
        return _c("! WARN", "38;2;255;196;92;1", color_on)
    if svc["expectedOff"]:
        return _c("- OFF ", "38;2;130;138;155", color_on)
    return _c("x DOWN", "38;2;255;104;107;1", color_on)


def _read_tail_logs(base_dir, limit=5):
    if not base_dir:
        return []
    candidates = [
        os.path.join(base_dir, "tray-status.log"),
        os.path.join(base_dir, "monitor-server.log"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    lines = [ln.rstrip("\r\n") for ln in fh.readlines()]
                return lines[-limit:]
            except Exception:
                continue
    return []


# Original sunglasses-suit agent silhouette (safe generic motif, no movie still)
AGENT_SILHOUETTE = [
    "              .:===++===:.              ",
    "           .=*#%%@@@@%%#*+=.            ",
    "          =*#@@@@@@@@@@@@@#*=           ",
    "         +#@@@@@@@@@@@@@@@@@#+          ",
    "        +%@@@@@@@@@@@@@@@@@@@%+         ",
    "        #@  ▓▓▓▓▓▓▓▓  ▓▓▓▓▓▓ @#         ",
    "        #@  ▓▓▓▓▓▓▓▓══▓▓▓▓▓▓ @#         ",
    "        +%@@  ▀▀▀▀▀▀  ▀▀▀▀▀▀@%+         ",
    "         +#@@%###%%%%%###%@@#+          ",
    "          =#@@@%*+===+*%@@@#=           ",
    "           :*%@@%#**##%@@%*:            ",
    "             :=*%@@@@@%*-:              ",
    "          .:=*#%@@*+%@@%#*+:.           ",
    "      .:=*#%%@@@@@%#%@@@@@%%#*+:.       ",
    "   .-+#%%@@@@@@%##%@@%##%@@@@@@%%#=-.   ",
    "  -*%%@@@@@@@@#**%@@@@%**#@@@@@@@@%%*-  ",
    " -*%@@@@@@@@@%***#@@@@#***%@@@@@@@@@%*- ",
]

MATRIX_GLYPHS = "01アイウエオカキクケコサシスセソタチツテト#$%*+=:."


def render_screensaver_frame(width=78, height=24, frame_no=0, names=None, color=None, seed=42):
    """Render one Matrix-green code rain frame with the original agent silhouette."""
    color_on = _use_color(color)
    width = max(48, min(width, 120))
    height = max(20, min(height, 44))
    rng = random.Random(seed + frame_no * 3)
    sil_h = len(AGENT_SILHOUETTE)
    sil_w = max(len(ln) for ln in AGENT_SILHOUETTE)
    top_y = max(1, (height - sil_h) // 2)
    left_x = max(0, (width - sil_w) // 2)

    active_names = [n for n in (names or []) if n]
    name_tag = f"  [ {', '.join(active_names[:4])} ]  " if active_names else "  [ AGENTS ONLINE ]  "

    # Column heads drift downward deterministically per frame
    col_rng = random.Random(seed)
    heads = [(col_rng.randint(0, height * 2) + frame_no) % (height + 8) for _ in range(width)]

    lines = []
    for y in range(height):
        row = []
        sil_y = y - top_y
        for x in range(width):
            in_sil = 0 <= sil_y < sil_h and left_x <= x < left_x + len(AGENT_SILHOUETTE[sil_y])
            sil_ch = AGENT_SILHOUETTE[sil_y][x - left_x] if in_sil else " "
            dist = heads[x] - y
            if in_sil and sil_ch != " ":
                if sil_ch in ("▓", "▀", "═"):
                    ch = sil_ch
                    row.append(_c(ch, "38;2;210;255;215;1", color_on))
                else:
                    row.append(_c(sil_ch, "38;2;64;232;112;1", color_on))
            elif dist == 0:
                ch = rng.choice(MATRIX_GLYPHS)
                row.append(_c(ch, "38;2;225;255;225;1", color_on))
            elif 0 < dist < 5:
                ch = rng.choice(MATRIX_GLYPHS)
                row.append(_c(ch, "38;2;56;214;104", color_on))
            elif 5 <= dist < 11:
                ch = rng.choice(MATRIX_GLYPHS)
                row.append(_c(ch, "38;2;22;118;54", color_on))
            else:
                row.append(" ")
        lines.append("".join(row))

    # Overlay subtle status line near the bottom
    if height >= 4:
        hint = (name_tag + "  아무 키나 누르면 복귀")[:width]
        pad_x = max(0, (width - _disp_width(hint)) // 2)
        plain_line = (" " * pad_x) + hint
        lines[-1] = _c(plain_line, "38;2;120;245;155;1", color_on)
    return "\n".join(lines)


def _format_fkey_bar(items, inner_w, color_on):
    parts = []
    for key, label in items:
        if color_on:
            k_s = f"\x1b[48;2;56;126;214;38;2;255;255;255;1m {key} \x1b[0m"
            l_s = f"\x1b[48;2;28;36;54;38;2;215;224;240m {label} \x1b[0m"
            parts.append(k_s + l_s)
        else:
            parts.append(f"[{key}] {label}")
    sep = "" if color_on else " "
    bar = sep.join(parts)
    if color_on:
        pad = max(0, inner_w - _disp_width(bar))
        return bar + f"\x1b[48;2;28;36;54m{' ' * pad}\x1b[0m"
    return _pad(bar, inner_w)


def render_frame(
    status,
    selected=0,
    message="",
    update_info=None,
    color=None,
    query="",
    show_logs=False,
    log_lines=None,
    filtering=False,
):
    """Render a Claude Code / m11 (Mdir III) inspired dashboard frame."""
    color_on = _use_color(color)
    services = status.get("services") or []
    if query:
        ql = query.lower()
        shown = [s for s in services if ql in s["name"].lower() or ql in str(s.get("port", ""))]
    else:
        shown = list(services)

    ssh = status.get("ssh") or {}
    ver = (status.get("version") or {}).get("label", "unknown")
    app_name = status.get("appName") or core.APP_NAME
    now_s = datetime.datetime.now().strftime("%H:%M:%S")

    ok_cnt = sum(1 for s in services if s["alive"] and (s["port"] <= 0 or s["portOk"]))
    warn_cnt = sum(1 for s in services if s["alive"] and not (s["port"] <= 0 or s["portOk"]))
    down_cnt = sum(1 for s in services if not s["alive"] and not s["expectedOff"])

    if update_info:
        upd_badge = (
            _c("^ UPDATE", "38;2;255;196;92;1", color_on)
            if update_info.get("update_available")
            else _c("* UP TO DATE", "38;2;94;229;148", color_on)
        )
    else:
        upd_badge = ""

    ssh_state = ssh.get("state", "none")
    ssh_age = ssh.get("ageSeconds")
    ssh_label = f"SSH: {ssh_state}" + (f" ({ssh_age}s)" if ssh_age is not None else "")
    ssh_code = (
        "38;2;94;229;148"
        if ssh_state == "fresh"
        else ("38;2;255;196;92" if ssh_state == "stale" else "38;2;130;138;155")
    )

    name_w = max((_disp_width(s["name"]) for s in services), default=14)
    name_w = max(24, min(name_w, 34))

    rows = []
    for idx, svc in enumerate(shown):
        is_sel = idx == selected
        pointer = _c(">", "38;2;112;214;255;1", color_on) if is_sel else " "
        badge = _status_badge(svc, color_on=color_on)
        port_s = f":{svc['port']}" if svc["port"] > 0 else "-"
        task_s = svc["taskState"] or "-"
        name_text = _pad(_clip(svc["name"], name_w), name_w)
        row_plain = f"{pointer} {badge}  {name_text}  {_pad(port_s, 6)}  {_pad(task_s, 8)}"
        if is_sel and color_on:
            raw = f"> {_status_badge(svc, color_on=False)}  {name_text}  {_pad(port_s, 6)}  {_pad(task_s, 8)}"
            row_plain = f"\x1b[48;2;36;58;96;38;2;255;255;255;1m{raw}\x1b[0m"
        rows.append(row_plain)

    banner_lines = [
        _gradient_line(ln, i, len(COMPACT_BANNER), color_on)
        for i, ln in enumerate(COMPACT_BANNER)
    ]

    devices = ssh.get("devices") or []
    dev_line = ""
    if devices:
        dev_items = [
            f"{d['name']} {_c('OK', '38;2;94;229;148', color_on) if d['ok'] else _c('NG', '38;2;255;104;107', color_on)}"
            for d in devices
        ]
        dev_line = _c("DEVICES  ", "38;2;130;138;155", color_on) + "   ".join(dev_items)

    fkeys = [
        ("j/k", "이동"),
        ("s", "시작"),
        ("x", "정지"),
        ("r", "갱신"),
        ("u", "업데이트"),
        ("/", "필터"),
        ("l", "로그"),
        ("m", "스크린세이버"),
        ("q", "종료"),
    ]

    inner_w = max(
        74,
        *(_disp_width(b) for b in banner_lines),
        _disp_width(dev_line),
        *(_disp_width(r) for r in rows),
        _disp_width(_format_fkey_bar(fkeys, 0, False)),
    )

    # Top Mdir III style title bar
    top_left = f" {app_name}  {ver}"
    top_right = f"{now_s} "
    top_gap = max(1, (inner_w + 2) - _disp_width(top_left) - _disp_width(top_right))
    top_bar = top_left + (" " * top_gap) + top_right
    if color_on:
        top_bar = f"\x1b[48;2;32;74;135;38;2;245;248;255;1m{top_bar}\x1b[0m"

    meta_parts = [
        f"UP {_c(str(ok_cnt), '38;2;94;229;148;1', color_on)}/{len(services)}",
    ]
    if warn_cnt:
        meta_parts.append(f"WARN {_c(str(warn_cnt), '38;2;255;196;92;1', color_on)}")
    if down_cnt:
        meta_parts.append(f"DOWN {_c(str(down_cnt), '38;2;255;104;107;1', color_on)}")
    meta_parts.append(_c(ssh_label, ssh_code, color_on))
    if upd_badge:
        meta_parts.append(upd_badge)
    if query or filtering:
        q_disp = f"/{query}{'_' if filtering else ''}"
        meta_parts.append(_c(f"FILTER {q_disp}", "38;2;112;214;255;1", color_on))
    meta_line = "  |  ".join(meta_parts)

    lines = [
        top_bar,
        _box_rule("╭", "─", "╮", inner_w, color_on),
    ]
    for b in banner_lines:
        lines.append(_box_line(b, inner_w, color_on))
    sub = _rgb("   local control panel  ·  zero-dependency TUI", 160, 174, 198, color_on)
    lines.append(_box_line(sub, inner_w, color_on))
    lines.append(_box_rule("├", "─", "┤", inner_w, color_on))
    lines.append(_box_line(meta_line, inner_w, color_on))
    lines.append(_box_rule("├", "─", "┤", inner_w, color_on))

    col_head = f"  {_pad('STATE', 6)}  {_pad('SERVICE', name_w)}  {_pad('PORT', 6)}  TASK"
    lines.append(_box_line(_c(col_head, "38;2;130;138;155;1", color_on), inner_w, color_on))

    if not rows:
        empty_msg = f"  (필터 '{query}' 결과 없음)" if query else "  (등록된 서비스 없음)"
        lines.append(_box_line(_c(empty_msg, "38;2;130;138;155", color_on), inner_w, color_on))
    else:
        for row in rows:
            lines.append(_box_line(row, inner_w, color_on))

    if dev_line:
        lines.append(_box_rule("├", "─", "┤", inner_w, color_on))
        lines.append(_box_line(dev_line, inner_w, color_on))

    if show_logs:
        lines.append(_box_rule("├", "─", "┤", inner_w, color_on))
        lines.append(_box_line(_c("LOGS (recent)", "38;2;112;214;255;1", color_on), inner_w, color_on))
        tail = log_lines if log_lines is not None else []
        if not tail:
            lines.append(_box_line(_c("  (표시할 로그 없음)", "38;2;130;138;155", color_on), inner_w, color_on))
        else:
            for ln in tail[-5:]:
                lines.append(_box_line(_c("  " + _clip(ln, inner_w - 2), "38;2;180;190;210", color_on), inner_w, color_on))

    lines.append(_box_rule("╰", "─", "╯", inner_w, color_on))
    lines.append(" " + _format_fkey_bar(fkeys, inner_w, color_on))

    if message:
        lines.append(f"  {_rgb('>', 112, 214, 255, color_on, bold=True)} {message}")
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
                if ch == "\x08":
                    return "backspace"
                if ch == "\r":
                    return "enter"
                if ch == "\x1b":
                    return "esc"
                return ch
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
        return "esc"
    if ch in ("\x7f", "\x08"):
        return "backspace"
    if ch in ("\r", "\n"):
        return "enter"
    return ch


def _enable_vt_on_windows():
    if os.name == "nt":
        os.system("")


def run_tui(config_path):
    config_path = os.path.abspath(config_path)
    base_dir = os.path.dirname(config_path)
    _enable_vt_on_windows()

    selected = 0
    message = ""
    query = ""
    filtering = False
    show_logs = False
    screensaver = False
    ss_frame = 0
    last_input = time.monotonic()
    idle_seconds = 60.0
    update_info = core.check_update(base_dir, fetch=False)
    status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)

    old_attrs = None
    if os.name != "nt" and sys.stdin.isatty():
        fd = sys.stdin.fileno()
        old_attrs = termios.tcgetattr(fd)
        tty.setcbreak(fd)

    try:
        while True:
            all_services = status.get("services") or []
            if query:
                ql = query.lower()
                services = [s for s in all_services if ql in s["name"].lower() or ql in str(s.get("port", ""))]
            else:
                services = all_services
            if services:
                selected = max(0, min(selected, len(services) - 1))
            else:
                selected = 0

            if screensaver:
                ts = shutil.get_terminal_size((78, 24))
                names = [s["name"] for s in all_services if s.get("alive")]
                frame = render_screensaver_frame(
                    width=ts.columns,
                    height=max(20, ts.lines - 1),
                    frame_no=ss_frame,
                    names=names,
                )
                ss_frame += 1
                sys.stdout.write("\x1b[2J\x1b[H" + frame + "\n")
                sys.stdout.flush()
                key = _read_key(timeout=0.18)
                if key:
                    screensaver = False
                    last_input = time.monotonic()
                    message = "스크린세이버 종료"
                continue

            logs = _read_tail_logs(base_dir, limit=5) if show_logs else None
            frame = render_frame(
                status,
                selected=selected,
                message=message,
                update_info=update_info,
                query=query,
                show_logs=show_logs,
                log_lines=logs,
                filtering=filtering,
            )
            sys.stdout.write("\x1b[2J\x1b[H" + frame + "\n")
            sys.stdout.flush()

            key = _read_key(timeout=1.5)
            if not key:
                if time.monotonic() - last_input >= idle_seconds:
                    screensaver = True
                    ss_frame = 0
                    continue
                status = core.build_status(config_path, force=False, base_dir=base_dir, include_overview=False)
                continue
            last_input = time.monotonic()

            if filtering:
                if key == "esc":
                    query = ""
                    filtering = False
                    message = "필터 해제"
                elif key == "enter":
                    filtering = False
                    message = f"필터 적용: '{query}'" if query else "필터 해제"
                elif key == "backspace":
                    query = query[:-1]
                elif len(key) == 1 and key.isprintable():
                    query += key
                continue

            kl = key.lower()
            if kl == "q" or key == "esc":
                break
            if kl == "m":
                screensaver = True
                ss_frame = 0
                continue
            if key == "/":
                filtering = True
                message = "필터 입력 중 (Enter 확정 / Esc 해제)"
                continue
            if kl == "l":
                show_logs = not show_logs
                message = "로그 패널 표시" if show_logs else "로그 패널 숨김"
                continue
            if kl == "j" or key == "down":
                if services:
                    selected = (selected + 1) % len(services)
                continue
            if kl == "k" or key == "up":
                if services:
                    selected = (selected - 1) % len(services)
                continue
            if kl == "r":
                status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)
                message = "새로고침 완료"
                continue
            if kl == "u":
                loading = render_frame(
                    status,
                    selected=selected,
                    message="원격 저장소에서 업데이트 확인 중...",
                    update_info=update_info,
                    query=query,
                    show_logs=show_logs,
                    log_lines=logs,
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
            if kl == "s" and services:
                target = core.find_service(config_path, services[selected]["name"])
                try:
                    res = core.start_service(target)
                    message = f"{target['name']}: {res}"
                except Exception as err:
                    message = f"시작 실패: {err}"
                status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)
                continue
            if kl == "x" and services:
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
    parser.add_argument("--screensaver-once", action="store_true", help="Print one Matrix screensaver frame and exit")
    parser.add_argument("--color", action="store_true", help="Force ANSI TrueColor output")
    args = parser.parse_args(argv)
    if args.screensaver_once:
        config_path = os.path.abspath(args.config)
        base_dir = os.path.dirname(config_path)
        status = core.build_status(config_path, force=False, base_dir=base_dir, include_overview=False)
        names = [s["name"] for s in (status.get("services") or []) if s.get("alive")]
        print(render_screensaver_frame(names=names, color=True if args.color else None))
        return 0
    if args.once:
        config_path = os.path.abspath(args.config)
        base_dir = os.path.dirname(config_path)
        status = core.build_status(config_path, force=True, base_dir=base_dir, include_overview=False)
        update_info = core.check_update(base_dir, fetch=False)
        print(render_frame(status, selected=0, update_info=update_info, color=True if args.color else None))
        return 0
    return run_tui(args.config)


if __name__ == "__main__":
    raise SystemExit(main())
