# Macros 탭(터미널): 등록된 키보드 매크로 목록·검증 상태·안전한 dry-run 미리보기.
# 매크로 로드·검증·실행은 macros.py 함수를 그대로 쓴다(여기서 다시 구현하지 않는다).
from __future__ import annotations

from tui_keys import format_key_hints
from tui_style import (
    _box_line,
    _box_rule,
    _box_titled_rule,
    _c,
    _clip,
    _clip_ellipsis,
    _fg_code,
    _theme_palette,
    _use_color,
)

MACROS_HINT = format_key_hints("macros", "shell")
MACROS_TITLE = "Macros · DRY-RUN ONLY"


def _trace_rows(trace):
    """run_macro trace를 터미널 표시 줄로 바꾼다(비밀값은 값 대신 ***)."""
    rows = []
    for row in trace or []:
        if not isinstance(row, dict):
            continue
        kind = row.get("type")
        idx = row.get("index", 0)
        if kind == "delay":
            state = "waited" if row.get("applied") else "skipped"
            rows.append(f"delay: {row.get('delay_sec', 0):g}s ({state})")
        elif kind == "text":
            rows.append(f"{idx}: text (len={row.get('length', 0)})")
        elif kind == "key":
            rows.append(f"{idx}: key {row.get('key', '')}")
        elif kind == "sleep":
            rows.append(f"{idx}: sleep {row.get('ms', 0)}ms")
        elif kind == "voice":
            rows.append(f"{idx}: voice backend={row.get('backend', '')} elapsed={row.get('elapsed_ms')}")
        elif kind == "secret":
            rows.append(f"{idx}: secret {row.get('ref', '')} -> {row.get('value', '***')}")
    return rows


def render_macros_frame(summary, *, width=78, height=24, cursor=0, trace=None,
                        preview_name="", message="", error="", theme=None, color=None,
                        help_lines=None):
    """Macros 탭 본문: 목록(커서 강조) + 검증 상태 + 미리보기 trace를 width×height 안에 그린다.

    summary는 macros.load_summary() 결과(또는 같은 모양의 dict). trace가 있으면
    미리보기 결과를 아래 영역에 표시한다. 색은 활성 테마 팔레트만 쓴다.
    """
    width, height = max(20, int(width)), max(10, int(height))
    inner_w = max(8, width - 4)
    inner_h = max(1, height - 2)
    pal = _theme_palette(theme)
    color_on = _use_color(color)
    border_code = _fg_code(pal["border"])

    summary = summary if isinstance(summary, dict) else {}
    available = bool(summary.get("available"))
    items = list(summary.get("macros") or []) if available else []
    config_file = str(summary.get("configFile") or "")
    error_text = str(error or summary.get("error") or "")
    if items:
        cursor = max(0, min(int(cursor), len(items) - 1))
    else:
        cursor = 0

    if available:
        status_text = f"검증 OK · {len(items)}개"
    elif summary:
        status_text = "검증 실패"
    else:
        status_text = "불러오는 중"

    note = error_text or str(message or "")
    note_color = pal["down"] if error_text else pal["message"]

    top = _box_titled_rule("╭", "╮", MACROS_TITLE, status_text, inner_w, color_on, border_code)
    bottom = _box_rule("╰", "─", "╯", inner_w, color_on, border_code)
    if help_lines is not None:
        # ? 도움말 오버레이: 정본 표의 전체 키 안내를 폭에 맞춰 보여 준다.
        rows = [_c("전체 키 안내 — [?] 또는 Esc 닫기", _fg_code(pal["text_dim"]), color_on)]
        rows += [_c(str(ln), _fg_code(pal["text_dim"]), color_on) for ln in help_lines]
        rows = rows[:inner_h]
        while len(rows) < inner_h:
            rows.append("")
        lines = [top] + [_box_line(_clip_ellipsis(r, inner_w), inner_w, color_on, border_code)
                         for r in rows] + [bottom]
        return "\n".join(_clip_ellipsis(line, width) for line in lines[:height])

    # 본문 예산: 힌트 1줄 + (있으면) 안내 1줄을 빼고 목록·미리보기에 나눠 쓴다.
    budget = max(1, inner_h - 1 - (1 if note else 0))
    body_rows = []

    if not available:
        body_rows.append(error_text or "매크로 설정 없음")
        if config_file:
            body_rows.append(f"설정 파일: {config_file}")
        body_rows.append("macros.example.json을 복사해 .runtime/state/macros.local.json에 두세요")
        body_rows = body_rows[:budget]
    elif not items:
        body_rows.append("등록된 매크로 없음")
        body_rows.append("tools/silent-hub/macros.example.json 참고")
        body_rows = body_rows[:budget]
    else:
        list_rows = []
        for i, item in enumerate(items):
            selected = i == cursor
            prefix = "> " if selected else "  "
            mark = _c(prefix, _fg_code(pal["accent"], True), color_on) if selected else prefix
            name_text = _c(f"{item.get('name', '')} ({item.get('steps', 0)} steps)",
                           _fg_code(pal["sel_fg"] if selected else pal["text"], selected), color_on)
            lock = _c(" [secret]", _fg_code(pal["warn"], True), color_on) if item.get("hasSecret") else ""
            desc = str(item.get("description") or "")
            desc_text = _c("  " + desc, _fg_code(pal["text_dim"]), color_on) if desc else ""
            list_rows.append(mark + name_text + lock + desc_text)

        trace_display = None
        if trace is not None:
            applied = any(isinstance(r, dict) and r.get("applied") for r in trace)
            mode = "APPLIED" if applied else "DRY-RUN"
            trace_display = [_c(f"미리보기: {preview_name or '-'} ({mode})",
                                _fg_code(pal["subtitle"], True), color_on)]
            trace_display += [_c(line, _fg_code(pal["text"]), color_on) for line in _trace_rows(trace)]

        if trace_display:
            trace_budget = min(len(trace_display), max(1, budget // 2))
            list_budget = max(1, budget - trace_budget)
            list_taken = min(len(list_rows), list_budget)
            trace_taken = max(0, budget - list_taken)
            start = 0
            if len(list_rows) > list_taken:
                start = max(0, min(cursor - list_taken + 1, len(list_rows) - list_taken))
            body_rows = list_rows[start:start + list_taken] + trace_display[:trace_taken]
        else:
            start = 0
            if len(list_rows) > budget:
                start = max(0, min(cursor - budget + 1, len(list_rows) - budget))
            body_rows = list_rows[start:start + budget]
        body_rows = body_rows[:budget]

    top = _box_titled_rule("╭", "╮", MACROS_TITLE, status_text, inner_w, color_on, border_code)
    rows = list(body_rows)
    while len(rows) < budget:
        rows.append("")
    if note:
        rows.append(_c(str(note), _fg_code(note_color), color_on))
    rows.append(_c(format_key_hints("macros", "shell", width=inner_w),
                   _fg_code(pal["text_dim"]), color_on))
    # 안내·힌트가 예산을 넘지 않게 정확히 inner_h줄로 맞춘다.
    if len(rows) > inner_h:
        rows = rows[:inner_h - 1] + [rows[-1]]
    while len(rows) < inner_h:
        rows.append("")
    lines = [top]
    for row in rows:
        lines.append(_box_line(_clip_ellipsis(row, inner_w), inner_w, color_on, border_code))
    lines.append(_box_rule("╰", "─", "╯", inner_w, color_on, border_code))
    return "\n".join(_clip_ellipsis(line, width) for line in lines[:height])
