# TUI Monitor 화면(서비스 목록·필터·로그 패널)과 로딩 화면 렌더링.


from __future__ import annotations

import datetime
import math
import os
import re

import core

from tui_nexus import _nexus_fmt_pct
from tui_style import (
    ANSI_RE,
    CARD_MIN_H,
    COMPACT_BANNER,
    LOADING_PULSE_FRAMES,
    MIN_TERM_H,
    MIN_TERM_W,
    NARROW_MONITOR_W,
    SPINNER_FRAMES,
    _bg_fg_code,
    _box_line,
    _box_rule,
    _box_titled_rule,
    _c,
    _clamp_size,
    _clip,
    _disp_width,
    _fg_code,
    _format_fkey_bar,
    _gradient_line,
    _pad,
    _rgb,
    _scale_rgb,
    _theme_palette,
    _truncate_ansi,
    _use_color,
    _fps_tag,
)


# --- 서비스 배지·로그 꼬리 ---
def _status_badge(svc, color_on=False, palette=None):
    # Pure ASCII-width symbols keep every terminal aligned identically.
    pal = _theme_palette(palette)
    if svc.get("pending"):
        return _c("~ PROC", _fg_code(pal["warn"], True), color_on)
    if svc["alive"] and (svc["port"] <= 0 or svc["portOk"]):
        if svc.get("dependencyDown"):
            return _c("! WARN", _fg_code(pal["warn"], True), color_on)
        return _c("* OK  ", _fg_code(pal["ok"], True), color_on)
    if svc["alive"]:
        return _c("! WARN", _fg_code(pal["warn"], True), color_on)
    if svc["expectedOff"]:
        return _c("- OFF ", _fg_code(pal["off"]), color_on)
    return _c("x DOWN", _fg_code(pal["down"], True), color_on)


_LOG_TAIL_BYTES = 8192  # 파일마다 끝에서 이만큼만 읽어 비용을 묶는다
_LOG_TAIL_MAX_FILES = 16  # 최근에 바뀐 *.log 파일 최대 개수
_LOG_TS_RE = re.compile(r"^ts=(\S+)")


def _log_line_epoch(line):
    """logfmt 줄의 ts=ISO 시각을 epoch 초로. ts가 없거나 파싱 실패면 None."""
    match = _LOG_TS_RE.match(line)
    if not match:
        return None
    try:
        return datetime.datetime.fromisoformat(match.group(1).strip('"')).timestamp()
    except ValueError:
        return None


def _read_tail_logs(base_dir=None, limit=5):
    """Services 로그 패널: 저장소 tmp/logs/*.log 최근 꼬리 limit줄.

    실행 로그 정본 위치는 core._runtime_tmp_dir()/logs(tmp/logs/<name>.log)다. 회전본
    (*.log.1~3)은 제외하고 최근에 바뀐 파일에서 끝 일부만 읽어, ts 기준으로 합쳐
    마지막 limit줄을 `[파일명] 줄`로 돌려준다. base_dir 인자는 기존 호출 호환용이다.
    """
    try:
        limit = max(1, int(limit))
    except (TypeError, ValueError):
        limit = 5
    logs_dir = os.path.join(str(core._runtime_tmp_dir()), "logs")
    try:
        names = [n for n in os.listdir(logs_dir) if n.endswith(".log")]
    except OSError:
        return []
    files = []
    for name in names:
        path = os.path.join(logs_dir, name)
        try:
            st = os.stat(path)
            if not os.path.isfile(path):
                continue
        except OSError:
            continue
        files.append((st.st_mtime, name, path, st.st_size))
    files.sort(key=lambda item: (item[0], item[1]), reverse=True)
    entries = []
    for mtime, name, path, size in files[:_LOG_TAIL_MAX_FILES]:
        try:
            with open(path, "rb") as fh:
                start = max(0, size - _LOG_TAIL_BYTES)
                if start:
                    fh.seek(start)
                chunk = fh.read()
        except OSError:
            continue
        lines = chunk.decode("utf-8", errors="replace").splitlines()
        if start and lines:
            lines = lines[1:]  # 앞이 잘린 첫 줄은 버린다
        for idx, line in enumerate(lines):
            if not line.strip():
                continue
            ts = _log_line_epoch(line)
            entries.append((mtime if ts is None else ts, idx, name, line))
    entries.sort(key=lambda e: (e[0], e[2], e[1]))
    return [f"[{name}] {line}" for _ts, _idx, name, line in entries[-limit:]]


# --- 로딩 화면 ---
def _loading_pulse_wave(frame_no):
    """프레임 번호에 따른 0.0~1.0 사인파(하트비트처럼 부드러운 밝기 변화)."""
    try:
        f = float(frame_no)
    except (TypeError, ValueError):
        f = 0.0
    phase = (f % float(LOADING_PULSE_FRAMES)) / float(LOADING_PULSE_FRAMES)
    return 0.5 + 0.5 * math.sin(2.0 * math.pi * phase)


def _loading_word_rgb(pal, frame_no):
    """LOADING 문자열의 현재 프레임 색. 제한 팔레트는 팔레트 내 단계 전환."""
    wave = _loading_pulse_wave(frame_no)
    if pal.get("restrictedPalette") or pal.get("bannerStyle") == "steps":
        shades = [c for c in (pal.get("off"), pal.get("hint"), pal.get("text_bright")) if c]
        if not shades:
            return (255, 255, 255)
        idx = min(len(shades) - 1, int(wave * len(shades)))
        return shades[idx]
    stops = pal.get("banner") or []
    base = stops[2] if len(stops) > 2 else (pal.get("orb_body") or pal.get("ok") or (96, 255, 144))
    return _scale_rgb(base, 0.35 + 0.65 * wave)


def render_loading_frame(width=78, height=24, frame_no=0, color=None, theme=None, spinner_frame=None, version=None):
    """로딩 전용 중앙 화면: SILENT 배너 + 스피너 + 하트비트 LOADING.

    평소 Monitor 화면에는 배너를 두지 않고, 로딩 중에만 이 화면을 보여 준다.
    frame_no가 바뀌면 LOADING 밝기가 사인파(0.35~1.0)로 부드럽게 오르내린다.
    """
    pal = _theme_palette(theme)
    color_on = _use_color(color)
    try:
        w, h = _clamp_size(width, height)
    except (TypeError, ValueError):
        w, h = MIN_TERM_W, MIN_TERM_H
    spin_i = frame_no if spinner_frame is None else spinner_frame
    try:
        spin_i = int(spin_i)
    except (TypeError, ValueError):
        spin_i = 0
    spin = SPINNER_FRAMES[spin_i % len(SPINNER_FRAMES)]
    banner = list(COMPACT_BANNER)
    banner_w = max(_disp_width(b) for b in banner)
    use_banner = (w >= banner_w + 2) and (h >= len(banner) + 3)
    banner_lines = []
    if use_banner:
        for i, ln in enumerate(banner):
            colored = _gradient_line(ln, i, len(banner), color_on, stops=pal["banner"],
                                     discrete=(pal.get("bannerStyle") == "steps"))
            pad = max(0, (w - _disp_width(ln)) // 2)
            rendered = _truncate_ansi(" " * pad + colored, w)
            rendered += " " * max(0, w - _disp_width(rendered))
            banner_lines.append(rendered)
    else:
        logo = "SILENT"
        logo_line = _c(logo, _fg_code(pal.get("accent") or pal["ok"], True), color_on)
        pad = max(0, (w - _disp_width(logo)) // 2)
        rendered = _truncate_ansi(" " * pad + logo_line, w)
        rendered += " " * max(0, w - _disp_width(rendered))
        banner_lines.append(rendered)
    word_plain = f"{spin} LOADING"
    if color_on:
        word_line = (_c(spin, _fg_code(pal.get("accent") or pal["ok"], True), color_on)
                     + " "
                     + _c("LOADING", _fg_code(_loading_word_rgb(pal, frame_no), True), color_on))
    else:
        word_line = word_plain
    pad = max(0, (w - _disp_width(word_plain)) // 2)
    word_line = _truncate_ansi(" " * pad + word_line, w)
    word_line += " " * max(0, w - _disp_width(word_line))
    block = list(banner_lines)
    if version:
        vplain = str(version)
        vline = _c(vplain, _fg_code(pal.get("hint") or pal["ok"]), color_on)
        pad = max(0, (w - _disp_width(vplain)) // 2)
        vline = _truncate_ansi(" " * pad + vline, w)
        vline += " " * max(0, w - _disp_width(vline))
        block.append(vline)
    block.append(word_line)
    top = max(0, (h - len(block)) // 2)
    lines = [""] * top + block
    while len(lines) < h:
        lines.append("")
    return "\n".join(lines[:h])


# --- Monitor 화면 ---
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
    max_width=None,
    max_height=None,
    ime_lang="EN",
    fps=None,
    theme=None,
    loading=False,
    loading_frame=0,
    sys_info=None,
    storage_summary=None,
):
    """미니멀 Monitor 화면: 상단 1줄 요약 · 상태 점 목록 · 하단 1줄 단축키.

    평소 화면에는 SILENT 배너를 넣지 않는다. loading=True일 때만 중앙 배너와
    스피너·하트비트 LOADING을 그린다. max_height가 주어지면 정확히 그 높이만큼
    줄을 채워 앱 셸 본문 아래 빈 줄이 남지 않게 한다.
    """
    if loading:
        lw = max_width if max_width is not None else 78
        lh = max_height if max_height is not None else 24
        return render_loading_frame(lw, lh, frame_no=loading_frame, spinner_frame=loading_frame,
                                    color=color, theme=theme,
                                    version=(status.get("version") or {}).get("label"))

    pal = _theme_palette(theme)
    border_code = _fg_code(pal["border"])
    color_on = _use_color(color)
    services = status.get("services") or []
    # 샌드박스는 감독 서비스가 아니라 services 밖에 있지만, TUI Services
    # 목록 맨 아래에 실행 항목으로 함께 보여 준다(트레이 메뉴에는 없음).
    sandbox = status.get("sandbox")
    all_rows = list(services) + ([sandbox] if isinstance(sandbox, dict)
                                  and sandbox.get("name") else [])
    if query:
        ql = query.lower()
        shown = [s for s in all_rows if ql in s["name"].lower() or ql in str(s.get("port", ""))]
    else:
        shown = list(all_rows)

    ssh = status.get("ssh") or {}
    ver = (status.get("version") or {}).get("label", "unknown")
    app_name = status.get("appName") or core.APP_NAME
    now_full = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    now_short = datetime.datetime.now().strftime("%H:%M:%S")

    ok_cnt = sum(1 for s in all_rows if s["alive"] and (s["port"] <= 0 or s["portOk"])
                 and not s.get("dependencyDown"))
    warn_cnt = sum(1 for s in all_rows if s["alive"] and (
        not (s["port"] <= 0 or s["portOk"]) or s.get("dependencyDown")))
    down_cnt = sum(1 for s in all_rows if not s["alive"] and not s["expectedOff"])

    if update_info:
        upd_badge = (
            _c("^ UPDATE", _fg_code(pal["warn"], True), color_on)
            if update_info.get("update_available")
            else _c("* UP TO DATE", _fg_code(pal["ok"]), color_on)
        )
    else:
        upd_badge = ""

    ssh_state = ssh.get("state", "none")
    ssh_age = ssh.get("ageSeconds")
    ssh_label = f"SSH: {ssh_state}" + (f" ({ssh_age}s)" if ssh_age is not None else "")

    fkeys = [
        ("j/k", "Move"),
        ("Enter", "Start/Stop"),
        ("r", "Refresh"),
        ("d", "Storage"),
        ("q", "Quit"),
    ]

    devices = ssh.get("devices") or []

    if max_width is not None:
        clamped_w, _ = _clamp_size(max_width, max_height if max_height is not None else MIN_TERM_H)
        inner_w = max(8, clamped_w - 4)
    else:
        clamped_w = None
        inner_w = 74

    eff_max_h = None
    if max_height is not None:
        _, eff_max_h = _clamp_size(max_width if max_width is not None else MIN_TERM_W, max_height)

    narrow = inner_w < NARROW_MONITOR_W
    card_mode = narrow and (eff_max_h is None or eff_max_h >= CARD_MIN_H)
    if not narrow:
        name_w = max(8, min(40, inner_w - 26))
    else:
        name_w = max(6, inner_w - 12)

    left_pad = ""
    if max_width is not None and clamped_w is not None and max_width > clamped_w:
        left_pad = " " * ((max_width - clamped_w) // 2)

    sel_bg = _bg_fg_code(pal["sel_bg"], pal["sel_fg"], True)
    dot_color = {
        "ok": _fg_code(pal["ok"], True),
        "warn": _fg_code(pal["warn"], True),
        "down": _fg_code(pal["down"], True),
        "off": _fg_code(pal["off"]),
    }

    def _dep_note(svc):
        if svc.get("dependencyDown"):
            return f" · 상위 꺼짐 ({svc.get('dependsOn') or '-'})"
        return ""

    def _svc_dot(svc):
        if svc.get("pending"):
            return "warn"
        if svc["alive"] and (svc["port"] <= 0 or svc["portOk"]):
            return "warn" if svc.get("dependencyDown") else "ok"
        if svc["alive"]:
            return "warn"
        if svc.get("expectedOff"):
            return "off"
        return "down"

    row_blocks = []
    for idx, svc in enumerate(shown):
        is_sel = idx == selected
        pointer = _c(">", _fg_code(pal["accent"], True), color_on) if is_sel else " "
        sel_prefix = ">" if is_sel else " "
        dcls = _svc_dot(svc)
        dot = _c("●", dot_color[dcls], color_on)
        port_s = f":{svc['port']}" if svc["port"] > 0 else "-"
        task_s = "Processing" if svc.get("pending") else (svc["taskState"] or "-")
        if svc.get("sandbox") and not svc.get("pending"):
            # 예약 작업 상태(Ready)가 아니라 샌드박스 자체 실행 여부를 보여 준다
            task_s = "Running" if svc.get("alive") else "Off"
        if card_mode:
            name_text = _clip(svc["name"], max(4, inner_w - 4))
            raw1 = f"{sel_prefix} ● {name_text}"
            line1 = f"{pointer} {dot} {name_text}"
            detail_plain = f"    {port_s}  {_clip(task_s, 16)}{_dep_note(svc)}"
            if is_sel and color_on:
                line1 = f"\x1b[{sel_bg}m{_pad(raw1, inner_w)}\x1b[0m"
                detail = f"\x1b[{sel_bg}m{_pad(detail_plain, inner_w)}\x1b[0m"
            else:
                detail = _c(detail_plain, _fg_code(pal["text_dim"]), color_on)
            row_blocks.append([
                _box_line(line1, inner_w, color_on, border_code),
                _box_line(detail, inner_w, color_on, border_code),
            ])
        elif narrow:
            note = _dep_note(svc)
            name_text = _clip(svc["name"], max(4, inner_w - 6 - _disp_width(note)))
            raw = f"{sel_prefix} ● {name_text}{note}"
            line1 = f"{pointer} {dot} {name_text}{note}"
            if is_sel and color_on:
                line1 = f"\x1b[{sel_bg}m{_pad(raw, inner_w)}\x1b[0m"
            row_blocks.append([_box_line(line1, inner_w, color_on, border_code)])
        else:
            note = _dep_note(svc)
            name_text = _pad(_clip(svc["name"], name_w), name_w)
            task_text = _pad(_clip(task_s, 10), 10)
            raw = f"{sel_prefix} ● {_pad(_clip(svc['name'], name_w), name_w)}  {_pad(port_s, 6)}  {task_text}{note}"
            row_plain = f"{pointer} {dot} {name_text}  {_pad(port_s, 6)}  {task_text}{note}"
            if is_sel and color_on:
                row_plain = f"\x1b[{sel_bg}m{_pad(raw, inner_w)}\x1b[0m"
            row_blocks.append([_box_line(row_plain, inner_w, color_on, border_code)])

    # 상단 1줄 요약: 장비 · UP · CPU/RAM · SSH · IME
    host = devices[0]["name"] if devices else "local"
    summary_parts = [host,
                     f"{_c('UP ' + str(ok_cnt), _fg_code(pal['ok'], True), color_on)}/{len(all_rows)}"]
    if warn_cnt:
        summary_parts.append(_c(f"WARN {warn_cnt}", _fg_code(pal["warn"], True), color_on))
    if down_cnt:
        summary_parts.append(_c(f"DOWN {down_cnt}", _fg_code(pal["down"], True), color_on))
    if isinstance(sys_info, dict):
        cpu = sys_info.get("cpu_pct")
        ram = sys_info.get("ram_pct")
        if cpu is not None:
            summary_parts.append(f"CPU {_nexus_fmt_pct(cpu)}")
        if ram is not None:
            summary_parts.append(f"RAM {_nexus_fmt_pct(ram)}")
    summary_parts.append(ssh_label)
    summary_parts.append(f"[{ime_lang}]")
    if upd_badge and inner_w >= 62:
        summary_parts.append(upd_badge)
    if query or filtering:
        summary_parts.append(f"FILTER /{query}{'_' if filtering else ''}")
    summary_line = _clip(" · ".join(summary_parts), inner_w)

    # 선택된 항목만 상세/제어 안내를 한 줄로 보여 준다
    detail_line = ""
    sel_svc = shown[selected] if shown and 0 <= selected < len(shown) else None
    if sel_svc is not None and not (narrow and eff_max_h is not None and eff_max_h < CARD_MIN_H):
        pids = sel_svc.get("pids") or []
        pid_s = (" pid " + ",".join(str(p) for p in pids[:3])) if pids else ""
        port_s = f":{sel_svc['port']}" if sel_svc["port"] > 0 else "-"
        task_s = "Processing" if sel_svc.get("pending") else (sel_svc["taskState"] or "-")
        if sel_svc.get("sandbox"):
            state_label = "실행 중" if sel_svc.get("alive") else "꺼짐"
            action_label = "이미 실행 중" if sel_svc.get("alive") else "실행"
            detail_plain = (f"{sel_svc['name']} · 샌드박스 {state_label} · "
                            f"task {sel_svc.get('task') or '-'}{pid_s} · [Enter] {action_label}")
        else:
            action_label = "끄기" if sel_svc.get("alive") else "켜기"
            detail_plain = f"{sel_svc['name']} · port {port_s} · task {task_s}{pid_s} · [Enter] {action_label}"
        detail_plain += _dep_note(sel_svc)
        detail_line = _c(_clip(" " + detail_plain, inner_w), _fg_code(pal["text_dim"]), color_on)

    # 가벼운 Storage 요약 1줄 ([d] 또는 클릭으로 상세 트리 확대)
    if isinstance(storage_summary, dict):
        st_repo = storage_summary.get("repo") or "repo"
        st_total = storage_summary.get("total_text") or storage_summary.get("total_pretty") or "-"
        st_git = storage_summary.get("git_text") or storage_summary.get("git_pretty") or "-"
        st_text = f"{st_repo}  {st_total}  ·  .git {st_git}"
        if storage_summary.get("scanning"):
            st_text += "  ·  scanning…"
        st_text += "  [d] 상세"
    elif isinstance(storage_summary, str) and storage_summary.strip():
        st_text = storage_summary.strip()
        if "[d]" not in st_text:
            st_text += "  [d] 상세"
    else:
        st_text = "[d] 상세 용량"
    storage_line = _clip("Storage  " + st_text, inner_w)
    if color_on:
        storage_line = (_c("Storage", _fg_code(pal["accent"], True), color_on)
                        + _clip(storage_line, inner_w)[len("Storage"):])

    log_block = []
    if show_logs:
        log_block.append(_box_line(_c("Logs", _fg_code(pal["accent"], True), color_on), inner_w, color_on, border_code))
        tail = list(log_lines or [])
        if not tail:
            log_block.append(_box_line(_c("  (표시할 로그 없음)", _fg_code(pal["off"]), color_on), inner_w, color_on, border_code))
        else:
            for ln in tail[-4:]:
                log_block.append(_box_line(_c("  " + _clip(ln, inner_w - 2), _fg_code(pal["text_dim"]), color_on),
                                           inner_w, color_on, border_code))

    # 외곽: 상단 테두리 · 내부 · 하단 테두리 · 단축키 1줄 (+ 선택 메시지)
    app_label = f"{app_name} {pal['headerTag']}".strip() if pal.get("headerTag") else app_name
    title_left = f"{app_label} {ver}".strip()
    now_s = now_full if inner_w >= 46 else now_short
    right_bits = []
    if fps is not None:
        right_bits.append(_fps_tag(fps))
    right_bits.append(now_s)
    short_border = inner_w < 40
    if short_border:
        title_left = ""
    top_rule = _box_titled_rule("╭", "╮", title_left, " ".join(right_bits), inner_w,
                                color_on, border_code)
    bottom_rule = _box_rule("╰", "─", "╯", inner_w, color_on, border_code)

    message_line = ""
    if message:
        message_line = f"  {_rgb('>', *pal['message'], color_on, bold=True)} {_clip(message, max(10, inner_w - 4))}"

    fkey_raw = _format_fkey_bar(fkeys, inner_w, color_on, palette=pal)
    if _disp_width(fkey_raw) > inner_w + 1:
        fkey_raw = _clip(ANSI_RE.sub("", fkey_raw), inner_w)
    footer_line = " " + fkey_raw

    fixed_inside = 1 + 1 + len(log_block)  # summary + storage + logs
    if detail_line:
        fixed_inside += 1
    outer_extra = 2 + 1 + (1 if message else 0)  # top/bottom rules + footer + optional message

    visible_blocks = []
    scroll_note = ""
    total_block_lines = sum(len(b) for b in row_blocks)
    if eff_max_h is not None:
        avail_for_rows = max(1, eff_max_h - outer_extra - fixed_inside)
        if row_blocks and total_block_lines > avail_for_rows:
            avail = max(1, avail_for_rows)
            line_starts = []
            pos = 0
            for blk in row_blocks:
                line_starts.append(pos)
                pos += len(blk)
            sel_idx = min(max(0, selected), len(row_blocks) - 1)
            sel_mid = line_starts[sel_idx] + len(row_blocks[sel_idx]) // 2
            win_start = max(0, min(sel_mid - avail // 2, total_block_lines - avail))
            win_end = win_start + avail
            vis = [i for i, (s, blk) in enumerate(zip(line_starts, row_blocks))
                   if s >= win_start and s + len(blk) <= win_end]
            if sel_idx not in vis:
                vis = [sel_idx]
            visible_blocks = [row_blocks[i] for i in vis]
            if len(vis) < len(row_blocks):
                scroll_note = f"{vis[0] + 1}-{vis[-1] + 1}/{len(row_blocks)}"
        else:
            visible_blocks = row_blocks
    else:
        visible_blocks = row_blocks

    lines = [top_rule]
    lines.append(_box_line(summary_line, inner_w, color_on, border_code))
    if not row_blocks:
        empty_msg = f" (필터 '{query}' 결과 없음)" if query else " (등록된 서비스 없음)"
        lines.append(_box_line(_c(_clip(empty_msg, inner_w), _fg_code(pal["off"]), color_on),
                               inner_w, color_on, border_code))
    for blk in visible_blocks:
        lines.extend(blk)
    # 남는 세로 공간은 목록 아래 여백으로 두고, 하단 정보·단축키는 아래에 고정한다.
    used_inside = sum(len(b) for b in visible_blocks) + (1 if not row_blocks else 0) + fixed_inside
    if eff_max_h is not None:
        spacer = eff_max_h - outer_extra - used_inside
        if spacer > 0:
            for _ in range(spacer):
                lines.append(_box_line("", inner_w, color_on, border_code))
    lines.extend(log_block)
    if detail_line:
        lines.append(_box_line(detail_line, inner_w, color_on, border_code))
    lines.append(_box_line(storage_line, inner_w, color_on, border_code))
    lines.append(bottom_rule)
    if scroll_note and _disp_width(footer_line) + _disp_width(scroll_note) + 2 <= inner_w:
        footer_line = footer_line.rstrip() + "  " + scroll_note
    lines.append(footer_line)
    if message_line:
        lines.append(message_line)

    if eff_max_h is not None:
        if len(lines) > eff_max_h:
            # 최소 높이에서도 상태바·하단 테두리가 사라지지 않게 상단부터 자른다
            lines = lines[:eff_max_h]
        elif len(lines) < eff_max_h:
            lines.extend([""] * (eff_max_h - len(lines)))
    if left_pad:
        lines = [left_pad + ln for ln in lines]
    return "\n".join(lines)
