"""Static HTTP timeout guard for tools/ and devices/ scripts.

device-and-setup.md section 5 requires an explicit timeout on every outbound
HTTP call (1s loopback, 5s external, 5s local bridge, 60s agent; longer only
when the call site states why). This test fails when a Python, shell, or
PowerShell call site under tools/ or devices/ has no timeout.
"""

import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCAN_ROOTS = ("tools", "devices")
# Vendored upstream copies keep their original form.
VENDORED = "/upstream/"

PY_HTTP_FUNCS = {"urlopen", "urlretrieve"}

# curl/wget invocation: the option, a URL, or a variable right after the command.
SHELL_CALL = re.compile(r"(?<![\w./-])(curl|wget)\s+['\"]?(?:-{1,2}[\w-]|https?://|\$)")
SHELL_TIMEOUT = re.compile(r"(?:^|\s)(?:--max-time|-m|--timeout|-T)(?:\s|=)\s*\d+")
PS_HTTP = re.compile(r"\bInvoke-(?:RestMethod|WebRequest)\b", re.I)
PS_TIMEOUT = re.compile(r"-TimeoutSec\b", re.I)


def _iter_files(pattern):
    for base in SCAN_ROOTS:
        for path in sorted((ROOT / base).rglob(pattern)):
            rel = path.relative_to(ROOT).as_posix()
            if VENDORED in f"/{rel}":
                continue
            yield rel, path


def _logical_lines(text):
    """Yield (start_line_no, joined_text) with trailing backslash continuations."""
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        start = index + 1
        full = lines[index]
        while full.rstrip().endswith("\\") and index + 1 < len(lines):
            index += 1
            full = full.rstrip()[:-1] + " " + lines[index]
        yield start, full
        index += 1


def python_timeout_violations():
    violations = []
    for rel, path in _iter_files("*.py"):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Attribute):
                name = func.attr
            elif isinstance(func, ast.Name):
                name = func.id
            else:
                continue
            if name not in PY_HTTP_FUNCS:
                continue
            if name == "urlretrieve":
                # urlretrieve cannot set a timeout at all; use urlopen(timeout=...).
                violations.append(f"{rel}:{node.lineno}: urlretrieve has no timeout parameter")
                continue
            keywords = {kw.arg for kw in node.keywords}
            if "timeout" not in keywords and len(node.args) < 3:
                violations.append(f"{rel}:{node.lineno}: urlopen without timeout")
    return violations


def shell_timeout_violations():
    violations = []
    for rel, path in _iter_files("*.sh"):
        text = path.read_text(encoding="utf-8", errors="replace")
        for start, full in _logical_lines(text):
            stripped = full.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if SHELL_CALL.search(full) and not SHELL_TIMEOUT.search(full):
                violations.append(f"{rel}:{start}: {stripped[:120]}")
    return violations


def powershell_timeout_violations():
    violations = []
    for rel, path in _iter_files("*.ps1"):
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        lines = text.splitlines()
        index = 0
        while index < len(lines):
            start = index + 1
            full = lines[index]
            while full.rstrip().endswith("`") and index + 1 < len(lines):
                index += 1
                full = full.rstrip()[:-1] + " " + lines[index]
            stripped = full.strip()
            if stripped and not stripped.startswith("#"):
                if PS_HTTP.search(full) and not PS_TIMEOUT.search(full):
                    violations.append(f"{rel}:{start}: {stripped[:120]}")
            index += 1
    return violations


class HttpTimeoutRegressionTest(unittest.TestCase):
    def test_python_http_calls_have_timeout(self):
        self.assertEqual(python_timeout_violations(), [])

    def test_shell_http_calls_have_timeout(self):
        self.assertEqual(shell_timeout_violations(), [])

    def test_powershell_http_calls_have_timeout(self):
        self.assertEqual(powershell_timeout_violations(), [])


if __name__ == "__main__":
    unittest.main()
