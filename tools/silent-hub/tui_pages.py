# 서비스·SSH·예약 작업·에이전트 프로세스·Reason·Phones 페이지 TUI 렌더링.
# 웹 HTML 레거시를 대체한다. 데이터는 core.build_status 스냅샷(services/ssh/overview) 재사용.
from __future__ import annotations

import copy
import json

from tui_keys import format_key_hints, is_control_key, list_step, normalize_hotkey
from tui_monitor import _status_badge, render_loading_frame
from tui_nexus import _nexus_fmt_pct
from tui_style import (_bg_fg_code, _c, _clip, _clip_ellipsis, _disp_width, _fg_code, _pad,
                       _theme_palette, _use_color)

PAGE_TITLES = {
    "services": "서비스 제어",
    "ssh": "장비별 SSH 상태",
    "tasks": "예약 작업",
    "agents": "에이전트 프로세스",
    "reason": "Reason 네트워크",
    "scrcpy": "안드로이드 폰 연결",
}

# 하단 안내는 tui_keys.format_key_hints()가 단일 정본(CONTROL_KEYS + TAB_EXTRA_KEYS)에서 만든다.
# 콘솔은 R로 새로고침하지만 웹은 R이 비(rain) 토글이라 새로고침 키를 안내하지 않는다.
# scrcpy 페이지는 웹에서도 R이 목록 새로고침이어서 같은 안내를 쓴다.
# Services는 구 Monitor 탭의 필터(/)·로그 꼬리(L)·업데이트(U)·Storage 이동(D)을 흡수했다.
# 상수는 호환·테스트용으로 정본 생성 결과를 그대로 둔다.
PAGE_HINT = format_key_hints("ssh", "shell")
SERVICES_PAGE_HINT = format_key_hints("services", "shell")
SERVICES_PAGE_HINT_COMPACT = format_key_hints("services", "shell", 80)
WEB_PAGE_HINT = format_key_hints("ssh", "shell", web=True)
SERVICES_WEB_PAGE_HINT = format_key_hints("services", "shell", web=True)
SCRCPY_PAGE_HINT = format_key_hints("scrcpy", "shell")
SERVICES_LOG_TAIL = 5
ERROR_ROWS_MAX = 3


def status_error_rows(status, pal, color_on):
    """TUI 상태 화면의 오류 행 — build_status의 errors(core_errors 정본)를 그대로 읽는다.

    로그([core] <source> failed:)와 같은 레코드라 별도 오류 창·풍선 알림 없이
    Services 탭 맨 위와 앱 쉘 상태표시줄에 같이 보인다. 선택 불가 행(offset 계산에 포함).
    """
    errors = status.get("errors") if isinstance(status, dict) else None
    if not isinstance(errors, (list, tuple)) or not errors:
        return []
    shown = [e for e in errors if isinstance(e, dict) and str(e.get("error") or "").strip()]
    if not shown:
        return []
    out = []
    down = _fg_code(pal["down"])
    badge = _fg_code(pal["down"], True)
    for item in shown[:ERROR_ROWS_MAX]:
        source = str(item.get("source") or "").strip()
        error = str(item.get("error") or "").strip()
        label = f"[{source}] {error}" if source else error
        out.append(_c("x ", badge, color_on) + _c(label, down, color_on))
    hidden = len(shown) - ERROR_ROWS_MAX
    if hidden > 0:
        out.append(_c("  ", _fg_code(pal["text_dim"]), color_on)
                   + _c(f"... 오류 {hidden}건 더 (L 로그에서 확인)", _fg_code(pal["text_dim"]), color_on))
    return out


def page_hint(view, web=False, width=None):
    """페이지별 하단 안내 줄. 정본 표에서 폭에 맞게 생성한다(단어 중간 잘림 없음)."""
    return format_key_hints(view, "shell", width, web=web)


def filter_services_status(status, query):
    """Services 탭 필터(구 Monitor 필터): 이름·포트에 query가 든 서비스와 샌드박스만 남긴다.

    `page_items("services", ...)` 와 선택 인덱스가 같은 필터된 목록을 쓰도록 status 스냅샷을
    복사해 돌려준다(원본 status 는 건드리지 않는다).
    """
    status = status or {}
    ql = str(query or "").strip().lower()
    if not ql:
        return status

    def _hit(svc):
        if not isinstance(svc, dict):
            return False
        return ql in str(svc.get("name") or "").lower() or ql in str(svc.get("port", ""))

    filtered = dict(status)
    filtered["services"] = [sv for sv in (status.get("services") or []) if _hit(sv)]
    sandbox = status.get("sandbox")
    if isinstance(sandbox, dict) and sandbox.get("name"):
        filtered["sandbox"] = sandbox if _hit(sandbox) else None
    return filtered


def _services_summary(status, pal, color_on, *, update_info=None, query="", filtering=False,
                      sys_info=None, ime_lang=""):
    """Services 탭 상단 1줄 요약: 장비 · UP/WARN/DOWN · CPU/RAM · SSH · IME · 업데이트 · 필터.

    구 Monitor 탭(tui_monitor.render_frame)이 보여 주던 요약을 Services 페이지가 그대로 쓴다.
    """
    services = status.get("services") or []
    sandbox = status.get("sandbox")
    all_rows = list(services) + ([sandbox] if isinstance(sandbox, dict)
                                  and sandbox.get("name") else [])
    ok_cnt = sum(1 for s in all_rows if s.get("alive") and (s.get("port", 0) <= 0 or s.get("portOk"))
                 and not s.get("dependencyDown"))
    warn_cnt = sum(1 for s in all_rows if s.get("alive") and (
        not (s.get("port", 0) <= 0 or s.get("portOk")) or s.get("dependencyDown")))
    down_cnt = sum(1 for s in all_rows if not s.get("alive") and not s.get("expectedOff"))
    ssh = status.get("ssh") or {}
    ssh_devices = ssh.get("devices") or []
    host = "local"
    if ssh_devices and isinstance(ssh_devices[0], dict) and ssh_devices[0].get("name"):
        host = ssh_devices[0]["name"]
    parts = [str(host),
             _c(f"UP {ok_cnt}/{len(all_rows)}", _fg_code(pal["ok"], True), color_on)]
    if warn_cnt:
        parts.append(_c(f"WARN {warn_cnt}", _fg_code(pal["warn"], True), color_on))
    if down_cnt:
        parts.append(_c(f"DOWN {down_cnt}", _fg_code(pal["down"], True), color_on))
    if isinstance(sys_info, dict):
        cpu = sys_info.get("cpu_pct")
        ram = sys_info.get("ram_pct")
        if cpu is not None:
            parts.append(f"CPU {_nexus_fmt_pct(cpu)}")
        if ram is not None:
            parts.append(f"RAM {_nexus_fmt_pct(ram)}")
    ssh_state = ssh.get("state", "none")
    ssh_age = ssh.get("ageSeconds")
    parts.append(f"SSH: {ssh_state}" + (f" ({ssh_age}s)" if ssh_age is not None else ""))
    if ime_lang:
        parts.append(f"[{ime_lang}]")
    if update_info:
        if update_info.get("update_available"):
            parts.append(_c("^ UPDATE", _fg_code(pal["warn"], True), color_on))
        else:
            parts.append(_c("* UP TO DATE", _fg_code(pal["ok"]), color_on))
    if query or filtering:
        parts.append(f"FILTER /{query}{'_' if filtering else ''}")
    return " · ".join(parts)


# 이름 열 정렬 폭 상한. 너무 긴 이름은 상한에서 _clip으로 잘라 열을 무너뜨리지 않는다.
_NAME_CAP = 28
_REASON_NAME_CAP = 18
_REASON_STATUS_CAP = 10
_REASON_DEVICE_CAP = 9
_REASON_AGENT_CAP = 9
# 80칼럼 TUI에서 이름·장비·에이전트·상태·unreachable·tier 6열을 다 보여 줄 수 있는 최소 폭
_REASON_RICH_MIN_WIDTH = 76


def _name_column(names, cap=_NAME_CAP):
    """표시할 이름들의 최대 표시 폭(상한 cap). 빈 목록이면 1."""
    width = 1
    for name in names:
        width = max(width, _disp_width(str(name or "")))
    return max(1, min(cap, width))


def _cell(text, width):
    """표시 폭 width에 맞춰 자르고 공백으로 채운 한 열."""
    return _pad(_clip(str(text or ""), width), width)


# 예약 작업 LastTaskResult 중 실패가 아닌 성공/대기 상태(스케줄러 S_ 코드)
_TASK_RESULT_NEUTRAL = frozenset({0x41300, 0x41301, 0x41302, 0x41303, 0x41304, 0x41305})


def session_label(session_id):
    """Windows 세션 번호 표기: 0은 서비스(S0), 1 이상은 사용자 세션(S1+)."""
    if session_id is None or isinstance(session_id, bool):
        return ""
    try:
        sid = int(session_id)
    except (TypeError, ValueError):
        return ""
    if sid == 0:
        return "S0"
    if sid >= 1:
        return "S1+"
    return ""


def short_user(user):
    """`DOMAIN\\user` 실행 계정을 `user`로 줄인다(SYSTEM은 그대로)."""
    text = str(user or "").strip()
    if not text:
        return ""
    if "\\" in text:
        text = text.rsplit("\\", 1)[-1]
    return "SYSTEM" if text.upper() == "SYSTEM" else text


def format_uptime(seconds):
    """가동 시간을 간결하게 표기한다(예: `2h15m`, `3d4h`, `5m30s`)."""
    try:
        total = int(float(seconds))
    except (TypeError, ValueError):
        return "-"
    total = max(0, total)
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days:
        return f"{days}d{hours}h" if hours else f"{days}d"
    if hours:
        return f"{hours}h{minutes}m" if minutes else f"{hours}h"
    if minutes:
        return f"{minutes}m{secs}s" if secs else f"{minutes}m"
    return f"{secs}s"


def format_cpu(seconds):
    """누적 CPU 시간을 간결하게 표기한다(예: `12.3s`, `1m20s`)."""
    try:
        value = float(seconds)
    except (TypeError, ValueError):
        return "-"
    value = max(0.0, value)
    if value < 60:
        return f"{value:.1f}s"
    total = int(value)
    minutes, secs = divmod(total, 60)
    if minutes < 60:
        return f"{minutes}m{secs}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h{minutes}m"


def task_result_code(value):
    if value is None or value == "" or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(text, 0)
    except ValueError:
        try:
            return int(text)
        except ValueError:
            return None


def format_task_result(value):
    """LastTaskResult를 `0x0`·`0x1` 같은 16진수 코드로 표기한다."""
    code = task_result_code(value)
    if code is None:
        return "-"
    if code < 0:
        return f"-{abs(code)}"
    return "0x%x" % code


def task_result_kind(value):
    """LastTaskResult 분류: `ok`(0x0)·`neutral`(대기/실행 중)·`fail`(그 밖)·빈 값."""
    code = task_result_code(value)
    if code is None:
        return ""
    if code == 0:
        return "ok"
    if code in _TASK_RESULT_NEUTRAL:
        return "neutral"
    return "fail"


def _battery_text(value):
    if value is None or isinstance(value, bool):
        return "-"
    try:
        pct = int(str(value).strip())
    except (TypeError, ValueError):
        return "-"
    return f"{pct}%" if 0 <= pct <= 100 else "-"


def _api_text(value):
    if value is None or isinstance(value, bool):
        return "-"
    try:
        api = int(str(value).strip())
    except (TypeError, ValueError):
        return "-"
    return str(api) if api > 0 else "-"


def _tailscale_text(value):
    """Tailscale 주소 표시. 미연결·미확인은 `-`로 분명히 보여 준다."""
    text = str(value or "").strip()
    return text or "-"


def _reason_raw(member):
    raw = member.get("raw")
    return raw if isinstance(raw, dict) else {}


def _reason_device_text(member):
    """Reason 멤버의 장비/호스트 표시. 없으면 `-`(값을 지어내지 않는다)."""
    value = str(member.get("device") or "").strip()
    if not value:
        raw = _reason_raw(member)
        for key in ("machine", "device", "host", "hostname", "computer", "node"):
            if isinstance(raw.get(key), str) and raw[key].strip():
                value = raw[key].strip()
                break
    return value or "-"


def _reason_agent_text(member):
    """Reason 멤버의 에이전트/도구 표시. 없으면 `-`."""
    value = str(member.get("agent") or "").strip()
    if not value:
        raw = _reason_raw(member)
        for key in ("agent", "tool", "runtime", "harness", "client"):
            if isinstance(raw.get(key), str) and raw[key].strip():
                value = raw[key].strip()
                break
    return value or "-"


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


# 상세 줄에서 앞쪽 요약에 이미 보여 준 원본 필드.
_REASON_DETAIL_SHOWN_KEYS = frozenset({
    "name", "agent", "device", "machine", "status", "status_text", "tier", "tier_text",
    "online", "unreachable", "unreachableCount",
})


def _reason_raw_value_text(value):
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def reason_detail_text(member):
    """Reason 선택 항목 상세 한 줄: 대표 필드와 비밀값을 제외한 원본 필드를 모두 보여 준다."""
    if not isinstance(member, dict):
        return "-"
    name = str(member.get("name") or "-")
    parts = [name]
    status_text = _reason_status_text(member)
    if status_text != "-":
        parts.append(status_text)
    device = _reason_device_text(member)
    if device != "-":
        parts.append(f"장비 {device}")
    agent = _reason_agent_text(member)
    if agent != "-":
        parts.append(f"에이전트 {agent}")
    unreach = _reason_unreach_text(member)
    if unreach != "-":
        parts.append(f"unreachable {unreach}")
    tier = _reason_tier_text(member)
    if tier != "-":
        parts.append(tier)
    raw = _reason_raw(member)
    for key in sorted(raw):
        if key in _REASON_DETAIL_SHOWN_KEYS:
            continue
        value = raw.get(key)
        if value is None or value == "":
            continue
        parts.append(f"{key}={_reason_raw_value_text(value)}")
    return " · ".join(parts)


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


def _reason_rows(status, pal, color_on, width=None):
    """Reason Network 페이지: 상태 요약·열 머리글(선택 불가) + 멤버 행(선택 가능).

    대표 필드(status·unreachable·tier·장비·에이전트)만 그대로 표시하고 없는 값은 '-'다.
    76칼럼 이상에서는 장비·에이전트 열을 따로 보여 주고, 좁은 창에서는 이름 열로 줄인다.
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
    rich = width is None or width >= _REASON_RICH_MIN_WIDTH
    device_texts = [_reason_device_text(m) for m in items] if rich else []
    agent_texts = [_reason_agent_text(m) for m in items] if rich else []
    if rich:
        device_w = max(_disp_width("장비"), min(
            _REASON_DEVICE_CAP, max(_disp_width(t) for t in device_texts)))
        agent_w = max(_disp_width("에이전트"), min(
            _REASON_AGENT_CAP, max(_disp_width(t) for t in agent_texts)))
        head = (_cell("이름", name_w)
                + "  " + _cell("장비", device_w)
                + "  " + _cell("에이전트", agent_w)
                + "  " + _cell("상태", status_w)
                + "  " + _cell("unreachable", unreach_w)
                + "  " + _cell("tier", tier_w))
    else:
        head = (_cell("이름" if name_w < 8 else "장비/에이전트", name_w)
                + "  " + _cell("상태", status_w)
                + "  " + _cell("unreachable", unreach_w)
                + "  " + _cell("tier", tier_w))
    # 배지(6칸)+공백 1칸 뒤에 이름 열이 시작한다
    out.append(_c(" " * 7 + head, _fg_code(pal["text_dim"]), color_on))
    for idx, (member, st, un, tr) in enumerate(zip(items, status_texts, unreach_texts, tier_texts)):
        if _reason_bad(member):
            badge = _c("x DOWN", _fg_code(pal["down"], True), color_on)
        else:
            badge = _c("* OK  ", _fg_code(pal["ok"], True), color_on)
        if rich:
            out.append(f"{badge} {_cell(member.get('name', ''), name_w)}  "
                       f"{_cell(device_texts[idx], device_w)}  "
                       f"{_cell(agent_texts[idx], agent_w)}  "
                       f"{_cell(st, status_w)}  {_cell(un, unreach_w)}  {_cell(tr, tier_w)}")
        else:
            out.append(f"{badge} {_cell(member.get('name', ''), name_w)}  "
                       f"{_cell(st, status_w)}  {_cell(un, unreach_w)}  {_cell(tr, tier_w)}")
    return out


def _fit_pid_segment(pids, avail):
    """남은 폭 avail에 맞는 ` · PID ...` 꼬리를 만든다.

    다 안 들어가면 `PID 123,456 +N`으로 묶어 꼬리를 줄이고, 한 개도 안 들어가면
    PID 꼬리를 생략한다(단어 중간 잘림 방지). avail=None이면 제한 없이 보여 준다.
    """
    ids = [str(p) for p in (pids or []) if str(p)]
    if not ids:
        return ""
    prefix = " · "
    full = "PID " + ",".join(ids)
    if avail is None or _disp_width(prefix + full) <= avail:
        return prefix + full
    for keep in range(len(ids) - 1, 0, -1):
        more = len(ids) - keep
        text = "PID " + ",".join(ids[:keep]) + (f" +{more}" if more else "")
        if _disp_width(prefix + text) <= avail:
            return prefix + text
    return ""


def _rows(view, status, pal, color_on, checked=None, width=None):
    if view == "services":
        svcs = status.get("services") or []
        sandbox = status.get("sandbox")
        has_sandbox = isinstance(sandbox, dict) and sandbox.get("name")
        names = [sv.get("name", "") for sv in svcs]
        if has_sandbox:
            names.append(sandbox.get("name", ""))
        name_w = _name_column(names)
        # 행은 `> ` 또는 `  ` 2칸 들여쓰기 뒤에 그려진다.
        row_w = (int(width) - 2) if width else None
        head_w = 6 + 1 + name_w + 2  # 배지(6)+공백+이름열+공백 2칸
        out = status_error_rows(status, pal, color_on)
        for sv in svcs:
            sub_parts = ["켜짐" if sv.get("alive") else ("꺼짐(의도적)" if sv.get("expectedOff") else "꺼짐")]
            if sv.get("dependencyDown"):
                sub_parts.append(f"상위 꺼짐 ({sv.get('dependsOn') or '-'})")
            if sv.get("port"):
                sub_parts.append(f"포트 {sv['port']}" + (" 응답" if sv.get("portOk") else " 무응답"))
            base_sub = " · ".join(sub_parts)
            pid_seg = ""
            if sv.get("pids"):
                avail = None if row_w is None else row_w - head_w - _disp_width(base_sub)
                pid_seg = _fit_pid_segment(sv["pids"], avail)
            sub = base_sub + pid_seg
            if sv.get("taskState"):
                state_seg = " · " + str(sv["taskState"])
                # 상태 표기가 남은 폭에 안 들어가면 잘린 채 붙이지 않고 생략한다.
                if row_w is None or head_w + _disp_width(sub) + _disp_width(state_seg) <= row_w:
                    sub += state_seg
            out.append(f"{_status_badge(sv, color_on, pal)} {_cell(sv.get('name', ''), name_w)}  {sub}")
        if has_sandbox:
            state_text = "실행 중" if sandbox.get("alive") else "꺼짐"
            tail = " · [Enter] " + ("이미 실행 중" if sandbox.get("alive") else "실행")
            pid_seg = ""
            if sandbox.get("pids"):
                avail = (None if row_w is None else
                         row_w - head_w - _disp_width(state_text) - _disp_width(tail))
                pid_seg = _fit_pid_segment(sandbox["pids"], avail)
            sub = state_text + pid_seg + tail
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
        return _reason_rows(status, pal, color_on, width)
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
            sub += (f" · 배터리 {_battery_text(dev.get('battery'))}"
                    f" · API {_api_text(dev.get('api'))}"
                    f" · Tailscale {_tailscale_text(dev.get('tailscaleIp'))}")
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
            if "next" in tk:
                sub += f" · 다음 {tk.get('next') or '-'}"
            if "lastResult" in tk:
                result_text = f"결과 {format_task_result(tk.get('lastResult'))}"
                kind = task_result_kind(tk.get("lastResult"))
                if kind == "fail":
                    sub += " · " + _c(f"! {result_text}", _fg_code(pal["down"], True), color_on)
                elif kind == "ok":
                    sub += " · " + _c(result_text, _fg_code(pal["ok"]), color_on)
                else:
                    sub += f" · {result_text}"
            if "principal" in tk:
                sub += f" · 계정 {tk.get('principal') or '-'}"
            out.append(f"{mark} {_cell(tk.get('name', ''), name_w)}  {sub}")
        return out
    processes = ov.get("processes") or []
    name_w = _name_column([pr.get("name", "") for pr in processes])
    out = []
    for pr in processes:
        sub = f"PID {pr.get('pid','')} · {pr.get('mem','')}MB"
        sid = session_label(pr.get("sessionId"))
        if sid:
            sub += f" · {sid}"
        user = short_user(pr.get("user"))
        if user:
            sub += f" · {user}"
        if pr.get("uptimeSeconds") is not None:
            sub += f" · 가동 {format_uptime(pr.get('uptimeSeconds'))}"
        if pr.get("cpuSeconds") is not None:
            sub += f" · CPU {format_cpu(pr.get('cpuSeconds'))}"
        ports = pr.get("ports") or []
        if ports:
            sub += " · 포트 " + ",".join(f":{p}" for p in ports)
        if pr.get("orphan"):
            sub += " · " + _c("! 고아", _fg_code(pal["warn"], True), color_on)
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
                out.append(copy.deepcopy(member))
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
    ("connect_all", None). 이동은 W/S·↑/↓·j/k 공통(list_step), 새로고침은 r 공통(is_control_key).
    """
    items = page_items(view, status, checked)
    if is_control_key(key, "refresh"):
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
        if is_control_key(key, "enter"):
            picked = [str(it.get("serial") or "") for it in items if it.get("checked")]
            if not picked:
                picked = [str(items[selected].get("serial") or "")]
            return selected, ("connect", picked)
        if normalize_hotkey(key) == "a":
            return selected, ("connect_all", None)
        return selected, None
    if is_control_key(key, "enter"):
        item = items[selected]
        name = str(item.get("name") or "")
        if view == "services":
            return selected, ("toggle", name)
        if view == "ssh":
            state = "연결됨" if item.get("ok") else "실패"
            return selected, ("detail", f"{name}: SSH {state}")
        if view == "tasks":
            parts = [f"{name}: {item.get('state') or ''}"]
            if item.get("next"):
                parts.append(f"다음 {item['next']}")
            if "lastResult" in item:
                parts.append(f"결과 {format_task_result(item.get('lastResult'))}")
            if item.get("principal"):
                parts.append(f"계정 {item['principal']}")
            return selected, ("detail", " · ".join(parts))
        if view == "reason":
            return selected, ("detail", reason_detail_text(item))
        return selected, ("detail", f"{name}: PID {item.get('pid', '')}")
    return selected, None


def _services_log_block(log_lines, pal, color_on, width):
    """Services 탭 로그 꼬리(기본 5줄, 구 Monitor 로그 패널 흡수)."""
    out = [_c("Logs", _fg_code(pal["accent"], True), color_on)]
    tail = [str(ln) for ln in (log_lines or [])][-SERVICES_LOG_TAIL:]
    if not tail:
        out.append(_c("  (표시할 로그 없음)", _fg_code(pal["off"]), color_on))
        return out
    for ln in tail:
        out.append(_c("  " + _clip(ln, max(4, width - 4)), _fg_code(pal["text_dim"]), color_on))
    return out


def render_page_frame(view, status, width=100, height=30, color=True, theme=None,
                      selected=0, message="", hint=None, checked=None,
                      update_info=None, query="", filtering=False,
                      log_lines=None, show_logs=False, sys_info=None, ime_lang="",
                      full_status=None, loading=False, loading_frame=0, version=None,
                      help_lines=None):
    pal = _theme_palette(theme)
    color_on = _use_color(color)
    # 외부 조회·탐색으로 기다리는 화면(Reason·Phones 등)은 첫 실행에 쓰던 로딩 화면을
    # 그대로 재사용한다(새 로딩 UI를 만들지 않는다). 캐시가 이미 있으면 그대로 보여 준다.
    if not loading:
        if view == "reason":
            rs = status.get("reason") if isinstance((status or {}).get("reason"), dict) else {}
            loading = bool(rs.get("loading")) and not page_items("reason", status)
        elif view == "scrcpy":
            sc = status.get("scrcpy") if isinstance((status or {}).get("scrcpy"), dict) else {}
            loading = bool(sc.get("loading")) and not page_items("scrcpy", status, checked)
    if loading:
        return render_loading_frame(width=width, height=height, frame_no=loading_frame,
                                    spinner_frame=loading_frame, color=color_on,
                                    theme=theme, version=version)
    title = PAGE_TITLES.get(view, view)
    if help_lines is not None:
        # ? 도움말 오버레이: 정본 표의 전체 키 안내를 폭에 맞춰 보여 준다.
        out = [_c(f"[{title}]", _fg_code(pal["border"], True), color_on), "",
               _c("전체 키 안내 — [?] 또는 Esc 닫기", _fg_code(pal["text_dim"]), color_on)]
        for ln in help_lines:
            out.append("  " + _clip_ellipsis(str(ln), max(1, width - 2)))
        lines = [_pad(_clip_ellipsis(ln, width), width) for ln in out[:max(0, height)]]
        while len(lines) < height:
            lines.append(" " * width)
        return "\n".join(lines[:height])
    if hint is None:
        hint = page_hint(view, web=False, width=width)
    lines = [_c(f"[{title}]", _fg_code(pal["border"], True), color_on), ""]
    if view == "services":
        # 구 Monitor 탭의 상단 요약(OK/WARN/DOWN · CPU/RAM · SSH · IME · 업데이트 배지 · 필터)을 흡수한다.
        # 요약 집계는 필터 전 전체 목록(full_status) 기준이다(구 Monitor와 같은 규칙).
        summary = _services_summary(full_status or status or {}, pal, color_on, update_info=update_info,
                                    query=query, filtering=filtering,
                                    sys_info=sys_info, ime_lang=ime_lang)
        lines.append(_clip(summary, width))
    rows = _rows(view, status or {}, pal, color_on, checked, width=width)
    items = page_items(view, status, checked)
    offset = len(rows) - len(items)  # ssh 상태 머리줄처럼 선택 불가 행 수
    # Services 로그 꼬리 5줄(L 토글): 안내·메시지 줄 위에 고정한다.
    log_block = []
    if view == "services" and show_logs:
        log_block = _services_log_block(log_lines, pal, color_on, width)
    fixed = 1 + len(log_block)  # 안내·메시지 1줄 + 로그 블록
    if rows:
        sel = max(0, min(selected, len(items) - 1)) if items else -1
        header = rows[:offset]
        options = rows[offset:]
        # 제목·요약·빈 줄·머리줄·로그·안내 줄을 빼고 선택 항목이 보일 수 있는 행 수
        capacity = max(0, height - len(lines) - len(header) - fixed)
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
                    plain = sel + _pad(_clip_ellipsis(row, inner).replace("\x1b[0m", sel), inner) + "\x1b[0m"
                lines.append("> " + plain)
            else:
                lines.append("  " + row)
    else:
        if view == "services" and query:
            lines.append("  " + _c(_clip(f"(필터 '{query}' 결과 없음)", width), _fg_code(pal["off"]), color_on))
        else:
            lines.append("없음")
    lines.extend(log_block)
    # 안내·메시지 줄은 행이 넘쳐도 창 맨 아래에 남기도록 한 줄을 비워 둔다
    notice = _pad(_clip_ellipsis(message or hint, width), width)
    body = lines[:max(0, height - 1)] if height > 0 else []
    lines = [_pad(_clip_ellipsis(ln, width), width) for ln in body]
    if height > 0:
        lines.append(notice)
    while len(lines) < height:
        lines.append(" " * width)
    return "\n".join(lines[:height])
