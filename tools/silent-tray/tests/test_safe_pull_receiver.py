"""safe_pull_receiver.py 계약 회귀 테스트.

진짜 임시 git 저장소(bare origin + seed + local clone)와 임시 HTTP 서버로 확인한다.
- 유효한 서명 push: 기본은 dry-run(`behind`), apply일 때만 fast-forward(`updated`).
- 토큰·서명 불일치 401, 토큰 미설정 500, 다른 경로 404, 다른 메서드 405, 잘못된 JSON 400.
- 다른 source·ref·repo는 200 ignored.
- 동시 요청은 락으로 순서대로 처리하고, 로그에는 `event=` 한 줄만 있으며 토큰·서명 원문이 없다.
"""
import contextlib
import hashlib
import hmac
import http.client
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

spec = importlib.util.spec_from_file_location("safe_pull_receiver", ROOT / "safe_pull_receiver.py")
receiver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(receiver)

TOKEN = "unit-token"
OTHER_TOKEN = "wrong-token"
ALLOWED_REPO = "owner/my-repo"

GIT_ENV = {
    **os.environ,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_TERMINAL_PROMPT": "0",
}
IDENTITY = ["-c", "user.name=Test User", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]


def git(cwd, *args, check=True):
    res = subprocess.run(
        ["git", *IDENTITY, *args],
        cwd=str(cwd),
        env=GIT_ENV,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if check and res.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {res.stderr or res.stdout}")
    return res


def head_of(cwd, ref="HEAD"):
    return git(cwd, "rev-parse", ref).stdout.strip()


def sign(body, token=TOKEN):
    return "sha256=" + hmac.new(token.encode("utf-8"), body, hashlib.sha256).hexdigest()


def push_payload(**overrides):
    payload = {
        "source": "github-push",
        "repo": ALLOWED_REPO,
        "ref": "refs/heads/main",
        "before": "1" * 40,
        "after": "2" * 40,
        "deliveryId": "delivery-1",
        "headCommitMessage": "feat: test push",
        "receivedAt": "2027-01-01T00:00:00.000Z",
    }
    payload.update(overrides)
    return payload


def encode_payload(payload):
    return json.dumps(payload, separators=(",", ":")).encode("utf-8")


def signed_headers(body, token=TOKEN, include_auth=True, include_signature=True, signature=None):
    headers = {"Content-Type": "application/json"}
    if include_auth:
        headers["Authorization"] = f"Bearer {token}"
    if include_signature:
        headers["X-Signature-256"] = signature if signature is not None else sign(body, token)
    return headers


def http_request(server, method="POST", path="/update", body=b"", headers=None):
    host, port = server.server_address[:2]
    conn = http.client.HTTPConnection(host, port, timeout=20)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        raw = response.read()
        parsed = json.loads(raw.decode("utf-8")) if raw else None
        response_headers = {key.lower(): value for key, value in response.getheaders()}
        return response.status, parsed, response_headers
    finally:
        conn.close()


class SafePullReceiverTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.origin = self.base / "origin.git"
        git(self.base, "init", "--bare", "--initial-branch=main", str(self.origin))

        self.seed = self.base / "seed"
        git(self.base, "clone", str(self.origin), str(self.seed))
        (self.seed / "a.txt").write_text("one\n", encoding="utf-8")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-m", "initial")
        git(self.seed, "push", "origin", "main")

        self.local = self.base / "local"
        git(self.base, "clone", str(self.origin), str(self.local))

        self._original_safe_pull = receiver.safe_pull_module.safe_pull
        self.pull_calls = []

        def recording_pull(*args, **kwargs):
            self.pull_calls.append((args, kwargs))
            return self._original_safe_pull(*args, **kwargs)

        receiver.safe_pull_module.safe_pull = recording_pull
        self.servers = []

    def tearDown(self):
        receiver.safe_pull_module.safe_pull = self._original_safe_pull
        for server, thread in self.servers:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
        self._tmp.cleanup()

    def advance_origin(self, text):
        (self.seed / "a.txt").write_text(text, encoding="utf-8")
        git(self.seed, "add", "-A")
        git(self.seed, "commit", "-m", f"origin {text.strip()}")
        git(self.seed, "push", "origin", "main")
        return head_of(self.seed)

    def start(self, **overrides):
        options = {"token": TOKEN, "repo_dir": str(self.local), "allowed_repo": ALLOWED_REPO}
        options.update(overrides)
        config = receiver.ReceiverConfig(**options)
        server = receiver.create_server(config, port=0)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        self.servers.append((server, thread))
        return server

    def test_valid_push_dry_run_reports_behind_without_moving_head(self):
        server = self.start()
        before = head_of(self.local)
        remote = self.advance_origin("two\n")
        body = encode_payload(push_payload())

        status, response, _ = http_request(server, body=body, headers=signed_headers(body))

        self.assertEqual(status, 200)
        self.assertTrue(response["ok"])
        self.assertEqual(response["result"]["status"], "behind")
        self.assertFalse(response["result"]["updated"])
        self.assertEqual(response["result"]["target"], remote)
        self.assertEqual(head_of(self.local), before)
        self.assertEqual((self.local / "a.txt").read_text(encoding="utf-8"), "one\n")
        self.assertEqual(len(self.pull_calls), 1)
        args, kwargs = self.pull_calls[0]
        self.assertEqual(args[0], str(self.local))
        self.assertEqual(kwargs["branch"], "main")
        self.assertEqual(kwargs["remote"], "origin")
        self.assertFalse(kwargs["apply"])

    def test_valid_push_with_apply_fast_forwards(self):
        server = self.start(apply=True)
        before = head_of(self.local)
        remote = self.advance_origin("two\n")
        body = encode_payload(push_payload())

        status, response, _ = http_request(server, body=body, headers=signed_headers(body))

        self.assertEqual(status, 200)
        self.assertTrue(response["ok"])
        self.assertEqual(response["result"]["status"], "updated")
        self.assertTrue(response["result"]["updated"])
        self.assertEqual(response["result"]["before"], before)
        self.assertEqual(response["result"]["after"], remote)
        self.assertEqual(head_of(self.local), remote)
        self.assertEqual((self.local / "a.txt").read_text(encoding="utf-8"), "two\n")
        self.assertEqual(len(self.pull_calls), 1)
        self.assertTrue(self.pull_calls[0][1]["apply"])

    def test_apply_comes_only_from_cli_flag_or_env(self):
        parser = receiver.build_parser()
        base_env = {"LOCAL_UPDATE_TOKEN": TOKEN}

        default_args = parser.parse_args(["--repo", str(self.local)])
        default_config = receiver.config_from_args(default_args, environ=base_env)
        self.assertFalse(default_config.apply)
        self.assertEqual(default_config.repo_dir, str(self.local))
        self.assertFalse(receiver.config_from_args(default_args, environ={**base_env, "SAFE_PULL_APPLY": "0"}).apply)
        self.assertTrue(receiver.config_from_args(default_args, environ={**base_env, "SAFE_PULL_APPLY": "1"}).apply)
        self.assertTrue(receiver.config_from_args(parser.parse_args(["--apply"]), environ=base_env).apply)

        multi = receiver.config_from_args(
            default_args,
            environ={**base_env, "ALLOWED_REFS": " refs/heads/main , refs/heads/release "},
        )
        self.assertEqual(multi.allowed_refs, ("refs/heads/main", "refs/heads/release"))
        self.assertEqual(default_config.allowed_refs, ("refs/heads/main",))
        self.assertEqual(default_config.token, TOKEN)

    def test_missing_or_wrong_token_returns_401(self):
        server = self.start()
        body = encode_payload(push_payload())
        wrong_token_headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {OTHER_TOKEN}",
            "X-Signature-256": sign(body, TOKEN),
        }
        malformed_headers = {
            "Content-Type": "application/json",
            "Authorization": TOKEN,
            "X-Signature-256": sign(body, TOKEN),
        }
        for headers in (
            signed_headers(body, include_auth=False),
            wrong_token_headers,
            malformed_headers,
        ):
            status, response, _ = http_request(server, body=body, headers=headers)
            self.assertEqual(status, 401)
            self.assertEqual(response, {"ok": False, "error": "unauthorized"})
        self.assertEqual(self.pull_calls, [])

    def test_missing_or_bad_signature_returns_401(self):
        server = self.start()
        body = encode_payload(push_payload())
        for headers in (
            signed_headers(body, include_signature=False),
            signed_headers(body, signature=sign(body, OTHER_TOKEN)),
            signed_headers(body, signature=sign(body + b" ", TOKEN)),
            signed_headers(body, signature="sha256=not-hex"),
        ):
            status, response, _ = http_request(server, body=body, headers=headers)
            self.assertEqual(status, 401)
            self.assertEqual(response, {"ok": False, "error": "unauthorized"})
        self.assertEqual(self.pull_calls, [])

    def test_uppercase_signature_hex_is_accepted(self):
        server = self.start()
        body = encode_payload(push_payload())
        uppercase = "sha256=" + hmac.new(TOKEN.encode("utf-8"), body, hashlib.sha256).hexdigest().upper()

        status, response, _ = http_request(server, body=body, headers=signed_headers(body, signature=uppercase))

        self.assertEqual(status, 200)
        self.assertTrue(response["ok"])
        self.assertEqual(len(self.pull_calls), 1)

    def test_missing_token_configuration_returns_500(self):
        server = self.start(token="")
        body = encode_payload(push_payload())

        status, response, _ = http_request(server, body=body, headers=signed_headers(body))

        self.assertEqual(status, 500)
        self.assertEqual(response, {"ok": False, "error": "token_not_configured"})
        self.assertEqual(self.pull_calls, [])

    def test_unknown_path_is_404_and_other_methods_are_405(self):
        server = self.start()
        body = encode_payload(push_payload())
        headers = signed_headers(body)

        status, response, _ = http_request(server, path="/other", body=body, headers=headers)
        self.assertEqual(status, 404)
        self.assertEqual(response, {"ok": False, "error": "not_found"})

        status, response, response_headers = http_request(server, method="GET", body=b"")
        self.assertEqual(status, 405)
        self.assertEqual(response, {"ok": False, "error": "method_not_allowed"})
        self.assertEqual(response_headers.get("allow"), "POST")

        status, response, _ = http_request(server, method="PUT", body=b"")
        self.assertEqual(status, 405)
        self.assertEqual(response, {"ok": False, "error": "method_not_allowed"})
        self.assertEqual(self.pull_calls, [])

    def test_wrong_source_ref_repo_are_ignored_with_200(self):
        server = self.start()
        cases = [
            (push_payload(ref="refs/heads/dev"), "ref_not_allowed"),
            (push_payload(repo="other/repo"), "repo_not_allowed"),
            (push_payload(source="something-else"), "source_not_supported"),
            ({key: value for key, value in push_payload().items() if key != "source"}, "source_not_supported"),
        ]
        for payload, reason in cases:
            body = encode_payload(payload)
            status, response, _ = http_request(server, body=body, headers=signed_headers(body))
            self.assertEqual(status, 200)
            self.assertEqual(response, {"ok": True, "ignored": reason})

        body = encode_payload(push_payload(ref=""))
        status, response, _ = http_request(server, body=body, headers=signed_headers(body))
        self.assertEqual(status, 400)
        self.assertEqual(response, {"ok": False, "error": "missing_ref"})
        self.assertEqual(self.pull_calls, [])

    def test_allowed_repo_match_is_case_insensitive(self):
        server = self.start(allowed_repo="Owner/My-Repo")
        body = encode_payload(push_payload(repo="owner/MY-repo"))

        status, response, _ = http_request(server, body=body, headers=signed_headers(body))

        self.assertEqual(status, 200)
        self.assertEqual(response["result"]["status"], "up_to_date")
        self.assertEqual(len(self.pull_calls), 1)

    def test_invalid_json_returns_400(self):
        server = self.start()
        for raw, error in ((b"{not json", "invalid_json"), (b"[]", "invalid_payload")):
            status, response, _ = http_request(server, body=raw, headers=signed_headers(raw))
            self.assertEqual(status, 400)
            self.assertEqual(response, {"ok": False, "error": error})
        self.assertEqual(self.pull_calls, [])

    def test_concurrent_requests_are_serialized_by_lock(self):
        server = self.start()
        self.advance_origin("two\n")
        body = encode_payload(push_payload())
        headers = signed_headers(body)
        entered = threading.Event()
        release = threading.Event()
        state = {"active": 0, "max_active": 0}
        original = self._original_safe_pull

        def slow_pull(*args, **kwargs):
            state["active"] += 1
            state["max_active"] = max(state["max_active"], state["active"])
            entered.set()
            release.wait(5)
            try:
                return original(*args, **kwargs)
            finally:
                state["active"] -= 1

        receiver.safe_pull_module.safe_pull = slow_pull
        results = []
        errors = []

        def call():
            try:
                results.append(http_request(server, body=body, headers=headers))
            except Exception as exc:  # 테스트 스레드에서 난 예외를 모아 아래에서 단언한다.
                errors.append(exc)

        first = threading.Thread(target=call)
        first.start()
        self.assertTrue(entered.wait(5), "first request never reached safe_pull")
        second = threading.Thread(target=call)
        second.start()
        time.sleep(0.3)
        release.set()
        first.join(timeout=10)
        second.join(timeout=10)

        self.assertFalse(first.is_alive())
        self.assertFalse(second.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual([item[0] for item in results], [200, 200])
        self.assertEqual(state["max_active"], 1)

    def test_logs_are_event_logfmt_and_hide_token_and_signature(self):
        server = self.start()
        body = encode_payload(push_payload())
        headers = signed_headers(body)
        signature_hex = headers["X-Signature-256"].split("=", 1)[1]
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            ok_status, _, _ = http_request(server, body=body, headers=headers)
            bad_status, _, _ = http_request(
                server,
                body=body,
                headers=signed_headers(body, include_auth=False),
            )

        lines = [line for line in (out.getvalue() + err.getvalue()).splitlines() if line.strip()]
        combined = "\n".join(lines)
        self.assertEqual(ok_status, 200)
        self.assertEqual(bad_status, 401)
        self.assertTrue(lines)
        for line in lines:
            self.assertTrue(line.startswith("event="), line)
        self.assertIn("event=update_accepted", combined)
        self.assertIn("event=safe_pull_completed", combined)
        self.assertIn("event=update_rejected", combined)
        self.assertNotIn(TOKEN, combined)
        self.assertNotIn(signature_hex, combined)


if __name__ == "__main__":
    unittest.main()
