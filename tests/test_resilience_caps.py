"""Static resilience-cap guard for device-and-setup.md section 5.

Checks the operational reliability caps: a long-running autostart task registers
with RestartCount 3 and a 1-minute interval (and nothing asks for more than 3),
systemd units with Restart= declare RestartSec and a start-rate cap, launchd
KeepAlive agents declare a ThrottleInterval backoff, and no new unbounded
`while ($true)` / `while true` loop or unbounded `.log` redirect is introduced
without a documented intentional exception.
"""

import importlib.util
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCAN_ROOTS = ("devices", "tools")

# One-shot / on-demand Register-AutostartTask call sites: not long-running
# daemons, so no automatic crash restart is registered.
AUTOSTART_ONESHOT_EXEMPT = {
    "devices/generic-windows/scripts/setup-log-shipper.ps1":
        "logon retry upload task, exits after one delivery attempt",
    "devices/generic-windows/scripts/setup-autologon.ps1":
        "manual one-shot Autologon window launcher",
    "devices/desktop/scripts/setup-phonebox-server.ps1":
        "temporary launch/install tasks, unregistered in finally",
    "devices/desktop/scripts/setup-hermes-mobile.ps1":
        "temporary setup wrapper task, unregistered in finally",
    "devices/generic-windows/scripts/setup-tailremote.ps1":
        "temporary interactive launch task, unregistered in finally",
    "devices/desktop/scripts/setup-sandbox.ps1":
        "logon sandbox window launcher that exits after positioning the window",
    "tools/agent-auto-resume/register-task.ps1":
        "repeating one-shot worker driven by its repetition trigger",
    "tools/agent-headless/register-agent-task.ps1":
        "on-demand agent command task (no trigger, one-shot by default)",
    "tools/channel-ops/register-task.ps1":
        "daily one-shot job with a 30-minute execution time limit",
}

# Unbounded loops that are intentional (documented in section 5) or are not
# restart/supervisor loops at all.
UNBOUNDED_LOOP_EXEMPT = {
    "devices/desktop/scripts/run-phonebox-nas-tunnel.ps1":
        "intentional 5s ssh reconnect wrapper: conhost drops the child exit code",
    "devices/pi4-display/scripts/setup_bluetooth_speaker_bridge.sh":
        "intentional 30s Bluetooth speaker reconnect watcher",
    "tools/silent-hub/youtube/youtube-ad-skip.ps1":
        "window polling watcher, not a restart loop",
    "tools/silent-hub/youtube/youtube-auto-resume.ps1":
        "prompt and ad-pause polling watcher, not a restart loop",
    "devices/desktop/scripts/setup-codyssey-claude.ps1":
        "interactive API key prompt loop",
    "devices/desktop/scripts/setup-hostname.ps1":
        "interactive hostname prompt loop",
    "devices/pi4-display/scripts/setup_magic_mirror.sh":
        "interactive coordinate/choice prompt loops",
    "tools/bw-session/bw-session.ps1":
        "interactive masked password input loop",
    "tools/silent-hub/scrcpy/connect-scrcpy.sh":
        "comma-separated argument parsing loop",
}

# Redirects to a .log file whose rotation is handled elsewhere or which are not
# a single growing service log.
LOG_REDIRECT_EXEMPT = {
    "devices/ds218plus/projects/silent-inbox/run.sh":
        "rotates server.log at 1 MB x 3 with 14-day pruning before each start",
    "devices/silent-oracle-1/scripts/setup-a1-retry.sh":
        "check_a1_capacity.py rotates ~/a1-capacity.log before each cron run",
    "devices/silent-oracle-1/scripts/setup-low-usage-alert.sh":
        "the generated low-usage-alert.sh rotates ~/low-usage-alert.log before logging",
}

PS_WHILE_TRUE = re.compile(r"while\s*\(\s*\$true\s*\)", re.I)
SH_WHILE_TRUE = re.compile(r"while\s+(?:true|:)\b")
LOG_REDIRECT = re.compile(r"(?:\*?>>|\btee\s+-a)\s*[^\n]*\.log")
PER_RUN_SETUP_LOG = re.compile(r"\$log_dir/setup\.log")


def _iter_files(suffix):
    for base in SCAN_ROOTS:
        for path in sorted((ROOT / base).rglob(f"*{suffix}")):
            rel = path.relative_to(ROOT).as_posix()
            if any(marker in f"/{rel}" for marker in
                   ("/upstream/", "/tests/", "/test/", "/node_modules/")):
                continue
            yield rel, path


def _ps_statements(text):
    """Yield (start_line, joined_statement) joining trailing-backtick continuations."""
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        start = index + 1
        full = lines[index]
        while full.rstrip().endswith("`") and index + 1 < len(lines):
            index += 1
            full = full.rstrip()[:-1].rstrip() + " " + lines[index].strip()
        yield start, full
        index += 1


def _heredocs(text):
    """Yield bodies of `cat > ... <<'TAG'` ... TAG heredocs."""
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        match = re.search(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?\s*$", lines[index])
        if match and "cat " in lines[index]:
            tag = match.group(1)
            body = []
            index += 1
            while index < len(lines) and lines[index].strip() != tag:
                body.append(lines[index])
                index += 1
            yield "\n".join(body)
        index += 1


def _systemd_units():
    for rel, path in _iter_files(".service"):
        yield rel, path.read_text(encoding="utf-8-sig", errors="replace")
    for rel, path in _iter_files(".sh"):
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        for body in _heredocs(text):
            if "[Service]" in body:
                yield rel, body


def _launchd_plists():
    for rel, path in _iter_files(".plist"):
        yield rel, path.read_text(encoding="utf-8-sig", errors="replace")
    for rel, path in _iter_files(".sh"):
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        for body in _heredocs(text):
            if "<plist" in body:
                yield rel, body


def autostart_missing_restart_cap():
    violations = []
    for rel, path in _iter_files(".ps1"):
        if path.name == "lib-autostart.ps1" or rel in AUTOSTART_ONESHOT_EXEMPT:
            continue
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        for start, statement in _ps_statements(text):
            if statement.lstrip().startswith("#") or "Register-AutostartTask" not in statement:
                continue
            has_count = re.search(r"-RestartCount\s+3\b", statement)
            has_interval = re.search(r"-RestartIntervalMinutes\s+1\b", statement)
            if not (has_count and has_interval):
                violations.append(f"{rel}:{start}")
    return violations


class ResilienceCapsRegressionTest(unittest.TestCase):
    def test_autostart_daemons_declare_restart_cap(self):
        self.assertEqual(autostart_missing_restart_cap(), [])

    def test_exempt_lists_are_not_stale(self):
        for rel in (*AUTOSTART_ONESHOT_EXEMPT, *UNBOUNDED_LOOP_EXEMPT, *LOG_REDIRECT_EXEMPT):
            self.assertTrue((ROOT / rel).is_file(), f"stale exemption: {rel}")

    def test_no_restart_count_above_cap(self):
        violations = []
        pattern = re.compile(r"(?:-RestartCount\s+|RestartCount\s*=\s*)(\d+)")
        for rel, path in _iter_files(".ps1"):
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            for start, statement in _ps_statements(text):
                if statement.lstrip().startswith("#"):
                    continue
                for match in pattern.finditer(statement):
                    if int(match.group(1)) > 3:
                        violations.append(f"{rel}:{start}: RestartCount {match.group(1)}")
        self.assertEqual(violations, [])

    def test_systemd_units_have_backoff_and_start_limit(self):
        violations = []
        for rel, unit in _systemd_units():
            if not re.search(r"^Restart=(?:always|on-failure)\s*$", unit, re.M):
                continue
            if not re.search(r"^RestartSec=\d+", unit, re.M):
                violations.append(f"{rel}: Restart= without RestartSec backoff")
            burst = re.search(r"^StartLimitBurst=(\d+)\s*$", unit, re.M)
            if not burst or int(burst.group(1)) > 3:
                violations.append(f"{rel}: missing or excessive StartLimitBurst")
            if not re.search(r"^StartLimitIntervalSec=\d+", unit, re.M):
                violations.append(f"{rel}: missing StartLimitIntervalSec")
        self.assertEqual(violations, [])

    def test_launchd_keepalive_agents_have_throttle_interval(self):
        violations = []
        for rel, plist in _launchd_plists():
            if not re.search(r"<key>KeepAlive</key>\s*<true\s*/>", plist):
                continue
            match = re.search(r"<key>ThrottleInterval</key>\s*<integer>(\d+)</integer>", plist)
            if not match or int(match.group(1)) < 1:
                violations.append(rel)
        self.assertEqual(violations, [])

    def test_no_new_unbounded_loop(self):
        violations = []
        for suffix, pattern in ((".ps1", PS_WHILE_TRUE), (".sh", SH_WHILE_TRUE)):
            for rel, path in _iter_files(suffix):
                if rel in UNBOUNDED_LOOP_EXEMPT:
                    continue
                text = path.read_text(encoding="utf-8-sig", errors="replace")
                for number, line in enumerate(text.splitlines(), 1):
                    if line.strip().startswith("#"):
                        continue
                    if pattern.search(line):
                        violations.append(f"{rel}:{number}")
        self.assertEqual(violations, [])

    def test_no_new_unbounded_log_redirect(self):
        violations = []
        for rel, path in (*_iter_files(".sh"), *_iter_files(".ps1")):
            if rel in LOG_REDIRECT_EXEMPT:
                continue
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            for number, line in enumerate(text.splitlines(), 1):
                stripped = line.strip()
                if stripped.startswith("#") or PER_RUN_SETUP_LOG.search(line):
                    continue
                if LOG_REDIRECT.search(line):
                    violations.append(f"{rel}:{number}: {stripped[:100]}")
        self.assertEqual(violations, [])

    def test_a1_capacity_rotates_redirected_log(self):
        module_path = ROOT / "devices/silent-oracle-1/projects/a1-capacity-alert/check_a1_capacity.py"
        sys.path.insert(0, str(module_path.parent))
        try:
            spec = importlib.util.spec_from_file_location("check_a1_capacity_resilience", module_path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            with tempfile.TemporaryDirectory() as tmp:
                log_path = Path(tmp) / "a1-capacity.log"
                log_path.write_bytes(b"x" * (module.silent_log.MAX_LOG_BYTES + 1))
                old = os.environ.get("A1_CAPACITY_LOG")
                os.environ["A1_CAPACITY_LOG"] = str(log_path)
                try:
                    module.rotate_stdout_log()
                    self.assertFalse(log_path.exists())
                    old_copy = Path(str(log_path) + ".1")
                    self.assertTrue(old_copy.exists())
                    expired = time.time() - 15 * 86400
                    os.utime(old_copy, (expired, expired))
                    module.rotate_stdout_log()
                    self.assertFalse(old_copy.exists())
                finally:
                    if old is None:
                        os.environ.pop("A1_CAPACITY_LOG", None)
                    else:
                        os.environ["A1_CAPACITY_LOG"] = old
        finally:
            sys.path.remove(str(module_path.parent))


if __name__ == "__main__":
    unittest.main()
