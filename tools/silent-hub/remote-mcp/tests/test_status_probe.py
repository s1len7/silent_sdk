"""remote-mcp 경량 상태 프로브(status_probe.py) 단위 테스트.

실제 네트워크·tailscale·muse-cli·git 호출 없이 가짜 실행기/포트 프로브/헬스 프로브를 주입한다.
"""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib import error as urlerror

PROBE_PATH = Path(__file__).resolve().parents[1] / "status_probe.py"
SPEC = importlib.util.spec_from_file_location("remote_mcp_status_probe", PROBE_PATH)
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


class FakeResult:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _cgnat(second: int, third: int, fourth: int) -> str:
    """테스트용 CGNAT IPv4 조각. 리터럴 100.64~127 대역을 소스에 박지 않는다."""
    return f"100.{second}.{third}.{fourth}"


def _make_repo(root: Path, monitor_port: int = 8777) -> Path:
    """silent-hub 모니터 포트를 담은 tray-config.json을 갖춘 가짜 저장소 루트를 만든다."""
    tray_config = root / probe.TRAY_CONFIG_REL
    tray_config.parent.mkdir(parents=True, exist_ok=True)
    tray_config.write_text(json.dumps({"monitorPort": monitor_port}), encoding="utf-8")
    return root


TAILSCALE_JSON = {
    "BackendState": "Running",
    "Self": {
        "HostName": "silent-desktop",
        "DNSName": "silent-desktop.example-tailnet.ts.net.",
        "TailscaleIPs": [_cgnat(64, 0, 10), "fd7a:115c:a1e0::1"],
    },
    "Peer": {
        "nodekey-offline": {
            "HostName": "imac-27",
            "DNSName": "imac-27.example-tailnet.ts.net.",
            "TailscaleIPs": [_cgnat(64, 0, 12)],
            "Online": False,
            "NodeKey": "nodekey-secret-offline",
            "PublicKey": "pubkey-secret-offline",
        },
        "nodekey-online": {
            "HostName": "galaxy-s23",
            "DNSName": "galaxy-s23.example-tailnet.ts.net.",
            "TailscaleIPs": ["fd7a:115c:a1e0::2", _cgnat(64, 0, 11)],
            "Online": True,
            "NodeKey": "nodekey-secret-online",
            "PublicKey": "pubkey-secret-online",
        },
    },
}


class PortProbeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = _make_repo(Path(self.tmp.name), 8777)

    def test_ports_check_reports_open_closed_only(self):
        open_ports = {8788, 8790}
        result = probe.ports_check(port_probe=lambda port: port in open_ports, repo_root=self.repo)
        self.assertEqual(
            result,
            {
                "ok": True,
                "ports": {
                    "silent-hub:8777": "closed",
                    "webhook:8788": "open",
                    "remote-mcp:8790": "open",
                    "agent-bridge:14674": "closed",
                },
            },
        )

    def test_monitor_port_reads_tray_config_and_handles_invalid(self):
        self.assertEqual(probe.monitor_port(self.repo), 8777)
        self.assertEqual(
            probe.core_ports(self.repo),
            [("silent-hub", 8777), ("webhook", 8788), ("remote-mcp", 8790), ("agent-bridge", 14674)],
        )
        self.assertIsNone(probe.monitor_port(Path(self.tmp.name) / "missing"))
        bad_dir = Path(self.tmp.name) / "bad"
        tray_config = bad_dir / probe.TRAY_CONFIG_REL
        tray_config.parent.mkdir(parents=True, exist_ok=True)
        tray_config.write_text("not-json", encoding="utf-8")
        self.assertIsNone(probe.monitor_port(bad_dir))
        # monitorPort가 없거나 범위 밖이면 silent-hub를 빼고 나머지 포트만 본다
        tray_config.write_text(json.dumps({"monitorPort": "abc"}), encoding="utf-8")
        self.assertIsNone(probe.monitor_port(bad_dir))
        self.assertEqual(
            [name for name, _port in probe.core_ports(bad_dir)],
            ["webhook", "remote-mcp", "agent-bridge"],
        )

    def test_is_port_open_uses_socket_and_handles_refusal(self):
        with mock.patch.object(probe.socket, "create_connection") as connect:
            connect.return_value.__enter__.return_value = object()
            self.assertTrue(probe.is_port_open(8790))
            connect.assert_called_once_with(
                ("127.0.0.1", 8790), timeout=probe.PORT_CONNECT_TIMEOUT_SECONDS
            )
        with mock.patch.object(probe.socket, "create_connection", side_effect=OSError("refused")):
            self.assertFalse(probe.is_port_open(8790))


class HubStatusTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = _make_repo(Path(self.tmp.name), 8777)
        self.logs = self.repo / "tmp" / "logs"
        self.logs.mkdir(parents=True)

    def _write(self, name: str, lines: list[str]) -> None:
        (self.logs / name).write_text("\n".join(lines) + "\n", encoding="utf-8")

    def test_hub_status_collects_only_error_lines_masked(self):
        bearer_value = "BearerAbcdef" + "1234567890"
        raw_value = "super" + "secretvalue1234567890abcdef"
        self._write(
            "silent-hub.log",
            [
                "ts=2027-01-02T10:00:00+09:00 level=info msg=started host=desktop module=silent-hub",
                f'ts=2027-01-02T10:01:00+09:00 level=error msg="auth failed" host=desktop module=silent-hub error="Authorization: Bearer {bearer_value}"',
                "ts=2027-01-02T10:02:00+09:00 level=warn msg=careful host=desktop module=silent-hub",
                f"ts=2027-01-02T10:03:00+09:00 level=error msg=leak host=desktop module=silent-hub token={raw_value}",
            ],
        )
        self._write(
            "other.log",
            ["ts=2027-01-02T10:05:00+09:00 level=error msg=\"other service failed\" host=desktop"],
        )
        # 회전본(*.log.1)은 읽지 않는다
        (self.logs / "silent-hub.log.1").write_text(
            "ts=2027-01-02T09:00:00+09:00 level=error msg=rotated host=desktop\n", encoding="utf-8"
        )
        result = probe.hub_status(self.repo, port_probe=lambda port: port == 8777)
        self.assertEqual(result["ok"], True)
        self.assertEqual(result["running"], True)
        self.assertEqual(result["port"], 8777)
        errors = result["errors"]
        self.assertEqual(len(errors), 3)
        joined = "\n".join(errors)
        self.assertIn("[silent-hub.log]", joined)
        self.assertIn("[other.log]", joined)
        self.assertNotIn("rotated", joined)
        self.assertNotIn("level=info", joined)
        self.assertNotIn("level=warn", joined)
        self.assertNotIn(bearer_value, joined)
        self.assertNotIn(raw_value, joined)
        self.assertIn("***", joined)
        # 시간순 정렬: 가장 최신(other.log)이 마지막
        self.assertTrue(errors[-1].startswith("[other.log]"))
        self.assertIn("other service failed", errors[-1])

    def test_hub_status_keeps_last_20_and_clips_long_lines(self):
        long_line = (
            "ts=2027-01-02T10:59:00+09:00 level=error msg=" + "detail words " * 50
        )
        lines = [
            f"ts=2027-01-02T10:{i:02d}:00+09:00 level=error msg=err-{i:02d}"
            for i in range(30)
        ]
        lines.append(long_line)
        lines.append("ts=2027-01-02T11:00:00+09:00 level=error msg=\x1b[31mcontrol\x1b[0m")
        self._write("app.log", lines)
        result = probe.hub_status(self.repo, port_probe=lambda port: False)
        self.assertEqual(result["running"], False)
        errors = result["errors"]
        self.assertEqual(len(errors), probe.HUB_ERROR_LINES)
        joined = "\n".join(errors)
        self.assertNotIn("err-00", joined)
        self.assertNotIn("err-10", joined)
        self.assertNotIn("err-11", joined)
        self.assertIn("err-29", joined)
        clipped = [line for line in errors if "detail words" in line]
        self.assertEqual(len(clipped), 1)
        body = clipped[0].split("] ", 1)[1]
        self.assertLessEqual(len(body), probe.HUB_ERROR_LINE_MAX_CHARS)
        self.assertTrue(body.endswith("…"))
        self.assertNotIn("\x1b", joined)

    def test_collect_recent_error_lines_handles_missing_dir_and_zero_limit(self):
        self.assertEqual(probe.collect_recent_error_lines(self.logs / "missing"), [])
        self.assertEqual(probe.collect_recent_error_lines(self.logs, limit=0), [])
        self.assertEqual(probe.collect_recent_error_lines(self.logs, limit=-1), [])

    def test_mask_secrets_patterns(self):
        self.assertIsNotNone(probe._load_core_masker())
        cases = (
            "Authorization: Bearer abcdefgh987654",
            "https://example.invalid/x?token=querysecret123",
            "password=hunter2hunter2",
            "raw " + "A" * 40,
        )
        for text in cases:
            with self.subTest(text=text):
                masked = probe.mask_secrets(text)
                self.assertIn("***", masked)
        self.assertNotIn("abcdefgh987654", probe.mask_secrets(cases[0]))
        self.assertNotIn("querysecret123", probe.mask_secrets(cases[1]))
        self.assertNotIn("A" * 40, probe.mask_secrets(cases[3]))


class GitLogShortTest(unittest.TestCase):
    def test_git_log_short_returns_at_most_eight_lines(self):
        calls = []
        output = "\n".join(f"{i:07x} 2027-01-0{(i % 9) + 1} subject {i}" for i in range(12))

        def runner(argv, *, cwd=None, timeout=None):
            calls.append((argv, cwd, timeout))
            return FakeResult(0, output)

        result = probe.git_log_short("/repo", runner=runner)
        self.assertEqual(result["ok"], True)
        self.assertEqual(len(result["commits"]), 8)
        self.assertEqual(result["commits"][0], "0000000 2027-01-01 subject 0")
        self.assertEqual(
            calls[0][0],
            ["git", "log", "-n8", "--date=short", "--format=%h %ad %s", "--no-color"],
        )
        self.assertEqual(calls[0][1], "/repo")

    def test_git_log_short_failures_are_structured(self):
        failed = probe.git_log_short("/repo", runner=lambda argv, **kw: FakeResult(128, "", "fatal: not a repo"))
        self.assertEqual(failed["ok"], False)
        self.assertEqual(failed["error"], "git_log_failed")
        self.assertIn("fatal: not a repo", failed["detail"])

        def timeout_runner(argv, **kw):
            raise subprocess.TimeoutExpired(argv, 1)

        timed_out = probe.git_log_short("/repo", runner=timeout_runner)
        self.assertEqual(timed_out, {"ok": False, "error": "git_timeout_or_missing"})

    def test_parse_branch_header_variants(self):
        self.assertEqual(
            probe._parse_branch_header("## main...origin/main [ahead 1, behind 2]"),
            {"branch": "main", "ahead": 1, "behind": 2},
        )
        self.assertEqual(
            probe._parse_branch_header("## main...origin/main"),
            {"branch": "main", "ahead": 0, "behind": 0},
        )
        self.assertEqual(
            probe._parse_branch_header("## main"), {"branch": "main", "ahead": 0, "behind": 0}
        )
        self.assertEqual(
            probe._parse_branch_header("## HEAD (no branch)"),
            {"branch": "HEAD", "ahead": 0, "behind": 0},
        )
        self.assertEqual(
            probe._parse_branch_header("## No commits yet on main"),
            {"branch": "main", "ahead": 0, "behind": 0},
        )

    def test_git_brief_reads_status_header_dirty_and_short_head(self):
        def runner(argv, **kw):
            if argv[1] == "status":
                return FakeResult(
                    0,
                    "\n".join(
                        ["## main...origin/main [behind 3]", " M a.py", "?" + "? b.txt"]
                    )
                    + "\n",
                )
            if argv[1] == "rev-parse":
                return FakeResult(0, "7e8312ff\n")
            raise AssertionError(argv)

        result = probe.git_brief("/repo", runner=runner)
        self.assertEqual(
            result,
            {"branch": "main", "head": "7e8312ff", "dirty": 2, "ahead": 0, "behind": 3},
        )

    def test_git_brief_reports_error_when_git_unavailable(self):
        def runner(argv, **kw):
            raise OSError("git missing")

        result = probe.git_brief("/repo", runner=runner)
        self.assertEqual(result["error"], "git_unavailable")
        self.assertEqual(result["branch"], "")


class WebhookStatusTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        (self.repo / ".git").mkdir()
        self.fetch_head = self.repo / ".git" / "FETCH_HEAD"
        self.fetch_head.write_text("deadbeef\t\tbranch 'main' of example\n", encoding="utf-8")
        self.fetch_mtime = 1772490000
        os.utime(self.fetch_head, (self.fetch_mtime, self.fetch_mtime))

    def test_webhook_status_reads_reflog_and_fetch_head(self):
        pull_epoch = 1772491512
        calls = []

        def runner(argv, **kw):
            calls.append(argv)
            if argv[1] == "reflog":
                return FakeResult(
                    0,
                    f"HEAD@{{{pull_epoch + 100}}}\tcommit: later work\n"
                    f"HEAD@{{{pull_epoch}}}\tpull --ff-only origin main: Fast-forward\n"
                    f"HEAD@{1772400000}\tcommit: old\n",
                )
            if argv[1] == "rev-parse":
                return FakeResult(0, ".git/FETCH_HEAD\n")
            raise AssertionError(argv)

        result = probe.webhook_status(
            self.repo,
            runner=runner,
            health_probe=lambda: {"health": "up", "http_status": 405},
        )
        self.assertEqual(result["ok"], True)
        self.assertEqual(result["port"], 8788)
        self.assertEqual(result["health"], "up")
        self.assertEqual(result["http_status"], 405)
        self.assertEqual(result["last_pull"], probe._iso_from_epoch(pull_epoch))
        self.assertIn("pull --ff-only origin main", result["last_pull_subject"])
        self.assertEqual(result["last_fetch"], probe._iso_from_epoch(self.fetch_mtime))

    def test_read_last_pull_without_pull_entry_or_fetch_head(self):
        self.fetch_head.unlink()

        def runner(argv, **kw):
            if argv[1] == "reflog":
                return FakeResult(0, "HEAD@{1772400000}\tcommit: old work\n")
            if argv[1] == "rev-parse":
                return FakeResult(0, ".git/FETCH_HEAD\n")
            raise AssertionError(argv)

        info = probe.read_last_pull(self.repo, runner=runner)
        self.assertEqual(info, {"last_pull": None, "last_pull_subject": None, "last_fetch": None})

    def test_read_last_pull_handles_git_failures(self):
        info = probe.read_last_pull(
            self.repo, runner=lambda argv, **kw: FakeResult(128, "", "fatal: not a git repository")
        )
        self.assertEqual(info, {"last_pull": None, "last_pull_subject": None, "last_fetch": None})

    def test_webhook_health_up_on_405_method_not_allowed(self):
        err = urlerror.HTTPError(
            "http://127.0.0.1:8788/update",
            405,
            "Method Not Allowed",
            None,
            io.BytesIO(b'{"ok":false,"error":"method_not_allowed"}'),
        )
        opener = mock.Mock()
        opener.open.side_effect = err
        with mock.patch.object(probe, "_opener", return_value=opener):
            self.assertEqual(probe.webhook_health(), {"health": "up", "http_status": 405})

    def test_webhook_health_unexpected_and_down(self):
        not_found = urlerror.HTTPError(
            "http://127.0.0.1:8788/update",
            404,
            "Not Found",
            None,
            io.BytesIO(b'{"ok":false,"error":"not_found"}'),
        )
        opener = mock.Mock()
        opener.open.side_effect = not_found
        with mock.patch.object(probe, "_opener", return_value=opener):
            self.assertEqual(
                probe.webhook_health(), {"health": "unexpected", "http_status": 404}
            )

        down_opener = mock.Mock()
        down_opener.open.side_effect = urlerror.URLError("connection refused")
        with mock.patch.object(probe, "_opener", return_value=down_opener):
            result = probe.webhook_health()
        self.assertEqual(result["health"], "down")
        self.assertIsNone(result["http_status"])
        self.assertEqual(result["error"], "URLError")

    def test_webhook_status_health_down_still_reports_history(self):
        result = probe.webhook_status(
            self.repo,
            runner=lambda argv, **kw: FakeResult(1, "", "fatal"),
            health_probe=lambda: {"health": "down", "http_status": None, "error": "URLError"},
        )
        self.assertEqual(result["health"], "down")
        self.assertIsNone(result["last_pull"])
        self.assertIsNone(result["last_fetch"])


class TailscaleStatusTest(unittest.TestCase):
    def test_parse_tailscale_status_keeps_only_name_online_and_cgnat_ip(self):
        parsed = probe.parse_tailscale_status(json.dumps(TAILSCALE_JSON))
        self.assertEqual(parsed["ok"], True)
        self.assertEqual(parsed["state"], "Running")
        self.assertEqual(
            parsed["self"],
            {"name": "silent-desktop", "online": True, "ip": _cgnat(64, 0, 10)},
        )
        self.assertEqual(
            parsed["peers"],
            [
                {"name": "galaxy-s23", "online": True, "ip": _cgnat(64, 0, 11)},
                {"name": "imac-27", "online": False, "ip": _cgnat(64, 0, 12)},
            ],
        )
        dumped = json.dumps(parsed)
        for hidden in (
            "nodekey-secret",
            "pubkey-secret",
            "NodeKey",
            "PublicKey",
            "example-tailnet.ts.net",
            "fd7a:115c",
        ):
            self.assertNotIn(hidden, dumped)

    def test_parse_tailscale_status_invalid_inputs(self):
        self.assertEqual(probe.parse_tailscale_status(""), {"ok": False, "error": "empty_status"})
        self.assertEqual(probe.parse_tailscale_status("not json"), {"ok": False, "error": "invalid_json"})
        self.assertEqual(probe.parse_tailscale_status("[]"), {"ok": False, "error": "invalid_status"})

    def test_tailscale_status_unavailable_paths(self):
        not_installed = probe.tailscale_status(which=lambda name: None, runner=None)
        self.assertEqual(not_installed["state"], "unavailable")
        self.assertEqual(not_installed["error"], "not_installed")
        self.assertIsNone(not_installed["self"])
        self.assertEqual(not_installed["peers"], [])

        def timeout_runner(argv, **kw):
            raise subprocess.TimeoutExpired(argv, 1)

        timed_out = probe.tailscale_status(
            which=lambda name: "/usr/bin/tailscale", runner=timeout_runner
        )
        self.assertEqual(timed_out["error"], "timeout_or_missing")

        exited = probe.tailscale_status(
            which=lambda name: "/usr/bin/tailscale",
            runner=lambda argv, **kw: FakeResult(1, "", "failed to connect"),
        )
        self.assertEqual(exited["error"], "exit_1")

        bad_json = probe.tailscale_status(
            which=lambda name: "/usr/bin/tailscale",
            runner=lambda argv, **kw: FakeResult(0, "not-json"),
        )
        self.assertEqual(bad_json["error"], "invalid_json")

    def test_tailscale_status_returns_fixture_and_brief_counts(self):
        calls = []

        def runner(argv, *, cwd=None, timeout=None):
            calls.append((argv, timeout))
            return FakeResult(0, json.dumps(TAILSCALE_JSON))

        full = probe.tailscale_status(which=lambda name: "/usr/bin/tailscale", runner=runner)
        self.assertEqual(full["state"], "Running")
        self.assertEqual(calls[0][0], ["/usr/bin/tailscale", "status", "--json"])
        self.assertEqual(calls[0][1], probe.TAILSCALE_TIMEOUT_SECONDS)

        brief = probe._tailscale_brief(which=lambda name: "/usr/bin/tailscale", runner=runner)
        self.assertEqual(brief, {"state": "Running", "peers_online": 1, "peers_total": 2})

        missing_brief = probe._tailscale_brief(which=lambda name: None, runner=runner)
        self.assertEqual(
            missing_brief, {"state": "unavailable", "peers_online": 0, "peers_total": 0}
        )

    def test_find_tailscale_windows_fallback_uses_program_files_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "Tailscale" / "tailscale.exe"
            exe.parent.mkdir()
            exe.write_text("", encoding="utf-8")
            self.assertEqual(
                probe._find_tailscale(
                    lambda name: None, os_name="nt", environ={"ProgramFiles": tmp}
                ),
                str(exe),
            )
            self.assertIsNone(
                probe._find_tailscale(
                    lambda name: None,
                    os_name="nt",
                    environ={"ProgramFiles": str(Path(tmp) / "missing")},
                )
            )
            self.assertIsNone(
                probe._find_tailscale(lambda name: None, os_name="posix", environ={"ProgramFiles": tmp})
            )


class BatchStatusTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = _make_repo(Path(self.tmp.name), 8777)

    def _runner(self, calls):
        def runner(argv, *, cwd=None, timeout=None):
            calls.append((argv, cwd, timeout))
            if argv[:2] == ["git", "status"]:
                return FakeResult(0, "## main...origin/main [ahead 1]\n M changed.py\n")
            if argv[1:3] == ["rev-parse", "--short"]:
                return FakeResult(0, "7e8312ff\n")
            if argv[0].endswith("muse-cli"):
                return FakeResult(0, '{"ok":true}')
            if argv[0].endswith("tailscale"):
                return FakeResult(0, json.dumps(TAILSCALE_JSON))
            raise AssertionError(argv)

        return runner

    def test_batch_status_returns_five_targets_in_one_payload(self):
        calls = []
        which = {"muse-cli": "/usr/bin/muse-cli", "tailscale": "/usr/bin/tailscale"}.get
        result = probe.batch_status(
            self.repo,
            port_probe=lambda port: port in (8777, probe.WEBHOOK_PORT),
            runner=self._runner(calls),
            which=which,
        )
        self.assertEqual(
            set(result),
            {"ok", "ts", "silent_hub", "webhook", "git", "muse_cli", "tailscale"},
        )
        self.assertEqual(result["ok"], True)
        self.assertEqual(result["silent_hub"], "up")
        self.assertEqual(result["webhook"], "up")
        self.assertEqual(
            result["git"],
            {"branch": "main", "head": "7e8312ff", "dirty": 1, "ahead": 1, "behind": 0},
        )
        self.assertEqual(result["muse_cli"], "ok")
        self.assertEqual(
            result["tailscale"], {"state": "Running", "peers_online": 1, "peers_total": 2}
        )
        # 한 줄 JSON으로 직렬화된다
        line = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        self.assertNotIn("\n", line)
        self.assertIn('"silent_hub":"up"', line)
        # muse-cli는 status 하위 명령으로 검사한다
        muse_calls = [argv for argv, _cwd, _timeout in calls if argv[0].endswith("muse-cli")]
        self.assertEqual(muse_calls, [["/usr/bin/muse-cli", "status"]])

    def test_batch_status_reports_missing_tools_without_running_them(self):
        calls = []

        def runner(argv, **kw):
            calls.append(argv)
            if argv[1] == "status":
                return FakeResult(0, "## main...origin/main\n")
            if argv[1] == "rev-parse":
                return FakeResult(0, "abc1234\n")
            raise AssertionError(argv)

        result = probe.batch_status(
            self.repo,
            port_probe=lambda port: False,
            runner=runner,
            which=lambda name: None,
        )
        self.assertEqual(result["silent_hub"], "down")
        self.assertEqual(result["webhook"], "down")
        self.assertEqual(result["muse_cli"], "missing")
        self.assertEqual(
            result["tailscale"], {"state": "unavailable", "peers_online": 0, "peers_total": 0}
        )
        self.assertFalse(any("muse-cli" in argv[0] or "tailscale" in argv[0] for argv in calls))

    def test_muse_cli_state_error_and_timeout(self):
        self.assertEqual(
            probe.muse_cli_state(
                which=lambda name: "/usr/bin/muse-cli",
                runner=lambda argv, **kw: FakeResult(2, "", "error"),
            ),
            "error",
        )

        def timeout_runner(argv, **kw):
            raise subprocess.TimeoutExpired(argv, 1)

        self.assertEqual(
            probe.muse_cli_state(which=lambda name: "/usr/bin/muse-cli", runner=timeout_runner),
            "timeout",
        )

    def test_batch_status_git_unavailable_is_structured(self):
        def runner(argv, **kw):
            raise OSError("git missing")

        result = probe.batch_status(
            self.repo, port_probe=lambda port: False, runner=runner, which=lambda name: None
        )
        self.assertEqual(result["git"]["error"], "git_unavailable")


class CliTest(unittest.TestCase):
    def test_main_ports_check_prints_single_json_line(self):
        payload = {"ok": True, "ports": {"webhook:8788": "closed"}}
        buffer = io.StringIO()
        with mock.patch.object(probe, "ports_check", return_value=payload):
            with contextlib.redirect_stdout(buffer):
                code = probe.main(["--mode", "ports-check"])
        self.assertEqual(code, 0)
        lines = buffer.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0]), payload)

    def test_main_reports_unexpected_error_as_ok_false(self):
        buffer = io.StringIO()
        with mock.patch.object(probe, "run_mode", side_effect=RuntimeError("boom")):
            with contextlib.redirect_stdout(buffer):
                code = probe.main(["--mode", "batch-status"])
        self.assertEqual(code, 1)
        payload = json.loads(buffer.getvalue())
        self.assertEqual(payload["ok"], False)
        self.assertIn("probe_error: RuntimeError: boom", payload["error"])

    def test_cli_subprocess_ports_check_end_to_end(self):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        proc = subprocess.run(
            [sys.executable, str(PROBE_PATH), "--mode", "ports-check"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
            env=env,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.splitlines()
        self.assertEqual(len(lines), 1)
        payload = json.loads(lines[0])
        self.assertEqual(payload["ok"], True)
        self.assertEqual(
            sorted(payload["ports"]),
            ["agent-bridge:14674", "remote-mcp:8790", "silent-hub:8777", "webhook:8788"],
        )
        self.assertTrue(set(payload["ports"].values()) <= {"open", "closed"})


if __name__ == "__main__":
    unittest.main()
