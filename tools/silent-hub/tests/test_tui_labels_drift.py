"""가짜 라벨 제거·오브 상하/좌우 균형 유영 회귀 테스트."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tui  # noqa: E402
from page_source import page_source  # noqa: E402

FAKE_LABELS = ("HANDS-FREE", "VISION", "PILOT", "[1/2/3]", "1/2/3")
CORE_RE = re.compile(r"\x1b\[(?:1;)?38;2;240;255;240m(.)")


def _plain(frame):
    return tui.ANSI_RE.sub("", frame)


class FakeLabelRemovalTest(unittest.TestCase):
    def test_screensaver_nexus_voice_frames_have_no_fake_mode_labels(self):
        frames = []
        for frame_no in (0, 17, 51):
            frames.append(tui.render_screensaver_frame(width=100, height=30, frame_no=frame_no, color=False))
            frames.append(tui.render_nexus_frame(width=100, height=24, frame_no=frame_no, color=False,
                                                 chat_log=["hi"], chat_input=""))
            frames.append(tui.render_voice_frame(width=100, height=30, frame_no=frame_no, color=False))
        for frame in frames:
            for label in FAKE_LABELS:
                self.assertNotIn(label, frame)
        # 색상 출력에서도 가짜 모드 pill·시계 모드명이 없어야 한다
        for frame in (
            tui.render_screensaver_frame(width=100, height=30, frame_no=5, color=True),
            tui.render_nexus_frame(width=100, height=24, frame_no=5, color=True, chat_log=["hi"]),
            tui.render_voice_frame(width=100, height=30, frame_no=5, color=True),
        ):
            plain = _plain(frame)
            for label in FAKE_LABELS:
                self.assertNotIn(label, plain)

    def test_clock_bar_shows_only_time_and_voice_state(self):
        line = tui.render_screensaver_frame(width=120, height=30, frame_no=0, color=False,
                                            voice_state="LISTENING").splitlines()[0]
        self.assertRegex(line, r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
        self.assertIn("● LISTENING", line)
        self.assertEqual(line.count("·"), 1)  # 시계와 상태 구분점 하나만

    def test_hint_and_voice_footer_have_no_mode_keys(self):
        self.assertEqual(tui.SS_HINT_SUFFIX, "[r]레인 [Esc]복귀")
        self.assertNotIn("오브", tui.SS_HINT_SUFFIX)
        self.assertNotIn("Space", tui.SS_HINT_SUFFIX)
        self.assertNotIn("1/2/3", tui.SS_HINT_SUFFIX)
        self.assertNotIn("모드", tui.SS_HINT_SUFFIX)
        self.assertNotIn("1/2/3", tui.VOICE_FOOTER)
        self.assertNotIn("모드", tui.VOICE_FOOTER)
        # 삭제된 오브 토글·무동작 키 안내를 Voice HUD 하단에 남기지 않는다
        self.assertNotIn("[a]", tui.VOICE_FOOTER)
        self.assertNotIn("오브", tui.VOICE_FOOTER)
        self.assertNotIn("Space", tui.VOICE_FOOTER)
        frame = tui.render_screensaver_frame(width=120, height=30, frame_no=0, color=False)
        self.assertEqual(frame.splitlines()[-1].strip(), tui.SS_HINT_SUFFIX)

    def test_fake_mode_constants_and_key_branch_removed(self):
        self.assertFalse(hasattr(tui, "VOICE_MODES"))
        self.assertFalse(hasattr(tui, "SS_ACTIVE_MODE_DEFAULT"))
        src = (ROOT / "tui.py").read_text(encoding="utf-8")
        self.assertNotIn("voice_mode_idx", src)
        self.assertNotIn('key in ("1", "2", "3")', src)

    def test_web_page_has_no_dead_names_tag_or_fake_mode_labels(self):
        page = page_source()
        self.assertNotIn("namesTag", page)
        self.assertNotIn("refreshNames", page)
        self.assertNotIn("HANDS-FREE", page)
        self.assertNotIn("/api/names", page)
        capture = (ROOT / "web" / "check-capture.mjs").read_text(encoding="utf-8")
        self.assertNotIn("HANDS-FREE", capture)


class OrbBalancedDriftTest(unittest.TestCase):
    def _center(self, frame_no, width=120, height=30):
        max_r = min((width / tui.SS_ASPECT) * tui.SS_ORB["max_r_w"], height * tui.SS_ORB["max_r_h"])
        t_frame = frame_no * tui.SS_FRAME_INTERVAL / tui.SS_BASE_INTERVAL
        return tui._orb_drift_center(t_frame, width, height, max_r)

    def test_orb_moves_meaningfully_vertically_and_balanced_with_horizontal(self):
        xs, ys = [], []
        for frame_no in range(0, 600, 4):
            cx, cy = self._center(frame_no)
            xs.append(cx)
            ys.append(cy)
        y_range = max(ys) - min(ys)
        x_range_phys = (max(xs) - min(xs)) / tui.SS_ASPECT
        self.assertGreaterEqual(y_range, 3.0)   # 120x30에서 상하로 3행 이상 의미 있게 이동
        self.assertGreater(x_range_phys, 1.0)   # 좌우도 함께 유영
        ratio = y_range / x_range_phys
        self.assertGreater(ratio, 0.7)          # 좌우만 치우치지 않고 균형
        self.assertLess(ratio, 1.4)

    def test_rendered_orb_center_moves_vertically(self):
        w, h = 120, 30
        rows = []
        for frame_no in range(0, 600, 12):
            frame = tui.render_vui_frame(width=w, height=h, frame_no=frame_no, color=True,
                                         show_rain=False)
            rr = []
            for y, line in enumerate(frame.splitlines()):
                for _m in CORE_RE.finditer(line):
                    rr.append(y)
            if rr:
                rows.append(sum(rr) / len(rr))
        self.assertGreaterEqual(max(rows) - min(rows), 3.0)

    def test_orb_stays_clear_of_clock_and_hint_rows_and_edges(self):
        for w, h in ((36, 12), (80, 24), (120, 30), (200, 50), (120, 19)):
            max_r = min((w / tui.SS_ASPECT) * tui.SS_ORB["max_r_w"], h * tui.SS_ORB["max_r_h"])
            orb_r = (max_r * tui.SS_ORB["ring_r"] + tui.SS_ORB["ring_width"]
                     + max_r * tui.SS_ORB["wobble_scale"] * (tui.SS_ORB["wobble1"] + tui.SS_ORB["wobble2"]))
            for frame_no in range(0, 400, 5):
                t_frame = frame_no * tui.SS_FRAME_INTERVAL / tui.SS_BASE_INTERVAL
                cx, cy = tui._orb_drift_center(t_frame, w, h, max_r)
                self.assertGreaterEqual(cy - orb_r, -1e-6)
                self.assertLessEqual(cy + orb_r, h - 1.0 + 1e-6)
                self.assertGreaterEqual(cx - orb_r * tui.SS_ASPECT, -1e-6)
                self.assertLessEqual(cx + orb_r * tui.SS_ASPECT, w - 1.0 + 1e-6)

    def test_nexus_half_height_orb_also_drifts_vertically(self):
        ys = []
        for frame_no in range(0, 600, 4):
            _cx, cy = self._center(frame_no, 120, 19)  # 120x24 Nexus의 VUI 높이
            ys.append(cy)
        self.assertGreaterEqual(max(ys) - min(ys), 2.0)

    def test_drift_is_not_a_simple_repeating_axis_ratio(self):
        # x:y 주파수 비가 정수비가 아니고 2차 고조파·위상차가 들어간다
        self.assertNotEqual(tui.SS_DRIFT["x_freq"], tui.SS_DRIFT["y_freq"])
        self.assertGreater(tui.SS_DRIFT["y_amp"], 0.1)
        self.assertGreater(tui.SS_DRIFT["x_harm_ratio"], 0)
        self.assertGreater(tui.SS_DRIFT["y_harm_ratio"], 0)
        self.assertNotEqual(tui.SS_DRIFT["x_phase"], tui.SS_DRIFT["y_phase"])


if __name__ == "__main__":
    unittest.main()
