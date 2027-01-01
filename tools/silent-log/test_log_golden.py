#!/usr/bin/env python3
"""로그 공통화 골든·회전 테스트.

같은 입력에 bash(silent-log.sh)와 PowerShell(silent-log.ps1)이 똑같은 logfmt
이스케이프 결과를 내는지, 파일이 1 MB에 닿으면 회전해 회전본 3개를 유지하고
14일이 지난 회전본을 지우는지 세 구현(silent_log.py, silent-log.sh,
silent-log.ps1)에서 각각 검사한다. 설계: docs/architecture/setup-log-format.md

실행: python -m unittest tools/silent-log/test_log_golden.py
PowerShell 실행 파일(pwsh 또는 powershell)이 없으면 그쪽 검사는 건너뛴다.
"""

import os
import shutil
import sys
import subprocess
import tempfile
import time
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


DAY = 24 * 60 * 60


def find_powershell():
    for name in ("pwsh", "powershell", "powershell.exe"):
        path = shutil.which(name)
        if path:
            return path
    return None


POWERSHELL = find_powershell()


def _bash_usable() -> bool:
    if not shutil.which("bash"):
        return False
    try:
        out = subprocess.run(
            ["bash", "-c", 'source "$1"; declare -F logfmt_file >/dev/null', "_", str(LIB_SH)],
            capture_output=True, text=True, encoding="utf-8", timeout=30, **NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return out.returncode == 0


BASH_USABLE = _bash_usable()


def bash_script(script: str, *args: str, env=None):
    return subprocess.run(
        ["bash", "-c", script, "_", str(LIB_SH), *args],
        capture_output=True, text=True, encoding="utf-8", timeout=120, env=env, **NO_WINDOW,
    )


def write_bytes(path: Path, content: bytes) -> None:
    path.write_bytes(content)


class TestSilentLogPythonRotation(unittest.TestCase):
    def test_default_limits(self):
        self.assertEqual(silent_log.MAX_LOG_BYTES, 1_000_000)
        self.assertEqual(silent_log.LOG_KEEP, 3)
        self.assertEqual(silent_log.LOG_KEEP_DAYS, 14)

    def test_rotation_keeps_three_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "app.log")
            for index in range(4):
                write_bytes(Path(path), b"a" * 150)
                self.assertTrue(silent_log.rotate_if_needed(path, max_bytes=100, keep=3))
            self.assertFalse(os.path.exists(path))
            self.assertTrue(os.path.exists(path + ".1"))
            self.assertTrue(os.path.exists(path + ".3"))
            self.assertFalse(os.path.exists(path + ".4"))
            self.assertEqual(sorted(os.listdir(tmp)), ["app.log.1", "app.log.2", "app.log.3"])

    def test_rotation_below_limit_does_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "app.log")
            write_bytes(Path(path), b"a" * 50)
            self.assertFalse(silent_log.rotate_if_needed(path, max_bytes=100, keep=3))
            self.assertEqual(os.listdir(tmp), ["app.log"])

    def test_prune_removes_only_expired_rotated_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "app.log")
            now = time.time()
            write_bytes(Path(path), b"active")
            ages = {1: 1, 2: 15, 3: 13}
            for index, days in ages.items():
                rotated = f"{path}.{index}"
                write_bytes(Path(rotated), b"r")
                os.utime(rotated, (now - days * DAY, now - days * DAY))
            self.assertEqual(silent_log.prune_rotated(path, keep=3, keep_days=14, now=now), 1)
            self.assertFalse(os.path.exists(path + ".2"))
            self.assertTrue(os.path.exists(path + ".1"))
            self.assertTrue(os.path.exists(path + ".3"))
            self.assertTrue(os.path.exists(path))

    def test_rotation_prunes_expired_copy_even_below_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "app.log")
            old = path + ".1"
            write_bytes(Path(old), b"old")
            old_time = time.time() - 15 * DAY
            os.utime(old, (old_time, old_time))
            write_bytes(Path(path), b"a" * 10)
            self.assertFalse(silent_log.rotate_if_needed(path, max_bytes=100, keep=3))
            self.assertFalse(os.path.exists(old))
            self.assertTrue(os.path.exists(path))

    def test_log_writes_file_and_rotates(self):
        saved = dict(silent_log._config)
        self.addCleanup(silent_log._config.update, saved)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "app.log")
            write_bytes(Path(path), b"x" * silent_log.MAX_LOG_BYTES)
            silent_log.configure(file=path, console=False)
            silent_log.log("info", "Step finished", module="setup-wifi")
            self.assertTrue(os.path.exists(path + ".1"))
            with open(path, encoding="utf-8") as fh:
                self.assertIn("msg=\"Step finished\"", fh.read())


@unittest.skipUnless(BASH_USABLE, "bash에서 silent-log.sh를 읽을 수 없음")
class TestSilentLogBashRotation(unittest.TestCase):
    def test_default_limits(self):
        out = bash_script(
            'source "$1"; printf "%s %s %s" "$SILENT_LOG_MAX_BYTES" "$SILENT_LOG_KEEP" "$SILENT_LOG_KEEP_DAYS"'
        )
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout, "1000000 3 14")

    def test_logfmt_file_creates_dir_and_appends_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sub", "logfmt.log")
            out = bash_script(
                'set -e; source "$1"; logfmt_file "$2" info "Step finished" "module=setup-wifi" "result=FAIL"',
                path,
            )
            self.assertEqual(out.returncode, 0, out.stderr)
            with open(path, encoding="utf-8") as fh:
                line = fh.read().strip()
            self.assertRegex(
                line,
                r'^ts=\S+ level=info msg="Step finished" host=\S+ module=setup-wifi result=FAIL$',
            )

    def test_rotation_at_limit_keeps_three_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "rotate.log")
            script = r'''
set -euo pipefail
source "$1"
dir="$2"
p="$dir/rotate.log"
fill() { local n="$1" f="$2" i; : > "$f"; for ((i = 0; i < n; i++)); do printf a >> "$f"; done; }
fill 150 "$p"
log_rotate "$p" 100 3 14
[ -f "$p.1" ] && [ ! -e "$p" ]
[ "$(wc -c < "$p.1")" -eq 150 ]
for _ in 1 2 3; do
    fill 150 "$p"
    log_rotate "$p" 100 3 14
done
[ -f "$p.3" ] && [ ! -e "$p.4" ] && [ ! -e "$p" ]
fill 50 "$dir/small.log"
log_rotate "$dir/small.log" 100 3 14
[ -f "$dir/small.log" ] && [ ! -e "$dir/small.log.1" ]
'''
            out = bash_script(script, tmp)
            self.assertEqual(out.returncode, 0, out.stderr)

    def test_prune_removes_only_expired_rotated_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "retention.log")
            now = time.time()
            write_bytes(Path(path), b"active")
            for index, days in ((1, 1), (2, 15), (3, 13)):
                rotated = f"{path}.{index}"
                write_bytes(Path(rotated), b"r")
                os.utime(rotated, (now - days * DAY, now - days * DAY))
            out = bash_script('source "$1"; log_rotate "$2" 1000000 3 14', path)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertFalse(os.path.exists(path + ".2"))
            self.assertTrue(os.path.exists(path + ".1"))
            self.assertTrue(os.path.exists(path + ".3"))
            self.assertTrue(os.path.exists(path))

    def test_logfmt_file_rotates_when_limit_reached(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "env.log")
            env = dict(os.environ, SILENT_LOG_MAX_BYTES="200", SILENT_LOG_KEEP="3", SILENT_LOG_KEEP_DAYS="14")
            script = r'''
set -euo pipefail
source "$1"
p="$2"
msg="$(printf 'x%.0s' {1..100})"
for _ in 1 2 3 4 5; do
    logfmt_file "$p" info "$msg" "module=m"
done
[ -f "$p.1" ]
[ "$(wc -c < "$p")" -lt 400 ]
'''
            out = bash_script(script, path, env=env)
            self.assertEqual(out.returncode, 0, out.stderr)


PS_ROTATION_SCRIPT = r'''
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
. '@@LIB_PS1@@'
$dir = $env:LOG_ROTATION_DIR

if ($script:LogMaxBytes -ne 1000000 -or $script:LogKeep -ne 3 -or $script:LogKeepDays -ne 14) {
    throw "unexpected defaults: $script:LogMaxBytes/$script:LogKeep/$script:LogKeepDays"
}

$path = Join-Path $dir 'rotate.log'
for ($i = 1; $i -le 4; $i++) {
    [System.IO.File]::WriteAllText($path, ('a' * 150))
    if (-not (Invoke-LogRotation -FullPath $path -MaxBytes 100 -Keep 3 -KeepDays 14)) { throw "rotation $i returned false" }
}
if (Test-Path -LiteralPath $path) { throw 'active log still exists after rotation' }
if (Test-Path -LiteralPath "${path}.4") { throw 'kept more than 3 rotated logs' }
if (-not (Test-Path -LiteralPath "${path}.3")) { throw 'missing rotated log .3' }

$small = Join-Path $dir 'small.log'
[System.IO.File]::WriteAllText($small, ('b' * 50))
if (Invoke-LogRotation -FullPath $small -MaxBytes 100 -Keep 3 -KeepDays 14) { throw 'rotated below threshold' }
if (Test-Path -LiteralPath "${small}.1") { throw 'unexpected rotated file below threshold' }

$ret = Join-Path $dir 'retention.log'
$r1 = "${ret}.1"; $r2 = "${ret}.2"; $r3 = "${ret}.3"
[System.IO.File]::WriteAllText($r1, 'fresh1')
[System.IO.File]::WriteAllText($r2, 'old2')
[System.IO.File]::WriteAllText($r3, 'fresh3')
[System.IO.File]::WriteAllText($ret, ('c' * 50))
[System.IO.File]::SetLastWriteTime($r2, (Get-Date).AddDays(-15))
[System.IO.File]::SetLastWriteTime($r3, (Get-Date).AddDays(-13))
[System.IO.File]::SetLastWriteTime($r1, (Get-Date).AddHours(-1))
if (Invoke-LogRotation -FullPath $ret -MaxBytes 1000000 -Keep 3 -KeepDays 14) { throw 'rotated small file in retention test' }
if (Test-Path -LiteralPath $r2) { throw 'expired rotated log was not deleted' }
if (-not (Test-Path -LiteralPath $r1)) { throw 'fresh rotated log .1 was deleted' }
if (-not (Test-Path -LiteralPath $r3)) { throw '13-day rotated log was deleted' }
if (-not (Test-Path -LiteralPath $ret)) { throw 'active log was deleted' }

$write = Join-Path $dir 'write.log'
[System.IO.File]::WriteAllText($write, ('d' * 150))
$script:LogMaxBytes = 100
Write-LogfmtFile -Path $write -Level 'info' -Msg 'Step finished' -Fields ([ordered]@{ module = 'm' })
$script:LogMaxBytes = 1000000
if (-not (Test-Path -LiteralPath "${write}.1")) { throw 'Write-LogfmtFile did not rotate' }
if (([System.IO.File]::ReadAllText("${write}.1")).Length -ne 150) { throw 'rotated content changed' }
$line = [System.IO.File]::ReadAllText($write)
if ($line -notmatch '^ts=\S+ level=info msg="Step finished" host=\S+ module=m\r?\n$') { throw "unexpected line: $line" }
Write-Output 'PS_OK'
'''


@unittest.skipUnless(POWERSHELL, "PowerShell 실행 파일이 없음")
class TestSilentLogPowerShellRotation(unittest.TestCase):
    def test_rotation_retention_and_file_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib = str(LIB_PS1).replace("'", "''")
            command = PS_ROTATION_SCRIPT.replace("@@LIB_PS1@@", lib)
            env = dict(os.environ, LOG_ROTATION_DIR=tmp)
            out = subprocess.run(
                [POWERSHELL, "-NoProfile", "-Command", command],
                capture_output=True, text=True, encoding="utf-8", timeout=120,
                env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn("PS_OK", out.stdout)


if __name__ == "__main__":
    unittest.main()
