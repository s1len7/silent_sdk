# safe_pull 로컬 수신기 — github-push-webhook Worker가 보낸 push 알림을 검증하고 safe_pull.py를 호출한다.
# Python standard library only. 단독 CLI로 실행하며 monitor-server.py/server.py를 자동으로 띄우지 않는다.
# silent-log-exception: 단독 실행 수신기로, 요청 결과를 worker.js와 같은 `event=` logfmt 한 줄로 콘솔에 남긴다(파일 기록 없음).
"""safe_pull_receiver — Worker가 보낸 서명된 push 알림을 검증해 안전한 fast-forward pull을 실행한다.

계약은 devices/cloudflare-worker/projects/github-push-webhook/worker.js와 같다.
- `POST /update`만 받는다. 다른 경로는 404, 다른 메서드는 405.
- `Authorization: Bearer <LOCAL_UPDATE_TOKEN>`과
  `X-Signature-256: sha256=<HMAC-SHA256(LOCAL_UPDATE_TOKEN, raw_body) hex>`를 상수 시간 비교한다.
  토큰이 비어 있으면 500, 없거나 다르면 401.
- payload의 `source`·`ref`·`repo`가 필터(`ALLOWED_REFS`·`ALLOWED_REPO`)와 다르면 200으로 무시한다.
- 기본은 dry-run이고 `--apply` 또는 `SAFE_PULL_APPLY=1`일 때만 실제로 당긴다.
- 동시 요청은 락으로 순서대로 처리한다.
- 로그는 `event=`로 시작하는 logfmt 한 줄이며 토큰·서명 원문은 남기지 않는다.
"""
import argparse
import hashlib
import hmac
import importlib.util
import json
import os
import re
import sys
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
UPDATE_PATH = "/update"
# 자기 자신 바인딩은 원칙적으로 localhost지만, Windows의 IPv6 ::1 바인딩 불일치와 호스트 파일 없는 격리 환경을 피하려고 127.0.0.1을 기본으로 둔다.
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8788
DEFAULT_BRANCH = "main"
DEFAULT_REMOTE = "origin"
DEFAULT_ALLOWED_REFS = "refs/heads/main"
MAX_BODY_BYTES = 1_000_000
SOURCE_GITHUB_PUSH = "github-push"
TRUTHY_VALUES = {"1", "true", "yes", "on"}
BRANCH_REF_PREFIX = "refs/heads/"

_LOG_PLAIN_RE = re.compile(r"^[A-Za-z0-9_./:@-]+$")
_SIGNATURE_RE = re.compile(r"^sha256=([0-9a-fA-F]{64})$")

# 동시에 들어온 push가 같은 저장소를 겹쳐 당기지 않도록 safe_pull 호출 전체를 순서대로 실행한다.
PULL_LOCK = threading.Lock()


def _load_safe_pull():
    path = os.path.join(HERE, "safe_pull.py")
    spec = importlib.util.spec_from_file_location("safe_pull_receiver_safe_pull", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


safe_pull_module = _load_safe_pull()


def _log_value(value):
    if isinstance(value, bool):
        text = "true" if value else "false"
    else:
        text = str(value)
    if _LOG_PLAIN_RE.match(text):
        return text
    return json.dumps(text, ensure_ascii=False)


def log_event(event, fields=None, level="info"):
    """worker.js의 logEvent와 같은 `event=... key=value` logfmt 한 줄을 콘솔에 남긴다."""
    parts = [f"event={_log_value(event)}"]
    for key, value in (fields or {}).items():
        if value is None:
            continue
        parts.append(f"{key}={_log_value(value)}")
    line = " ".join(parts)
    stream = sys.stderr if level in ("warn", "error") else sys.stdout
    print(line, file=stream, flush=True)


def parse_allowed_refs(raw):
    """쉼표로 구분한 ALLOWED_REFS를 정리한다. 비면 기본 `refs/heads/main` 하나다."""
    refs = [item.strip() for item in str(raw or "").split(",")]
    cleaned = tuple(item for item in refs if item)
    return cleaned or (DEFAULT_ALLOWED_REFS,)


@dataclass(frozen=True)
class ReceiverConfig:
    token: str
    repo_dir: str
    branch: str = DEFAULT_BRANCH
    remote: str = DEFAULT_REMOTE
    allowed_refs: tuple = (DEFAULT_ALLOWED_REFS,)
    allowed_repo: str = ""
    apply: bool = False

    @classmethod
    def from_env(cls, environ=None, *, repo_dir=None, branch=None, remote=None, apply=None):
        """환경변수와 실행 인자에서 설정을 만든다. apply가 None이면 SAFE_PULL_APPLY를 따른다."""
        env = os.environ if environ is None else environ
        env_apply = str(env.get("SAFE_PULL_APPLY", "")).strip().lower() in TRUTHY_VALUES
        return cls(
            token=str(env.get("LOCAL_UPDATE_TOKEN") or "").strip(),
            repo_dir=os.path.abspath(repo_dir or os.getcwd()),
            branch=branch or DEFAULT_BRANCH,
            remote=remote or DEFAULT_REMOTE,
            allowed_refs=parse_allowed_refs(env.get("ALLOWED_REFS")),
            allowed_repo=str(env.get("ALLOWED_REPO") or "").strip(),
            apply=env_apply if apply is None else bool(apply),
        )


def _header(headers, name):
    """대소문자를 구분하지 않고 헤더 값을 찾는다(dict와 HTTPMessage 모두 지원)."""
    if headers is None:
        return None
    value = headers.get(name)
    if value is not None:
        return value
    target = name.lower()
    try:
        keys = headers.keys()
    except AttributeError:
        return None
    for key in keys:
        if str(key).lower() == target:
            return headers[key]
    return None


def _constant_time_equal(left, right):
    """길이와 내용에 따른 시간 차이를 없애기 위해 두 문자열의 SHA-256을 비교한다."""
    if not left or not right:
        return False
    left_digest = hashlib.sha256(left.encode("utf-8")).digest()
    right_digest = hashlib.sha256(right.encode("utf-8")).digest()
    return hmac.compare_digest(left_digest, right_digest)


def compute_signature(token, body):
    """LOCAL_UPDATE_TOKEN을 키로 raw body의 HMAC-SHA256 hex를 만든다."""
    return hmac.new(token.encode("utf-8"), body, hashlib.sha256).hexdigest()


def verify_signature(token, body, header_value):
    """`sha256=<64 hex>` 헤더를 raw body의 HMAC-SHA256과 상수 시간 비교한다."""
    if not isinstance(header_value, str):
        return False
    match = _SIGNATURE_RE.match(header_value.strip())
    if not match:
        return False
    expected = compute_signature(token, body)
    return _constant_time_equal(match.group(1).lower(), expected)


def branch_from_ref(ref, fallback):
    """refs/heads/<branch>면 그 브랜치 이름을, 아니면 설정된 기본 브랜치를 돌려준다."""
    if isinstance(ref, str) and ref.startswith(BRANCH_REF_PREFIX) and len(ref) > len(BRANCH_REF_PREFIX):
        return ref[len(BRANCH_REF_PREFIX):]
    return fallback


def _unauthorized(reason):
    log_event("update_rejected", {"reason": reason}, "warn")
    return 401, {"ok": False, "error": "unauthorized"}, {}


def _ignored(reason, repo, ref, delivery_id):
    log_event("update_ignored", {"reason": reason, "repo": repo, "ref": ref, "deliveryId": delivery_id})
    return 200, {"ok": True, "ignored": reason}, {}


def process_request(method, raw_path, headers, body, config):
    """요청 하나를 판정해 (status, body_dict, extra_headers)를 돌려준다. HTTP 계층과 분리해 둔 핵심 함수다."""
    path = urlsplit(raw_path or "").path or "/"
    if path != UPDATE_PATH:
        log_event("update_rejected", {"reason": "not_found", "method": method}, "warn")
        return 404, {"ok": False, "error": "not_found"}, {}
    if method != "POST":
        log_event("update_rejected", {"reason": "method_not_allowed", "method": method}, "warn")
        return 405, {"ok": False, "error": "method_not_allowed"}, {"Allow": "POST"}

    token = config.token
    if not token:
        log_event("update_rejected", {"reason": "token_not_configured"}, "error")
        return 500, {"ok": False, "error": "token_not_configured"}, {}

    authorization = _header(headers, "Authorization")
    if not isinstance(authorization, str) or not authorization.strip():
        return _unauthorized("missing_token")
    if not _constant_time_equal(authorization.strip(), f"Bearer {token}"):
        return _unauthorized("bad_token")

    signature_header = _header(headers, "X-Signature-256")
    if not isinstance(signature_header, str) or not signature_header.strip():
        return _unauthorized("missing_signature")
    if not verify_signature(token, body, signature_header):
        return _unauthorized("bad_signature")

    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        log_event("update_rejected", {"reason": "invalid_json"}, "warn")
        return 400, {"ok": False, "error": "invalid_json"}, {}
    if not isinstance(payload, dict):
        log_event("update_rejected", {"reason": "invalid_payload"}, "warn")
        return 400, {"ok": False, "error": "invalid_payload"}, {}

    delivery_id = payload.get("deliveryId") if isinstance(payload.get("deliveryId"), str) else None
    repo = payload.get("repo") if isinstance(payload.get("repo"), str) else ""
    ref = payload.get("ref") if isinstance(payload.get("ref"), str) else ""

    if payload.get("source") != SOURCE_GITHUB_PUSH:
        return _ignored("source_not_supported", repo, ref, delivery_id)
    if not ref:
        log_event("update_rejected", {"reason": "missing_ref", "deliveryId": delivery_id}, "warn")
        return 400, {"ok": False, "error": "missing_ref"}, {}
    if ref not in config.allowed_refs:
        return _ignored("ref_not_allowed", repo, ref, delivery_id)
    allowed_repo = config.allowed_repo.strip().lower()
    if allowed_repo and repo.lower() != allowed_repo:
        return _ignored("repo_not_allowed", repo, ref, delivery_id)

    branch = branch_from_ref(ref, config.branch)
    log_event(
        "update_accepted",
        {"repo": repo, "ref": ref, "branch": branch, "deliveryId": delivery_id, "apply": config.apply},
    )
    with PULL_LOCK:
        started = time.monotonic()
        report = safe_pull_module.safe_pull(
            config.repo_dir,
            branch=branch,
            remote=config.remote,
            apply=config.apply,
        )
        elapsed_ms = int((time.monotonic() - started) * 1000)

    status = report.get("status", "error") if isinstance(report, dict) else "error"
    log_event(
        "safe_pull_completed",
        {
            "status": status,
            "apply": config.apply,
            "ms": elapsed_ms,
            "repo": repo,
            "branch": branch,
            "deliveryId": delivery_id,
            "before": report.get("before") if isinstance(report, dict) else None,
            "after": report.get("after") if isinstance(report, dict) else None,
            "behind": report.get("behind") if isinstance(report, dict) else None,
            "dirty": report.get("dirty") if isinstance(report, dict) else None,
            "overlap": len(report.get("overlap_files") or []) if isinstance(report, dict) else None,
            "stashed": report.get("stashed") if isinstance(report, dict) else None,
            "restored": report.get("restored") if isinstance(report, dict) else None,
            "message": report.get("message") if isinstance(report, dict) else None,
        },
        "error" if status == "error" else "warn" if status == "conflict" else "info",
    )
    if status == "error":
        return 500, {"ok": False, "error": "safe_pull_error", "result": report}, {}
    if status == "conflict":
        return 409, {"ok": False, "error": "safe_pull_conflict", "result": report}, {}
    return 200, {"ok": True, "result": report}, {}


def _content_length(headers):
    raw = _header(headers, "Content-Length")
    if raw is None:
        return 0
    try:
        length = int(str(raw).strip())
    except ValueError:
        return 0
    return length if length > 0 else 0


class SafePullReceiverHandler(BaseHTTPRequestHandler):
    server_version = "safe-pull-receiver"
    sys_version = ""

    def log_message(self, format, *args):
        # 기본 액세스 로그는 event= logfmt가 아니므로 끄고, 결과는 process_request가 log_event로 남긴다.
        return

    def _handle(self):
        config = self.server.receiver_config
        body = b""
        if self.command == "POST":
            length = _content_length(self.headers)
            if length > MAX_BODY_BYTES:
                log_event("update_rejected", {"reason": "payload_too_large", "bytes": length}, "warn")
                self.close_connection = True
                self._send_json(413, {"ok": False, "error": "payload_too_large"})
                return
            if length > 0:
                body = self.rfile.read(length)
        status, payload, extra_headers = process_request(self.command, self.path, self.headers, body, config)
        self._send_json(status, payload, extra_headers)

    def _send_json(self, status, payload, extra_headers=None):
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)

    do_GET = _handle
    do_POST = _handle
    do_PUT = _handle
    do_PATCH = _handle
    do_DELETE = _handle
    do_HEAD = _handle
    do_OPTIONS = _handle


class SafePullReceiverServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, config):
        self.receiver_config = config
        super().__init__(address, SafePullReceiverHandler)


def create_server(config, host=DEFAULT_HOST, port=DEFAULT_PORT):
    return SafePullReceiverServer((host, port), config)


def build_parser():
    parser = argparse.ArgumentParser(
        description="github-push-webhook Worker의 push 알림을 검증해 safe_pull.py를 실행하는 로컬 수신기",
    )
    parser.add_argument("--host", default=DEFAULT_HOST, help=f"listen host (default: {DEFAULT_HOST})")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"listen port (default: {DEFAULT_PORT})")
    parser.add_argument("--repo", default=None, help="local git repository path (default: current directory)")
    parser.add_argument("--branch", default=None, help=f"fallback branch name (default: {DEFAULT_BRANCH})")
    parser.add_argument("--remote", default=None, help=f"git remote name (default: {DEFAULT_REMOTE})")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="actually fast-forward pull (default: dry-run unless SAFE_PULL_APPLY=1)",
    )
    return parser


def config_from_args(args, environ=None):
    return ReceiverConfig.from_env(
        environ,
        repo_dir=args.repo,
        branch=args.branch,
        remote=args.remote,
        apply=True if args.apply else None,
    )


def serve(config, host=DEFAULT_HOST, port=DEFAULT_PORT):
    server = create_server(config, host=host, port=port)
    bound_host, bound_port = server.server_address[:2]
    log_event(
        "start",
        {
            "host": bound_host,
            "port": bound_port,
            "mode": "apply" if config.apply else "dry-run",
            "repo": config.repo_dir,
            "remote": config.remote,
            "branch": config.branch,
            "token_configured": bool(config.token),
        },
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log_event("exit", {"reason": "interrupted"})
    finally:
        server.server_close()
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    config = config_from_args(args)
    return serve(config, host=args.host, port=args.port)


if __name__ == "__main__":
    sys.exit(main())
