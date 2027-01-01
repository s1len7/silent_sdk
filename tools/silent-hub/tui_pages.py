# Monitor 하위 섹션(서비스·SSH·예약 작업·에이전트 프로세스) TUI 페이지 렌더링.
# 웹 HTML 레거시를 대체한다. 데이터는 core.build_status 스냅샷(services/ssh/overview) 재사용.
from __future__ import annotations

from tui_keys import list_step, normalize_hotkey
from tui_monitor import _status_badge
from tui_style import _bg_fg_code, _c, _clip, _fg_code, _pad, _theme_palette, _use_color

PAGE_TITLES = {
    "services": "서비스 제어",
    "ssh": "장비별 SSH 상태",
    "tasks": "예약 작업",
    "agents": "에이전트 프로세스",
    "scrcpy": "안드로이드 폰 연결",
}

# 하단 안내. 콘솔은 R로 새로고침하지만 웹은 R이 비(rain) 토글이라 새로고침 키를 안내하지 않는다.
# scrcpy 페이지는 웹에서도 R이 목록 새로고침이어서 같은 안내를 쓴다.
PAGE_HINT = "[W/S·↑/↓] 선택  [Enter] 실행  [R] 새로고침"
WEB_PAGE_HINT = "[W/S·↑/↓] 선택  [Enter] 실행"
SCRCPY_PAGE_HINT = "[Space] 선택  [Enter] 연결  [A] 전체 연결  [R] 새로고침"


def page_hint(view, web=False):
    """페이지별 하단 안내 줄. scrcpy는 TUI·웹이 같은 키를 쓴다."""
    if view == "scrcpy":
        return SCRCPY_PAGE_HINT
    return WEB_PAGE_HINT if web else PAGE_HINT


def _rows(view, status, pal, color_on, checked=None):
    if view == "services":
        out = []
        for sv in status.get("services") or []:
            sub = "켜짐" if sv.get("alive") else ("꺼짐(의도적)" if sv.get("expectedOff") else "꺼짐")
            if sv.get("dependencyDown"):
                sub += f" · 상위 꺼짐 ({sv.get('dependsOn') or '-'})"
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
    if view == "scrcpy":
        sc = status.get("scrcpy") if isinstance(status.get("scrcpy"), dict) else {}
        items = page_items("scrcpy", status, checked)
        out = []
        if sc.get("error"):
            out.append(_c("x ", _fg_code(pal["down"], True), color_on) + str(sc["error"]))
        elif sc.get("loading") and not items:
            out.append(_c("- ", _fg_code(pal["text_dim"]), color_on) + "폰 목록을 찾는 중...")
        elif not items:
            out.append(_c("- ", _fg_code(pal["text_dim"]), color_on)
                       + "발견된 폰 없음 · 폰에서 무선 디버깅을 켜거나 USB로 연결하세요")
        else:
            picked = sum(1 for dev in items if dev.get("checked"))
            out.append(_c("- ", _fg_code(pal["text_dim"]), color_on)
                       + f"폰 {len(items)}대 · 선택 {picked}대")
        for dev in items:
            mark = "[x]" if dev.get("checked") else "[ ]"
            kind = "무선" if dev.get("kind") == "wireless" else "USB"
            serial = str(dev.get("serial") or "")
            address = str(dev.get("address") or "")
            # "연결됨"은 실제 scrcpy 창이 살아 있을 때만 붙인다. adb에만
            # 붙어 있는 상태(connected)와 마지막 연결 시도 실패를 구분한다.
            if dev.get("scrcpyRunning"):
                state = _c("연결됨", _fg_code(pal["ok"], True), color_on)
            elif dev.get("connectFailed"):
                state = _c("연결 실패", _fg_code(pal["down"], True), color_on)
            elif dev.get("connected"):
                state = _c("adb 연결됨", _fg_code(pal["warn"], True), color_on)
            else:
                state = _c("미연결", _fg_code(pal["text_dim"]), color_on)
            sub = f"[{kind}] {serial}"
            if dev.get("kind") != "usb" and address and address != serial:
                sub += f" · {address}"
            sub += f" · {state}"
            out.append(f"{mark} {sub}")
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


def page_items(view, status, checked=None):
    """페이지에서 선택 가능한 항목 목록(렌더링 행과 같은 순서).

    scrcpy 장치는 status["scrcpy"]["devices"]를 그대로 쓰고, checked(시리얼 모음)에
    든 장치에 checked=True를 붙여 TUI·웹이 같은 항목 모양을 쓴다.
    """
    status = status or {}
    if view == "services":
        items = list(status.get("services") or [])
        sandbox = status.get("sandbox")
        if isinstance(sandbox, dict) and sandbox.get("name"):
            items.append(sandbox)
        return items
    if view == "ssh":
        return list((status.get("ssh") or {}).get("devices") or [])
    if view == "scrcpy":
        sc = status.get("scrcpy") if isinstance(status.get("scrcpy"), dict) else {}
        if isinstance(checked, str):
            marks = {checked}
        else:
            marks = set(checked or ())
        out = []
        for dev in sc.get("devices") or []:
            if not isinstance(dev, dict):
                continue
            item = dict(dev)
            item["checked"] = str(item.get("serial") or "") in marks
            out.append(item)
        return out
    ov = status.get("overview") or {}
    if view == "tasks":
        return list(ov.get("tasks") or [])
    return list(ov.get("processes") or [])


def find_page_service(status, name):
    """서비스 페이지에서 이름으로 항목을 찾는다(샌드박스 포함, Monitor 필터와 무관한 원본)."""
    return next((x for x in page_items("services", status) if str(x.get("name") or "") == name), None)


def handle_page_key(view, key, selected, status, checked=None):
    """페이지 공통 키 처리. (선택 인덱스, 동작) 반환.

    동작: None | ("toggle", 이름) 서비스 시작/정지 | ("detail", 문구) |
    ("refresh", None) | scrcpy: ("mark", 시리얼) | ("connect", [시리얼]) |
    ("connect_all", None). 이동은 WASD·방향키 공통(list_step).
    """
    items = page_items(view, status, checked)
    if normalize_hotkey(key) == "r":
        sel = max(0, min(selected, len(items) - 1)) if items else 0
        return sel, ("refresh", None)
    if not items:
        return 0, None
    selected = max(0, min(selected, len(items) - 1))
    step = list_step(key)
    if step:
        return (selected + step) % len(items), None
    if view == "scrcpy":
        if key in (" ", "space"):
            return selected, ("mark", str(items[selected].get("serial") or ""))
        if key == "enter":
            picked = [str(it.get("serial") or "") for it in items if it.get("checked")]
            if not picked:
                picked = [str(items[selected].get("serial") or "")]
            return selected, ("connect", picked)
        if normalize_hotkey(key) == "a":
            return selected, ("connect_all", None)
        return selected, None
    if key == "enter":
        item = items[selected]
        name = str(item.get("name") or "")
        if view == "services":
            return selected, ("toggle", name)
        if view == "ssh":
            state = "연결됨" if item.get("ok") else "실패"
            return selected, ("detail", f"{name}: SSH {state}")
        if view == "tasks":
            return selected, ("detail", f"{name}: {item.get('state') or ''}")
        return selected, ("detail", f"{name}: PID {item.get('pid', '')}")
    return selected, None


def render_page_frame(view, status, width=100, height=30, color=True, theme=None,
                      selected=0, message="", hint=None, checked=None):
    pal = _theme_palette(theme)
    color_on = _use_color(color)
    title = PAGE_TITLES.get(view, view)
    if hint is None:
        hint = page_hint(view, web=False)
    lines = [_c(f"[{title}]", _fg_code(pal["border"], True), color_on), ""]
    rows = _rows(view, status or {}, pal, color_on, checked)
    items = page_items(view, status, checked)
    offset = len(rows) - len(items)  # ssh 상태 머리줄처럼 선택 불가 행 수
    if rows:
        sel = max(0, min(selected, len(items) - 1)) if items else -1
        header = rows[:offset]
        options = rows[offset:]
        # 제목 1 + 빈 줄 1 + 안내 1 줄을 빼고 선택 항목이 보일 수 있는 행 수
        capacity = max(0, height - 3 - len(header))
        start = 0
        if capacity > 0 and sel >= capacity:
            # 선택 항목이 화면 밖으로 밀리지 않도록 행을 스크롤한다
            start = min(sel - capacity + 1, max(0, len(options) - capacity))
        for row in header:
            lines.append("  " + row)
        for pos, row in enumerate(options[start:start + capacity] if capacity > 0 else []):
            if start + pos == sel:
                plain = row
                if color_on:
                    # 배지 색을 닫는 행 안의 \x1b[0m이 선택 배경·전경을 끊지 않도록
                    # 같은 선택 색을 다시 걸고, 줄 끝까지 배경을 칠한다 (tui_monitor의 선택 행과 같은 방식)
                    sel = f"\x1b[{_bg_fg_code(pal['sel_bg'], pal['sel_fg'], True)}m"
                    inner = max(0, width - 2)
                    plain = sel + _pad(_clip(row, inner).replace("\x1b[0m", sel), inner) + "\x1b[0m"
                lines.append("> " + plain)
            else:
                lines.append("  " + row)
    else:
        lines.append("없음")
    # 안내·메시지 줄은 행이 넘쳐도 창 맨 아래에 남기도록 한 줄을 비워 둔다
    notice = _pad(_clip(message or hint, width), width)
    body = lines[:max(0, height - 1)] if height > 0 else []
    lines = [_pad(_clip(ln, width), width) for ln in body]
    if height > 0:
        lines.append(notice)
    while len(lines) < height:
        lines.append(" " * width)
    return "\n".join(lines[:height])
