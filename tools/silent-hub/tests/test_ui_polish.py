"""UI polish regression tests: Nexus caption signal lamp, shared loading screen reuse.

- core.caption_tone/caption_signal: recording and MCP active/running stages use the red
  recording tone (so caption.ps1/caption_posix.py draw a red dot too); MCP disconnected is
  the idle (grey) signal; other captions stay green.
- tui.render_nexus_frame: Nexus caption line carries a signal dot (●) colored by stage.
- tui_pages.render_page_frame: Reason/Phones loading states reuse the existing first-run
  loading frame (render_loading_frame) instead of ad-hoc loading text; cached rows stay
  visible and explicit refresh/connect passes loading=True.
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import tui  # noqa: E402
import tui_pages  # noqa: E402


def _plain(frame):
    return tui.ANSI_RE.sub("", frame)


class CaptionSignalContractTest(unittest.TestCase):
    def test_recording_and_mcp_active_stages_use_red_tone(self):
        for stage in ("recording", "mcp_connected", "mcp_running"):
            with self.subTest(stage=stage):
                self.assertEqual(core.caption_tone(stage), core.CAPTION_TONE_RECORDING)
                self.assertEqual(core.caption_signal(stage), "red")
        for stage in ("listening", "speaking", "recognized", "mcp_disconnected", ""):
            with self.subTest(stage=stage):
                self.assertEqual(core.caption_tone(stage), core.CAPTION_TONE_NORMAL)
        self.assertEqual(core.caption_signal("mcp_disconnected"), "idle")
        self.assertEqual(core.caption_signal("listening"), "on")

    def test_write_voice_caption_records_red_tone_for_mcp_running(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tray = root / "tools" / "silent-hub"
            tray.mkdir(parents=True)
            record = core.write_voice_caption("mcp_running", speaker="Pickle", text="pickle_chat_send",
                                              now=1000.0, base_dir=str(tray))
            self.assertEqual(record["tone"], core.CAPTION_TONE_RECORDING)
            self.assertEqual(record["label"], "Pickle MCP 실행 중 · pickle_chat_send")
            saved = core.read_voice_caption(now=1001.0, base_dir=str(tray))
            self.assertEqual(saved["tone"], core.CAPTION_TONE_RECORDING)

    def test_voice_caption_priority_rule_is_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tray = root / "tools" / "silent-hub"
            tray.mkdir(parents=True)
            core.write_voice_caption("recording", speaker="뮤즈", now=1000.0, base_dir=str(tray))
            self.assertTrue(core.caption_voice_active(now=1001.0, base_dir=str(tray)))
            core.write_voice_caption("speaking", speaker="뮤즈", text="답", now=1010.0, base_dir=str(tray))
            self.assertTrue(core.caption_voice_active(now=1011.0, base_dir=str(tray)))
            core.write_voice_caption("listening", speaker="뮤즈", now=1020.0, base_dir=str(tray))
            self.assertFalse(core.caption_voice_active(now=1021.0, base_dir=str(tray)))


class NexusCaptionLampTest(unittest.TestCase):
    def _frame(self, record, color=False):
        label = record["label"] if record else ""
        with mock.patch.object(tui.core, "voice_caption", return_value=label), \
                mock.patch.object(tui.core, "read_voice_caption", return_value=record):
            return tui.render_nexus_frame(width=100, height=24, frame_no=5, color=color,
                                          chat_log=["hi"], chat_input="")

    def test_mcp_running_caption_shows_red_signal_dot(self):
        record = {"stage": "mcp_running", "label": "Pickle MCP 실행 중 · pickle_chat_send"}
        plain = _plain(self._frame(record))
        line = next(ln for ln in plain.split("\n") if "MCP 실행 중" in ln)
        self.assertIn("● Pickle MCP 실행 중", line)
        colored = self._frame(record, color=True)
        cap_line = next(ln for ln in colored.split("\n") if "MCP 실행 중" in ln)
        red_dot = tui._c("●", tui._fg_code((255, 104, 107), True), True)  # crt-green palette "down"
        self.assertIn(red_dot, cap_line)
        # 녹음 등(빨강) 컬러 코드는 팔레트 down 색이다
        self.assertEqual(core.caption_signal("mcp_running"), "red")

    def test_mcp_disconnected_shows_grey_dot_and_other_captions_green(self):
        grey_rec = {"stage": "mcp_disconnected", "label": "Pickle MCP 연결 해제"}
        plain = _plain(self._frame(grey_rec))
        self.assertTrue(any("● Pickle MCP 연결 해제" in ln for ln in plain.split("\n")))
        colored = self._frame(grey_rec, color=True)
        grey_line = next(ln for ln in colored.split("\n") if "MCP 연결 해제" in ln)
        self.assertIn(tui._c("●", tui._fg_code((110, 150, 120), False), True), grey_line)

        green_rec = {"stage": "listening", "label": "뮤즈 듣는 중"}
        green_plain = _plain(self._frame(green_rec))
        self.assertTrue(any("● 뮤즈 듣는 중" in ln for ln in green_plain.split("\n")))
        green_colored = self._frame(green_rec, color=True)
        green_line = next(ln for ln in green_colored.split("\n") if "듣는 중" in ln)
        self.assertIn(tui._c("●", tui._fg_code((94, 229, 148), True), True), green_line)

    def test_no_caption_draws_no_signal_dot(self):
        plain = _plain(self._frame(None))
        self.assertNotIn("● Pickle", plain)
        for label in ("MCP 실행 중", "MCP 연결 해제", "듣는 중"):
            self.assertNotIn(label, plain)


class LoadingFrameReuseTest(unittest.TestCase):
    def test_reason_initial_loading_reuses_first_run_loading_frame(self):
        status = {"reason": {"ok": True, "installed": True, "state": "loading",
                             "loading": True, "members": [], "message": "확인 중..."}}
        frame = tui_pages.render_page_frame("reason", status, width=80, height=20, color=False)
        plain = _plain(frame)
        self.assertIn("LOADING", plain)
        self.assertNotIn("[Reason 네트워크]", plain)
        # 첫 실행 로딩 화면과 같은 컴포넌트(render_loading_frame) 결과다
        expected = tui.render_loading_frame(80, 20, frame_no=0, spinner_frame=0, color=False)
        self.assertEqual(frame, expected)

    def test_phones_initial_loading_reuses_loading_frame(self):
        status = {"scrcpy": {"ok": True, "devices": [], "error": "", "loading": True}}
        frame = tui_pages.render_page_frame("scrcpy", status, width=80, height=20, color=False)
        plain = _plain(frame)
        self.assertIn("LOADING", plain)
        self.assertNotIn("[안드로이드 폰 연결]", plain)

    def test_cached_rows_stay_visible_when_loading_flag_is_set(self):
        status = {"reason": {"ok": True, "installed": True, "state": "ok", "loading": True,
                             "members": [{"name": "duckapi", "status": "online",
                                          "unreachable": 0, "tier": "push"}]}}
        frame = tui_pages.render_page_frame("reason", status, width=80, height=20, color=False)
        plain = _plain(frame)
        self.assertIn("duckapi", plain)
        self.assertNotIn("LOADING", plain)

    def test_explicit_refresh_or_connect_loading_shows_loading_frame(self):
        status = {"reason": {"ok": True, "installed": True, "state": "ok", "loading": False,
                             "members": [{"name": "duckapi", "status": "online",
                                          "unreachable": 0, "tier": "push"}]}}
        frame = tui_pages.render_page_frame("reason", status, width=80, height=20,
                                            color=False, loading=True, loading_frame=4)
        plain = _plain(frame)
        self.assertIn("LOADING", plain)
        self.assertEqual(frame, tui.render_loading_frame(80, 20, frame_no=4, spinner_frame=4,
                                                         color=False))

    def test_tui_wires_loading_state_and_frame_into_pages(self):
        src = (HERE / "tui.py").read_text(encoding="utf-8")
        self.assertIn("page_loading = bool(refreshing) or (page_view == \"scrcpy\" and scrcpy_busy)", src)
        self.assertIn("loading=page_loading, loading_frame=loading_frame", src)
        pages_src = (HERE / "tui_pages.py").read_text(encoding="utf-8")
        self.assertIn("from tui_monitor import _status_badge, render_loading_frame", pages_src)
        self.assertIn("return render_loading_frame(", pages_src)


if __name__ == "__main__":
    unittest.main()
