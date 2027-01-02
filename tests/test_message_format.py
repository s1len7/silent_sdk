"""tools/message-format/message_format.py 동작 회귀 테스트."""

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "tools" / "message-format" / "message_format.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("message_format_under_test", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mf = _load_module()


class SenderPrefixTest(unittest.TestCase):
    def test_sender_prefix_builds_bracketed_prefix(self):
        self.assertEqual(mf.sender_prefix("Pickle"), "[Pickle] ")
        self.assertEqual(mf.sender_prefix("  Muse "), "[Muse] ")
        self.assertEqual(mf.sender_prefix("[Kilo]"), "[Kilo] ")

    def test_sender_prefix_rejects_empty_name(self):
        with self.assertRaises(ValueError):
            mf.sender_prefix("   ")

    def test_add_sender_prefix_defaults_to_pickle(self):
        self.assertEqual(mf.add_sender_prefix("보고 드립니다"), "[Pickle] 보고 드립니다")
        self.assertEqual(mf.add_sender_prefix("  보고 드립니다"), "[Pickle] 보고 드립니다")

    def test_add_sender_prefix_does_not_duplicate_existing_prefix(self):
        self.assertEqual(mf.add_sender_prefix("[Pickle] 보고"), "[Pickle] 보고")
        self.assertEqual(
            mf.add_sender_prefix("[Muse] 보고", prefix="[Muse]"), "[Muse] 보고"
        )

    def test_add_sender_prefix_normalizes_custom_prefix(self):
        self.assertEqual(mf.add_sender_prefix("보고", prefix="[Muse]"), "[Muse] 보고")
        self.assertEqual(mf.add_sender_prefix("보고", prefix="Muse"), "Muse 보고")

    def test_add_sender_prefix_leaves_empty_text_alone(self):
        self.assertEqual(mf.add_sender_prefix(""), "")
        self.assertEqual(mf.add_sender_prefix("   \n"), "   \n")

    def test_add_sender_prefix_with_empty_prefix_only_trims(self):
        self.assertEqual(mf.add_sender_prefix("  보고", prefix=""), "보고")


class SplitMessageTest(unittest.TestCase):
    def test_short_text_is_single_chunk(self):
        self.assertEqual(mf.split_message("짧음", 2000), ["짧음"])

    def test_empty_text_returns_empty_list(self):
        self.assertEqual(mf.split_message("", 2000), [])
        self.assertEqual(mf.split_message("  \n ", 2000), [])

    def test_rejects_bad_arguments(self):
        with self.assertRaises(ValueError):
            mf.split_message("x", 0)
        with self.assertRaises(ValueError):
            mf.split_message("x", 10, boundary="sentence")
        with self.assertRaises(ValueError):
            mf.split_message("x", 10, reserve=10)
        with self.assertRaises(ValueError):
            mf.split_message("x", 10, reserve=-1)

    def test_newline_boundary_splits_on_line_breaks(self):
        long_text = ("a" * 3000) + "\n" + ("b" * 3000)
        self.assertEqual(mf.split_message(long_text, 4096), ["a" * 3000, "b" * 3000])
        self.assertEqual(len(mf.split_message("x" * 9000, 4096)), 3)

    def test_newline_boundary_hard_cuts_without_newline(self):
        text = "x" * 9000
        chunks = mf.split_message(text, 4096)
        self.assertTrue(all(len(chunk) <= 4096 for chunk in chunks))
        self.assertEqual("".join(chunks), text)

    def test_word_boundary_prefers_words_and_keeps_limit(self):
        text = ("word " * 600).strip()
        chunks = mf.split_message(text, 2000, boundary="word")
        self.assertTrue(all(0 < len(chunk) <= 2000 for chunk in chunks))
        self.assertEqual(" ".join(chunks).split(), text.split())

    def test_word_boundary_hard_cuts_long_words(self):
        text = "가" * 4500
        chunks = mf.split_message(text, 2000, boundary="word")
        self.assertTrue(all(len(chunk) <= 2000 for chunk in chunks))
        self.assertEqual("".join(chunks), text)

    def test_keep_code_fences_balances_every_chunk(self):
        code = "```python\n" + ("x = 1\n" * 800) + "```"
        chunks = mf.split_message(code, 2000, boundary="word", keep_code_fences=True)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 2000 for chunk in chunks))
        self.assertTrue(all(chunk.count("```") % 2 == 0 for chunk in chunks))

    def test_reserve_leaves_room_for_caller_suffix(self):
        chunks = mf.split_message("y" * 100, 50, reserve=8)
        self.assertTrue(all(len(chunk) <= 42 for chunk in chunks))
        self.assertEqual("".join(chunks), "y" * 100)

    def test_explicit_zero_reserve_disables_code_fence_reserve(self):
        chunks = mf.split_message(
            "x" * 80, 40, keep_code_fences=True, reserve=0
        )
        self.assertEqual(["x" * 40, "x" * 40], chunks)

    def test_newline_at_limit_is_used_as_cut(self):
        text = "a" * 10 + "\n" + "b" * 5
        self.assertEqual(mf.split_message(text, 10), ["a" * 10, "b" * 5])


class TruncateTextTest(unittest.TestCase):
    def test_text_within_limit_is_unchanged(self):
        self.assertEqual(mf.truncate_text("hello", 5), "hello")

    def test_chars_unit_appends_marker(self):
        self.assertEqual(mf.truncate_text("hello", 4), "hell\n...[truncated]")
        self.assertEqual(
            mf.truncate_text("hello", 3, marker=" …[truncated]"), "hel …[truncated]"
        )

    def test_bytes_unit_keeps_valid_utf8_boundary(self):
        text = "가" * 10  # UTF-8 30바이트
        truncated = mf.truncate_text(text, 7, unit="bytes")
        marker = "\n...[truncated]"
        self.assertTrue(truncated.endswith(marker))
        body = truncated[: -len(marker)]
        self.assertEqual(body, "가가")
        self.assertNotIn("\ufffd", truncated)
        self.assertLessEqual(len(body.encode("utf-8")), 7)

    def test_bytes_unit_chars_unit_differ_on_multibyte(self):
        self.assertEqual(mf.truncate_text("가가", 2, unit="chars"), "가가")
        self.assertNotEqual(mf.truncate_text("가가", 2, unit="bytes"), "가가")

    def test_rejects_bad_arguments(self):
        with self.assertRaises(ValueError):
            mf.truncate_text("x", 0)
        with self.assertRaises(ValueError):
            mf.truncate_text("x", 3, unit="words")


class FormatErrorTest(unittest.TestCase):
    def test_offline_reply_matches_channel_format(self):
        self.assertEqual(
            mf.format_error(TimeoutError("timed out"), sender="kiro", model="kiro", reason="timeout"),
            "[kiro] offline (model=kiro, reason=timeout)",
        )
        self.assertEqual(
            mf.format_error(ConnectionError("Connection refused"), sender="aside", model="aside",
                            reason="conn_refused"),
            "[aside] offline (model=aside, reason=conn_refused)",
        )
        self.assertEqual(
            mf.format_error(sender="hermes", reason="quota"),
            "[hermes] offline (reason=quota)",
        )

    def test_default_error_format_summarizes_exception(self):
        self.assertEqual(
            mf.format_error(TimeoutError("timed out"), model="gpt", message_id=42),
            "[Pickle] error: TimeoutError: timed out (model=gpt, msg=42)",
        )
        self.assertEqual(
            mf.format_error(RuntimeError("boom")),
            "[Pickle] error: RuntimeError: boom",
        )

    def test_detail_is_collapsed_to_one_line(self):
        formatted = mf.format_error(RuntimeError("line1\nline2\t\x00end"))
        self.assertNotIn("\n", formatted)
        self.assertNotIn("\x00", formatted)
        self.assertIn("line1 line2 end", formatted)

    def test_detail_is_truncated_to_limit(self):
        formatted = mf.format_error(RuntimeError("가" * 50), detail_limit=10)
        self.assertTrue(formatted.endswith("..."))
        self.assertIn("가" * 10, formatted)
        self.assertNotIn("가" * 11, formatted)

    def test_string_and_empty_error(self):
        self.assertEqual(mf.format_error("bad gateway"), "[Pickle] error: Error: bad gateway")
        self.assertEqual(
            mf.format_error(None, model="m", message_id=7),
            "[Pickle] error: Error (model=m, msg=7)",
        )

    def test_sender_is_normalized_and_defaulted(self):
        self.assertEqual(mf.format_error(RuntimeError("x"), sender="[Muse]"), "[Muse] error: RuntimeError: x")
        self.assertEqual(mf.format_error(RuntimeError("x"), sender="  "), "[Pickle] error: RuntimeError: x")

    def test_detail_limit_must_be_positive(self):
        with self.assertRaises(ValueError):
            mf.format_error(RuntimeError("x"), detail_limit=0)

    def test_label_and_legacy_detail_options_preserve_relay_error_format(self):
        self.assertEqual(
            mf.format_error(
                RuntimeError("HTTP Error 502: Bad Gateway"),
                sender="aside", model="aside", message_id="12",
                label="relay error", single_line=False, truncation_suffix="",
            ),
            "[aside] relay error: RuntimeError: HTTP Error 502: Bad Gateway (model=aside, msg=12)",
        )
        long_detail = "가" * 350
        self.assertEqual(
            mf.format_error(
                RuntimeError(long_detail), detail_limit=300,
                single_line=False, truncation_suffix="",
            ),
            "[Pickle] error: RuntimeError: " + long_detail[:300],
        )
        self.assertEqual(
            mf.format_error(RuntimeError("x" * 400), detail_limit=None),
            "[Pickle] error: RuntimeError: " + "x" * 400,
        )


if __name__ == "__main__":
    unittest.main()
