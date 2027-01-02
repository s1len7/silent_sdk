# Reason Network 상태 공용 코어 — 로컬 `reason-network`/`reason` CLI 또는 로컬 MCP
# `list_team`만 호출한다. 원격 OAuth 엔드포인트와 1회용 회전형 `refresh_token`은
# 절대 호출하지 않는다(폴링이 토큰을 소진해 세션을 끊지 않게).
# TUI(tui.py)와 웹(monitor-server.py·web/tui_page.py)이 모두 이 모듈 하나를 쓴다.
# core.py가 모든 공개/비공개 이름을 그대로 재수출한다.
# silent-log-exception: 오류는 반환값(state/error)으로 돌려주고 print()를 쓰지 않는다
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from core_chat import mask_chat_secrets
from core_config import _error_summary

# 캐시 TTL 5초: core_refresh의 Reason 탭 갱신 주기(5초)와 맞춘다.
REASON_CACHE_SECONDS = 5.0
REASON_TIMEOUT_SECONDS = 5
CREATE_NO_WINDOW = 0x08000000  # Windows pythonw에서 콘솔 창을 띄우지 않는다
MAX_MEMBERS = 200

_NAME_KEYS = ("name", "address", "agent", "device", "member", "session", "label", "id",
              "displayName", "display_name")
_DEVICE_KEYS = ("machine", "device", "host", "hostname", "computer", "node",
                "deviceName", "device_name")
_AGENT_KEYS = ("agent", "tool", "runtime", "harness", "client", "agentKind",
               "agent_kind", "kind")
_STATUS_KEYS = ("status", "state", "presence")
_CARD_KEYS = ("sessions", "members", "team", "devices", "agents", "items",
              "data", "result", "structuredContent")
_HEADER_WORDS = {"name", "address", "person", "agent", "tool", "runtime", "harness",
                 "device", "machine", "host", "hostname", "computer", "node",
                 "member", "members", "team", "status", "state", "tier", "unreachable",
                 "online", "offline", "who", "reason", "network", "type", "repo",
                 "branch", "doing", "이름", "상태", "장비/에이전트", "장비", "에이전트"}
# 표 머리글 낱말 → 정규화 멤버 필드 이름
_HEADER_FIELDS = {
    "name": "name", "이름": "name", "address": "address", "person": "person",
    "agent": "agent", "tool": "agent", "runtime": "agent", "harness": "agent",
    "에이전트": "agent", "device": "device", "machine": "device", "host": "device",
    "hostname": "device", "computer": "device", "장비": "device",
    "status": "status", "상태": "status", "state": "status", "unreachable": "unreachable",
    "tier": "tier", "repo": "repo", "branch": "branch", "doing": "doing",
    "장비/에이전트": "name",
}
_BAD_STATUS = ("offline", "unreachable", "down", "error", "failed", "inactive",
               "disabled")
# 설명 문장의 첫 단어가 멤버 이름으로 잡히지 않게 거르는 흔한 문장 단어.
_STOP_NAMES = frozenset({
    "a", "an", "the", "no", "not", "none", "to", "for", "of", "in", "on", "at",
    "by", "with", "from", "and", "or", "if", "when", "all", "any", "use", "note",
    "notes", "see", "this", "that", "is", "are", "was", "were", "be", "can", "will",
    "would", "should", "you", "your", "it", "its", "as", "but", "so", "than", "then",
    "there", "these", "those", "they", "we", "our", "push", "pull", "turn", "away",
    "online", "offline", "idle", "busy", "live", "tier", "status", "unreachable", "ok",
    "down", "active", "inactive", "members", "member",
})
# 헤더 아래 공백 한 칸 표 행에서 이름 뒤에 올 수 있는 값 토큰(대시·숫자·상태·tier·key=value).
_VALUE_RE = re.compile(r"^(?:-{1,2}|n/?a|none|unknown)$", re.I)
_NUMBER_VALUE_RE = re.compile(r"^\d+(?:\.\d+)?[%smhdy]?$", re.I)
_KEYVAL_VALUE_RE = re.compile(r"^(?:unreachable|tier|status|state)\s*[=:]\s*\S+$", re.I)
_ROW_MARK_RE = re.compile(r"^\s*[●•*✓✔·>|]")

# Reason directory 텍스트(`reason network who`·MCP list_team)의 장비 머리줄과 세션 행.
_MACHINE_HEADER_RE = re.compile(
    r"^(?:[●○]\s*)?(?P<person>[^\s·]+)\s+·\s+(?P<machine>[^\s·]+)\s+·\s+(?P<link>.+)$")
_TEAM_LINE_RE = re.compile(
    r"^team\s+(?P<team>.+?)\s+·\s+you are (?P<person>[^\s·]+) on (?P<machine>[^\s·]+)\s*$")
_RAW_ANNOTATION_RE = re.compile(r"\s*·\s*(?:(?P<unread>\d+)\s+unread|←\s*you)\s*$", re.I)
_DIR_STATUS_WORDS = frozenset({
    "online", "offline", "active", "inactive", "idle", "busy", "away", "connecting",
    "connected", "disconnected", "ok", "down", "unreachable", "unknown", "live",
})
_DIR_TIER_WORDS = frozenset({"push", "turn", "pull", "none", "-"})
# 원본 필드에서 비밀값으로 가릴 키 낱말과 문자열 값 패턴.
_SECRET_KEY_WORDS = frozenset({
    "token", "tokens", "secret", "secrets", "password", "passwd", "pwd", "passphrase",
    "authorization", "auth", "cookie", "cookies", "credential", "credentials", "bearer",
    "signature", "apikey",
})
_SECRET_VALUE_PATTERNS = (
    re.compile(r"\b(?:reason|ara)_[A-Za-z0-9_-]{8,}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
)
_RAW_MAX_DEPTH = 6

_KEYVAL_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_-]*)\s*[=:]\s*(\"[^\"]*\"|'[^']*'|[^\s,]+)")
_STATUS_RE = re.compile(
    r"\b(online|offline|active|inactive|idle|busy|away|connecting|connected|"
    r"disconnected|ok|down|unreachable|unknown|live)\b", re.I)
_TIER_RE = re.compile(r"\b(push|turn|pull)\b", re.I)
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
    """`reason network who --json` argv. 구조화 JSON 출력을 우선한다."""
    return build_command(binary, "network", "who", "--json")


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
                                  "no session", "no team", "0 member", "empty"))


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


def _is_secret_key(key):
    """키 이름이 비밀값(토큰·키·비밀번호·인증 헤더 등)을 뜻하는지."""
    words = [w.lower() for w in re.findall(r"[A-Z]?[a-z]+|[0-9]+", str(key or ""))]
    if not words:
        words = re.split(r"[^a-z0-9]+", str(key or "").lower())
    if any(w in _SECRET_KEY_WORDS for w in words):
        return True
    # `api_key`·`sessionKey` 같은 키 이름. `public_key`·`key_name`은 비밀이 아니다.
    if "key" in words and "public" not in words and "name" not in words:
        return True
    return False


def _mask_raw_text(text):
    """문자열 값 안에 섞여 들어온 토큰·인증 헤더·API 키·JWT를 가린다."""
    out = mask_chat_secrets(str(text if text is not None else ""))
    for pattern in _SECRET_VALUE_PATTERNS:
        out = pattern.sub("***", out)
    return out


def _sanitize_raw(value, depth=0):
    """상위 응답의 원본 필드를 비밀값만 가려 재귀적으로 보존한다."""
    if depth > _RAW_MAX_DEPTH:
        return _clean_str(_mask_raw_text(value), 240)
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            name = str(key)
            if _is_secret_key(name) and item not in (None, ""):
                out[name] = "***"
            else:
                out[name] = _sanitize_raw(item, depth + 1)
        return out
    if isinstance(value, (list, tuple)):
        return [_sanitize_raw(item, depth + 1) for item in value]
    if isinstance(value, str):
        return _mask_raw_text(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _mask_raw_text(str(value))


def _first_value(row, keys, limit=64):
    for key in keys:
        val = row.get(key)
        if isinstance(val, bool):
            continue
        if isinstance(val, (str, int, float)) and str(val).strip():
            return _clean_str(val, limit)
    return ""


def _normalize_member(row):
    """list_team/who 항목 하나를 공통 표시 모양으로 정규화한다.

    대표 필드(name·device·agent·status·unreachable·tier·online)는 정규화하고,
    비밀값을 가린 원본 필드 전체는 `raw`에 그대로 보존한다. 없는 필드는 지어내지 않는다.
    """
    if not isinstance(row, dict):
        return None
    name = _first_value(row, _NAME_KEYS)
    if not name or not any(ch.isalnum() for ch in name):
        return None
    device = _first_value(row, _DEVICE_KEYS, 48)
    agent = _first_value(row, _AGENT_KEYS, 48)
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
    if isinstance(val, str) and val.strip():
        low = val.strip().lower()
        if low in ("push", "turn", "pull"):
            tier = low
        elif low not in ("none", "null", "-"):
            tier = _clean_str(low, 16)
    unreachable = _to_int(row.get("unreachable"))
    if unreachable is None:
        unreachable = _to_int(row.get("unreachableCount"))
    return {"name": name, "device": device, "agent": agent, "status": status,
            "unreachable": unreachable, "tier": tier, "online": online,
            "raw": _sanitize_raw(row)}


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


def _plausible_name(name, explicit=False):
    """멤버 이름 후보가 설명 문장·상태/tier 토큰이 아닌지 판별한다."""
    cleaned = str(name or "").strip()
    if not cleaned or not any(ch.isalnum() for ch in cleaned):
        return False
    base = cleaned.strip(".,;:!?()[]{}\"'").lower()
    if not base or base.isdigit():
        return False
    if not explicit:
        if base in _HEADER_WORDS or base in _STOP_NAMES:
            return False
        if _STATUS_RE.fullmatch(base) or _TIER_RE.fullmatch(base):
            return False
        if base in ("-", "--", "+"):
            return False
    return True


def _member_identity(member):
    raw = member.get("raw") if isinstance(member.get("raw"), dict) else {}
    return (member.get("name", ""), str(raw.get("address") or ""),
            str(member.get("device") or ""))


def _append_member(members, member):
    if not member:
        return member
    identity = _member_identity(member)
    if all(_member_identity(existing) != identity for existing in members):
        members.append(member)
    return member


def _strip_directory_annotations(text):
    """행 끝의 ` · 2 unread` / ` · ← you` 표시를 떼고 값을 돌려준다."""
    unread = None
    is_me = None
    out = str(text or "").rstrip()
    for _ in range(4):
        match = _RAW_ANNOTATION_RE.search(out)
        if not match:
            break
        if match.group("unread") is not None:
            unread = int(match.group("unread"))
        else:
            is_me = True
        out = out[:match.start()].rstrip()
    return out, unread, is_me


def _parse_directory_row(stripped, machine):
    """Reason directory 텍스트의 들여쓴 세션 행 하나를 멤버 row로 바꾼다."""
    body, unread, is_me = _strip_directory_annotations(stripped)
    cells = [c.strip() for c in re.split(r" {2,}|\t+", body) if c.strip()]
    if len(cells) < 4:
        return None
    name = cells[0]
    agent = cells[1]
    status_text = cells[2]
    if len(cells) == 4:
        place = ""
        tier_text = cells[3]
    else:
        place = cells[-2]
        tier_text = cells[-1]
    if not _plausible_name(name) or not _plausible_name(agent):
        return None
    status_match = re.match(r"^(up|[a-z]+)(?:\s+(\S+))?$", status_text.strip(), re.I)
    if not status_match:
        return None
    word = status_match.group(1).lower()
    if word == "up":
        status_word = "live"
    elif word in _DIR_STATUS_WORDS:
        status_word = word
    else:
        return None
    tier_low = tier_text.strip().lower()
    if tier_low in ("none", "-"):
        tier_value = ""
    elif tier_low in ("push", "turn", "pull"):
        tier_value = tier_low
    elif tier_low == "not on reason network" or tier_low.startswith("after tool"):
        tier_value = ""
    else:
        return None
    row = {"name": name, "agent": agent, "status": status_word, "tier": tier_value}
    if machine:
        row["machine"] = machine
    if place:
        row["place"] = place
    if status_text.strip() != status_word:
        row["status_text"] = status_text.strip()
    if tier_text.strip() and tier_text.strip() != tier_value:
        row["tier_text"] = tier_text.strip()
    if unread is not None:
        row["unread"] = unread
    if is_me:
        row["is_me"] = True
    return row


def _attach_doing(member, doing):
    raw = member.get("raw") if isinstance(member, dict) else None
    if isinstance(raw, dict) and doing:
        raw["doing"] = _mask_raw_text(doing)


def _parse_directory_text(lines):
    """`reason network who`/MCP list_team directory 텍스트에서 세션 행만 읽는다.

    장비 머리줄(`person · machine · link`)에서 장비 이름을 얻고, 들여쓴 세션 행만
    멤버로 읽는다. `no sessions:`, `+ N idle...`, `push = ...` 같은 안내·범례 줄은 버린다.
    """
    members = []
    machine = ""
    last = None
    for raw_line in lines:
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped or _separator_line(stripped):
            continue
        if last is not None:
            if stripped.startswith("doing:"):
                _attach_doing(last, stripped[6:].strip())
                continue
            if stripped.startswith("↳"):
                _attach_doing(last, stripped[1:].strip())
                continue
        low = stripped.lower()
        if not line.startswith(" "):
            last = None
            if low.startswith(("team ", "no sessions", "to invite", "push", "turn", "+ ", "!")):
                continue
            match = _MACHINE_HEADER_RE.match(stripped)
            if match:
                machine = _clean_str(match.group("machine"), 48)
            continue
        if low.startswith(("+", "no sessions", "to invite", "push", "turn", "doing:", "↳", "!")):
            last = None
            continue
        row = _parse_directory_row(stripped, machine)
        if not row:
            last = None
            continue
        member = _normalize_member(row)
        _append_member(members, member)
        last = member
        if len(members) >= MAX_MEMBERS:
            break
    return members


def _parse_header_table(lines, has_header):
    """머리글 표·key=value·파이프 표 행을 읽는다. 설명 문장과 `no`/`push` 푸터는 버린다."""
    members = []
    in_table = False
    header_words = None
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
            header_words = _header_tokens(tokens)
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
        cols = _line_cells(body)
        if header_words and len(cols) >= 2 and len(cols) == len(header_words):
            for word, cell in zip(header_words, cols):
                field = _HEADER_FIELDS.get(word)
                if field and cell and cell not in ("-", "--"):
                    row.setdefault(field, cell)
        name = ""
        for key in _NAME_KEYS:
            if row.get(key.lower()):
                name = str(row[key.lower()])
                break
        explicit_name = bool(name)
        if not name:
            candidate = cols[0] if len(cols) > 1 else tokens[0]
            candidate = candidate.strip("(),[]{}:;.,!?").strip()
            if candidate and not candidate.isdigit():
                name = candidate
        if not name:
            continue
        if not _plausible_name(name, explicit=explicit_name):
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
        for key in ("device", "agent", "address", "repo", "branch", "doing",
                    "status_text", "tier_text"):
            if row.get(key):
                member_row[key] = row[key]
        member = _normalize_member(member_row)
        _append_member(members, member)
        if len(members) >= MAX_MEMBERS:
            break
    return members


def _parse_headerless_list(lines):
    """머리글 없는 한 줄 이름 목록. 한 토큰짜리만, `no`/`push` 같은 푸터 토큰은 거른다."""
    members = []
    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped or _separator_line(stripped):
            continue
        body = _row_body(raw_line)
        if not body:
            continue
        tokens = body.split()
        if len(tokens) != 1:
            continue
        candidate = tokens[0].strip("(),[]{}:;.,!?\"'").strip()
        if not _plausible_name(candidate):
            continue
        _append_member(members, _normalize_member({"name": candidate}))
        if len(members) >= MAX_MEMBERS:
            break
    return members


def _parse_text_members(raw):
    lines = str(raw or "").split("\n")
    # 머리글이 있는 출력은 구조화된 표 섹션만 파싱한다. 설명 문장·푸터·머리글 줄을
    # 멤버로 오인하지 않도록, 머리글 밖의 줄은 표 행 모양일 때만 읽는다.
    has_header = any(
        _is_header_line(_row_body(line).split())
        for line in lines if _row_body(line) and not _separator_line(_row_body(line))
    )
    if has_header:
        return _parse_header_table(lines, True)
    members = _parse_directory_text(lines)
    if members:
        return members
    return _parse_headerless_list(lines)


def _parse_text_meta(raw):
    """텍스트 출력의 머리글(`team ... · you are P on M`)과 경고 줄을 보존한다."""
    meta = {}
    for line in str(raw or "").split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        match = _TEAM_LINE_RE.match(stripped)
        if match:
            meta["team"] = _clean_str(match.group("team"), 120)
            meta["person"] = _clean_str(match.group("person"), 64)
            meta["machine"] = _clean_str(match.group("machine"), 64)
            continue
        if stripped.startswith("! ") and "config_warning" not in meta:
            meta["config_warning"] = _mask_raw_text(stripped[2:].strip())[:240]
    return meta


def _members_from_entries(entries):
    members = []
    for entry in entries:
        if isinstance(entry, dict):
            member = _normalize_member(entry)
        elif isinstance(entry, str):
            member = _normalize_member({"name": entry})
        else:
            member = None
        _append_member(members, member)
        if len(members) >= MAX_MEMBERS:
            break
    return members


def _json_payload(data, depth=0):
    if isinstance(data, dict) and data.get("isError"):
        raise ReasonError("Reason Network 오류: " + str(data)[:200])
    entries = _extract_members(data)
    if isinstance(data, dict) and isinstance(data.get("error"), str) and not entries:
        raise ReasonError(data["error"])
    members = _members_from_entries(entries)
    meta = {}
    if isinstance(data, dict):
        for key, val in data.items():
            if isinstance(val, (list, dict)) and (key in _CARD_KEYS or val is entries):
                continue
            meta[str(key)] = _sanitize_raw(val)
    if not meta and not members and depth < 3 and isinstance(data, dict) and len(data) == 1:
        inner = next(iter(data.values()))
        if isinstance(inner, dict):
            inner_members, inner_meta = _json_payload(inner, depth + 1)
            if inner_members or inner_meta:
                return inner_members, inner_meta
    if not meta and depth < 3 and isinstance(data, dict):
        for key, val in data.items():
            if key in _CARD_KEYS and isinstance(val, dict):
                _, inner_meta = _json_payload(val, depth + 1)
                if inner_meta:
                    meta = inner_meta
                    break
    return members, meta


def parse_reason_payload(text):
    """Reason 응답을 멤버 목록과 최상위 메타데이터로 해석한다.

    반환: {"members": [...], "meta": {...}, "structured": bool}.
    구조화 JSON을 우선하고, 실패할 때만 이유 텍스트(directory·표·한 줄 목록)를 읽는다.
    각 멤버는 비밀값을 가린 원본 필드 전체를 `raw`에 보존한다.
    """
    raw = str(text or "").lstrip("\ufeff").strip()
    if not raw:
        return {"members": [], "meta": {}, "structured": False}
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    if isinstance(data, (list, dict)):
        members, meta = _json_payload(data)
        return {"members": members, "meta": meta, "structured": True}
    return {"members": _parse_text_members(raw), "meta": _parse_text_meta(raw),
            "structured": False}


def parse_reason_who(text):
    """`reason network who --json`/MCP `list_team` 출력을 정규화된 멤버 목록으로 바꾼다.

    JSON(목록·{sessions...}·{members...}·{result...})을 우선하고, 일반 텍스트
    directory·표·한 줄 목록에도 대응한다. 대표 필드와 함께 비밀값을 가린 원본 필드를
    `raw`에 보존하며, 없는 값은 None/빈 문자열로 둔다.
    """
    return parse_reason_payload(text)["members"]


# --- 로컬 호출: CLI `reason network who` / 로컬 MCP `list_team` ---
def _result(ok, state, members=None, error="", source="", installed=True, meta=None):
    return {"ok": bool(ok), "installed": bool(installed), "state": state,
            "members": list(members or []), "error": str(error), "message": str(error),
            "source": source, "loading": False, "meta": dict(meta or {})}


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
        payload = parse_reason_payload(out)
    except ReasonError as exc:
        return _result(False, "error", error=_friendly_error(str(exc)))
    members = payload["members"]
    if not members and not payload.get("structured") and not _looks_empty(out):
        return _result(False, "error", error="Reason Network 응답을 해석할 수 없습니다.")
    return _result(True, "ok", members=members, source="reason network who",
                   meta=payload.get("meta"))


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
        payload = parse_reason_payload(text)
    except ReasonError as exc:
        return _result(False, "error", error=_friendly_error(str(exc)))
    members = payload["members"]
    if not members and not payload.get("structured") and not _looks_empty(text):
        return _result(False, "error", error="Reason Network 응답을 해석할 수 없습니다.")
    return _result(True, "ok", members=members, source="mcp list_team",
                   meta=payload.get("meta"))


def list_team(binary=None, *, runner=None, which=None, home=None,
              timeout=REASON_TIMEOUT_SECONDS, source=None):
    """로컬 Reason Network 팀 상태를 조회한다.

    구조화 JSON을 내는 `reason network who --json`을 먼저 시도하고, 없거나 실패하면
    로컬 MCP `list_team`으로 폴백한다. 원격 OAuth는 쓰지 않는다.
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
    if bins.get("cli"):
        res = list_team_cli(bins["cli"], runner=runner, timeout=timeout)
        if res.get("ok"):
            return res
        errors.append(res)
    if bins.get("mcp"):
        res = list_team_mcp(bins["mcp"], runner=runner, timeout=timeout)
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
                "source": "", "loading": True, "meta": {}}
    out = dict(data)
    out["members"] = [copy.deepcopy(m) for m in data.get("members") or []]
    out["meta"] = copy.deepcopy(data.get("meta") or {})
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
