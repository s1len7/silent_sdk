"""check-silent-log.sh의 무음 예외·콘솔 출력 우회 검사 회귀 테스트."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / ".githooks" / "check-silent-log.sh"
HAVE_SHELL = shutil.which("sh") is not None and shutil.which("git") is not None
TOOLS = "tools"
DEVICES = "devices"

CLEAN_PY = (
    "from silent_log import silent_log\n\n"
    "try:\n"
    "    run()\n"
    "except Exception:  # ignore: optional config\n"
    "    pass\n"
)
CLEAN_PS1 = "try {\n    Do-Thing\n} catch { }  # ignore: already closed\n"
CLEAN_SH = "#!/bin/sh\n. silent-log/silent-log.sh\nlog_console info hello\n"


@unittest.skipUnless(HAVE_SHELL, "sh and git are required")
class CheckSilentLogTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "test")
        self.git("config", "user.email", "test@example.invalid")
        (self.repo / "README.md").write_text("init\n", encoding="utf-8")
        self.git("add", "README.md")
        self.git("commit", "-q", "-m", "init")

    def tearDown(self):
        self._tmp.cleanup()

    def git(self, *args):
        return subprocess.run(
            ["git", *args], cwd=self.repo, capture_output=True, text=True, check=True
        )

    def write(self, rel, text):
        target = self.repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return rel

    def hook(self, *args):
        return subprocess.run(
            ["sh", str(HOOK), *args], cwd=self.repo, capture_output=True, text=True
        )

    def stage_all_and_run(self):
        self.git("add", "-A")
        return self.hook()

    def test_clean_tools_pass(self):
        self.write("/".join((TOOLS, "demo", "clean.py")), CLEAN_PY)
        self.write("/".join((TOOLS, "demo", "clean.ps1")), CLEAN_PS1)
        self.write("/".join((TOOLS, "demo", "clean.sh")), CLEAN_SH)
        result = self.stage_all_and_run()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_bare_except_fails(self):
        self.write(
            "/".join((TOOLS, "demo", "bare.py")),
            "from silent_log import silent_log\n\n"
            "try:\n"
            "    run()\n"
            "except:\n"
            "    fallback()\n",
        )
        result = self.stage_all_and_run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("silent bare except", result.stdout)

    def test_except_pass_fails_without_reason(self):
        self.write(
            "/".join((TOOLS, "demo", "swallow.py")),
            "from silent_log import silent_log\n\n"
            "try:\n"
            "    run()\n"
            "except Exception:\n"
            "    pass\n",
        )
        result = self.stage_all_and_run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("pass-only body", result.stdout)

    def test_except_pass_with_silent_log_exception_passes(self):
        self.write(
            "/".join((TOOLS, "demo", "documented.py")),
            "from silent_log import silent_log\n\n"
            "try:\n"
            "    run()\n"
            "except Exception:  # silent-log-exception: optional config\n"
            "    pass\n",
        )
        result = self.stage_all_and_run()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_empty_catch_powershell_fails(self):
        self.write(
            "/".join((TOOLS, "demo", "swallow.ps1")),
            "try {\n    Do-Thing\n} catch {}\n",
        )
        result = self.stage_all_and_run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("empty catch block", result.stdout)

    def test_empty_catch_javascript_fails(self):
        self.write(
            "/".join((TOOLS, "demo", "swallow.js")),
            "try { work(); } catch (e) {}\n",
        )
        result = self.stage_all_and_run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("empty catch block", result.stdout)

    def test_write_host_without_silent_log_fails(self):
        self.write("/".join((TOOLS, "demo", "host.ps1")), 'Write-Host "hello"\n')
        result = self.stage_all_and_run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Write-Host without silent-log", result.stdout)

    def test_echo_without_silent_log_fails(self):
        self.write("/".join((TOOLS, "demo", "echo.sh")), "#!/bin/sh\necho hello\n")
        result = self.stage_all_and_run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("echo without silent-log", result.stdout)

    def test_untouched_legacy_violation_passes(self):
        legacy = "/".join((TOOLS, "demo", "legacy.py"))
        self.write(
            legacy,
            "from silent_log import silent_log\n\n"
            "try:\n"
            "    run()\n"
            "except Exception:\n"
            "    pass\n",
        )
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "legacy")
        # 기존 위반 줄은 그대로 두고 다른 줄만 바꾼다.
        self.write(
            legacy,
            "from silent_log import silent_log\n\n"
            "# updated\n\n"
            "try:\n"
            "    run()\n"
            "except Exception:\n"
            "    pass\n",
        )
        result = self.stage_all_and_run()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_setup_script_without_silent_log_still_fails(self):
        self.write(
            "/".join((DEVICES, "demo", "scripts", "setup-demo.sh")),
            "#!/bin/sh\necho setup\n",
        )
        result = self.stage_all_and_run()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing silent-log usage", result.stdout)

    def test_explicit_file_argument_checks_whole_file(self):
        rel = self.write(
            "/".join((TOOLS, "demo", "arg.py")),
            "from silent_log import silent_log\n\n"
            "try:\n"
            "    run()\n"
            "except Exception:\n"
            "    pass\n",
        )
        result = self.hook(rel)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("pass-only body", result.stdout)


if __name__ == "__main__":
    unittest.main()
