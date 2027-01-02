"""외부 발신 메시지 양식 검사기(`tools/message-format/check_outbound_format.py`) 회귀 테스트."""

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL_DIR = ROOT / "tools" / "message-format"
CHECKER_PATH = TOOL_DIR / "check_outbound_format.py"
HOOK_PATH = ROOT / ".githooks" / "check-message-format.sh"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


checker = _load("check_outbound_format_under_test", CHECKER_PATH)
message_format = checker.message_format


class OutboundViolationsTest(unittest.TestCase):
    def test_prefixed_message_is_clean(self):
        self.assertEqual([], message_format.outbound_violations("[Pickle] 보고 드립니다"))

    def test_missing_prefix_is_reported(self):
        self.assertEqual(["missing_prefix"], message_format.outbound_violations("보고 드립니다"))

    def test_notice_prefix_is_allowed(self):
        self.assertEqual([], message_format.outbound_violations("[공지] 점검 안내"))

    def test_empty_body_is_not_missing_prefix(self):
        self.assertEqual([], message_format.outbound_violations("   "))

    def test_prefix_check_can_be_disabled(self):
        self.assertEqual([], message_format.outbound_violations("보고 드립니다", prefix=None))

    def test_forbidden_tags_are_reported_case_insensitively(self):
        text = "[Pickle] 모두에게 @Everyone 그리고 @here"
        problems = message_format.outbound_violations(text)
        self.assertIn("forbidden_tag:@everyone", problems)
        self.assertIn("forbidden_tag:@here", problems)
        self.assertNotIn("missing_prefix", problems)

    def test_custom_forbidden_tags(self):
        self.assertEqual(
            ["forbidden_tag:#secret"],
            message_format.outbound_violations("[Pickle] #secret", forbidden_tags=("#secret",)),
        )


class SourceScanTest(unittest.TestCase):
    def test_opt_in_caller_with_prefix_helper_passes(self):
        source = (
            "import message_format\n"
            "def send(text):\n"
            "    body = message_format.add_sender_prefix(text)\n"
            "    return message_format.split_message(body, 100)\n"
        )
        self.assertEqual([], checker.check_source(source, "tools/example/sender.py"))

    def test_body_builder_without_prefix_helper_is_reported(self):
        source = (
            "from message_format import split_message\n"
            "def parts(text):\n"
            "    return split_message(text, 100)\n"
        )
        violations = checker.check_source(source, "tools/example/sender.py")
        self.assertEqual([(3, "missing_prefix_helper")], [(line, code) for line, code, _ in violations])

    def test_module_alias_and_from_import_alias_are_resolved(self):
        source = (
            "import message_format as mf\n"
            "from message_format import add_sender_prefix as prefixed\n"
            "def parts(text):\n"
            "    mf.split_message(text, 50)\n"
            "    return prefixed(text)\n"
        )
        self.assertEqual([], checker.check_source(source, "tools/example/sender.py"))

    def test_unmigrated_file_without_import_is_out_of_scope(self):
        source = 'def send(text):\n    return "보고: " + text\n'
        self.assertEqual([], checker.check_source(source, "tools/example/legacy_sender.py"))

    def test_forbidden_tag_literal_is_reported(self):
        source = 'def broadcast():\n    return "[Pickle] @everyone 점검"\n'
        violations = checker.check_source(source, "tools/example/broadcast.py")
        self.assertEqual([(2, "forbidden_tag")], [(line, code) for line, code, _ in violations])

    def test_forbidden_tag_in_docstring_is_ignored(self):
        source = '"""@everyone·@here 금지 규칙 설명."""\nVALUE = 1\n'
        self.assertEqual([], checker.check_source(source, "tools/example/doc.py"))

    def test_invalid_prefix_literal_is_reported(self):
        source = (
            "import message_format\n"
            "def send(text):\n"
            '    return message_format.add_sender_prefix(text, "Pickle")\n'
        )
        violations = checker.check_source(source, "tools/example/prefix.py")
        self.assertEqual([(3, "invalid_prefix")], [(line, code) for line, code, _ in violations])

    def test_bracketed_prefix_literal_passes(self):
        source = (
            "import message_format\n"
            "def send(text):\n"
            '    return message_format.add_sender_prefix(text, "[Pickle]")\n'
        )
        self.assertEqual([], checker.check_source(source, "tools/example/prefix.py"))

    def test_exception_comment_skips_file(self):
        source = (
            "# message-format-exception: test fixture for mention parsing\n"
            'PATTERN = "@everyone"\n'
        )
        self.assertEqual([], checker.check_source(source, "tools/example/mentions.py"))

    def test_silent_hub_is_checked_after_migration(self):
        source = 'BROADCAST = "@everyone announcement"\n'
        violations = checker.check_source(source, "tools/silent-hub/agent-bridge/discord/bridge_messages.py")
        self.assertEqual([(1, "forbidden_tag")], [(line, code) for line, code, _ in violations])

    def test_test_files_are_skipped(self):
        source = 'SAMPLE = "@here"\n'
        self.assertEqual([], checker.check_source(source, "tools/example/tests/test_sender.py"))
        self.assertEqual([], checker.check_source(source, "tools/example/test_sender.py"))


class CheckerCliTest(unittest.TestCase):
    def test_text_mode_reports_missing_prefix(self):
        result = subprocess.run(
            [sys.executable, str(CHECKER_PATH), "--text", "접두사 없는 보고"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(1, result.returncode)
        self.assertIn("missing_prefix", result.stdout)

    def test_text_mode_accepts_compliant_message(self):
        result = subprocess.run(
            [sys.executable, str(CHECKER_PATH), "--text", "[Pickle] 정상 보고"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, result.returncode)

    def test_file_args_check_only_python_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "sender.py"
            bad.write_text(
                "import message_format\n"
                "def parts(text):\n"
                "    return message_format.split_message(text, 10)\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                [sys.executable, str(CHECKER_PATH), str(bad)],
                capture_output=True,
                text=True,
            )
        self.assertEqual(1, result.returncode)
        self.assertIn("missing_prefix_helper", result.stdout)

    def test_hook_script_checks_given_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "sender.py"
            bad.write_text('SEND = "@everyone ping"\n', encoding="utf-8")
            result = subprocess.run(
                ["sh", str(HOOK_PATH), str(bad)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
        self.assertEqual(1, result.returncode)
        self.assertIn("forbidden_tag", result.stdout)

    def test_repository_has_no_new_violations(self):
        result = subprocess.run(
            [sys.executable, str(CHECKER_PATH), "--all"],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(0, result.returncode, result.stdout)


if __name__ == "__main__":
    unittest.main()
