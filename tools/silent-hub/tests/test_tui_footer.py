"""Nexus/VUI 하단 서비스명 태그 제거·상단 좌측 버전 표시 회귀 테스트."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tui  # noqa: E402

NAMES = ["Happy CLI Daemon", "pickle@remote-bridge", "PhoneBox NAS Tunnel"]
VERSION = "v2026.12.31.0339"


class FooterWithoutServiceTagTest(unittest.TestCase):
    def test_nexus_frame_hides_service_names_in_footer(self):
        frame = tui.render_nexus_frame(width=100, height=24, color=False, names=NAMES,
                                       chat_log=["hi"], chat_input="")
        for name in NAMES:
            self.assertNotIn(name, frame)
        self.assertNotIn("[AGENTS ONLINE]", frame)
        # Nexus VUI에는 스크린세이버 전용 힌트([Space]상태·[Esc]복귀)를 그리지 않는다
        self.assertNotIn(tui.SS_HINT_SUFFIX, frame)
        self.assertNotIn("[Space]상태", frame)

    def test_screensaver_footer_is_hint_only(self):
        frame = tui.render_screensaver_frame(width=100, height=24, color=False, names=NAMES)
        for name in NAMES:
            self.assertNotIn(name, frame)
        self.assertNotIn("[AGENTS ONLINE]", frame)
        self.assertEqual(frame.splitlines()[-1].strip(), tui.SS_HINT_SUFFIX)
        self.assertEqual(tui.SS_HINT_SUFFIX, "[r]레인 [Esc]복귀")

    def test_names_parameter_kept_for_compatibility(self):
        tui.render_screensaver_frame(width=80, height=24, color=False, names=NAMES)
        tui.render_nexus_frame(width=80, height=24, color=False, names=NAMES)


class VersionTopLeftTest(unittest.TestCase):
    def test_version_shown_on_first_line_top_left(self):
        for frame in (
            tui.render_screensaver_frame(width=100, height=24, color=False, version=VERSION),
            tui.render_nexus_frame(width=100, height=24, color=False, version=VERSION),
        ):
            self.assertTrue(frame.splitlines()[0].startswith(VERSION))

    def test_version_omitted_when_not_given(self):
        line = tui.render_screensaver_frame(width=100, height=24, color=False).splitlines()[0]
        self.assertFalse(line.startswith("v"))
        self.assertNotIn(VERSION, line)

    def test_version_does_not_overlap_clock_or_fps(self):
        clk_re = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
        for width in (78, 100, 132, 200):
            line = tui.render_screensaver_frame(width=width, height=24, color=False,
                                                version=VERSION, fps=30.0).splitlines()[0]
            self.assertEqual(len(line), width)
            self.assertTrue(line.startswith(VERSION))
            self.assertTrue(line.endswith("30fps"))
            m = clk_re.search(line)
            self.assertIsNotNone(m)
            self.assertGreater(m.start(), len(VERSION))  # 좌측 버전과 최소 1칸 간격
            self.assertLess(m.end(), line.rindex("30fps"))  # 우측 fps와 겹치지 않음

    def test_narrow_width_keeps_parts_separate(self):
        for width in (36, 50):
            line = tui.render_screensaver_frame(width=width, height=24, color=False,
                                                version=VERSION, fps=30.0).splitlines()[0]
            self.assertLessEqual(tui._disp_width(line), width)
            self.assertTrue(line.startswith(VERSION))
            self.assertTrue(line.endswith("30fps"))
            self.assertGreater(line.rindex("30fps"), len(VERSION))

    def test_version_visible_when_colored(self):
        frame = tui.render_nexus_frame(width=100, height=24, color=True, version=VERSION)
        line = tui.ANSI_RE.sub("", frame.splitlines()[0])
        self.assertTrue(line.startswith(VERSION))

    def test_version_tag_accepts_core_version_dict(self):
        self.assertEqual(tui._version_tag({"version": "2026.12.31.0339", "commit": "2428f897"}),
                         VERSION)
        self.assertEqual(tui._version_tag({"version": "unknown"}), "")
        self.assertEqual(tui._version_tag(None), "")
        self.assertEqual(tui._version_tag(""), "")


if __name__ == "__main__":
    unittest.main()
