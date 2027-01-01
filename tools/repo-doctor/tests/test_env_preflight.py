"""Unit tests for repo-doctor --env preflight and --check-env-example drift check."""

import contextlib
import io
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

TOOL_DIR = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL_DIR))

import env_example_check  # noqa: E402
import env_preflight  # noqa: E402

DOCTOR_PY = str(TOOL_DIR / "doctor.py")


def run_main(module, root, **kwargs):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = module.main(root, **kwargs)
    return code, out.getvalue()


class EnvPreflightTest(unittest.TestCase):
    def test_env_values_are_never_printed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / ".env").write_text(
                "OPEN_AGENT_RELAY_TOKEN=relay-sentinel-1\nexport SILENT_INBOX_URL='inbox-sentinel-2'\n",
                encoding="utf-8",
            )
            (root / ".env.example").write_text(
                "# example\nFREELLMAPI_BASE_URL=http://example.invalid:3001\n", encoding="utf-8"
            )
            environ = {"HOME": str(root), "SILENT_INBOX_TOKEN": "token-sentinel-3"}
            code, out = run_main(
                env_preflight, root, environ=environ, git_config=lambda _root: ".githooks"
            )
        self.assertEqual(code, 0)
        for sentinel in ("relay-sentinel-1", "inbox-sentinel-2", "token-sentinel-3"):
            self.assertNotIn(sentinel, out)
        self.assertIn("- env key OPEN_AGENT_RELAY_TOKEN: SET", out)
        self.assertIn("- env key SILENT_INBOX_URL: SET", out)
        self.assertIn("- env key SILENT_INBOX_TOKEN: SET", out)
        self.assertIn("- env key OPEN_AGENT_RELAY_URL: MISSING", out)
        self.assertIn("- env key FREELLMAPI_BASE_URL: MISSING", out)
        key_lines = [line for line in out.splitlines() if line.startswith("- env key ")]
        self.assertTrue(key_lines)
        for line in key_lines:
            self.assertIn(line.rsplit(": ", 1)[1], ("SET", "MISSING"))

    def test_hooks_path_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            ok_lines, _ = env_preflight.build_report(root, environ={}, git_config=lambda _r: ".githooks")
            self.assertIn("- hooksPath: .githooks (OK)", ok_lines)
            missing_lines, _ = env_preflight.build_report(root, environ={}, git_config=lambda _r: None)
            self.assertTrue(any(line.startswith("- hooksPath: MISSING") for line in missing_lines))
            other_lines, _ = env_preflight.build_report(root, environ={}, git_config=lambda _r: "hooks")
            self.assertTrue(
                any(
                    line.startswith("- hooksPath: hooks (WARN: expected .githooks")
                    for line in other_lines
                )
            )

    def test_silent_sdk_dir_override_and_default(self):
        path, source = env_preflight.resolve_silent_sdk_dir(
            {"SILENT_SDK_DIR": "/opt/silent_sdk", "HOME": "/home/user"}
        )
        self.assertEqual(path, pathlib.Path("/opt/silent_sdk"))
        self.assertEqual(source, "env override")
        path, source = env_preflight.resolve_silent_sdk_dir({"HOME": "/home/user"})
        self.assertEqual(path, pathlib.Path("/home/user/silent_sdk"))
        self.assertEqual(source, "default")
        path, source = env_preflight.resolve_silent_sdk_dir({"USERPROFILE": "/win/user"})
        self.assertEqual(path, pathlib.Path("/win/user/silent_sdk"))
        self.assertEqual(source, "default")
        with mock.patch.object(env_preflight, "_home_for_user", return_value="/home/operator"):
            path, source = env_preflight.resolve_silent_sdk_dir(
                {"HOME": "/root", "SUDO_USER": "operator"}
            )
        self.assertEqual(path, pathlib.Path("/home/operator/silent_sdk"))
        self.assertEqual(source, "sudo default")
        with mock.patch.object(env_preflight, "_home_for_user", return_value=""):
            path, source = env_preflight.resolve_silent_sdk_dir({"HOME": "/root", "SUDO_USER": "unknown"})
        self.assertEqual(path, pathlib.Path("/root/silent_sdk"))
        self.assertEqual(source, "default")

    def test_silent_sdk_dir_override_shown_in_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            sdk = root / "custom-sdk"
            sdk.mkdir()
            lines, _ = env_preflight.build_report(
                root, environ={"SILENT_SDK_DIR": str(sdk), "HOME": str(root)}, git_config=lambda _r: ".githooks"
            )
            self.assertIn(f"- SILENT_SDK_DIR: {sdk} (env override, OK)", lines)
            missing_lines, _ = env_preflight.build_report(
                root, environ={"HOME": str(root)}, git_config=lambda _r: ".githooks"
            )
            self.assertTrue(
                any("(default, WARN: directory not found)" in line for line in missing_lines)
            )

    def _write_ports(self, root, conflict_section):
        config = root / "config"
        config.mkdir(exist_ok=True)
        (config / "ports.md").write_text(
            "# 포트 대장\n\n## 수신·노출 포트\n\n"
            "| Port | Service | Device/Scope | Protocol/Binding | Source file |\n"
            "| ---: | --- | --- | --- | --- |\n"
            "| 9100 | Printer A | host-a (NAS) | TCP · 0.0.0.0 | `a/compose.yaml:1` |\n"
            "| 9100 | Printer B | host-a (NAS) | HTTP · 0.0.0.0 | `a/compose.yaml:2` |\n"
            "| 9200 | Search A | host-a | TCP · 0.0.0.0 | `b/compose.yaml:1` |\n"
            "| 9200 | Search B | host-a | TCP · 0.0.0.0 | `b/compose.yaml:2` |\n"
            "| 9300 | Other X | host-a | TCP · 0.0.0.0 | `c:1` |\n"
            "| 9300 | Other Y | host-b | TCP · 0.0.0.0 | `c:2` |\n"
            "| 9400 | UDP Svc | host-a | UDP · 0.0.0.0 | `d:1` |\n"
            "| 9400 | TCP Svc | host-a | TCP · 0.0.0.0 | `d:2` |\n\n"
            "## 충돌·불일치\n\n" + conflict_section + "\n",
            encoding="utf-8",
        )

    def test_port_overlap_documented_warns_and_undocumented_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._write_ports(
                root,
                "### 1. host-a TCP `9100` overlap (documented)\n\n"
                "- reference: `x/compose.yaml:9200`",
            )
            code, out = run_main(
                env_preflight, root, environ={"HOME": tmp}, git_config=lambda _r: ".githooks"
            )
            self.assertEqual(code, 1)
            self.assertIn("port overlap (WARN, documented in config/ports.md): 9100/TCP on host-a", out)
            self.assertIn("port overlap (ERROR, undocumented): 9200/TCP on host-a", out)
            self.assertNotIn("port overlap", out.split("port overlap (WARN", 1)[0])
            self.assertNotIn("9300", out)
            self.assertNotIn("9400", out)
            self.assertIn("ports registry: 8 entries, 2 overlap(s), 1 undocumented", out)

    def test_port_overlap_all_documented_exits_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            self._write_ports(
                root,
                "### 1. host-a TCP 9100 overlap\n\n### 2. host-a TCP 9200 overlap",
            )
            code, out = run_main(
                env_preflight, root, environ={"HOME": tmp}, git_config=lambda _r: ".githooks"
            )
            self.assertEqual(code, 0)
            self.assertIn("ports registry: 8 entries, 2 overlap(s), 0 undocumented", out)
            self.assertIn("env preflight: OK", out)


class EnvExampleCheckTest(unittest.TestCase):
    def test_detects_missing_keys_and_ignores_optional_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / ".env.example").write_text(
                "# documented\nDOC_KEY=1\n# DISABLED_KEY=\n", encoding="utf-8"
            )
            (root / "app.py").write_text(
                "import os\n"
                "A = os.getenv('REQUIRED_PY')\n"
                "B = os.getenv('OPTIONAL_PY', 'x')\n"
                "C = os.environ.get('FALLBACK_PY') or 'x'\n"
                "D = os.environ.get('DOC_KEY')\n"
                "os.environ['ASSIGNED_KEY'] = 'x'\n"
                "E = os.environ['HARD_PY']\n"
                "if os.environ['COMPARED_PY'] == 'x':\n"
                "    pass\n",
                encoding="utf-8",
            )
            (root / "web.mjs").write_text(
                "const a = process.env.REQUIRED_JS;\n"
                "process.env.ASSIGNED_JS = '1';\n"
                "const b = process.env['DOC_KEY'];\n"
                "const c = process.env.OPTIONAL_JS || 'x';\n"
                "const d = process.env['OPTIONAL_JS2'] ?? 'x';\n"
                "const e = process.env.COMPARED_JS === 'x';\n",
                encoding="utf-8",
            )
            (root / "unrelated.bin").write_bytes(b"\x00\xff\xfe binary")
            (root / "compose.yaml").write_text(
                "services:\n"
                "  app:\n"
                "    environment:\n"
                "      A: ${REQ_COMPOSE:?need it}\n"
                "      B: ${OPT_COMPOSE:-default}\n"
                "      C: ${DOC_KEY}\n",
                encoding="utf-8",
            )
            (root / "sub").mkdir()
            (root / "sub" / "script.ps1").write_text(
                "$t = Get-SilentSecret -Name 'ROOT_SECRET'\n", encoding="utf-8"
            )
            code, out = run_main(env_example_check, root)
            self.assertEqual(code, 1)
            for key in (
                "REQUIRED_PY",
                "HARD_PY",
                "COMPARED_PY",
                "REQUIRED_JS",
                "COMPARED_JS",
                "REQ_COMPOSE",
                "ROOT_SECRET",
            ):
                self.assertIn(f"  - {key}:", out)
            for key in (
                "OPTIONAL_PY",
                "FALLBACK_PY",
                "ASSIGNED_KEY",
                "ASSIGNED_JS",
                "OPTIONAL_JS",
                "OPTIONAL_JS2",
                "OPT_COMPOSE",
                "DOC_KEY",
                "DISABLED_KEY",
            ):
                self.assertNotIn(f"  - {key}:", out)
            self.assertIn("checked 1 example file(s), 7 missing key(s)", out)

            (root / ".env.example").write_text(
                "DOC_KEY=1\n# DISABLED_KEY=\n"
                "REQUIRED_PY=\nHARD_PY=\nCOMPARED_PY=\n"
                "REQUIRED_JS=\nCOMPARED_JS=\nREQ_COMPOSE=\n# ROOT_SECRET=\n",
                encoding="utf-8",
            )
            code, out = run_main(env_example_check, root)
            self.assertEqual(code, 0)
            self.assertIn("checked 1 example file(s), 0 missing key(s)", out)

    def test_nested_example_owns_its_subtree(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / ".env.example").write_text("ROOT_KEY=1\n", encoding="utf-8")
            (root / "sub").mkdir()
            (root / "sub" / ".env.example").write_text("SUB_KEY=1\n", encoding="utf-8")
            (root / "sub" / "app.py").write_text(
                "import os\nA = os.getenv('SUB_KEY')\nB = os.getenv('SUB_NEW')\n", encoding="utf-8"
            )
            findings = env_example_check.check(root)
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0]["example"], "sub/.env.example")
            self.assertEqual(sorted(findings[0]["missing"]), ["SUB_NEW"])

    def test_unreadable_source_file_fails_the_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / ".env.example").write_text("DOC_KEY=1\n", encoding="utf-8")
            (root / "app.py").write_text(
                "import os\nA = os.getenv('DOC_KEY')\n", encoding="utf-8"
            )
            real_read = env_example_check._read_text

            def fake_read(path):
                if path.name == "app.py":
                    raise PermissionError("denied")
                return real_read(path)

            with mock.patch.object(env_example_check, "_read_text", side_effect=fake_read):
                code, out = run_main(env_example_check, root)
        self.assertEqual(code, 1)
        self.assertIn("- unreadable file skipped: app.py", out)
        self.assertIn("scan incomplete: 1 unreadable file(s)", out)


class DoctorCliDispatchTest(unittest.TestCase):
    def test_env_flag_dispatches(self):
        with tempfile.TemporaryDirectory() as tmp:
            done = subprocess.run(
                [sys.executable, DOCTOR_PY, "--env", tmp],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("env preflight (read-only)", done.stdout)

    def test_check_env_example_flag_dispatches(self):
        with tempfile.TemporaryDirectory() as tmp:
            done = subprocess.run(
                [sys.executable, DOCTOR_PY, "--check-env-example", tmp],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("checked 0 example file(s)", done.stdout)

    def test_default_doctor_mode_is_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "devices").mkdir()
            (root / "README.md").write_text("# test repo\n", encoding="utf-8")
            done = subprocess.run(
                [sys.executable, DOCTOR_PY, tmp],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("[확정 검사 포함]", done.stdout)


if __name__ == "__main__":
    unittest.main()
