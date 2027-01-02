"""Privacy guards for opt-in SSH key registration and setup log shipping.

Blocker 1: devices/generic-windows/scripts/setup-openssh-server.ps1 must not
register a hardcoded personal SSH key or GitHub handle by default.
Blocker 2: the setup log shippers must not embed a personal receive endpoint,
sendm8 form id or RSA public key; shipping is opt-in and skips when unconfigured.
"""

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

OPENSSH_SCRIPT = "devices/generic-windows/scripts/setup-openssh-server.ps1"
SHIPPER_SH = "devices/_shared/setup_log_shipper.sh"
SHIPPER_PS1 = "devices/generic-windows/scripts/setup-log-shipper.ps1"
RUN_MODULES = "tools/shared/run_modules.sh"
GENERIC_SETUP = "devices/generic-windows/setup.ps1"
GENERIC_README = "devices/generic-windows/README.md"

TARGET_FILES = (
    OPENSSH_SCRIPT,
    SHIPPER_SH,
    SHIPPER_PS1,
    RUN_MODULES,
    GENERIC_SETUP,
    GENERIC_README,
)

# Personal values removed in the blocker 1/2 scrub. Patterns are structural so
# the test itself does not carry the removed key material or identifiers.
FORBIDDEN_PATTERNS = (
    ("hardcoded GitHub key fetch", re.compile(r"github\.com/[A-Za-z0-9_.-]+\.keys")),
    ("hardcoded Ed25519 public key", re.compile(r"ssh-ed25519\s+AAAA")),
    ("embedded PEM public key", re.compile(r"-----BEGIN PUBLIC KEY-----")),
    ("embedded base64 key blob", re.compile(r"[A-Za-z0-9+/]{120,}={0,2}")),
    ("personal Worker domain", re.compile(r"workers\.dev|s1lentium", re.IGNORECASE)),
    ("built-in sendm8 form id (bash)", re.compile(r"SILENT_LOG_SENDM8_FORM:-\s*[A-Za-z0-9]")),
    ("built-in sendm8 form id (PowerShell)", re.compile(r"else\s*\{\s*'[a-z0-9]{6,}'\s*\}")),
    ("embedded RSA modulus literal", re.compile(r"PublicKeyModulus\s*=\s*'[A-Za-z0-9+/=]{40,}'")),
)


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8-sig")


class SetupPrivacyRegressionTest(unittest.TestCase):
    def test_target_files_have_no_personal_key_or_inbox_literals(self):
        violations = []
        for rel in TARGET_FILES:
            text = _read(rel)
            for label, pattern in FORBIDDEN_PATTERNS:
                match = pattern.search(text)
                if match:
                    violations.append(f"{rel}: {label}: {match.group(0)[:40]}")
        self.assertEqual(violations, [])

    def test_openssh_keys_are_opt_in_with_safe_default(self):
        text = _read(OPENSSH_SCRIPT)
        self.assertIn("[string]$GithubUser = ''", text)
        self.assertIn("[string]$AuthorizedKey = ''", text)
        self.assertIn("$env:OPENSSH_GITHUB_USER", text)
        self.assertIn("$env:OPENSSH_AUTHORIZED_KEY", text)
        self.assertIn("'OPENSSH_GITHUB_USER'", text)
        self.assertIn("'OPENSSH_AUTHORIZED_KEY'", text)
        self.assertIn("github.com/$githubUser.keys", text)
        self.assertIn("No admin SSH keys configured", text)
        self.assertNotIn("'s1len7'", text)
        self.assertNotIn('"s1len7"', text)
        # Explicit keys are tagged so -Cleanup removes only script-managed lines.
        self.assertIn("silent-sdk-authorized", text)

    def test_shippers_require_explicit_configuration(self):
        sh = _read(SHIPPER_SH)
        self.assertIn('sendm8_form="${SILENT_LOG_SENDM8_FORM:-}"', sh)
        self.assertIn("SILENT_SDK_LOG_PUBKEY_FILE", sh)
        self.assertIn("shipping_configured", sh)
        self.assertIn("--is-configured", sh)
        self.assertIn("not configured", sh)
        self.assertNotIn("public_key_pem=", sh)

        ps = _read(SHIPPER_PS1)
        self.assertIn("[switch]$TestConfigured", ps)
        self.assertIn("SILENT_INBOX_URL", ps)
        self.assertIn("SILENT_INBOX_TOKEN", ps)
        self.assertIn("SILENT_SDK_LOG_PUBKEY", ps)
        self.assertIn("SILENT_LOG_SENDM8_FORM", ps)
        self.assertIn("ShippingConfigured", ps)
        self.assertIn("not configured", ps)

        run_modules = _read(RUN_MODULES)
        self.assertIn('--is-configured', run_modules)
        setup = _read(GENERIC_SETUP)
        self.assertIn("-TestConfigured", setup)

    def test_docs_describe_opt_in_configuration(self):
        readme = _read(GENERIC_README)
        for key in (
            "OPENSSH_GITHUB_USER",
            "OPENSSH_AUTHORIZED_KEY",
            "SILENT_SDK_LOG_PUBKEY",
            "SILENT_INBOX_URL",
            "SILENT_INBOX_TOKEN",
            "SILENT_LOG_SENDM8_FORM",
        ):
            self.assertIn(key, readme)
        self.assertNotIn("Muse 에이전트", readme)
        self.assertNotIn("s1len7.keys", readme)

    def test_bash_shipper_skips_quietly_when_unconfigured(self):
        if shutil.which("bash") is None:
            self.skipTest("bash not available")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            script = tmp_dir / "setup_log_shipper.sh"
            shutil.copy2(ROOT / SHIPPER_SH, script)
            log_dir = tmp_dir / "logs"
            log_dir.mkdir()
            (log_dir / "setup.log").write_text("step failed\n", encoding="utf-8")

            env = {k: v for k, v in os.environ.items() if not k.startswith("SILENT_")}
            env.pop("XDG_DATA_HOME", None)
            env["HOME"] = str(tmp_dir / "home")
            env["XDG_DATA_HOME"] = str(tmp_dir / "xdg")
            queue_dir = Path(env["XDG_DATA_HOME"]) / "silent-sdk" / "log-queue"

            probe = subprocess.run(
                ["bash", str(script), "--is-configured"],
                env=env, capture_output=True, text=True, check=False,
            )
            self.assertEqual(probe.returncode, 1, probe.stderr)

            skipped = subprocess.run(
                ["bash", str(script), "--log-dir", str(log_dir), "--device", "test", "--failed", "step1"],
                env=env, capture_output=True, text=True, check=False,
            )
            self.assertEqual(skipped.returncode, 0, skipped.stderr)
            self.assertIn("not configured", skipped.stdout)
            self.assertFalse(queue_dir.exists() and any(queue_dir.iterdir()))
            self.assertTrue((log_dir / "setup.log").is_file())

            retry = subprocess.run(
                ["bash", str(script), "--retry-only"],
                env=env, capture_output=True, text=True, check=False,
            )
            self.assertEqual(retry.returncode, 0, retry.stderr)
            self.assertEqual(retry.stdout, "")

            # Endpoint, token and public key file configured through .env enable the opt-in.
            pubkey = tmp_dir / "pub.pem"
            pubkey.write_text("placeholder\n", encoding="utf-8")
            (tmp_dir / ".env").write_text(
                "SILENT_INBOX_URL=https://example.invalid/api/log\n"
                "SILENT_INBOX_TOKEN=dummy-token\n"
                "SILENT_SDK_LOG_PUBKEY_FILE=pub.pem\n",
                encoding="utf-8",
            )
            configured = subprocess.run(
                ["bash", str(script), "--is-configured"],
                env=env, capture_output=True, text=True, check=False,
            )
            self.assertEqual(configured.returncode, 0, configured.stderr)

    def test_bash_shipper_env_configuration_enables_opt_in(self):
        if shutil.which("bash") is None:
            self.skipTest("bash not available")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            script = tmp_dir / "setup_log_shipper.sh"
            shutil.copy2(ROOT / SHIPPER_SH, script)
            pubkey = tmp_dir / "pub.pem"
            pubkey.write_text("placeholder\n", encoding="utf-8")
            env = {k: v for k, v in os.environ.items() if not k.startswith("SILENT_")}
            env.update({
                "SILENT_INBOX_URL": "https://example.invalid/api/log",
                "SILENT_INBOX_TOKEN": "dummy-token",
                "SILENT_SDK_LOG_PUBKEY_FILE": str(pubkey),
            })
            configured = subprocess.run(
                ["bash", str(script), "--is-configured"],
                env=env, capture_output=True, text=True, check=False,
            )
            self.assertEqual(configured.returncode, 0, configured.stderr)
            # A missing public key file must keep shipping disabled.
            env["SILENT_SDK_LOG_PUBKEY_FILE"] = str(tmp_dir / "missing.pem")
            missing = subprocess.run(
                ["bash", str(script), "--is-configured"],
                env=env, capture_output=True, text=True, check=False,
            )
            self.assertEqual(missing.returncode, 1, missing.stderr)


if __name__ == "__main__":
    unittest.main()
