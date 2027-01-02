# silent-hub 오류 표시 정본 — 오류 요약(비밀값 마스킹), 로그 기록, TUI 상태 표시가 같은 레코드를 읽는다.
# silent-log-exception: [core] 로그 줄·CLI --json 출력은 이 모듈의 계약된 출력이다
# Python standard library only. core.py가 공개 이름을 재수출한다.
#
# - record(): 마스킹한 한 줄 요약을 만들고 `[core] <source> failed: <요약>` stderr 로그를 남긴 뒤
#   프로세스 안 활성 오류 레지스트리에 source별로 기록한다(호출자는 반환된 요약을 상태 필드에 쓰거나 버린다).
# - clear(): 성공으로 해소된 source를 레지스트리와 공유 저장소에서 지운다.
# - status_errors(): TUI 상태 화면(build_status의 errors)이 읽는 단일 목록. 프로세스 안 레지스트리와
#   다른 프로세스(Windows 트레이·브리지 런처)가 쓴 공유 저장소(tmp/hub-errors.json)를 합친다.
# 공유 저장소 형식: { "<source>": {"source": "<source>", "error": "<마스킹 요약>", "at": <unix 초>} }
import json
import os
import sys
import threading
import time
from pathlib import Path

ERROR_TTL_SECONDS = 900.0   # clear되지 않은 오류를 상태에 보여 주는 최대 시간(초)
MAX_ERRORS = 30             # 상태 오류 목록 상한(오래된 항목부터 버린다)
SUMMARY_LIMIT = 240
SHARED_FILENAME = "hub-errors.json"
MAX_SHARED_BYTES = 200_000

_registry = {}
_lock = threading.Lock()


def _runtime_tmp_dir():
    # 추적 대상이 아닌 저장소 tmp/ (core_config._runtime_tmp_dir와 같은 위치)
    return Path(__file__).resolve().parents[2] / "tmp"


def shared_store_path():
    """다른 프로세스와 공유하는 오류 저장소 경로(tmp/hub-errors.json)."""
    override = os.environ.get("SILENT_HUB_ERRORS_FILE")
    if override:
        return Path(override)
    return _runtime_tmp_dir() / SHARED_FILENAME


def error_summary(exc, limit=SUMMARY_LIMIT):
    """오류를 로그·상태에 남길 짧은 비밀값 없는 요약 한 줄로 만든다."""
    if isinstance(exc, BaseException):
        text = f"{type(exc).__name__}: {exc}"
    else:
        text = str(exc or "")
    text = " ".join(text.split())
    from core_chat import mask_chat_secrets  # noqa: PLC0415
    text = mask_chat_secrets(text)
    return text[:limit]


def _remember(source, summary, at):
    entry = {"source": source, "error": summary, "at": float(at)}
    with _lock:
        _registry[source] = entry
        if len(_registry) > MAX_ERRORS:
            oldest = sorted(_registry.items(), key=lambda kv: kv[1]["at"])
            for key, _ in oldest[: len(_registry) - MAX_ERRORS]:
                _registry.pop(key, None)
    return entry


def record(source, exc=None, *, message=None, log=True, now=None):
    """오류 하나를 정본에 기록한다(마스킹 요약 → stderr 로그 → 상태 레지스트리).

    반환값은 요약 문자열이다. 로그 줄 형식은 `[core] <source> failed: <요약>` 하나만 쓴다.
    """
    src = str(source or "").strip() or "error"
    summary = error_summary(exc if exc is not None else message)
    with _lock:
        prev = _registry.get(src)
    # 같은 source·같은 요약이 이미 활성이면 로그 줄을 반복해 쓰지 않는다(기록 시각만 갱신).
    if log and not (prev and prev.get("error") == summary):
        print(f"[core] {src} failed: {summary}", file=sys.stderr)
    at = time.time() if now is None else now
    _remember(src, summary, at)
    return summary


def _valid_entry(key, value, now, max_age):
    if not isinstance(value, dict):
        return None
    src = str(value.get("source") or key or "").strip()
    error = str(value.get("error") or "").strip()
    if not src or not error:
        return None
    try:
        at = float(value.get("at"))
    except (TypeError, ValueError):
        return None
    if max_age is not None and now - at > max_age:
        return None
    # 다른 프로세스(PS)가 쓴 요약이라도 표시 전에 Python 정본 규칙으로 다시 마스킹한다(방어 심층화).
    summary = error_summary(error)
    if not summary:
        return None
    return {"source": src, "error": summary, "at": at}


def load_shared(now=None, max_age=None):
    """공유 저장소(tmp/hub-errors.json)의 오류를 source→레코드 dict로 읽는다."""
    path = shared_store_path()
    try:
        if path.stat().st_size > MAX_SHARED_BYTES:
            return {}
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # 파일 없음·손상은 공유 오류 없음으로 본다(상태 표시를 막지 않는다)
        return {}
    if not isinstance(raw, dict):
        return {}
    now = time.time() if now is None else float(now)
    out = {}
    for key, value in raw.items():
        entry = _valid_entry(key, value, now, max_age)
        if entry:
            out[entry["source"]] = entry
    return out


def save_shared(errors):
    """공유 저장소를 원자적으로 쓴다. 실패해도 예외를 올리지 않고 로그만 남긴다."""
    path = shared_store_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(errors, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)
        return True
    except OSError as exc:
        print(f"[core] error store write failed: {error_summary(exc)}", file=sys.stderr)
        return False


def record_shared(source, exc=None, *, message=None, log=False, now=None):
    """공유 저장소에 오류를 기록한다(다른 프로세스가 쓴 항목은 유지)."""
    src = str(source or "").strip() or "error"
    summary = error_summary(exc if exc is not None else message)
    at = time.time() if now is None else float(now)
    if log:
        print(f"[core] {src} failed: {summary}", file=sys.stderr)
    current = load_shared(now=at, max_age=ERROR_TTL_SECONDS)
    current[src] = {"source": src, "error": summary, "at": at}
    if len(current) > MAX_ERRORS:
        ordered = sorted(current.values(), key=lambda e: e["at"])
        for entry in ordered[: len(current) - MAX_ERRORS]:
            current.pop(entry["source"], None)
    save_shared(current)
    return summary


def clear(source, *, shared=True):
    """성공으로 해소된 source를 레지스트리와 공유 저장소에서 지운다."""
    src = str(source or "").strip()
    if not src:
        return
    with _lock:
        _registry.pop(src, None)
    if not shared:
        return
    current = load_shared()
    if src in current:
        current.pop(src, None)
        save_shared(current)


def status_errors(now=None, max_age=ERROR_TTL_SECONDS, include_shared=True):
    """TUI 상태 화면에 보여 줄 활성 오류 목록 [{source, error}] (오래된 것부터).

    프로세스 안 레지스트리(record)와 공유 저장소(다른 프로세스 기록)를 합치고,
    같은 source는 프로세스 안 레코드가 이긴다. max_age가 지난 항목은 뺀다.
    """
    now = time.time() if now is None else float(now)
    merged = {}
    if include_shared:
        merged.update(load_shared(now=now, max_age=max_age))
    with _lock:
        local = [dict(entry) for entry in _registry.values()]
    for entry in local:
        if max_age is not None and now - float(entry.get("at", 0.0)) > max_age:
            continue
        merged[entry["source"]] = entry
    ordered = sorted(merged.values(), key=lambda e: (float(e.get("at", 0.0)), str(e.get("source"))))
    return [{"source": e["source"], "error": e["error"]} for e in ordered[-MAX_ERRORS:]]


def reset():
    """테스트용: 프로세스 안 레지스트리를 비운다."""
    with _lock:
        _registry.clear()


if __name__ == "__main__":
    # 수동 확인용: `python core_errors.py [--json]`은 현재 활성 오류를 출력한다.
    import argparse  # noqa: PLC0415

    parser = argparse.ArgumentParser(description="silent-hub 활성 오류 목록 출력")
    parser.add_argument("--json", action="store_true", help="JSON으로 출력")
    args = parser.parse_args()
    items = status_errors()
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
    else:
        for item in items:
            print(f"{item['source']}: {item['error']}")
