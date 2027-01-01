"""Regression guard against hardcoded install and user-home paths.

Windows install locations and per-user profile folders vary by drive letter,
environment and account name. Code and scripts must derive them from
environment variables (``$env:ProgramFiles``, ``$env:SystemDrive``,
``process.env.PROGRAMFILES``, ``os.environ.get("ProgramFiles")``, ...), not
from literal paths under Program Files or a named user's home directory.

Only comments and documented exceptions listed in ``ALLOWED`` pass. Standard
system paths that do not depend on the installation or the user (for example
the Windows system folder ``C:\\Windows\\System32``) are outside these rules.
Detection regexes that stop before a literal user name (for example
``.githooks/check-example-secrets.sh``) do not match either.
"""

import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCANNED_SUFFIXES = (".ps1", ".psm1", ".bat", ".cmd", ".sh", ".py", ".mjs", ".js", ".ts")
EXCLUDED_DIRS = {".git", "tmp", "node_modules", "upstream"}

# Drive-letter install folder, with one or more backslashes (escaped string
# literals) or forward slashes. The lookbehind keeps URLs like http://... out.
PROGRAM_FILES = re.compile(
    r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]+Program Files(?![A-Za-z])", re.IGNORECASE
)

# A named user profile: Windows, macOS and Linux home directories. A path
# starting with $, %, <, { or ~ is a variable/placeholder and does not match
# because the name group requires a letter or digit first.
USER_HOME = re.compile(
    r"(?:(?<![A-Za-z0-9])[A-Za-z]:[\\/]+Users[\\/]+|/Users/|/home/)"
    r"(?P<name>[A-Za-z0-9_.-]+)"
)


def _p(*parts):
    """Build a normalized path token without embedding a literal path."""
    return "/".join(parts)


def _norm(text):
    return re.sub(r"[\\/]+", "/", text)


# Documented exceptions: (relative path, rule, normalized token) -> reason.
ALLOWED = {
    (
        "devices/desktop/scripts/setup-sandbox.ps1",
        "user-home",
        _p("C:", "Users", "WDAGUtilityAccount"),
    ): "Windows Sandbox built-in account (WDAGUtilityAccount); Windows fixes its profile path",
    (
        "tools/repo-doctor/tests/test_env_preflight.py",
        "user-home",
        _p("/home", "user"),
    ): "generic placeholder in a unit test fixture",
    (
        "tools/repo-doctor/tests/test_env_preflight.py",
        "user-home",
        _p("/home", "operator"),
    ): "generic placeholder in a unit test fixture",
    (
        "tools/silent-hub/agent-bridge/tests/test_middleware.py",
        "user-home",
        _p("C:", "Users", "tester"),
    ): "generic placeholder in a unit test fixture",
    (
        "tools/silent-hub/control-chat-ui/tests/test_muse_cli_backend.py",
        "user-home",
        _p("C:", "Users", "me"),
    ): "generic placeholder in a unit test fixture",
    (
        "tools/silent-hub/control-chat-ui/tests/test_muse_cli_backend.py",
        "user-home",
        _p("/home", "me"),
    ): "generic placeholder in a unit test fixture",
    (
        "tools/silent-hub/tests/test_tray_native.py",
        "user-home",
        _p("C:", "Users", "me"),
    ): "generic placeholder in a unit test fixture",
    (
        "tools/m11-opentui/src/config.test.ts",
        "user-home",
        _p("/home", "user"),
    ): "generic placeholder in a unit test fixture",
    (
        "tools/silent-hub/tests/test_repo_task_filter.py",
        "program-files",
        _p("C:", "Program Files"),
    ): "synthetic Windows scheduled-task fixture (third-party task paths) in a unit test",
    (
        "tools/silent-hub/tests/test_repo_task_filter.py",
        "user-home",
        _p("C:", "Users", "user"),
    ): "generic placeholder in a unit test fixture",
    (
        "tools/silent-hub/tests/test_repo_task_filter.py",
        "user-home",
        _p("C:", "Users", "me"),
    ): "generic placeholder in a unit test fixture",
}


def _iter_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDED_DIRS)
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.suffix.lower() not in SCANNED_SUFFIXES:
                continue
            yield path.relative_to(ROOT).as_posix(), path


def _strip_hash_comment(line, powershell):
    """Drop a # comment that is outside quoted strings."""
    out = []
    quote = None
    index = 0
    while index < len(line):
        ch = line[index]
        if quote:
            out.append(ch)
            if powershell:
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
                if ch == "\\" and quote == '"' and index + 1 < len(line):
                    out.append(line[index + 1])
                    index += 2
                    continue
                if ch == quote:
                    quote = None
        else:
            if ch in ("'", '"'):
                quote = ch
                out.append(ch)
            elif ch == "#":
                break
            else:
                out.append(ch)
        index += 1
    return "".join(out)


def _strip_shell_comment(line):
    """Drop a shell # comment that starts a word outside quoted strings."""
    out = []
    quote = None
    index = 0
    while index < len(line):
        ch = line[index]
        if quote:
            out.append(ch)
            if ch == "\\" and quote == '"' and index + 1 < len(line):
                out.append(line[index + 1])
                index += 2
                continue
            if ch == quote:
                quote = None
        else:
            if ch in ("'", '"'):
                quote = ch
                out.append(ch)
            elif ch == "#" and (index == 0 or line[index - 1] in " \t;"):
                break
            else:
                out.append(ch)
        index += 1
    return "".join(out)


def _strip_batch_comment(line):
    stripped = line.lstrip()
    if stripped.startswith("::") or re.match(r"(?i)rem(?:\s|$)", stripped):
        return ""
    return line


def _js_code_lines(text):
    """Blank // and /* */ comments while keeping quoted strings intact."""
    lines = []
    in_block = False
    in_template = False
    for line in text.splitlines():
        out = []
        quote = "`" if in_template else None
        index = 0
        while index < len(line):
            ch = line[index]
            if in_block:
                if ch == "*" and index + 1 < len(line) and line[index + 1] == "/":
                    in_block = False
                    index += 2
                    continue
                index += 1
                continue
            if quote:
                out.append(ch)
                if ch == "\\" and index + 1 < len(line):
                    out.append(line[index + 1])
                    index += 2
                    continue
                if ch == quote:
                    quote = None
                index += 1
                continue
            if ch in ("'", '"', "`"):
                quote = ch
                out.append(ch)
                index += 1
                continue
            if ch == "/" and index + 1 < len(line):
                nxt = line[index + 1]
                if nxt == "/":
                    break
                if nxt == "*":
                    in_block = True
                    index += 2
                    continue
            out.append(ch)
            index += 1
        if quote == "`":
            in_template = True
        elif quote is None:
            in_template = False
        lines.append("".join(out))
    return lines


def _code_lines(text, suffix):
    if suffix in (".mjs", ".js", ".ts"):
        yield from enumerate(_js_code_lines(text), 1)
        return
    for line_no, line in enumerate(text.splitlines(), 1):
        if suffix in (".bat", ".cmd"):
            yield line_no, _strip_batch_comment(line)
        elif suffix == ".sh":
            yield line_no, _strip_shell_comment(line)
        elif suffix in (".ps1", ".psm1"):
            yield line_no, _strip_hash_comment(line, powershell=True)
        else:
            yield line_no, _strip_hash_comment(line, powershell=False)


def find_hits(rel, text):
    """Yield (relative path, line number, rule, normalized token) for one file."""
    suffix = Path(rel).suffix.lower()
    for line_no, code in _code_lines(text, suffix):
        for match in PROGRAM_FILES.finditer(code):
            yield rel, line_no, "program-files", _norm(match.group(0))
        for match in USER_HOME.finditer(code):
            yield rel, line_no, "user-home", _norm(match.group(0))


def collect_violations():
    violations = []
    for rel, path in _iter_files():
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        for hit in find_hits(rel, text):
            if (hit[0], hit[2], hit[3]) in ALLOWED:
                continue
            violations.append(f"{hit[0]}:{hit[1]} [{hit[2]}] {hit[3]}")
    return violations


class HardcodedPathsTest(unittest.TestCase):
    def test_detector_catches_program_files(self):
        samples = [
            "C:" + "\\Program Files\\Dummy\\app.exe",
            "C:" + "\\\\Program Files\\\\Dummy\\\\app.exe",
            "C:" + "/Program Files (x86)/Dummy/app.exe",
            "d:" + "\\program files\\Dummy\\app.exe",
        ]
        for sample in samples:
            hits = list(find_hits("sample.ps1", f"$exe = '{sample}'"))
            self.assertEqual(1, len(hits), (sample, hits))
            self.assertEqual("program-files", hits[0][2], sample)

    def test_detector_catches_hardcoded_user_homes(self):
        samples = [
            "C:" + "\\Users\\alice\\file.txt",
            "C:" + "\\\\Users\\\\alice\\\\AppData",
            "/Users/" + "alice/Library",
            "/home/" + "alice/notes",
        ]
        for sample in samples:
            hits = list(find_hits("sample.py", f"p = '{sample}'"))
            self.assertEqual(1, len(hits), (sample, hits))
            self.assertEqual("user-home", hits[0][2])

    def test_detector_ignores_variables_placeholders_and_comments(self):
        lines = [
            "$env:ProgramFiles\\Dummy\\app.exe",
            "%ProgramFiles%\\Dummy\\app.exe",
            "process.env.PROGRAMFILES + '/Dummy/app.exe'",
            "C:" + "\\Users\\$USER\\file",
            "C:" + "\\Users\\%USERNAME%\\file",
            "C:" + "\\Users\\<name>\\file",
            'C:' + '\\Users\\{user}\\file',
            "'/home/' + user",
            "C:" + "\\Windows\\System32\\drivers",
        ]
        for line in lines:
            for suffix in (".ps1", ".py", ".sh", ".mjs"):
                self.assertEqual([], list(find_hits("sample" + suffix, line)), (suffix, line))
        hash_comments = [
            "# $exe = 'C:" + "\\Program Files\\Dummy\\app.exe'",
            "$x = 1  # compare C:" + "\\Program Files\\Dummy\\app.exe",
        ]
        for line in hash_comments:
            for suffix in (".ps1", ".py", ".sh"):
                self.assertEqual([], list(find_hits("sample" + suffix, line)), (suffix, line))
        js_comments = [
            "// const p = 'C:" + "\\Program Files\\Dummy\\app.exe';",
            "/* C:" + "\\Program Files\\Dummy\\app.exe */",
        ]
        for line in js_comments:
            for suffix in (".mjs", ".js", ".ts"):
                self.assertEqual([], list(find_hits("sample" + suffix, line)), (suffix, line))

    def test_no_hardcoded_install_or_home_paths(self):
        violations = collect_violations()
        self.assertEqual(
            [],
            violations,
            "Derive Windows install and user-home paths from environment "
            "variables, or add a documented exception in ALLOWED:\n"
            + "\n".join(violations),
        )

    def test_allowed_exceptions_are_documented_and_used(self):
        seen = set()
        for rel, path in _iter_files():
            try:
                text = path.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeDecodeError):
                continue
            for hit in find_hits(rel, text):
                key = (hit[0], hit[2], hit[3])
                if key in ALLOWED:
                    seen.add(key)
        self.assertFalse(set(ALLOWED) - seen, "stale ALLOWED entries: %r" % (set(ALLOWED) - seen,))
        for key, reason in ALLOWED.items():
            self.assertTrue(reason.strip(), key)


if __name__ == "__main__":
    unittest.main()
