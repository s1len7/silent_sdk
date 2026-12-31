# 공용 코어 채팅 로그 정본 — Nexus 채팅 로그의 JSONL 영속화(원자적 기록·상한 관리)와
# 비밀값 마스킹, 저장/조회 헬퍼. TUI(tui.py)와 웹 서버(monitor-server.py·web/tui_page.py)가
# 같은 파일(tmp/nexus-chat.jsonl)을 쓴다. Python standard library only.
# core.py가 모든 공개/비공개 이름을 그대로 재수출한다.
import contextlib
import json
import os
import re
import threading
import time

CHAT_LOG_FILENAME = "nexus-chat.jsonl"
CHAT_LOG_MAX_ENTRIES = 200      # 파일·조회 상한(최근 줄 수)
CHAT_LOG_DISPLAY_LIMIT = 100    # 화면(chat_log 메모리)에 유지하는 줄 수
CHAT_LOG_ENTRY_TEXT_MAX = 4000  # 한 항목의 최대 글자 수
_CHAT_LOG_THREAD_LOCK = threading.Lock()

# 비밀값·토큰 마스킹: 일반적인 키=값, Bearer 헤더, 쿼리 토큰, 알려진 토큰 접두사.
# (채팅 내용은 tmp/ 파일과 GET /api/chat 응답에 남으므로 저장·조회 양쪽에서 가린다)
_SECRET_PATTERNS = (
    # Bearer 헤더를 먼저 가려야 "Authorization: Bearer …"의 토큰 값이 뒤 규칙에 잘리지 않는다
    (re.compile(r"(?i)(\bBearer\s+)([A-Za-z0-9._~+/=-]{4,})"), r"\1***"),
    (re.compile(r"(?i)([?&](?:t|token|key|api_key)=)([^&#\s]+)"), r"\1***"),
    (re.compile(r"(?i)(\b(?:access_token|refresh_token|token|api[_-]?key|secret|password|passwd|pwd)\b[\"']?\s*[=:]\s*[\"']?)([^\"'\s&,;]+)"),
     r"\1***"),
    (re.compile(r"(?i)(\bauthorization\b[\"']?\s*[=:]\s*[\"']?)(?!Bearer\b)([^\"'\s&,;]+)"), r"\1***"),
    (re.compile(r"(?i)((?:토큰|비밀번호|패스워드|시크릿)\s*[:=]\s*)(\S+)"), r"\1***"),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"), "***"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "***"),
)


def _core():
    """core 진입점(facade)을 호출 시점에 읽는다 — core.HERE 패치와 순환 import를 피한다."""
    import core  # noqa: PLC0415
    return core


def mask_chat_secrets(text):
    """채팅 줄에서 비밀값·토큰처럼 보이는 부분을 ***로 가린다."""
    out = str(text if text is not None else "")
    for pattern, repl in _SECRET_PATTERNS:
        out = pattern.sub(repl, out)
    return out


def parse_chat_line(line):
    """화면에 표시하는 채팅 한 줄을 {role, who, text} 구조로 나눈다."""
    raw = str(line if line is not None else "")
    if raw.startswith("silent> "):
        return {"role": "user", "who": "silent", "text": raw[len("silent> "):]}
    if raw.startswith("[sys]"):
        return {"role": "system", "who": "sys", "text": raw[len("[sys]"):].strip()}
    if raw.startswith("[err] "):
        return {"role": "error", "who": "err", "text": raw[len("[err] "):]}
    match = re.match(r"^\[([^\]]+)\]\s*(.*)$", raw, re.S)
    if match:
        return {"role": "assistant", "who": match.group(1), "text": match.group(2)}
    match = re.match(r"^([^\s>]+)> (.*)$", raw, re.S)
    if match:
        return {"role": "assistant", "who": match.group(1), "text": match.group(2)}
    return {"role": "system", "who": "sys", "text": raw}


def format_chat_line(entry):
    """저장 항목에 원래 표시줄이 없을 때 role·who·text로 표시줄을 되살린다."""
    if not isinstance(entry, dict):
        return str(entry if entry is not None else "")
    role = str(entry.get("role") or "system")
    who = str(entry.get("who") or "")
    text = str(entry.get("text") if entry.get("text") is not None else "")
    if role == "user":
        return "silent> " + text
    if role == "assistant":
        return f"[{who}] {text}" if who else text
    if role == "error":
        return "[err] " + text
    return "[sys] " + text


def _normalize_chat_entry(entry):
    """문자열/딕트 항목 하나를 저장용 {ts, role, who, text, line}으로 정규화한다."""
    if isinstance(entry, str):
        parsed = parse_chat_line(entry)
        parsed["line"] = entry
        entry = parsed
    if not isinstance(entry, dict):
        parsed = parse_chat_line(str(entry))
        parsed["line"] = str(entry)
        entry = parsed
    role = str(entry.get("role") or "system")
    who = str(entry.get("who") or "")
    text_raw = entry.get("text")
    if text_raw is None and entry.get("line") is not None:
        text_raw = parse_chat_line(str(entry.get("line"))).get("text", "")
    text = mask_chat_secrets(text_raw if text_raw is not None else "")
    if len(text) > CHAT_LOG_ENTRY_TEXT_MAX:
        text = text[:CHAT_LOG_ENTRY_TEXT_MAX] + "…"
    line_raw = entry.get("line")
    if isinstance(line_raw, str) and line_raw:
        line = mask_chat_secrets(line_raw)
        if len(line) > CHAT_LOG_ENTRY_TEXT_MAX + 64:
            line = line[:CHAT_LOG_ENTRY_TEXT_MAX + 64] + "…"
    else:
        line = format_chat_line({"role": role, "who": who, "text": text})
    try:
        ts = int(entry.get("ts"))
    except (TypeError, ValueError):
        ts = int(time.time())
    return {"ts": ts, "role": role, "who": who, "text": text, "line": line}


def chat_log_path(config_path=None, base_dir=None):
    """채팅 로그 JSONL 경로. tmp/tui-state.json과 같은 폴더에 둔다."""
    state = _core()._tui_state_path(config_path=config_path, base_dir=base_dir)
    return state.with_name(CHAT_LOG_FILENAME)


@contextlib.contextmanager
def _chat_log_file_lock(path):
    """다른 프로세스(TUI↔웹 서버)와 겹쳐 쓰지 않도록 잠금 파일에 배타 잠금을 건다."""
    lock_path = path.with_name(path.name + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock_path, "a+b")
    try:
        if os.name == "nt":
            try:
                import msvcrt  # noqa: PLC0415
                if fh.tell() == 0:
                    fh.write(b"\0")
                    fh.flush()
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
            except OSError:
                pass  # 잠금 실패 시에도 원자적 교체로 파일 손상은 막는다
        else:
            try:
                import fcntl  # noqa: PLC0415
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            except OSError:
                pass  # flock 미지원 파일시스템은 원자적 교체로 계속 진행
        yield
    finally:
        try:
            fh.close()
        except OSError:
            pass  # 잠금 해제는 파일 닫기로 충분하다


def _read_chat_entries(path):
    """JSONL 파일을 읽어 dict 항목만 돌려준다. 잘못된 줄은 건너뛴다."""
    try:
        with open(path, encoding="utf-8") as fh:
            raw_lines = fh.readlines()
    except FileNotFoundError:
        return []
    entries = []
    for raw in raw_lines:
        line = raw.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue  # 중간에 끊긴 기록·손상 줄은 무시한다
        if isinstance(item, dict) and (item.get("text") is not None or item.get("line") is not None):
            entries.append(item)
    return entries


def _write_chat_entries_atomic(path, entries):
    """전체 목록을 임시 파일에 쓰고 os.replace로 원자적 교체한다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        for entry in entries:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def chat_log_load(limit=None, config_path=None, base_dir=None):
    """최근 채팅 로그 항목( oldest→newest )을 돌려준다. limit=None이면 전체."""
    entries = _read_chat_entries(chat_log_path(config_path=config_path, base_dir=base_dir))
    normalized = [_normalize_chat_entry(e) for e in entries]
    if limit is not None:
        try:
            count = max(0, int(limit))
        except (TypeError, ValueError):
            count = CHAT_LOG_DISPLAY_LIMIT
        normalized = normalized[-count:] if count else []
    return normalized


def chat_log_lines(limit=None, config_path=None, base_dir=None):
    """화면 표시용 채팅 줄 목록. 최근 것부터가 아니라 시간순(오래된 줄 → 새 줄)."""
    return [e["line"] for e in chat_log_load(limit=limit, config_path=config_path, base_dir=base_dir)]


def chat_log_append(entries, config_path=None, base_dir=None):
    """채팅 줄(문자열 또는 항목 dict, 목록 가능)을 마스킹해 JSONL에 원자적으로 더한다."""
    if isinstance(entries, (str, dict)):
        items = [entries]
    else:
        items = list(entries or [])
    normalized = [_normalize_chat_entry(item) for item in items]
    if not normalized:
        return []
    path = chat_log_path(config_path=config_path, base_dir=base_dir)
    with _CHAT_LOG_THREAD_LOCK:
        with _chat_log_file_lock(path):
            existing = [_normalize_chat_entry(e) for e in _read_chat_entries(path)]
            existing.extend(normalized)
            if len(existing) > CHAT_LOG_MAX_ENTRIES:
                existing = existing[-CHAT_LOG_MAX_ENTRIES:]
            _write_chat_entries_atomic(path, existing)
    return normalized


def chat_log_append_line(line, config_path=None, base_dir=None):
    """표시줄 한 줄을 채팅 로그에 더한다(가장 흔한 진입점)."""
    return chat_log_append(line, config_path=config_path, base_dir=base_dir)
