# Reason Network 상태 공용 코어 — 로컬 `reason-network`/`reason` CLI 또는 로컬 MCP
# `list_team`만 호출한다. 원격 OAuth 엔드포인트와 1회용 회전형 `refresh_token`은
# 절대 호출하지 않는다(폴링이 토큰을 소진해 세션을 끊지 않게).
# TUI(tui.py)와 웹(monitor-server.py·web/tui_page.py)이 모두 이 모듈 하나를 쓴다.
# core.py가 모든 공개/비공개 이름을 그대로 재수출한다.
# silent-log-exception: 오류는 반환값(state/error)으로 돌려주고 print()를 쓰지 않는다
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from core_config import _error_summary

# 캐시 TTL 5초: core_refresh의 Reason 탭 갱신 주기(5초)와 맞춘다.
REASON_CACHE_SECONDS = 5.0
REASON_TIMEOUT_SECONDS = 5
CREATE_NO_WINDOW = 0x08000000  # Windows pythonw에서 콘솔 창을 띄우지 않는다
MAX_MEMBERS = 200

_NAME_KEYS = ("name", "agent", "device", "member", "session", "label", "id",
              "displayName", "display_name")
_STATUS_KEYS = ("status", "state", "presence")
_CARD_KEYS = ("members", "team", "devices", "agents", "sessions", "items",
              "data", "result", "structuredContent")
_HEADER_WORDS = {"name", "agent", "device", "member", "members", "team", "status",
                 "state", "tier", "unreachable", "online", "offline", "who",
                 "reason", "network", "type", "이름", "상태", "장비/에이전트"}
_BAD_STATUS = ("offline", "unreachable", "down", "error", "failed", "inactive",
               "disabled")
# 설명 문장의 첫 단어가 멤버 이름으로 잡히지 않게 거르는 흔한 문장 단어.
_STOP_NAMES = frozenset({
    "a", "an", "the", "no", "not", "none", "to", "for", "of", "in", "on", "at",
    "by", "with", "from", "and", "or", "if", "when", "all", "any", "use", "note",
    "notes", "see", "this", "that", "is", "are", "was", "were", "be", "can", "will",
    "would", "should", "you", "your", "it", "its", "as", "but", "so", "than", "then",
    "there", "these", "those", "they", "we", "our", "push", "pull", "away", "online",
    "offline", "idle", "busy", "tier", "status", "unreachable", "members", "member",
})
# 헤더 아래 공백 한 칸 표 행에서 이름 뒤에 올 수 있는 값 토큰(대시·숫자·상태·tier·key=value).
_VALUE_RE = re.compile(r"^(?:-{1,2}|n/?a|none|unknown)$", re.I)
_NUMBER_VALUE_RE = re.compile(r"^\d+(?:\.\d+)?[%smhdy]?$", re.I)
_KEYVAL_VALUE_RE = re.compile(r"^(?:unreachable|tier|status|state)\s*[=:]\s*\S+$", re.I)
_ROW_MARK_RE = re.compile(r"^\s*[●•*✓✔·>|]")

_KEYVAL_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_-]*)\s*[=:]\s*(\"[^\"]*\"|'[^']*'|[^\s,]+)")
_STATUS_RE = re.compile(
    r"\b(online|offline|active|inactive|idle|busy|away|connecting|connected|"
    r"disconnected|ok|down|unreachable|unknown)\b", re.I)
_TIER_RE = re.compile(r"\b(push|pull)\b", re.I)
_UNREACH_RE = re.compile(r"unreachable\s*[=:]?\s*(\d+)", re.I)


class ReasonError(Exception):
    """Reason 상태 조회·출력 해석 실패."""


def _core():
    """core 진입점(facade)을 호출 시점에 읽는다 — core.HERE 패치와 순환 import를 피한다."""
    import core  # noqa: PLC0415
    return core


# --- 로컬 바이너리 감지·명령 구성 ---
def _candidate_paths(home=None):
    base = Path(home) if home else Path.home()
    exe = ".exe" if os.name == "nt" else ""
    return {
        "cli": [base / ".local" / "bin" / f"reason{exe}",
                base / ".reason" / "bin" / f"reason{exe}"],
        "mcp": [base / ".reason" / "bin" / f"reason-network{exe}",
                base / ".local" / "bin" / f"reason-network{exe}"],
    }


def detect_reason_binaries(which=None, home=None):
    """로컬 Reason 실행 파일 경로를 찾는다. 반환: {"cli": 경로|None, "mcp": 경로|None}.

    cli는 `reason`(network who용), mcp는 `reason-network`(로컬 MCP stdio용)다.
    """
    lookup = which or shutil.which
    cands = _candidate_paths(home)

    def find(names, fallbacks):
        for name in names:
            try:
                found = lookup(name)
            except OSError:  # PATH 탐색 중 권한 오류 등은 미설치로 보고 다른 후보를 계속 본다
                found = None
            if found:
                return found
        for path in fallbacks:
            if path.is_file():
                return str(path)
        return None

    return {"cli": find(("reason",), cands["cli"]),
            "mcp": find(("reason-network",), cands["mcp"])}


def detect_reason_binary(which=None, home=None):
    """로컬 Reason 실행 파일 하나(없으면 None). mcp(reason-network) 우선."""
    bins = detect_reason_binaries(which=which, home=home)
    return bins.get("mcp") or bins.get("cli") or None


def build_command(binary, *args):
    """Reason 명령 argv를 만든다. 셸 문자열은 만들지 않는다(shell=False 전용)."""
    if not binary:
        raise ReasonError("Reason CLI가 설치되어 있지 않습니다.")
    return [str(binary)] + [str(a) for a in args]


def build_who_command(binary):
    """`reason network who` argv."""
    return build_command(binary, "network", "who")


def build_mcp_command(binary):
    """로컬 MCP stdio(`reason-network mcp`) argv."""
    return build_command(binary, "mcp")


def _run(argv, *, runner=None, timeout=REASON_TIMEOUT_SECONDS, input_text=None):
    run = runner or subprocess.run
    kwargs = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
        "shell": False,
    }
    if input_text is not None:
        kwargs["input"] = input_text
    if os.name == "nt":
        kwargs["creationflags"] = CREATE_NO_WINDOW  # 0x08000000 headless: 콘솔 창 없음
    return run(argv, **kwargs)


# --- 오류 문구 ---
def _friendly_error(text, returncode=None):
    """CLI/MCP 오류 출력을 사용자에게 친절한 상태 문구로 바꾼다."""
    raw = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    low = raw.lower()
    if any(k in low for k in ("not logged in", "login required", "unauthorized",
                              "unauthenticated", "http 401", " 401")):
        return "Reason Network에 로그인되어 있지 않습니다. `reason login`으로 로그인하세요."
    if any(k in low for k in ("invalid_grant", "refresh token", "refresh_token",
                              "token expired", "token has expired")):
        return "Reason 인증이 만료되었습니다. 로컬에서 `reason login`으로 다시 로그인하세요."
    if any(k in low for k in ("agent_network_offline", "network offline", "offline",
                              "econnrefused", "econnreset", "enotfound",
                              "getaddrinfo", "fetch failed", "network error",
                              "timed out", "timeout", "connection refused")):
        return "Reason Network에 연결할 수 없습니다. 장비가 오프라인이거나 네트워크가 끊겼습니다."
    if any(k in low for k in ("not in a network", "no network", "no network selected",
                              "not a member", "invite")):
        return "Reason Network에 가입되지 않았습니다. 초대 링크로 가입한 뒤 다시 확인하세요."
    if any(k in low for k in ("permission denied", "eacces", "access denied", "403")):
        return "Reason 명령을 실행할 권한이 없습니다. 로컬 계정과 실행 파일 권한을 확인하세요."
    for line in raw.split("\n"):
        line = line.strip()
        if not line or set(line) <= set("-─=~_ "):
            continue
        if line.lower().startswith(("error:", "reason:")):
            line = line.split(":", 1)[1].strip() or line
        return line[:240]
    if returncode is None:
        return "Reason 상태를 확인하지 못했습니다."
    return f"reason 명령 실행 실패 (exit {returncode})"


def _looks_empty(text):
    low = str(text or "").strip().lower()
    if not low:
        return True
    if low in ("[]", "{}", "-"):
        return True
    return any(k in low for k in ("no member", "no agent", "no device",
                                  "no session", "0 member", "empty"))


# --- 관대한 출력 파서(JSON·텍스트 모두) ---
def _clean_str(value, limit=64):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "online" if value else "offline"
    text = "".join(ch for ch in " ".join(str(value).split()) if ch.isprintable())
    return text[:limit]


def _to_int(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        match = re.search(r"\d+", str(value))
        return int(match.group(0)) if match else None


def _normalize_member(row):
    """list_team/who 항목 하나를 공통 표시 모양으로 정규화한다.

    확인된 필드(status·unreachable·tier)만 그대로 싣고, 없는 필드는 비워 둔다.
    """
    if not isinstance(row, dict):
        return None
    name = ""
    for key in _NAME_KEYS:
        val = row.get(key)
        if isinstance(val, (str, int, float)) and not isinstance(val, bool) and str(val).strip():
            name = _clean_str(val)
            break
    if not name or not any(ch.isalnum() for ch in name):
        return None
    status = ""
    for key in _STATUS_KEYS:
        val = row.get(key)
        if isinstance(val, bool):
            status = "online" if val else "offline"
            break
        if isinstance(val, str) and val.strip():
            status = _clean_str(val, 32)
            break
    online = None
    for key in ("online", "connected", "active"):
        if isinstance(row.get(key), bool):
            online = row[key]
            break
    tier = ""
    val = row.get("tier")
    if isinstance(val, str) and val.strip().lower() in ("push", "pull"):
        tier = val.strip().lower()
    unreachable = _to_int(row.get("unreachable"))
    if unreachable is None:
        unreachable = _to_int(row.get("unreachableCount"))
    return {"name": name, "status": status, "unreachable": unreachable,
            "tier": tier, "online": online}


def _extract_members(data, depth=0):
    if depth > 3:
        return []
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in _CARD_KEYS:
            val = data.get(key)
            if isinstance(val, (list, dict)):
                found = _extract_members(val, depth + 1)
                if found:
                    return found
        if any(k in data for k in _NAME_KEYS):
            return [data]
    return []


def _separator_line(text):
    """표 구분선(대시·파이프·상자 문자만 있는 줄)인지."""
    return not text or set(text) <= set("-─=~_ │|+•●*")


def _row_body(line):
    """줄 앞의 불릿·표 장식 문자를 떼고 본문만 남긴다."""
    return re.sub(r"^[\s●•*✓✔·>|\-]+", "", str(line or "").strip()).strip()


def _header_tokens(tokens):
    """열 머리글 토큰(구두점 제거) 목록."""
    words = [t.strip(":;|,()[]{}").lower() for t in tokens]
    return [w for w in words if w and not _separator_line(w)]


def _is_header_line(tokens):
    """머리글 줄: 모든 토큰이 머리글 낱말이고 2개 이상일 때만 인정한다."""
    words = _header_tokens(tokens)
    return len(words) >= 2 and all(w in _HEADER_WORDS for w in words)


def _line_cells(body):
    """표 한 줄을 열로 나눈다(파이프 표·탭·공백 2칸 이상 구분)."""
    text = str(body or "")
    if "|" in text:
        cells = [c.strip() for c in text.strip("|").split("|")]
        cells = [c for c in cells if c]
        if cells:
            return cells
    return [c.strip() for c in re.split(r"\t+| {2,}", text) if c.strip()]


def _is_value_token(token):
    """표 행의 이름 뒤 값 자리에 올 수 있는 토큰인지."""
    text = str(token or "").strip(",;()[]|")
    if not text:
        return False
    if _VALUE_RE.match(text) or _NUMBER_VALUE_RE.match(text) or _KEYVAL_VALUE_RE.match(text):
        return True
    return bool(_STATUS_RE.fullmatch(text) or _TIER_RE.fullmatch(text))


def _table_row_like(body, line, in_table):
    """구조화된 표 행 모양인지: key=value·파이프/다중 공백 열·불릿·(헤더 아래) 값 토큰 나열."""
    if _KEYVAL_RE.search(body):
        return True
    if len(_line_cells(body)) >= 2:
        return True
    if _ROW_MARK_RE.match(line):
        return True
    tokens = body.split()
    if in_table and len(tokens) >= 2:
        return all(_is_value_token(t) for t in tokens[1:])
    return False


def _parse_text_members(raw):
    lines = str(raw or "").split("\n")
    # 머리글이 있는 출력은 구조화된 표 섹션만 파싱한다. 설명 문장·푸터·머리글 줄을
    # 멤버로 오인하지 않도록, 머리글 밖의 줄은 표 행 모양일 때만 읽는다.
    has_header = any(
        _is_header_line(_row_body(line).split())
        for line in lines if _row_body(line) and not _separator_line(_row_body(line))
    )
    members = []
    in_table = False
    for raw_line in lines:
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped:
            in_table = False
            continue
        if _separator_line(stripped):
            continue
        body = _row_body(line)
        if not body:
            continue
        low = body.lower()
        if low in ("no members", "no members.", "no team members", "none") \
                or low.startswith("no members"):
            continue
        tokens = body.split()
        if _is_header_line(tokens):
            in_table = True
            continue
        if has_header and not in_table:
            continue  # 머리글 밖 설명 문장·푸터는 버린다
        row_like = _table_row_like(body, line, in_table or has_header)
        if has_header and in_table and not row_like:
            in_table = False
            continue
        if not has_header and not row_like:
            # 머리글 없는 목록은 한 토큰짜리 이름만 허용한다(여러 단어 설명 문장은 버린다).
            if len(tokens) != 1:
                continue
        row = {}
        for key, val in _KEYVAL_RE.findall(body):
            row.setdefault(key.lower(), val.strip("\"'"))
        name = ""
        for key in _NAME_KEYS:
            if row.get(key.lower()):
                name = str(row[key.lower()])
                break
        if not name:
            cols = _line_cells(body)
            candidate = cols[0] if len(cols) > 1 else tokens[0]
            candidate = candidate.strip("(),[]{}:;").strip()
            if candidate and not candidate.isdigit():
                name = candidate
        if not name:
            continue
        if name.lower() in _HEADER_WORDS and not row:
            continue
        if name.lower() in _STOP_NAMES and not row:
            continue
        rest = body.replace(name, "", 1)
        member_row = {"name": name}
        for key in _STATUS_KEYS:
            if row.get(key):
                member_row["status"] = row[key]
                break
        if not member_row.get("status"):
            match = _STATUS_RE.search(rest)
            if match:
                member_row["status"] = match.group(1).lower()
        if "tier" in row:
            member_row["tier"] = row["tier"]
        else:
            match = _TIER_RE.search(rest)
            if match:
                member_row["tier"] = match.group(1).lower()
        if "unreachable" in row:
            member_row["unreachable"] = row["unreachable"]
        else:
            match = _UNREACH_RE.search(body)
            if match:
                member_row["unreachable"] = match.group(1)
        for key in ("online", "connected", "active"):
            if key in row:
                member_row[key] = str(row[key]).lower() in ("1", "true", "yes", "online")
        member = _normalize_member(member_row)
        if member and all(member["name"] != m["name"] for m in members):
            members.append(member)
        if len(members) >= MAX_MEMBERS:
            break
    return members


def parse_reason_who(text):
    """`reason network who`/MCP `list_team` 출력을 정규화된 멤버 목록으로 바꾼다.

    JSON(목록·{members...}·{result...})과 일반 텍스트 표·한 줄 목록에 모두 대응한다.
    확인된 필드(status·unreachable·tier)만 읽고, 없는 값은 None/빈 문자열로 둔다.
    """
    raw = str(text or "").lstrip("\ufeff").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    if data is not None:
        if isinstance(data, dict) and data.get("isError"):
            raise ReasonError("Reason Network 오류: " + str(data)[:200])
        entries = _extract_members(data)
        if isinstance(data, dict) and isinstance(data.get("error"), str) and not entries:
            raise ReasonError(data["error"])
        members = []
        for entry in entries:
            if isinstance(entry, dict):
                member = _normalize_member(entry)
            elif isinstance(entry, str):
                member = _normalize_member({"name": entry})
            else:
                member = None
            if member and all(member["name"] != m["name"] for m in members):
                members.append(member)
            if len(members) >= MAX_MEMBERS:
                break
        return members
    return _parse_text_members(raw)


# --- 로컬 호출: CLI `reason network who` / 로컬 MCP `list_team` ---
def _result(ok, state, members=None, error="", source="", installed=True):
    return {"ok": bool(ok), "installed": bool(installed), "state": state,
            "members": list(members or []), "error": str(error), "message": str(error),
            "source": source, "loading": False}


def _mcp_request_lines(tool="list_team", arguments=None):
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                    "clientInfo": {"name": "silent-hub", "version": "0.1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": tool, "arguments": dict(arguments or {})}},
    ]
    return "\n".join(json.dumps(m, ensure_ascii=False) for m in messages) + "\n"


def _extract_mcp_tool_text(stdout):
    for line in str(stdout or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if data.get("id") != 2:
            continue
        if "error" in data:
            raise ReasonError(f"MCP 오류: {data['error']}")
        result = data.get("result") or {}
        parts = [item.get("text", "") for item in result.get("content", [])
                 if isinstance(item, dict) and item.get("type") == "text"]
        text = "\n".join(part for part in parts if part) or json.dumps(result)
        if result.get("isError"):
            raise ReasonError(f"list_team 실패: {text[:240]}")
        return text
    raise ReasonError("MCP 응답을 받지 못했습니다.")


def list_team_cli(binary=None, *, runner=None, which=None, home=None,
                  timeout=REASON_TIMEOUT_SECONDS):
    """로컬 `reason network who` 결과를 조회한다. 예외 대신 상태 dict를 돌려준다."""
    if not binary:
        binary = detect_reason_binaries(which=which, home=home).get("cli")
    if not binary:
        return _result(False, "missing", installed=False,
                       error="Reason CLI가 설치되어 있지 않습니다.")
    try:
        argv = build_who_command(binary)
    except ReasonError as exc:
        return _result(False, "missing", installed=False, error=str(exc))
    try:
        proc = _run(argv, runner=runner, timeout=timeout)
    except FileNotFoundError:
        return _result(False, "missing", installed=False,
                       error="Reason CLI가 설치되어 있지 않습니다.")
    except subprocess.TimeoutExpired:
        return _result(False, "timeout",
                       error="Reason Network 응답 시간이 초과되었습니다 (5초).")
    except OSError as exc:
        return _result(False, "error", error=f"Reason CLI를 실행할 수 없습니다: {exc}")
    out = getattr(proc, "stdout", "") or ""
    err = getattr(proc, "stderr", "") or ""
    code = getattr(proc, "returncode", 1)
    if code != 0:
        msg = _friendly_error(err or out, code)
        state = "offline" if "연결할 수 없" in msg else (
            "auth" if "로그인" in msg or "인증" in msg else "error")
        return _result(False, state, error=msg)
    try:
        members = parse_reason_who(out)
    except ReasonError as exc:
        return _result(False, "error", error=_friendly_error(str(exc)))
    if not members and not _looks_empty(out):
        return _result(False, "error", error="Reason Network 응답을 해석할 수 없습니다.")
    return _result(True, "ok", members=members, source="reason network who")


def list_team_mcp(binary=None, *, runner=None, which=None, home=None,
                  timeout=REASON_TIMEOUT_SECONDS):
    """로컬 MCP stdio `list_team`을 한 번 호출해 결과를 조회한다."""
    if not binary:
        binary = detect_reason_binaries(which=which, home=home).get("mcp")
    if not binary:
        return _result(False, "missing", installed=False,
                       error="Reason CLI가 설치되어 있지 않습니다.")
    try:
        argv = build_mcp_command(binary)
    except ReasonError as exc:
        return _result(False, "missing", installed=False, error=str(exc))
    try:
        proc = _run(argv, runner=runner, timeout=timeout,
                    input_text=_mcp_request_lines("list_team"))
    except FileNotFoundError:
        return _result(False, "missing", installed=False,
                       error="Reason CLI가 설치되어 있지 않습니다.")
    except subprocess.TimeoutExpired:
        return _result(False, "timeout",
                       error="Reason Network 응답 시간이 초과되었습니다 (5초).")
    except OSError as exc:
        return _result(False, "error", error=f"Reason CLI를 실행할 수 없습니다: {exc}")
    out = getattr(proc, "stdout", "") or ""
    err = getattr(proc, "stderr", "") or ""
    code = getattr(proc, "returncode", 1)
    if code != 0:
        msg = _friendly_error(err or out, code)
        state = "offline" if "연결할 수 없" in msg else (
            "auth" if "로그인" in msg or "인증" in msg else "error")
        return _result(False, state, error=msg)
    try:
        text = _extract_mcp_tool_text(out)
        members = parse_reason_who(text)
    except ReasonError as exc:
        return _result(False, "error", error=_friendly_error(str(exc)))
    if not members and not _looks_empty(text):
        return _result(False, "error", error="Reason Network 응답을 해석할 수 없습니다.")
    return _result(True, "ok", members=members, source="mcp list_team")


def list_team(binary=None, *, runner=None, which=None, home=None,
              timeout=REASON_TIMEOUT_SECONDS, source=None):
    """로컬 Reason Network 팀 상태를 조회한다.

    로컬 reason-network가 있으면 MCP list_team(확인된 status/unreachable/tier 포함)을
    먼저 시도하고, 없거나 실패하면 `reason network who`로 폴백한다. 원격 OAuth는 쓰지 않는다.
    """
    if binary:
        name = os.path.basename(str(binary)).lower()
        if source == "mcp" or (source is None and "reason-network" in name):
            return list_team_mcp(binary, runner=runner, timeout=timeout)
        return list_team_cli(binary, runner=runner, timeout=timeout)
    try:
        bins = detect_reason_binaries(which=which, home=home)
    except Exception as exc:
        return _result(False, "error", error=f"Reason 실행 파일 탐색 실패: {_error_summary(exc)}")
    errors = []
    if bins.get("mcp"):
        res = list_team_mcp(bins["mcp"], runner=runner, timeout=timeout)
        if res.get("ok"):
            return res
        errors.append(res)
    if bins.get("cli"):
        res = list_team_cli(bins["cli"], runner=runner, timeout=timeout)
        if res.get("ok"):
            return res
        errors.append(res)
    if not errors:
        return _result(False, "missing", installed=False,
                       error="Reason CLI(reason / reason-network)가 설치되어 있지 않습니다.")
    # 둘 다 실패하면 더 구체적인 오류(설치됨·상태 있음)를 우선 돌려준다
    informative = [err for err in errors if err.get("state") != "missing"]
    return (informative or errors)[0]


# --- TUI·웹 공용 캐시: 프레임 요청은 캐시만 읽고, 오래되면 배경에서 갱신한다 ---
_cache_lock = threading.Lock()
_team_cache = {"at": 0.0, "data": None, "refreshing": False}


def _copy_status(data):
    if not data:
        return {"ok": True, "installed": True, "state": "loading", "members": [],
                "error": "", "message": "Reason Network 상태를 확인하는 중...",
                "source": "", "loading": True}
    out = dict(data)
    out["members"] = [dict(m) for m in data.get("members") or []]
    out["loading"] = False
    return out


def _store_status(result):
    with _cache_lock:
        _team_cache["data"] = result
        _team_cache["at"] = time.monotonic()
        _team_cache["refreshing"] = False
        return _copy_status(result)


def cached_status(force=False, *, runner=None, which=None, home=None):
    """캐시된 Reason Network 상태. force=True면 지금 동기 조회, 아니면 오래됐을 때만 배경 갱신."""
    kw = {"runner": runner, "which": which, "home": home}
    if force:
        try:
            result = list_team(**kw)
        except Exception as exc:  # 상태 조회 실패는 화면에 오류로 보여 준다
            result = _result(False, "error", error=str(exc))
        return _store_status(result)
    now = time.monotonic()
    with _cache_lock:
        data = _team_cache["data"]
        stale = data is None or (now - _team_cache["at"] >= REASON_CACHE_SECONDS)
        spawn = stale and not _team_cache["refreshing"]
        if spawn:
            _team_cache["refreshing"] = True
        out = _copy_status(data)
    if spawn:
        def work():
            try:
                result = list_team(**kw)
            except Exception as exc:
                result = _result(False, "error", error=str(exc))
            _store_status(result)
        threading.Thread(target=work, daemon=True).start()
    return out


def refresh_async(*, runner=None, which=None, home=None):
    """Reason 상태를 배경에서 강제로 다시 조회한다. 이미 갱신 중이면 False."""
    with _cache_lock:
        if _team_cache["refreshing"]:
            return False
        _team_cache["refreshing"] = True
    kw = {"runner": runner, "which": which, "home": home}

    def work():
        try:
            result = list_team(**kw)
        except Exception as exc:
            result = _result(False, "error", error=str(exc))
        _store_status(result)

    threading.Thread(target=work, daemon=True).start()
    return True


def _reset_cache():
    """테스트용 캐시 초기화."""
    with _cache_lock:
        _team_cache.update({"at": 0.0, "data": None, "refreshing": False})
