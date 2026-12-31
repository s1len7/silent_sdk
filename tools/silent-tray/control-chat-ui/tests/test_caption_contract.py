"""음성 캡션 공유 계약(core.py) · wakeword · caption.ps1 · TUI 회귀 테스트."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

TOOL_DIR = Path(__file__).resolve().parents[1]
TRAY_DIR = TOOL_DIR.parent
for _path in (str(TOOL_DIR), str(TRAY_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import core  # noqa: E402
import tui  # noqa: E402
import wakeword  # noqa: E402


class CaptionFormatTest(unittest.TestCase):
    def test_stage_label_with_speaker(self):
        self.assertEqual(core.format_caption("recording", speaker="뮤즈"), "뮤즈 녹음 중")
        self.assertEqual(core.format_caption("asking"), "답변 대기 중")
        self.assertEqual(core.format_caption("no_speech", speaker="Pickle"),
                         "Pickle 음성이 감지되지 않았습니다")

    def test_recognized_and_detail_stages_include_text(self):
        self.assertEqual(core.format_caption("recognized", speaker="뮤즈", text="안녕"),
                         "뮤즈 인식: 안녕")
        self.assertEqual(core.format_caption("asking", speaker="뮤즈", text="안녕"),
                         "뮤즈 답변 대기 중 · 안녕")
        self.assertEqual(core.format_caption("speaking", speaker="뮤즈", text="안녕"),
                         "뮤즈 답변 재생 중 · 안녕")
        self.assertEqual(core.format_caption("recording", speaker="뮤즈", text="안녕"),
                         "뮤즈 녹음 중")

    def test_unknown_stage_has_no_caption(self):
        self.assertEqual(core.format_caption("bogus", speaker="뮤즈"), "")

    def test_control_chars_collapse_to_one_line(self):
        self.assertEqual(core.format_caption("recognized", text="첫 줄\n둘째\t줄\x07"),
                         "인식: 첫 줄 둘째 줄")

    def test_long_text_clipped_to_shared_max(self):
        line = core.format_caption("asking", speaker="뮤즈", text="가" * 200)
        self.assertLessEqual(len(line), core.CAPTION_MAX_CHARS)
        self.assertTrue(line.endswith(core.CAPTION_ELLIPSIS))
        self.assertTrue(line.startswith("뮤즈 답변 대기 중"))

    def test_tone_and_ttl_defaults(self):
        self.assertEqual(core.caption_tone("recording"), core.CAPTION_TONE_RECORDING)
        self.assertEqual(core.caption_tone("asking"), core.CAPTION_TONE_NORMAL)
        self.assertEqual(core.caption_ttl("asking"), 120.0)
        self.assertEqual(core.caption_ttl("recording"), 12.0)
        self.assertEqual(core.caption_ttl("asking", seconds=7), 7.0)
        self.assertEqual(core.caption_ttl("asking", seconds="bad"), 120.0)
        self.assertEqual(core.caption_ttl("bogus"), core.CAPTION_DEFAULT_TTL)

    def test_speech_seconds_clamped(self):
        self.assertEqual(core.caption_speech_seconds(""), core.CAPTION_SPEECH_MIN_SECONDS)
        self.assertGreater(core.caption_speech_seconds("가" * 50), core.CAPTION_SPEECH_MIN_SECONDS)
        self.assertEqual(core.caption_speech_seconds("가" * 5000), core.CAPTION_SPEECH_MAX_SECONDS)


class CaptionStateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tray = self.root / "tools" / "silent-tray"
        self.tray.mkdir(parents=True)
        self.state_path = self.root / "tmp" / "voice-caption.json"

    def test_write_and_read_roundtrip_shared_file(self):
        record = core.write_voice_caption("recording", speaker="뮤즈", now=1000.0,
                                          base_dir=str(self.tray))
        self.assertTrue(self.state_path.is_file())
        data = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.assertEqual(data["label"], "뮤즈 녹음 중")
        self.assertEqual(data["tone"], "recording")
        self.assertEqual(data["stage"], "recording")
        self.assertAlmostEqual(data["expires_at"], 1012.0)
        self.assertEqual(record["label"], data["label"])
        self.assertEqual(core.voice_caption(now=1005.0, base_dir=str(self.tray)), "뮤즈 녹음 중")
        self.assertEqual(list(self.state_path.parent.glob("*.tmp")), [])

    def test_expiry_and_clear(self):
        core.write_voice_caption("asking", speaker="뮤즈", text="질문", now=1000.0,
                                 base_dir=str(self.tray))
        self.assertEqual(core.voice_caption(now=1119.0, base_dir=str(self.tray)),
                         "뮤즈 답변 대기 중 · 질문")
        self.assertEqual(core.voice_caption(now=1120.1, base_dir=str(self.tray)), "")
        core.write_voice_caption("listening", now=1000.0, base_dir=str(self.tray))
        core.clear_voice_caption(base_dir=str(self.tray))
        self.assertFalse(self.state_path.exists())
        core.clear_voice_caption(base_dir=str(self.tray))
        self.assertEqual(core.voice_caption(now=1001.0, base_dir=str(self.tray)), "")

    def test_corrupt_or_unknown_record_returns_empty(self):
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text("{not json", encoding="utf-8")
        self.assertEqual(core.voice_caption(now=1.0, base_dir=str(self.tray)), "")
        self.state_path.write_text(json.dumps({"label": "", "expires_at": time.time() + 10}),
                                   encoding="utf-8")
        self.assertEqual(core.voice_caption(now=time.time(), base_dir=str(self.tray)), "")

    def test_unknown_stage_clears_caption(self):
        core.write_voice_caption("listening", speaker="뮤즈", now=1000.0, base_dir=str(self.tray))
        self.assertIsNone(core.write_voice_caption("bogus", speaker="뮤즈",
                                                   base_dir=str(self.tray)))
        self.assertFalse(self.state_path.exists())

    def test_voice_caption_path_defaults_to_repo_tmp(self):
        path = core.voice_caption_path()
        self.assertEqual(path.name, core.VOICE_CAPTION_FILENAME)
        self.assertEqual(path.parent.name, "tmp")
        self.assertNotIn("..", path.parts)


class TuiCaptionRenderTest(unittest.TestCase):
    def test_caption_layout_avoids_spectrum_hint_and_clock_rows(self):
        for width, height in ((78, 24), (100, 24), (80, 12), (60, 16)):
            cap = tui.nexus_caption_layout(width, height)
            self.assertIsNotNone(cap, (width, height))
            spec = tui.nexus_spectrum_layout(width, height)
            if spec is not None:
                self.assertNotIn(cap["row"], spec["rows"])
            vui_h = tui.nexus_chat_layout(width, height)["vui_h"]
            self.assertGreaterEqual(cap["row"], 2)
            self.assertLess(cap["row"], vui_h - 1)

    def test_caption_layout_respects_sys_wide_box(self):
        sys_info = {"error": None}
        lay = tui.nexus_caption_layout(78, 12, sys_info=sys_info)
        slay = tui.nexus_sys_layout(78, 12, False, False)
        self.assertIsNotNone(lay)
        if slay["row"] <= lay["row"] < slay["row"] + slay["h"] and slay["col"] > 0:
            self.assertEqual(lay["width"], slay["col"])

    def test_render_shows_caption_even_when_spectrum_is_active(self):
        with mock.patch.object(core, "voice_caption", return_value="뮤즈 녹음 중"), \
                mock.patch.object(core, "voice_diagnostics_line", return_value="voice diag: ok"):
            frame = tui.render_nexus_frame(width=78, height=24, frame_no=3, color=False,
                                           chat_log=["hi"], show_rain=False,
                                           voice_level=1.0, voice_bands=[0.9] * 16)
        lines = frame.split("\n")
        cap_lay = tui.nexus_caption_layout(78, 24)
        self.assertIn("뮤즈 녹음 중", lines[cap_lay["row"]])
        for row in tui.nexus_spectrum_layout(78, 24)["rows"]:
            self.assertNotIn("뮤즈 녹음 중", lines[row])

    def test_render_without_caption_adds_none(self):
        with mock.patch.object(core, "voice_caption", return_value=""), \
                mock.patch.object(core, "voice_diagnostics_line", return_value="voice diag: none"):
            frame = tui.render_nexus_frame(width=78, height=24, frame_no=3, color=False,
                                           chat_log=["hi"], show_rain=False)
        self.assertNotIn("뮤즈", frame)

    def test_korean_diagnostics_line_keeps_frame_width(self):
        long_diag = "voice diag: stage=recognized " + "가" * 80
        with mock.patch.object(core, "voice_caption", return_value=""), \
                mock.patch.object(core, "voice_diagnostics_line", return_value=long_diag):
            frame = tui.render_nexus_frame(width=78, height=24, frame_no=3, color=False,
                                           chat_log=["hi"], show_rain=False)
        for line in frame.split("\n"):
            self.assertLessEqual(tui._disp_width(line), 78)


class CaptionScriptContractTest(unittest.TestCase):
    def test_script_has_utf8_bom_and_crlf(self):
        raw = (TOOL_DIR / "caption.ps1").read_bytes()
        self.assertEqual(raw[:3], b"\xef\xbb\xbf")
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))

    def test_script_reads_shared_caption_contract(self):
        text = (TOOL_DIR / "caption.ps1").read_text(encoding="utf-8-sig")
        self.assertIn(core.VOICE_CAPTION_FILENAME, text)
        self.assertIn("$state.label", text)
        self.assertIn("$state.tone", text)
        self.assertIn("$state.expires_at", text)
        self.assertIn(core.CAPTION_TONE_RECORDING, text)
        self.assertIn("ShowWithoutActivation", text)
        self.assertNotIn("-Text", text)

    def test_caption_launcher_uses_shared_state_path_not_text(self):
        core_src = (TRAY_DIR / "core_voice.py").read_text(encoding="utf-8")
        self.assertIn("-StatePath", core_src)
        self.assertIn("voice_caption_path(", core_src)
        self.assertIn("caption.ps1", core_src)
        self.assertNotIn("show_caption(", core_src)
        src = (TOOL_DIR / "wakeword.py").read_text(encoding="utf-8")
        self.assertIn("core.spawn_caption_window()", src)
        self.assertIn("core.stop_caption_window()", src)
        self.assertNotIn('"-Text"', src)
        self.assertNotIn("show_caption(", src)
        self.assertNotIn("conhost", src)


class WakewordStageTest(unittest.TestCase):
    def setUp(self):
        self.diags = []
        self.captions = []
        patches = [
            mock.patch.object(wakeword.silent_log, "log"),
            mock.patch.object(wakeword.core, "write_voice_diagnostics",
                              side_effect=self._record_diag),
            mock.patch.object(wakeword.core, "write_voice_caption",
                              side_effect=self._record_caption),
            mock.patch.object(wakeword, "_show_caption_window"),
        ]
        for patcher in patches:
            self.addCleanup(patcher.stop)
            patcher.start()

    def _record_diag(self, data, base_dir=None):
        self.diags.append(dict(data))

    def _record_caption(self, stage, speaker="", text="", seconds=None, **kwargs):
        record = {"stage": stage, "speaker": speaker, "text": text, "seconds": seconds}
        self.captions.append(record)
        return record

    def test_set_stage_writes_diagnostics_and_caption_with_speaker(self):
        wakeword.set_stage("recording", speaker="뮤즈")
        self.assertEqual(self.captions[-1]["stage"], "recording")
        self.assertEqual(self.captions[-1]["speaker"], "뮤즈")
        self.assertEqual(self.diags[-1]["stage"], "recording")
        self.assertIsNone(self.diags[-1]["text"])
        wakeword._show_caption_window.assert_called_once()

    def test_set_stage_clears_previous_text_when_not_given(self):
        wakeword.set_stage("asking", speaker="뮤즈", text="질문")
        self.assertEqual(self.diags[-1]["text"], "질문")
        wakeword.set_stage("speaking", speaker="뮤즈")
        self.assertIsNone(self.diags[-1]["text"])

    def test_heartbeat_keeps_current_stage_and_text(self):
        wakeword._stage.update({
            "stage": "asking", "text": "질문", "last_score": 0.42, "threshold": 0.5,
            "last_detected_at": 12.0, "model": "ok_nabu",
        })
        wakeword._write_diagnostics()
        data = self.diags[-1]
        self.assertEqual(data["stage"], "asking")
        self.assertEqual(data["text"], "질문")
        self.assertEqual(data["last_score"], 0.42)

    def test_set_stage_without_record_does_not_open_window(self):
        with mock.patch.object(wakeword.core, "write_voice_caption", return_value=None):
            wakeword.set_stage("bogus", speaker="뮤즈")
        wakeword._show_caption_window.assert_not_called()

    def test_clear_caption_clears_shared_state_and_window(self):
        with mock.patch.object(wakeword.core, "clear_voice_caption") as clear_shared, \
                mock.patch.object(wakeword, "_stop_caption_window") as stop_window:
            wakeword.clear_caption()
        clear_shared.assert_called_once()
        stop_window.assert_called_once()


if __name__ == "__main__":
    unittest.main()
