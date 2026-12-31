#!/usr/bin/env python3
"""로그 공통화 골든 테스트.

같은 입력에 bash(silent-log.sh)와 PowerShell(silent-log.ps1)이 똑같은 logfmt
이스케이프 결과를 내는지 검사한다. 설계: .agents/architecture/setup-log-format.md

실행: python -m unittest tools/silent-log/test_log_golden.py
PowerShell 실행 파일(pwsh 또는 powershell)이 없으면 그쪽 검사는 건너뛴다.
"""

import os
import shutil
import sys
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Windows에서 자식 콘솔 창이 뜨지 않게 한다.
NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
LIB_SH = HERE / "silent-log.sh"
LIB_PS1 = HERE / "silent-log.ps1"
sys.path.insert(0, str(HERE))
import silent_log  # noqa: E402

# (입력, 기대 이스케이프 결과)
CASES = [
    ("", '""'),
    ("abc", "abc"),
    ("already installed", '"already installed"'),
    ("a=b", '"a=b"'),
    ('say "hi"', '"say \\"hi\\""'),
    ("C:\\path", '"C:\\\\path"'),
    ("line1\nline2", '"line1\\nline2"'),
    ("tab\there", '"tab\\there"'),
    ("cr\rhere", '"cr\\rhere"'),
    ("bell\x07esc\x1b[31m", "bellesc[31m"),
    ("한글", "한글"),
    ('{"code":3}', '"{\\"code\\":3}"'),
    ("\xa0", "\xa0"),
    (" lead", '" lead"'),
    ("trail ", '"trail "'),
    ("crlf\r\nline", '"crlf\\r\\nline"'),
    ("literal\\n", '"literal\\\\n"'),
    ("   ", '"   "'),
    ('"', '"\\""'),
    ("ends\\", '"ends\\\\"'),
    ("vt\x0bff\x0cdel\x7f", "vtffdel"),
]


def _bash_usable() -> bool:
    if not shutil.which("bash"):
        return False
    try:
        out = subprocess.run(
            ["bash", "-c", 'source "$1"; logfmt_escape ok', "_", str(LIB_SH)],
            capture_output=True, text=True, encoding="utf-8", timeout=30, **NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return out.returncode == 0 and out.stdout == "ok"


BASH_USABLE = _bash_usable()


def bash_escape(value: str) -> str:
    out = subprocess.run(
        ["bash", "-c", 'source "$1"; logfmt_escape "$2"', "_", str(LIB_SH), value],
        capture_output=True, text=True, encoding="utf-8", check=True, **NO_WINDOW,
    )
    return out.stdout


def find_powershell():
    for name in ("pwsh", "powershell", "powershell.exe"):
        path = shutil.which(name)
        if path:
            return path
    return None


POWERSHELL = find_powershell()


def powershell_escape(value: str) -> str:
    env = dict(os.environ, LOG_GOLDEN_INPUT=value)
    command = (
        "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
        f". '{LIB_PS1}'; "
        "ConvertTo-LogfmtValue -Value $env:LOG_GOLDEN_INPUT"
    )
    out = subprocess.run(
        [POWERSHELL, "-NoProfile", "-Command", command],
        capture_output=True, text=True, encoding="utf-8", check=True, env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return out.stdout.rstrip("\r\n")


class TestNoSkipInCi(unittest.TestCase):
    """CI에서는 bash와 PowerShell 검사가 모두 돌아야 한다."""

    def test_both_runtimes_available_in_ci(self):
        if os.environ.get("CI") != "true":
            self.skipTest("CI 환경이 아님")
        self.assertTrue(BASH_USABLE, "CI에서 bash 검사가 건너뛰어짐")
        self.assertIsNotNone(POWERSHELL, "CI에서 PowerShell 검사가 건너뛰어짐")


class TestLogfmtEscapeGolden(unittest.TestCase):
    def test_python(self):
        for value, expected in CASES:
            with self.subTest(value=value):
                self.assertEqual(silent_log.escape(value), expected)

    @unittest.skipUnless(BASH_USABLE, "bash에서 silent-log.sh를 읽을 수 없음")
    def test_bash(self):
        for value, expected in CASES:
            with self.subTest(value=value):
                self.assertEqual(bash_escape(value), expected)

    @unittest.skipUnless(POWERSHELL, "PowerShell 실행 파일이 없음")
    def test_powershell(self):
        for value, expected in CASES:
            with self.subTest(value=value):
                self.assertEqual(powershell_escape(value), expected)


class TestLogfmtLine(unittest.TestCase):
    """logfmt 한 줄의 필드 순서와 reason 이스케이프를 검사한다."""

    def test_python_line(self):
        saved = dict(silent_log._config)
        self.addCleanup(silent_log._config.update, saved)
        silent_log.configure(module="setup-wifi", console=False, file="-")
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            silent_log.log("error", "Step finished", result="FAIL", seconds=31,
                           reason='no IPv4 "address"')
        line = out.getvalue().strip()
        self.assertRegex(line, r"^ts=\S+ level=error msg=\"Step finished\" host=\S+ "
                               r"module=setup-wifi result=FAIL seconds=31 "
                               r"reason=\"no IPv4 \\\"address\\\"\"$")

    @unittest.skipUnless(BASH_USABLE, "bash에서 silent-log.sh를 읽을 수 없음")
    def test_bash_line(self):
        out = subprocess.run(
            ["bash", "-c",
             'source "$1"; logfmt error "Step finished" "module=setup-wifi" '
             '"result=FAIL" "seconds=31" "reason=no IPv4 \\"address\\""',
             "_", str(LIB_SH)],
            capture_output=True, text=True, encoding="utf-8", check=True,
        )
        line = out.stdout.strip()
        self.assertRegex(line, r"^ts=\S+ level=error msg=\"Step finished\" host=\S+ "
                               r"module=setup-wifi result=FAIL seconds=31 "
                               r"reason=\"no IPv4 \\\"address\\\"\"$")

    @unittest.skipUnless(POWERSHELL, "PowerShell 실행 파일이 없음")
    def test_powershell_line(self):
        command = (
            "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
            f". '{LIB_PS1}'; "
            "Write-Logfmt -Level 'error' -Msg 'Step finished' -Fields "
            "([ordered]@{ module = 'setup-wifi'; result = 'FAIL'; seconds = 31; "
            "reason = 'no IPv4 \"address\"' }) 6>&1 | Out-String -Width 500"
        )
        out = subprocess.run(
            [POWERSHELL, "-NoProfile", "-Command", command],
            capture_output=True, text=True, encoding="utf-8", check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        line = out.stdout.strip()
        self.assertRegex(line, r"^ts=\S+ level=error msg=\"Step finished\" host=\S+ "
                               r"module=setup-wifi result=FAIL seconds=31 "
                               r"reason=\"no IPv4 \\\"address\\\"\"$")


if __name__ == "__main__":
    unittest.main()
