"""Static checks for the shared batch progress logger (tools/silent-log/bat-log.bat).

Windows cmd.exe is not available on Linux CI, so these checks verify the parts that
can be established statically: helper path resolution, required log points, encoding,
line endings, label targets and balanced blocks.
"""

import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "tools" / "silent-log" / "bat-log.bat"
HELPER_REL = "tools/silent-log/bat-log.bat"


def _bat_files():
    return sorted(ROOT.glob("tools/**/*.bat"))


def _launcher_files():
    return [p for p in _bat_files() if p.resolve() != HELPER.resolve()]


def _helper_rel_from(bat: Path) -> str:
    rel_dir = bat.parent.relative_to(ROOT / "tools")
    ups = "" if rel_dir == Path(".") else "..\\" * len(rel_dir.parts)
    return ups + "silent-log\\bat-log.bat"


def _unquoted(line: str) -> str:
    out = []
    quoted = False
    for ch in line:
        if ch == '"':
            quoted = not quoted
            continue
        if not quoted:
            out.append(ch)
    return "".join(out)


class BatLogLauncherTest(unittest.TestCase):
    def test_helper_exists(self):
        self.assertTrue(HELPER.is_file(), HELPER_REL)

    def test_every_tool_bat_uses_shared_helper(self):
        launchers = _launcher_files()
        self.assertGreaterEqual(len(launchers), 25)
        for bat in launchers:
            rel = bat.relative_to(ROOT).as_posix()
            text = bat.read_text(encoding="utf-8")
            with self.subTest(bat=rel):
                expected = f'set "BAT_LOG=%~dp0{_helper_rel_from(bat)}"'
                self.assertIn(expected, text)
                rel_path = _helper_rel_from(bat).replace("\\", os.sep)
                resolved = (bat.parent / rel_path).resolve()
                self.assertEqual(HELPER.resolve(), resolved)
                self.assertRegex(
                    text,
                    r'if exist "%BAT_LOG%" call "%BAT_LOG%" start "[a-z0-9-]+" "[^"]+"',
                )
                self.assertRegex(
                    text,
                    r'if exist "%BAT_LOG%" call "%BAT_LOG%" (step \d+ \d+|info|ok|warn|err) "[^"]+"',
                )
                self.assertIn('set "BAT_RC=%ERRORLEVEL%"', text)
                self.assertRegex(
                    text,
                    r'if exist "%BAT_LOG%" call "%BAT_LOG%" end %BAT_RC% "[^"]+"',
                )
                self.assertLess(text.index(" start "), text.index(" end "))

    def test_launchers_keep_pause_as_last_line(self):
        for bat in _launcher_files():
            lines = [line.strip() for line in bat.read_text(encoding="utf-8").splitlines() if line.strip()]
            with self.subTest(bat=bat.relative_to(ROOT).as_posix()):
                self.assertEqual("pause", lines[-1])

    def test_log_lines_never_print_secrets(self):
        secret_names = ("%CODE%", "TOKEN", "SECRET", "PASSWORD")
        for bat in _bat_files():
            for line in bat.read_text(encoding="utf-8").splitlines():
                if 'call "%BAT_LOG%"' not in line:
                    continue
                with self.subTest(bat=bat.relative_to(ROOT).as_posix(), line=line):
                    for name in secret_names:
                        self.assertNotIn(name, line)

    def test_bat_encoding_and_line_endings(self):
        for bat in _bat_files():
            rel = bat.relative_to(ROOT).as_posix()
            raw = bat.read_bytes()
            with self.subTest(bat=rel):
                text = raw.decode("utf-8")
                self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "batch files must stay BOM-less")
                has_crlf = b"\r\n" in raw
                has_lone_lf = b"\n" in raw.replace(b"\r\n", b"")
                has_lone_cr = b"\r" in raw.replace(b"\r\n", b"")
                self.assertFalse(has_lone_cr, "stray CR line ending")
                self.assertFalse(has_crlf and has_lone_lf, "mixed line endings")
                first_non_ascii = next((i for i, ch in enumerate(text) if ord(ch) > 127), None)
                if first_non_ascii is not None:
                    chcp = text.find("chcp 65001")
                    self.assertNotEqual(chcp, -1, "non-ASCII batch text needs chcp 65001")
                    self.assertLess(chcp, first_non_ascii)

    def test_parentheses_balanced(self):
        for bat in _bat_files():
            depth = 0
            for lineno, line in enumerate(bat.read_text(encoding="utf-8").splitlines(), 1):
                stripped = line.strip().lower()
                if stripped.startswith("rem ") or stripped == "rem" or stripped.startswith("::"):
                    continue
                for ch in _unquoted(line):
                    if ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                        with self.subTest(bat=bat.relative_to(ROOT).as_posix(), line=lineno):
                            self.assertGreaterEqual(depth, 0)
            with self.subTest(bat=bat.relative_to(ROOT).as_posix()):
                self.assertEqual(0, depth)


class BatLogHelperTest(unittest.TestCase):
    def setUp(self):
        self.text = HELPER.read_text(encoding="utf-8")
        self.lines = self.text.splitlines()

    def test_actions_and_console_format(self):
        self.assertEqual("@echo off", self.lines[0])
        for action in ("start", "step", "info", "ok", "warn", "err", "end"):
            self.assertIn(f'if "%BAT_LOG_CMD%"=="{action}" goto :bl_{action}', self.text)
        self.assertIn("yyyy-MM-dd HH:mm:ss.fff", self.text)
        self.assertIn("[%BAT_LOG_APP%][%BAT_LOG_MODULE%]", self.text)
        self.assertIn("[OK]", self.text)
        self.assertIn("[WARN]", self.text)
        self.assertIn("[ERR]", self.text)
        self.assertIn("[%~2/%~3]", self.text)
        self.assertIn("elapsed=%BAT_LOG_SECONDS%s", self.text)

    def test_keeps_state_in_caller_scope(self):
        code = [
            line.strip().lower()
            for line in self.lines
            if not line.strip().lower().startswith("rem")
        ]
        self.assertFalse(any("setlocal" in line for line in code))

    def test_labels_resolve_and_are_unique(self):
        defined = []
        for line in self.lines:
            m = re.match(r"^:([A-Za-z0-9_]+)\s*$", line)
            if m:
                defined.append(m.group(1))
        self.assertEqual(len(defined), len(set(defined)), "duplicate label")
        self.assertEqual([], [d for d in set(defined) if not d.startswith("bl_")])
        for line in self.lines:
            m = re.search(r"\b(?:goto|call)\s+:([A-Za-z0-9_]+)", line)
            if m:
                self.assertIn(m.group(1), defined, line)

    def test_end_returns_exit_code(self):
        self.assertIn("exit /b %BAT_LOG_RC%", self.text)
        self.assertIn('if "%BAT_LOG_RC%"=="0" exit /b 0', self.text)


if __name__ == "__main__":
    unittest.main()
