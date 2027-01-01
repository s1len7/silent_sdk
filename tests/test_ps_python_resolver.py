"""Static guard against bare `python`/`python3` calls in PowerShell scripts.

On Windows, a bare `python`/`python3` can resolve to the Microsoft Store app
execution alias in %LOCALAPPDATA%\\Microsoft\\WindowsApps, which fails with
"Python was not found". PowerShell scripts must resolve a real interpreter
through the shared helper `devices/_shared/lib-python.ps1` (`Resolve-PythonExe`),
which skips WindowsApps paths and verifies every candidate with `-c pass`.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = "devices/_shared/lib-python.ps1"
HELPER_PATH = ROOT / HELPER

EXCLUDED_MARKERS = ("/.git/", "/tmp/", "/node_modules/", "/upstream/")

# Documented exceptions: none today. A bare call may be allowed only with an
# entry here that explains why the interpreter path is already verified.
BARE_PYTHON_ALLOWED = {}

# Only the shared resolver may look up the bare `python` command name.
PYTHON_LOOKUP_ALLOWED = {
    HELPER: "shared resolver probes python/python3 after the WindowsApps filter",
}

CALL_OPERATOR = re.compile(r"&\s*[\"']?python3?(?:\.exe)?[\"']?(?=\s|$|[;)|])")
STATEMENT_START = re.compile(r"(?:^\s*|[;{|]\s*)python3?(?:\.exe)?(?=\s|$|[;)}])")
START_PROCESS = re.compile(
    r"Start-Process\b[^\r\n]*?(?<![\w$])python3?(?:\.exe)?(?![\w-])"
)
PYTHON_LOOKUP = re.compile(r"Get-Command\s+[\"']?python3?(?:\.exe)?(?![\w-])")


def _ps_files():
    for path in sorted(ROOT.rglob("*")):
        if path.suffix not in (".ps1", ".psm1") or not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        if any(marker in f"/{rel}" for marker in EXCLUDED_MARKERS):
            continue
        yield rel, path


def _strip_comment(line):
    """Drop a PowerShell `#` comment that is outside quoted strings."""
    out = []
    quote = None
    index = 0
    while index < len(line):
        ch = line[index]
        if quote:
            out.append(ch)
            if ch == "`" and quote == '"' and index + 1 < len(line):
                out.append(line[index + 1])
                index += 2
                continue
            if ch == quote:
                if index + 1 < len(line) and line[index + 1] == quote:
                    out.append(line[index + 1])
                    index += 2
                    continue
                quote = None
        else:
            if ch in ("'", '"'):
                quote = ch
            elif ch == "#":
                break
            out.append(ch)
        index += 1
    return "".join(out)


def _bare_python_hits(text):
    for line_no, line in enumerate(text.splitlines(), 1):
        code = _strip_comment(line)
        for label, pattern in (
            ("call-operator", CALL_OPERATOR),
            ("statement-start", STATEMENT_START),
            ("start-process", START_PROCESS),
        ):
            if pattern.search(code):
                yield line_no, label, line.strip()


def _lookup_hits(text):
    for line_no, line in enumerate(text.splitlines(), 1):
        code = _strip_comment(line)
        if PYTHON_LOOKUP.search(code):
            yield line_no, line.strip()


class PsPythonResolverTest(unittest.TestCase):
    def test_shared_helper_guards_against_store_stub(self):
        self.assertTrue(HELPER_PATH.is_file(), HELPER)
        text = HELPER_PATH.read_text(encoding="utf-8-sig")
        self.assertIn("function Resolve-PythonExe", text)
        self.assertIn("*\\WindowsApps\\*", text)
        self.assertIn("-c 'pass'", text)
        self.assertIn("windowed", text.lower())

    def test_detector_catches_bare_calls(self):
        bad = "\n".join(
            [
                "& python script.py",
                "& python3 -m pip install x",
                "& 'python' script.py",
                "python -m mod",
                "if ($x) { python script.py }",
                "Start-Process python -ArgumentList 'x.py'",
            ]
        )
        hits = list(_bare_python_hits(bad))
        self.assertEqual(6, len(hits), hits)

    def test_detector_allows_resolved_interpreter(self):
        good = "\n".join(
            [
                "$pyExe = $python.Exe",
                "& $pyExe @pyArgs script.py",
                "& 'C:\\Python312\\python.exe' script.py",
                "Start-Process -FilePath $pythonw.Exe -ArgumentList 'x.py'",
                "# & python is forbidden here but this comment is fine",
            ]
        )
        self.assertEqual([], list(_bare_python_hits(good)))

    def test_no_unverified_bare_python_call(self):
        violations = []
        for rel, path in _ps_files():
            if rel in BARE_PYTHON_ALLOWED:
                continue
            text = path.read_text(encoding="utf-8-sig")
            for line_no, label, line in _bare_python_hits(text):
                violations.append(f"{rel}:{line_no} [{label}] {line}")
        self.assertEqual(
            [],
            violations,
            "Use devices/_shared/lib-python.ps1 (Resolve-PythonExe) instead of "
            "bare python/python3:\n" + "\n".join(violations),
        )

    def test_python_lookup_only_in_shared_helper(self):
        violations = []
        for rel, path in _ps_files():
            if rel in PYTHON_LOOKUP_ALLOWED:
                continue
            text = path.read_text(encoding="utf-8-sig")
            for line_no, line in _lookup_hits(text):
                violations.append(f"{rel}:{line_no} {line}")
        self.assertEqual([], violations, "\n".join(violations))

    def test_resolver_callers_import_shared_helper(self):
        missing = []
        for rel, path in _ps_files():
            if rel == HELPER:
                continue
            text = path.read_text(encoding="utf-8-sig")
            if "Resolve-PythonExe" in text and "lib-python.ps1" not in text:
                missing.append(rel)
        self.assertEqual([], missing, "\n".join(missing))

    def test_voice_switch_resolves_interpreter_before_job(self):
        text = (ROOT / "tools/silent-hub/platform-windows/tray-status.ps1").read_text(
            encoding="utf-8-sig"
        )
        start = text.index("'voice-switch-click'")
        block = text[start:start + 3000]
        self.assertIn("Resolve-PythonExe", block)
        self.assertNotRegex(block, r"&\s*python")
        self.assertIn("$using:voicePythonExe", block)
        self.assertIn("@prefixArgs", block)
        self.assertIn("(no output)", block)
        self.assertIn("exit $code", block)


if __name__ == "__main__":
    unittest.main()
