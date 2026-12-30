"""Unit tests for OpenTUI-style _FrameDiffer in silent-tray tui.py."""

import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tui  # noqa: E402


class TestFrameDiffer(unittest.TestCase):
    def test_first_frame_and_identical_noop(self):
        d = tui._FrameDiffer()
        out1 = d.render("a\nb\nc", size=(80, 24))
        self.assertIn("\x1b[?2026h", out1)
        self.assertIn("\x1b[1;1Ha", out1)
        self.assertEqual(d.render("a\nb\nc", size=(80, 24)), "")

    def test_only_changed_lines_emitted(self):
        d = tui._FrameDiffer()
        d.render("line1\nline2\nline3", size=(80, 24))
        diff = d.render("line1\nCHANGED\nline3", size=(80, 24))
        self.assertIn("\x1b[2;1HCHANGED", diff)
        self.assertNotIn("line1", diff)
        self.assertNotIn("line3", diff)

    def test_shrink_clears_trailing_lines(self):
        d = tui._FrameDiffer()
        d.render("1\n2\n3", size=(80, 24))
        diff = d.render("1", size=(80, 24))
        self.assertIn("\x1b[2;1H\x1b[K", diff)
        self.assertIn("\x1b[3;1H\x1b[K", diff)

    def test_resize_resets_full_render(self):
        d = tui._FrameDiffer()
        d.render("x\ny", size=(80, 24))
        out = d.render("x\ny", size=(100, 30))
        self.assertIn("\x1b[1;1Hx", out)
        self.assertIn("\x1b[2;1Hy", out)

    def test_diff_throughput_budget(self):
        d = tui._FrameDiffer()
        base = "\n".join(f"row {i:02d} status ok" for i in range(40))
        d.render(base, size=(120, 42))
        t0 = time.monotonic()
        for k in range(200):
            frame = base.replace("row 05 status ok", f"row 05 status tick={k}")
            d.render(frame, size=(120, 42))
        elapsed = time.monotonic() - t0
        self.assertLess(elapsed, 0.5)

    def test_resize_emits_home_and_erase(self):
        d = tui._FrameDiffer()
        d.render("x\ny", size=(80, 24))
        out = d.render("x\ny", size=(60, 20))
        self.assertIn("\x1b[H", out)
        self.assertIn("\x1b[J", out)

    def test_viewport_size_matches_nexus_baseline(self):
        import types
        self.assertEqual(tui._viewport_size(types.SimpleNamespace(columns=80, lines=24)),
                         (80 - tui.VIEWPORT_PAD_W, 24 - tui.VIEWPORT_PAD_H))
        self.assertEqual(tui.VIEWPORT_PAD_H, 0)
        self.assertEqual(tui._viewport_size(types.SimpleNamespace(columns=1, lines=1)), (1, 1))

    def test_fit_frame_to_viewport_clips_ansi_and_height(self):
        raw = "\x1b[32mabcdefghij\x1b[0m\nline2\nline3"
        fitted = tui._fit_frame_to_viewport(raw, max_width=5, max_height=2)
        lines = fitted.split("\n")
        self.assertEqual(len(lines), 2)
        self.assertIn("abcde", lines[0])
        self.assertNotIn("fghij", lines[0])
        self.assertTrue(lines[0].endswith("\x1b[0m"))


if __name__ == "__main__":
    unittest.main()
