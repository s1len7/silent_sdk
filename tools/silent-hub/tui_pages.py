# Monitor 하위 섹션(서비스·SSH·예약 작업·에이전트 프로세스) TUI 페이지 렌더링.
# 웹 HTML 레거시를 대체한다. 데이터는 core.build_status 스냅샷(services/ssh/overview) 재사용.
from __future__ import annotations

from tui_monitor import _status_badge
from tui_style import _c, _clip, _fg_code, _pad, _theme_palette, _use_color

PAGE_TITLES = {
    "services": "서비스 제어",
    "ssh": "장비별 SSH 상태",
    "tasks": "예약 작업",
    "agents": "에이전트 프로세스",
}


def _rows(view, status, pal, color_on):
    if view == "services":
        out = []
        for sv in status.get("services") or []:
            sub = "켜짐" if sv.get("alive") else ("꺼짐(의도적)" if sv.get("expectedOff") else "꺼짐")
            if sv.get("port"):
                sub += f" · 포트 {sv['port']}" + (" 응답" if sv.get("portOk") else " 무응답")
            if sv.get("taskState"):
                sub += f" · {sv['taskState']}"
            if sv.get("pids"):
                sub += " · PID " + ",".join(str(p) for p in sv["pids"][:3])
            out.append(f"{_status_badge(sv, color_on, pal)} {sv.get('name','')}  {sub}")
        sandbox = status.get("sandbox")
        if isinstance(sandbox, dict) and sandbox.get("name"):
            sub = "실행 중" if sandbox.get("alive") else "꺼짐"
            if sandbox.get("pids"):
                sub += " · PID " + ",".join(str(p) for p in sandbox["pids"][:3])
            sub += " · [Enter] " + ("이미 실행 중" if sandbox.get("alive") else "실행")
            out.append(f"{_status_badge(sandbox, color_on, pal)} {sandbox.get('name','')}  {sub}")
        return out
    if view == "ssh":
        ssh = status.get("ssh") or {}
        age = ssh.get("ageSeconds")
        age_text = "" if age is None else (f"{age}초 전" if age < 90 else f"{round(age/60)}분 전")
        out = [f"상태 {ssh.get('state','none')}" + (f" · 마지막 갱신 {age_text}" if age_text else "")]
        for dev in ssh.get("devices") or []:
            mark = _c("* OK  ", _fg_code(pal["ok"], True), color_on) if dev.get("ok") \
                else _c("x DOWN", _fg_code(pal["down"], True), color_on)
            sub = "SSH 연결됨" if dev.get("ok") else "SSH 실패"
            if dev.get("ms"):
                sub += f" · {dev['ms']}ms"
            if not dev.get("ok") and dev.get("error"):
                sub += f" · {dev['error']}"
            out.append(f"{mark} {dev.get('name','')}  {sub}")
        return out
    ov = status.get("overview") or {}
    if view == "tasks":
        out = []
        for tk in ov.get("tasks") or []:
            mark = _c("* RUN ", _fg_code(pal["ok"], True), color_on) if tk.get("state") == "Running" \
                else _c("-     ", _fg_code(pal["off"]), color_on)
            sub = str(tk.get("state") or "")
            if tk.get("last"):
                sub += f" · 마지막 {tk['last']}"
            out.append(f"{mark} {tk.get('name','')}  {sub}")
        return out
    out = []
    for pr in ov.get("processes") or []:
        sub = f"PID {pr.get('pid','')} · {pr.get('mem','')}MB"
        if pr.get("summary"):
            sub += f" · {pr['summary']}"
        if pr.get("parent"):
            sub += f" · 부모 {pr['parent']}"
        if pr.get("started"):
            sub += f" · 시작 {pr['started']}"
        out.append(f"{_c('* OK  ', _fg_code(pal['ok'], True), color_on)} "
                   f"{pr.get('name','')}  {sub}")
    return out


def render_page_frame(view, status, width=100, height=30, color=True, theme=None):
    pal = _theme_palette(theme)
    color_on = _use_color(color)
    title = PAGE_TITLES.get(view, view)
    lines = [_c(f"[{title}]", _fg_code(pal["border"], True), color_on), ""]
    rows = _rows(view, status or {}, pal, color_on)
    lines += rows or ["없음"]
    lines = [_pad(_clip(ln, width), width) for ln in lines[:height]]
    while len(lines) < height:
        lines.append(" " * width)
    return "\n".join(lines)
