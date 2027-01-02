"""Static call-site guard for the setup log shipper.

Regression: devices/desktop/scripts/setup-claude-settings.ps1 called
devices/generic-windows/scripts/setup-log-shipper.ps1 with -BundlePath, which
the shipper never declared. The caller runs with $ErrorActionPreference = 'Stop',
so the claude-settings step failed every time ~/.claude already existed.

The guard parses the shipper's param() block, checks every named parameter at
every setup-log-shipper.ps1 call site in tracked files (direct path or a
variable assigned from that path) is declared, checks the claude settings
backup stays local instead of calling the shipper, and checks the long options
used with devices/_shared/setup_log_shipper.sh by tools/shared/run_modules.sh
are handled by that script.
"""

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHIPPER_PS1 = "devices/generic-windows/scripts/setup-log-shipper.ps1"
SHIPPER_SH = "devices/_shared/setup_log_shipper.sh"
RUN_MODULES = "tools/shared/run_modules.sh"
CLAUDE_SETTINGS = "devices/desktop/scripts/setup-claude-settings.ps1"

BINARY_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".zip", ".pdf",
    ".woff", ".woff2", ".ttf", ".mp3", ".mp4", ".wav", ".pyc",
}
PS1_PARAM_TOKEN = re.compile(r"(?<![\w-])-([A-Za-z][A-Za-z0-9_]*)")


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8-sig")


def _tracked_text_files():
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode("utf-8")
    for rel in out.split("\0"):
        if not rel:
            continue
        path = ROOT / rel
        if path.suffix.lower() in BINARY_SUFFIXES:
            continue
        try:
            yield rel, path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue


def _ps1_param_names(text):
    block = re.search(r"^param\s*\((.*?)^\s*\)", text, re.S | re.M)
    if not block:
        raise AssertionError("param() block not found")
    return set(re.findall(r"\$([A-Za-z_][A-Za-z0-9_]*)", block.group(1)))


def _ps1_shipper_call_parameters(rel, text):
    """Yield (line_no, parameter_name) for named arguments passed to the shipper."""
    aliases = set(re.findall(
        r"\$([A-Za-z_][A-Za-z0-9_]*)\s*=\s*[^\r\n]*setup-log-shipper\.ps1", text
    ))
    for line_no, line in enumerate(text.splitlines(), 1):
        tails = []
        if "setup-log-shipper.ps1" in line:
            tails.append(line.rsplit("setup-log-shipper.ps1", 1)[1])
        for alias in aliases:
            match = re.search(r"&\s*\"?\$" + re.escape(alias) + r"\b", line)
            if match:
                tails.append(line[match.end():])
        for tail in tails:
            # Stop at a comment so prose after the call is not read as a switch.
            tail = re.split(r"(?<!['\"])#", tail, maxsplit=1)[0]
            for name in PS1_PARAM_TOKEN.findall(tail):
                yield line_no, name


class SetupLogShipperCallSiteTest(unittest.TestCase):
    def test_ps1_shipper_declares_the_expected_parameters(self):
        params = _ps1_param_names(_read(SHIPPER_PS1))
        self.assertEqual(
            params,
            {
                "LogDir", "FailedSteps", "Device", "RetryOnly",
                "EnableLogonRetryTask", "TestConfigured",
            },
        )
        self.assertNotIn("BundlePath", params)

    def test_every_ps1_shipper_call_site_uses_declared_parameters(self):
        params = _ps1_param_names(_read(SHIPPER_PS1))
        violations = []
        call_count = 0
        for rel, text in _tracked_text_files():
            if rel == "tests/test_setup_log_shipper_calls.py":
                continue  # this file documents the old bad call in its docstring
            for line_no, name in _ps1_shipper_call_parameters(rel, text):
                call_count += 1
                if name not in params:
                    violations.append(f"{rel}:{line_no}: -{name}")
        self.assertEqual(violations, [])
        # Desktop, generic-windows, thinkpad-s2-2g, titan-s260 and the docs
        # must keep at least the known call sites visible to this guard.
        self.assertGreaterEqual(call_count, 10)

    def test_claude_settings_backup_stays_local(self):
        text = _read(CLAUDE_SETTINGS)
        self.assertNotIn("setup-log-shipper", text)
        self.assertNotIn("-BundlePath", text)
        # The existing global ~/.claude folder is still zipped before the merge.
        self.assertIn("Compress-Archive -Path (Join-Path $claudeHome '*') -DestinationPath $zipPath -Force", text)
        self.assertIn("Write-LogConsole 'setup-claude-settings' \"Claude Code: zipped current global settings to $zipPath as a local backup\"", text)
        # The shipper path is still the real shared module (guards renames).
        self.assertTrue((ROOT / "devices" / "generic-windows" / "scripts" / "setup-log-shipper.ps1").is_file())

    def test_bash_shipper_handles_the_flags_run_modules_passes(self):
        shipper = _read(SHIPPER_SH)
        case_block = re.search(r'case "\$1" in(.*?)esac', shipper, re.S)
        self.assertIsNotNone(case_block)
        handled = set(re.findall(r"(--[a-z][a-z-]*)\)", case_block.group(1)))
        if re.search(r'==\s*"--is-configured"', shipper):
            handled.add("--is-configured")
        self.assertTrue({"--retry-only", "--log-dir", "--device", "--failed", "--is-configured"} <= handled)
        runner = _read(RUN_MODULES)
        passed = set(re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", runner))
        self.assertTrue({"--retry-only", "--log-dir", "--device", "--failed", "--is-configured"} <= passed)
        self.assertEqual(passed - handled, set())


if __name__ == "__main__":
    unittest.main()
