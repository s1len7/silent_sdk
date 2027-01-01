# Monitor 하위 섹션(서비스·SSH·예약 작업·에이전트 프로세스) TUI 페이지 렌더링.
# 웹 HTML 레거시를 대체한다. 데이터는 core.build_status 스냅샷(services/ssh/overview) 재사용.
from __future__ import annotations

from tui_keys import list_step, normalize_hotkey
from tui_monitor import _status_badge
from tui_style import _bg_fg_code, _c, _clip, _disp_width, _fg_code, _pad, _theme_palette, _use_color

PAGE_TITLES = {
    "services": "서비스 제어",
    "ssh": "장비별 SSH 상태",
    "tasks": "예약 작업",
    "agents": "에이전트 프로세스",
    "reason": "Reason 네트워크",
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


# 이름 열 정렬 폭 상한. 너무 긴 이름은 상한에서 _clip으로 잘라 열을 무너뜨리지 않는다.
_NAME_CAP = 28
_REASON_NAME_CAP = 18
_REASON_STATUS_CAP = 10


def _name_column(names, cap=_NAME_CAP):
    """표시할 이름들의 최대 표시 폭(상한 cap). 빈 목록이면 1."""
    width = 1
    for name in names:
        width = max(width, _disp_width(str(name or "")))
    return max(1, min(cap, width))


def _cell(text, width):
    """표시 폭 width에 맞춰 자르고 공백으로 채운 한 열."""
    return _pad(_clip(str(text or ""), width), width)


def _reason_status_text(member):
    status = str(member.get("status") or "").strip()
    if status:
        return status
    online = member.get("online")
    if online is True:
        return "온라인"
    if online is False:
        return "오프라인"
    return "-"


def _reason_unreach_text(member):
    value = member.get("unreachable")
    return "-" if value is None else str(value)


def _reason_tier_text(member):
    tier = str(member.get("tier") or "").strip().lower()
    return tier or "-"


def _reason_bad(member):
    if member.get("online") is False:
        return True
    unreachable = 0
    if member.get("unreachable") is not None:
        try:
            unreachable = int(member["unreachable"])
        except (TypeError, ValueError):
            unreachable = 0
    if unreachable > 0:
        return True
    return str(member.get("status") or "").strip().lower() in (
        "offline", "unreachable", "down", "error", "failed", "inactive", "disabled")


def _reason_rows(status, pal, color_on):
    """Reason Network 페이지: 상태 요약·열 머리글(선택 불가) + 멤버 행(선택 가능).

    확인된 필드(status·unreachable·tier)만 그대로 표시하고 없는 값은 '-'다.
    """
    rs = status.get("reason") if isinstance(status.get("reason"), dict) else {}
    items = page_items("reason", status)
    out = []
    if rs.get("loading") and not items:
        out.append(_c("- ", _fg_code(pal["text_dim"]), color_on)
                   + (rs.get("message") or "Reason Network 상태를 확인하는 중..."))
        return out
    if rs.get("installed") is False or rs.get("state") == "missing":
        out.append(_c("x ", _fg_code(pal["down"], True), color_on)
                   + str(rs.get("error") or "Reason CLI가 설치되어 있지 않습니다."))
        return out
    if rs.get("error"):
        out.append(_c("x ", _fg_code(pal["down"], True), color_on) + str(rs["error"]))
    else:
        state = str(rs.get("state") or "ok")
        summary = f"상태 {state} · 멤버 {len(items)}개"
        if rs.get("source"):
            summary += f" · {rs['source']}"
        out.append(_c("- ", _fg_code(pal["text_dim"]), color_on) + summary)
    if not items:
        return out
    name_w = _name_column([m.get("name", "") for m in items], _REASON_NAME_CAP)
    status_texts = [_reason_status_text(m) for m in items]
    unreach_texts = [_reason_unreach_text(m) for m in items]
    tier_texts = [_reason_tier_text(m) for m in items]
    status_w = max(_disp_width("상태"), min(
        _REASON_STATUS_CAP, max(_disp_width(t) for t in status_texts)))
    unreach_w = max(_disp_width("unreachable"), max(_disp_width(t) for t in unreach_texts))
    tier_w = max(_disp_width("tier"), max(_disp_width(t) for t in tier_texts))
    head = (_cell("이름" if name_w < 8 else "장비/에이전트", name_w)
            + "  " + _cell("상태", status_w)
            + "  " + _cell("unreachable", unreach_w)
            + "  " + _cell("tier", tier_w))
    # 배지(6칸)+공백 1칸 뒤에 이름 열이 시작한다
    out.append(_c(" " * 7 + head, _fg_code(pal["text_dim"]), color_on))
    for member, st, un, tr in zip(items, status_texts, unreach_texts, tier_texts):
        if _reason_bad(member):
            badge = _c("x DOWN", _fg_code(pal["down"], True), color_on)
        else:
            badge = _c("* OK  ", _fg_code(pal["ok"], True), color_on)
        out.append(f"{badge} {_cell(member.get('name', ''), name_w)}  "
                   f"{_cell(st, status_w)}  {_cell(un, unreach_w)}  {_cell(tr, tier_w)}")
    return out


def _rows(view, status, pal, color_on, checked=None):
    if view == "services":
        svcs = status.get("services") or []
        sandbox = status.get("sandbox")
        has_sandbox = isinstance(sandbox, dict) and sandbox.get("name")
        names = [sv.get("name", "") for sv in svcs]
        if has_sandbox:
            names.append(sandbox.get("name", ""))
        name_w = _name_column(names)
        out = []
        for sv in svcs:
            sub = "켜짐" if sv.get("alive") else ("꺼짐(의도적)" if sv.get("expectedOff") else "꺼짐")
            if sv.get("dependencyDown"):
                sub += f" · 상위 꺼짐 ({sv.get('dependsOn') or '-'})"
            if sv.get("port"):
                sub += f" · 포트 {sv['port']}" + (" 응답" if sv.get("portOk") else " 무응답")
            if sv.get("taskState"):
                sub += f" · {sv['taskState']}"
            if sv.get("pids"):
                sub += " · PID " + ",".join(str(p) for p in sv["pids"][:3])
            out.append(f"{_status_badge(sv, color_on, pal)} {_cell(sv.get('name', ''), name_w)}  {sub}")
        if has_sandbox:
            sub = "실행 중" if sandbox.get("alive") else "꺼짐"
            if sandbox.get("pids"):
                sub += " · PID " + ",".join(str(p) for p in sandbox["pids"][:3])
            sub += " · [Enter] " + ("이미 실행 중" if sandbox.get("alive") else "실행")
            out.append(f"{_status_badge(sandbox, color_on, pal)} {_cell(sandbox.get('name', ''), name_w)}  {sub}")
        return out
    if view == "ssh":
        ssh = status.get("ssh") or {}
        age = ssh.get("ageSeconds")
        age_text = "" if age is None else (f"{age}초 전" if age < 90 else f"{round(age/60)}분 전")
        out = [f"상태 {ssh.get('state','none')}" + (f" · 마지막 갱신 {age_text}" if age_text else "")]
        devices = ssh.get("devices") or []
        name_w = _name_column([dev.get("name", "") for dev in devices])
        for dev in devices:
            mark = _c("* OK  ", _fg_code(pal["ok"], True), color_on) if dev.get("ok") \
                else _c("x DOWN", _fg_code(pal["down"], True), color_on)
            sub = "SSH 연결됨" if dev.get("ok") else "SSH 실패"
            if dev.get("ms"):
                sub += f" · {dev['ms']}ms"
            if not dev.get("ok") and dev.get("error"):
                sub += f" · {dev['error']}"
            out.append(f"{mark} {_cell(dev.get('name', ''), name_w)}  {sub}")
        return out
    if view == "reason":
        return _reason_rows(status, pal, color_on)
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
        tasks = ov.get("tasks") or []
        name_w = _name_column([tk.get("name", "") for tk in tasks])
        out = []
        for tk in tasks:
            mark = _c("* RUN ", _fg_code(pal["ok"], True), color_on) if tk.get("state") == "Running" \
                else _c("-     ", _fg_code(pal["off"]), color_on)
            sub = str(tk.get("state") or "")
            if tk.get("last"):
                sub += f" · 마지막 {tk['last']}"
            out.append(f"{mark} {_cell(tk.get('name', ''), name_w)}  {sub}")
        return out
    processes = ov.get("processes") or []
    name_w = _name_column([pr.get("name", "") for pr in processes])
    out = []
    for pr in processes:
        sub = f"PID {pr.get('pid','')} · {pr.get('mem','')}MB"
        if pr.get("summary"):
            sub += f" · {pr['summary']}"
        if pr.get("parent"):
            sub += f" · 부모 {pr['parent']}"
        if pr.get("started"):
            sub += f" · 시작 {pr['started']}"
        out.append(f"{_c('* OK  ', _fg_code(pal['ok'], True), color_on)} "
                   f"{_cell(pr.get('name', ''), name_w)}  {sub}")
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
    if view == "reason":
        rs = status.get("reason") if isinstance(status.get("reason"), dict) else {}
        out = []
        for member in rs.get("members") or []:
            if isinstance(member, dict) and str(member.get("name") or "").strip():
                out.append(dict(member))
        return out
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
        if view == "reason":
            parts = []
            status_text = _reason_status_text(item)
            if status_text and status_text != "-":
                parts.append(status_text)
            unreach = _reason_unreach_text(item)
            if unreach != "-":
                parts.append(f"unreachable {unreach}")
            tier = _reason_tier_text(item)
            if tier != "-":
                parts.append(tier)
            return selected, ("detail", f"{name}: " + (" · ".join(parts) or "-"))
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
