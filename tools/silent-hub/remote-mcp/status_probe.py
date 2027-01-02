#!/usr/bin/env python3
# silent-log-exception: remote-mcp 상태 프로브 CLI가 결과 JSON 한 줄을 표준 출력으로 내보낸다
"""remote-mcp 경량 상태 프로브.

허용 목록(remote-mcp config.json)에서 부르는 읽기 전용 상태 조회 6개를 한 파일에 모은다.
- batch-status: silent-hub·webhook(:8788)·git·muse-cli·tailscale 5개 핵심 상태 일괄
- hub-status: silent-hub 실행 여부 + tmp/logs 최근 에러 로그 마지막 20줄(비밀값 마스킹)
- webhook-status: :8788 safe_pull_receiver 헬스 + 마지막 pull(reflog)·fetch(FETCH_HEAD) 시각
- git-log-short: 최신 커밋 8줄 요약
- tailscale-status: 장비별 온라인 여부·Tailscale IPv4 요약(노드 키·DNS 이름은 내보내지 않음)
- ports-check: 핵심 로컬 포트 열림/닫힘

결과는 항상 한 줄 JSON으로 stdout에 쓴다(ok=false면 exit 1). 조회·소켓 연결 외의 동작은 하지 않는다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable
from urllib import error as urlerror
from urllib import request as urlrequest

REPO_ROOT_DEFAULT = Path(__file__).resolve().parents[3]

# config/ports.md 정본의 desktop·공용(tools) 핵심 로컬 포트.
# silent-hub 모니터 포트는 하드코딩하지 않고 tray-config.json의 monitorPort를 읽는다(monitor_port()).
WEBHOOK_PORT = 8788         # tools/silent-hub/safe_pull_receiver.py
REMOTE_MCP_PORT = 8790      # tools/silent-hub/remote-mcp/config.json
AGENT_BRIDGE_PORT = 14674   # tools/silent-hub/agent-bridge/middleware.py
TRAY_CONFIG_REL = Path("tools") / "silent-hub" / "tray-config.json"

PORT_CONNECT_TIMEOUT_SECONDS = 0.5
HTTP_TIMEOUT_SECONDS = 2.0
GIT_TIMEOUT_SECONDS = 5.0
TAILSCALE_TIMEOUT_SECONDS = 3.0
MUSE_CLI_TIMEOUT_SECONDS = 8.0

HUB_ERROR_LINES = 20
HUB_ERROR_LINE_MAX_CHARS = 300
HUB_LOG_TAIL_BYTES = 8192
HUB_LOG_MAX_FILES = 16

GIT_LOG_COUNT = 8
GIT_LINE_MAX_CHARS = 160
GIT_MESSAGE_MAX_CHARS = 200

_LEVEL_ERROR_RE = re.compile(r'(?:^|\s)level=(?:"error"|error)(?:\s|$)')
_LOG_TS_RE = re.compile(r'^ts=(?:"([^"]+)"|(\S+))')
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# 이름 없는 긴 토큰(32자 이상 영숫자·_-)도 비밀값으로 보고 가린다.
_LONG_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9_\-]{32,}(?![A-Za-z0-9])")
_PULL_REFLOG_RE = re.compile(r"^pull\b", re.IGNORECASE)


def _iso_now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _iso_from_epoch(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


def _short(value: Any, limit: int = GIT_MESSAGE_MAX_CHARS) -> str:
    text = _CONTROL_RE.sub(" ", str(value if value is not None else "")).strip()
    if limit <= 0 or len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def run_command(argv: list[str], *, cwd: str | None = None, timeout: float = GIT_TIMEOUT_SECONDS):
    """하위 프로세스를 셸 없이 실행한다(Windows에서는 콘솔 창 없이)."""
    kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
        "check": False,
    }
    if cwd is not None:
        kwargs["cwd"] = cwd
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return subprocess.run(argv, **kwargs)


def _run_quiet(runner, argv: list[str], *, cwd: str | None = None, timeout: float = GIT_TIMEOUT_SECONDS):
    """실행 실패·타임아웃이면 None. 호출자는 '조회 불가'로 보고한다."""
    try:
        return runner(argv, cwd=cwd, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None


def is_port_open(port: int, host: str = "127.0.0.1", timeout: float = PORT_CONNECT_TIMEOUT_SECONDS) -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


# --- 비밀값 마스킹(공용 core_chat.mask_chat_secrets + 긴 토큰 규칙) ---

def _fallback_mask(text: str) -> str:
    text = re.sub(r"(?i)(\bBearer\s+)([A-Za-z0-9._~+/=-]{4,})", r"\1***", text)
    text = re.sub(
        r"(?i)(\b(?:token|secret|password|passwd|pwd|api[_-]?key|authorization)\b[\"']?\s*[=:]\s*[\"']?)([^\"'\s&,;]+)",
        r"\1***",
        text,
    )
    return _LONG_TOKEN_RE.sub("***", text)


def _load_core_masker() -> Callable[[str], str] | None:
    path = Path(__file__).resolve().parents[1] / "core_chat.py"
    try:
        spec = importlib.util.spec_from_file_location("remote_mcp_status_probe_core_chat", path)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        masker = getattr(module, "mask_chat_secrets", None)
        return masker if callable(masker) else None
    except Exception:  # 공용 모듈을 못 읽어도 내장 규칙으로 마스킹을 계속한다
        return None


_MASKER: Callable[[str], str] | None = None


def mask_secrets(text: str) -> str:
    """로그 줄에서 토큰·비밀번호·긴 랜덤 문자열을 ***로 가린다."""
    global _MASKER
    if _MASKER is None:
        _MASKER = _load_core_masker() or _fallback_mask
    out = str(text if text is not None else "")
    try:
        out = _MASKER(out)
    except Exception:  # 마스커 예외 시 내장 규칙으로 폴백
        out = _fallback_mask(out)
    return _LONG_TOKEN_RE.sub("***", out)


# --- hub-status ---

def _log_line_epoch(line: str) -> float | None:
    match = _LOG_TS_RE.match(line)
    if not match:
        return None
    raw = (match.group(1) or match.group(2) or "").strip()
    try:
        return dt.datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def collect_recent_error_lines(log_dir: Path, limit: int = HUB_ERROR_LINES) -> list[str]:
    """tmp/logs/*.log에서 level=error 줄만 모아 최신 순 마지막 limit줄을 `[파일명] 줄`로 돌려준다."""
    limit = int(limit)
    if limit <= 0:
        return []
    log_dir = Path(log_dir)
    try:
        names = [name for name in os.listdir(log_dir) if name.endswith(".log")]
    except OSError:
        return []
    files = []
    for name in names:
        path = log_dir / name
        try:
            st = path.stat()
        except OSError:
            continue
        if not path.is_file():
            continue
        files.append((st.st_mtime, name, path, st.st_size))
    files.sort(key=lambda item: (item[0], item[1]), reverse=True)
    entries: list[tuple[float, int, str, str]] = []
    for mtime, name, path, size in files[:HUB_LOG_MAX_FILES]:
        try:
            with open(path, "rb") as fh:  # 읽기 전용 꼬리만 본다
                start = max(0, size - HUB_LOG_TAIL_BYTES)
                if start:
                    fh.seek(start)
                chunk = fh.read()
        except OSError:
            continue
        lines = chunk.decode("utf-8", errors="replace").splitlines()
        if start and lines:
            lines = lines[1:]  # 앞이 잘린 첫 줄은 버린다
        for idx, line in enumerate(lines):
            if not line.strip() or not _LEVEL_ERROR_RE.search(line):
                continue
            ts = _log_line_epoch(line)
            entries.append((mtime if ts is None else ts, idx, name, line))
    entries.sort(key=lambda item: (item[0], item[2], item[1]))
    result = []
    for _ts, _idx, name, line in entries[-limit:]:
        clean = _CONTROL_RE.sub(" ", line).strip()
        result.append(f"[{name}] {_short(mask_secrets(clean), HUB_ERROR_LINE_MAX_CHARS)}")
    return result


def monitor_port(repo_root: Path = REPO_ROOT_DEFAULT) -> int | None:
    """silent-hub 모니터 포트. tray-config.json의 monitorPort가 정본이다(core.monitor_port와 같은 값)."""
    path = Path(repo_root) / TRAY_CONFIG_REL
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    try:
        port = int(data.get("monitorPort") or 0)
    except (TypeError, ValueError):
        return None
    return port if 0 < port < 65536 else None


def core_ports(repo_root: Path = REPO_ROOT_DEFAULT) -> list[tuple[str, int]]:
    """ports-check가 보는 핵심 로컬 포트 목록(이름, 포트). silent-hub만 tray-config.json에서 읽는다."""
    ports: list[tuple[str, int]] = []
    hub_port = monitor_port(repo_root)
    if hub_port is not None:
        ports.append(("silent-hub", hub_port))
    ports.extend(
        (
            ("webhook", WEBHOOK_PORT),
            ("remote-mcp", REMOTE_MCP_PORT),
            ("agent-bridge", AGENT_BRIDGE_PORT),
        )
    )
    return ports


def hub_status(
    repo_root: Path = REPO_ROOT_DEFAULT,
    *,
    port_probe: Callable[[int], bool] = is_port_open,
    log_dir: Path | None = None,
) -> dict[str, Any]:
    port = monitor_port(repo_root)
    errors = collect_recent_error_lines(log_dir or (Path(repo_root) / "tmp" / "logs"))
    return {
        "ok": True,
        "running": bool(port is not None and port_probe(port)),
        "port": port,
        "errors": errors,
    }


# --- git-log-short / batch-status 의 git 요약 ---

def git_log_short(
    repo_root: Path = REPO_ROOT_DEFAULT,
    *,
    runner=run_command,
    count: int = GIT_LOG_COUNT,
) -> dict[str, Any]:
    count = max(1, min(int(count), 20))
    res = _run_quiet(
        runner,
        ["git", "log", f"-n{count}", "--date=short", "--format=%h %ad %s", "--no-color"],
        cwd=str(repo_root),
    )
    if res is None:
        return {"ok": False, "error": "git_timeout_or_missing"}
    if res.returncode != 0:
        return {"ok": False, "error": "git_log_failed", "detail": _short(res.stderr or res.stdout)}
    commits = [_short(line, GIT_LINE_MAX_CHARS) for line in res.stdout.splitlines() if line.strip()][:count]
    return {"ok": True, "commits": commits}


def _parse_branch_header(header: str) -> dict[str, Any]:
    text = header[3:].strip() if header.startswith("## ") else header.strip()
    info: dict[str, Any] = {"branch": "", "ahead": 0, "behind": 0}
    if text.startswith("No commits yet on "):
        info["branch"] = text[len("No commits yet on "):].strip()
        return info
    if text.startswith("HEAD (no branch)"):
        info["branch"] = "HEAD"
        return info
    main_part, _, rest = text.partition("...")
    info["branch"] = main_part.strip()
    match = re.search(r"\[([^\]]*)\]", rest)
    if match:
        for part in match.group(1).split(","):
            key, _, value = part.strip().partition(" ")
            if key in ("ahead", "behind") and value.isdigit():
                info[key] = int(value)
    return info


def git_brief(repo_root: Path = REPO_ROOT_DEFAULT, *, runner=run_command) -> dict[str, Any]:
    """현재 브랜치·HEAD·변경 파일 수·ahead/behind를 한 번의 status와 rev-parse로 요약한다."""
    status = _run_quiet(runner, ["git", "status", "--porcelain=v1", "-b"], cwd=str(repo_root))
    if status is None:
        return {"branch": "", "head": "", "dirty": 0, "ahead": 0, "behind": 0, "error": "git_unavailable"}
    if status.returncode != 0:
        return {"branch": "", "head": "", "dirty": 0, "ahead": 0, "behind": 0, "error": "git_status_failed"}
    lines = status.stdout.splitlines()
    header = lines[0] if lines and lines[0].startswith("## ") else ""
    info = _parse_branch_header(header)
    dirty = sum(1 for line in lines[1:] if line.strip())
    head = ""
    rev = _run_quiet(runner, ["git", "rev-parse", "--short", "HEAD"], cwd=str(repo_root))
    if rev is not None and rev.returncode == 0:
        head = rev.stdout.strip()
    return {
        "branch": info["branch"],
        "head": head,
        "dirty": dirty,
        "ahead": info["ahead"],
        "behind": info["behind"],
    }


# --- webhook-status ---

def _opener():
    # 로컬 수신기 헬스 확인이라 시스템 프록시를 타지 않게 한다.
    return urlrequest.build_opener(urlrequest.ProxyHandler({}))


def webhook_health(
    port: int = WEBHOOK_PORT,
    host: str = "127.0.0.1",
    timeout: float = HTTP_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """safe_pull_receiver 헬스: GET /update가 405 method_not_allowed JSON이면 정상 가동이다."""
    url = f"http://{host}:{int(port)}/update"
    req = urlrequest.Request(url, method="GET")
    try:
        with _opener().open(req, timeout=timeout) as resp:
            return {"health": "unexpected", "http_status": int(getattr(resp, "status", 200))}
    except urlerror.HTTPError as err:
        try:
            body = err.read(2048)
        except OSError:
            body = b""
        try:
            data = json.loads(body.decode("utf-8", "replace"))
        except ValueError:
            data = {}
        status = int(err.code)
        if status == 405 and isinstance(data, dict) and data.get("error") == "method_not_allowed":
            return {"health": "up", "http_status": status}
        return {"health": "unexpected", "http_status": status}
    except (urlerror.URLError, OSError, TimeoutError) as err:  # 연결 거부·타임아웃은 down
        return {"health": "down", "http_status": None, "error": type(err).__name__}


def read_last_pull(repo_root: Path = REPO_ROOT_DEFAULT, *, runner=run_command) -> dict[str, Any]:
    """마지막 pull 시각·메시지(reflog)와 마지막 fetch 시각(FETCH_HEAD mtime)을 읽는다.

    safe_pull_receiver는 파일 로그를 남기지 않으므로 로컬 git 기록에서 읽는다.
    """
    info: dict[str, Any] = {"last_pull": None, "last_pull_subject": None, "last_fetch": None}
    reflog = _run_quiet(
        runner,
        ["git", "reflog", "-n", "100", "--date=unix", "--format=%gd%x09%gs"],
        cwd=str(repo_root),
    )
    if reflog is not None and reflog.returncode == 0:
        for line in reflog.stdout.splitlines():
            selector, _, subject = line.partition("\t")
            match = re.search(r"@\{(\d+)\}", selector)
            if not match or not _PULL_REFLOG_RE.search(subject.strip()):
                continue
            info["last_pull"] = _iso_from_epoch(int(match.group(1)))
            info["last_pull_subject"] = _short(subject, 100)
            break
    path_res = _run_quiet(
        runner, ["git", "rev-parse", "--git-path", "FETCH_HEAD"], cwd=str(repo_root)
    )
    if path_res is not None and path_res.returncode == 0 and path_res.stdout.strip():
        fetch_path = Path(path_res.stdout.strip())
        if not fetch_path.is_absolute():
            fetch_path = Path(repo_root) / fetch_path
        try:
            info["last_fetch"] = _iso_from_epoch(fetch_path.stat().st_mtime)
        except OSError:
            info["last_fetch"] = None
    return info


def webhook_status(
    repo_root: Path = REPO_ROOT_DEFAULT,
    *,
    runner=run_command,
    health_probe: Callable[[], dict[str, Any]] = webhook_health,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"ok": True, "port": WEBHOOK_PORT}
    payload.update(health_probe())
    payload.update(read_last_pull(repo_root, runner=runner))
    return payload


# --- tailscale-status ---

def _find_tailscale(
    which=shutil.which,
    *,
    os_name: str | None = None,
    environ: dict[str, str] | None = None,
) -> str | None:
    exe = which("tailscale")
    if exe:
        return exe
    is_windows = (os.name == "nt") if os_name is None else os_name == "nt"
    if is_windows:
        # 기본 설치 경로는 env로만 만든다(설치 경로 리터럴을 코드에 박지 않는다).
        env = os.environ if environ is None else environ
        program_files = env.get("ProgramFiles") or env.get("ProgramW6432")
        if program_files:
            candidate = Path(program_files) / "Tailscale" / "tailscale.exe"
            if candidate.is_file():
                return str(candidate)
    return None


def _is_cgnat_ipv4(value: Any) -> bool:
    """Tailscale(CGNAT 100.64.0.0/10) IPv4인지 본다. secret-ok: CGNAT 범위"""
    parts = str(value or "").strip().split(".")
    if len(parts) != 4 or not all(part.isdigit() for part in parts):
        return False
    nums = [int(part) for part in parts]
    if any(num > 255 for num in nums):
        return False
    return nums[0] == 100 and 64 <= nums[1] <= 127


def _tailscale_node(peer: Any, *, default_online: bool) -> dict[str, Any] | None:
    if not isinstance(peer, dict):
        return None
    host = str(peer.get("HostName") or "").strip()
    dns = str(peer.get("DNSName") or "").strip().rstrip(".")
    name = host or (dns.split(".", 1)[0] if dns else "")
    raw_ips = peer.get("TailscaleIPs")
    if isinstance(raw_ips, str):
        raw_ips = [raw_ips]
    if not isinstance(raw_ips, (list, tuple)):
        raw_ips = []
    ip = next((str(value).strip() for value in raw_ips if _is_cgnat_ipv4(value)), "")
    online = peer.get("Online")
    return {
        "name": name,
        "online": online if isinstance(online, bool) else default_online,
        "ip": ip,
    }


def parse_tailscale_status(raw: Any) -> dict[str, Any]:
    """`tailscale status --json`에서 전체 상태와 HostName·온라인·CGNAT IPv4만 꺼낸다."""
    if isinstance(raw, (bytes, bytearray)):
        raw = raw.decode("utf-8", "replace")
    if isinstance(raw, str):
        raw = raw.lstrip("\ufeff").strip()
        if not raw:
            return {"ok": False, "error": "empty_status"}
        try:
            raw = json.loads(raw)
        except ValueError:
            return {"ok": False, "error": "invalid_json"}
    if not isinstance(raw, dict):
        return {"ok": False, "error": "invalid_status"}
    state = str(raw.get("BackendState") or "")
    self_node = _tailscale_node(raw.get("Self"), default_online=(state == "Running"))
    peers_raw = raw.get("Peer")
    if isinstance(peers_raw, dict):
        rows = list(peers_raw.values())
    elif isinstance(peers_raw, list):
        rows = peers_raw
    else:
        rows = []
    peers = [
        node
        for node in (_tailscale_node(peer, default_online=False) for peer in rows)
        if node is not None
    ]
    peers.sort(key=lambda node: (not node["online"], str(node["name"]).lower()))
    return {"ok": True, "state": state, "self": self_node, "peers": peers}


def tailscale_status(
    *,
    which=shutil.which,
    runner=run_command,
    timeout: float = TAILSCALE_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    def unavailable(reason: str) -> dict[str, Any]:
        return {"ok": True, "state": "unavailable", "error": reason, "self": None, "peers": []}

    exe = _find_tailscale(which)
    if not exe:
        return unavailable("not_installed")
    res = _run_quiet(runner, [exe, "status", "--json"], timeout=timeout)
    if res is None:
        return unavailable("timeout_or_missing")
    if res.returncode != 0:
        return unavailable(f"exit_{res.returncode}")
    parsed = parse_tailscale_status(res.stdout)
    if not parsed.get("ok"):
        return unavailable(str(parsed.get("error") or "invalid_status"))
    return parsed


def _tailscale_brief(*, which=shutil.which, runner=run_command) -> dict[str, Any]:
    full = tailscale_status(which=which, runner=runner)
    if full.get("state") == "unavailable":
        return {"state": "unavailable", "peers_online": 0, "peers_total": 0}
    peers = full.get("peers") or []
    return {
        "state": full.get("state") or "unknown",
        "peers_online": sum(1 for peer in peers if peer.get("online")),
        "peers_total": len(peers),
    }


# --- muse-cli / ports-check / batch-status ---

def muse_cli_state(
    *,
    which=shutil.which,
    runner=run_command,
    timeout: float = MUSE_CLI_TIMEOUT_SECONDS,
) -> str:
    exe = which("muse-cli")
    if not exe:
        return "missing"
    res = _run_quiet(runner, [exe, "status"], timeout=timeout)
    if res is None:
        return "timeout"
    return "ok" if res.returncode == 0 else "error"


def ports_check(
    *, port_probe: Callable[[int], bool] = is_port_open, repo_root: Path = REPO_ROOT_DEFAULT
) -> dict[str, Any]:
    ports = {}
    for name, port in core_ports(repo_root):
        ports[f"{name}:{port}"] = "open" if port_probe(port) else "closed"
    return {"ok": True, "ports": ports}


def batch_status(
    repo_root: Path = REPO_ROOT_DEFAULT,
    *,
    port_probe: Callable[[int], bool] = is_port_open,
    runner=run_command,
    which=shutil.which,
) -> dict[str, Any]:
    """silent-hub·webhook·git·muse-cli·tailscale 5개 핵심 상태를 한 번에 돌려준다."""
    hub_port = monitor_port(repo_root)
    return {
        "ok": True,
        "ts": _iso_now(),
        "silent_hub": "up" if hub_port is not None and port_probe(hub_port) else "down",
        "webhook": "up" if port_probe(WEBHOOK_PORT) else "down",
        "git": git_brief(repo_root, runner=runner),
        "muse_cli": muse_cli_state(which=which, runner=runner),
        "tailscale": _tailscale_brief(which=which, runner=runner),
    }


MODES = (
    "batch-status",
    "hub-status",
    "webhook-status",
    "git-log-short",
    "tailscale-status",
    "ports-check",
)


def run_mode(mode: str, repo_root: Path = REPO_ROOT_DEFAULT) -> dict[str, Any]:
    if mode == "batch-status":
        return batch_status(repo_root)
    if mode == "hub-status":
        return hub_status(repo_root)
    if mode == "webhook-status":
        return webhook_status(repo_root)
    if mode == "git-log-short":
        return git_log_short(repo_root)
    if mode == "tailscale-status":
        return tailscale_status()
    if mode == "ports-check":
        return ports_check(repo_root=repo_root)
    raise ValueError(f"unknown mode: {mode}")


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="Read-only status probe for remote-mcp actions.")
    parser.add_argument("--mode", required=True, choices=MODES)
    parser.add_argument("--repo-root", default=str(REPO_ROOT_DEFAULT))
    args = parser.parse_args(argv)
    try:
        payload = run_mode(args.mode, Path(args.repo_root))
    except Exception as err:  # 예외를 구조화해 ok=false 한 줄로 돌려준다
        payload = {"ok": False, "error": f"probe_error: {type(err).__name__}: {_short(err)}"}
    print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), flush=True)
    return 0 if payload.get("ok") is True else 1


if __name__ == "__main__":
    raise SystemExit(main())
