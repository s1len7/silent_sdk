"""Voice pipeline regression tests: wakeword, STT, TTS, and recognition routing.

Covers the fixes for:
- cancel/stop phrase safety (Korean/English, whitespace/punctuation/case folding)
- transcript cleanup (special tokens, whitespace, punctuation-only noise)
- STT max-length guard, clear model-load messages, CLI validation
- Edge TTS timeout, Piper fallback when the local model exists, playback cleanup
- mic open/read failures and clean shutdown with voice-state reset
- diagnostics stage reset after speaking (no stuck `speaking` stage)
- monotonic cooldown and first-trigger handling
"""
import asyncio
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

TOOL_DIR = Path(__file__).resolve().parent.parent
TRAY_DIR = TOOL_DIR.parent
for _path in (str(TOOL_DIR), str(TRAY_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import core  # noqa: E402
import macros  # noqa: E402
import speak  # noqa: E402
import stt  # noqa: E402
import wakeword  # noqa: E402


class _FakeStream:
    def __init__(self, text):
        self.accepted = None
        self.result = SimpleNamespace(text=text)

    def accept_waveform(self, sample_rate, samples):
        self.accepted = (sample_rate, list(samples))


class _FakeRecognizer:
    def __init__(self, text):
        self.stream = _FakeStream(text)
        self.decoded = False

    def create_stream(self):
        return self.stream

    def decode_stream(self, stream):
        self.decoded = stream is self.stream


class TranscriptTests(unittest.TestCase):
    def test_normalize_transcript_strips_tokens_controls_and_whitespace(self):
        self.assertEqual(
            stt.normalize_transcript("  <|ko|>안녕\n하세요\x07 <|NEUTRAL|>"),
            "안녕 하세요",
        )
        self.assertEqual(stt.normalize_transcript(None), "")
        self.assertEqual(stt.normalize_transcript(" 평문 "), "평문")

    def test_has_meaningful_text_rejects_symbol_only_output(self):
        for noise in ("", "   ", "...", "!!!", "…~"):
            self.assertFalse(stt.has_meaningful_text(noise), noise)
        for speech in ("안녕", "ok", "3번"):
            self.assertTrue(stt.has_meaningful_text(speech), speech)

    def test_transcribe_filters_punctuation_only_noise(self):
        rec = _FakeRecognizer("... !!!")
        out = stt.transcribe_samples(rec, [0.1, 0.2], 16000)
        self.assertTrue(rec.decoded)
        self.assertEqual(out["text"], "")

    def test_transcribe_cleans_special_tokens_and_whitespace(self):
        rec = _FakeRecognizer(" <|ko|> 현관문\t잠겼어?  ")
        out = stt.transcribe_samples(rec, [0.1, 0.2], 16000)
        self.assertEqual(out["text"], "현관문 잠겼어?")

    def test_transcribe_truncates_overlong_audio(self):
        rec = _FakeRecognizer("ok")
        sample_rate = 10
        samples = [0.0] * (int(sample_rate * stt.MAX_TRANSCRIBE_SECONDS) + 1)
        out = stt.transcribe_samples(rec, samples, sample_rate)
        self.assertEqual(len(rec.stream.accepted[1]), int(sample_rate * stt.MAX_TRANSCRIBE_SECONDS))
        self.assertEqual(out["samples"], int(sample_rate * stt.MAX_TRANSCRIBE_SECONDS))
        self.assertTrue(out["truncated"])

    def test_transcribe_short_audio_has_no_truncated_flag(self):
        rec = _FakeRecognizer("ok")
        out = stt.transcribe_samples(rec, [0.1, 0.2], 16000)
        self.assertNotIn("truncated", out)

    def test_create_recognizer_reports_missing_sherpa_dependency(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / stt.DEFAULT_MODEL_FILE).write_bytes(b"m")
            (base / stt.DEFAULT_TOKENS_FILE).write_bytes(b"t")
            with mock.patch.dict(sys.modules, {"sherpa_onnx": None}):
                with self.assertRaises(RuntimeError) as ctx:
                    stt.create_recognizer(base)
        self.assertIn("sherpa-onnx is not installed", str(ctx.exception))

    def test_create_recognizer_wraps_model_load_error(self):
        class _BrokenOfflineRecognizer:
            @staticmethod
            def from_sense_voice(**kwargs):
                raise ValueError("bad model")

        fake_mod = SimpleNamespace(OfflineRecognizer=_BrokenOfflineRecognizer)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / stt.DEFAULT_MODEL_FILE).write_bytes(b"m")
            (base / stt.DEFAULT_TOKENS_FILE).write_bytes(b"t")
            with self.assertRaises(RuntimeError) as ctx:
                stt.create_recognizer(base, sherpa_module=fake_mod)
        self.assertIn("failed to load STT model", str(ctx.exception))
        self.assertIn("bad model", str(ctx.exception))

    def test_main_rejects_non_positive_seconds(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                stt.main(["--mic", "--seconds", "0"])
        self.assertEqual(ctx.exception.code, 2)


class SpeakTimeoutAndFallbackTests(unittest.TestCase):
    def setUp(self):
        log_patcher = mock.patch.object(speak.silent_log, "log")
        log_patcher.start()
        self.addCleanup(log_patcher.stop)

    def test_edge_timeout_raises_clear_timeout_error(self):
        async def slow_stt(text, voice):
            await asyncio.sleep(1)
            return b"x"

        with mock.patch.object(speak, "_synthesize_mp3", new=slow_stt):
            with self.assertRaises(TimeoutError) as ctx:
                speak.synthesize("안녕", speak.DEFAULT_VOICE, timeout=0.01)
        self.assertIn("timed out", str(ctx.exception))

    def test_synthesize_with_fallback_uses_edge_when_it_succeeds(self):
        with mock.patch.object(speak, "synthesize", return_value=("audio", 16000)) as edge, \
                mock.patch.object(speak, "synthesize_piper") as piper:
            result = speak.synthesize_with_fallback("안녕", "voice")
        self.assertEqual(result, ("audio", 16000))
        piper.assert_not_called()

    def test_fallback_to_piper_when_model_available(self):
        with mock.patch.object(speak, "synthesize", side_effect=RuntimeError("offline")), \
                mock.patch.object(speak, "piper_available", return_value=True), \
                mock.patch.object(speak, "synthesize_piper", return_value=("piper-audio", 22050)) as piper:
            result = speak.synthesize_with_fallback("안녕", "voice")
        self.assertEqual(result, ("piper-audio", 22050))
        piper.assert_called_once_with("안녕")

    def test_fallback_handles_no_audio_system_exit(self):
        with mock.patch.object(speak, "synthesize", side_effect=SystemExit("tts produced no audio")), \
                mock.patch.object(speak, "piper_available", return_value=True), \
                mock.patch.object(speak, "synthesize_piper", return_value=("piper-audio", 22050)):
            self.assertEqual(speak.synthesize_with_fallback("안녕"), ("piper-audio", 22050))

    def test_no_fallback_without_local_piper_model_reraises(self):
        with mock.patch.object(speak, "synthesize", side_effect=RuntimeError("offline")), \
                mock.patch.object(speak, "piper_available", return_value=False), \
                mock.patch.object(speak, "synthesize_piper") as piper:
            with self.assertRaises(RuntimeError):
                speak.synthesize_with_fallback("안녕")
        piper.assert_not_called()

    def test_piper_available_requires_both_model_files(self):
        paths = speak.piper_model_paths()
        self.assertEqual(len(paths), 2)
        self.assertTrue(all(Path(p).parent.name == "models" for p in paths))
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / "a.onnx"
            second = Path(tmp) / "a.onnx.json"
            first.write_bytes(b"m")
            with mock.patch.object(speak, "piper_model_paths", return_value=[str(first), str(second)]):
                self.assertFalse(speak.piper_available())
                second.write_bytes(b"j")
                self.assertTrue(speak.piper_available())

    def test_main_stops_playback_device_after_error(self):
        fake_sd = SimpleNamespace(
            play=mock.Mock(),
            wait=mock.Mock(side_effect=RuntimeError("device lost")),
            stop=mock.Mock(),
        )
        with mock.patch.object(speak, "synthesize_with_fallback", return_value=([1], 16000)), \
                mock.patch.dict(sys.modules, {"sounddevice": fake_sd}):
            with self.assertRaises(RuntimeError):
                speak.main(["안녕"])
        fake_sd.play.assert_called_once_with([1], 16000)
        fake_sd.stop.assert_called_once()

    def test_main_stops_playback_device_after_success(self):
        fake_sd = SimpleNamespace(play=mock.Mock(), wait=mock.Mock(), stop=mock.Mock())
        with mock.patch.object(speak, "synthesize_with_fallback", return_value=([1], 16000)), \
                mock.patch.dict(sys.modules, {"sounddevice": fake_sd}):
            self.assertEqual(speak.main(["안녕"]), 0)
        fake_sd.stop.assert_called_once()


class WakewordRecognitionTests(unittest.TestCase):
    def test_cancel_phrase_ignores_case_space_and_punctuation(self):
        for phrase in ("취소", " 취소! ", "그만 해", "STOP.", "Cancel...", "Never mind!", "스톱~"):
            self.assertTrue(wakeword.is_cancel_phrase(phrase), phrase)
        for phrase in ("", "   ", "취소하지 마", "스톱워치 켜 줘", "stop the music please"):
            self.assertFalse(wakeword.is_cancel_phrase(phrase), phrase)

    def test_should_trigger_allows_first_detection_and_enforces_cooldown(self):
        self.assertFalse(wakeword.should_trigger(0.4, 0.5, 0.1, None, 5.0))
        # 첫 감지는 모노토닉 시계가 작아도(부팅 직후) 허용된다.
        self.assertTrue(wakeword.should_trigger(0.5, 0.5, 0.1, None, 5.0))
        self.assertFalse(wakeword.should_trigger(0.9, 0.5, 3.0, 0.1, 5.0))
        self.assertTrue(wakeword.should_trigger(0.9, 0.5, 5.2, 0.1, 5.0))

    def test_cancelled_stage_is_shared_caption_and_terminal_stage(self):
        self.assertEqual(core.format_caption("cancelled", speaker="뮤즈"), "뮤즈 취소했습니다")
        self.assertEqual(core.caption_ttl("cancelled"), 3.0)
        self.assertIn("cancelled", macros.VOICE_TERMINAL_STAGES)

    def test_state_file_adapter_completes_on_cancelled_stage(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "voice-state.txt"
            diag = Path(tmp) / "voice-diagnostics.json"
            diag.write_text(json.dumps({"stage": "listening"}), encoding="utf-8")
            adapter = macros.StateFileVoiceAdapter(state_path=state, diagnostics_path=diag)
            adapter.start()
            self.assertFalse(adapter.is_done())
            diag.write_text(json.dumps({"stage": "cancelled"}), encoding="utf-8")
            self.assertTrue(adapter.is_done())

    def test_clear_caption_resets_diagnostics_stage(self):
        diags = []
        captions = []
        saved_stage = dict(wakeword._stage)
        self.addCleanup(lambda: (wakeword._stage.clear(), wakeword._stage.update(saved_stage)))
        with mock.patch.object(wakeword.silent_log, "log"), \
                mock.patch.object(wakeword.core, "write_voice_diagnostics",
                                  side_effect=lambda data, base_dir=None: diags.append(dict(data))), \
                mock.patch.object(wakeword.core, "write_voice_caption",
                                  side_effect=lambda stage, **kw: captions.append(stage) or {"stage": stage}), \
                mock.patch.object(wakeword, "_show_caption_window"), \
                mock.patch.object(wakeword.core, "clear_voice_caption") as clear_shared, \
                mock.patch.object(wakeword, "_stop_caption_window") as stop_window:
            wakeword.set_stage("speaking", speaker="뮤즈", text="질문")
            self.assertEqual(diags[-1]["stage"], "speaking")
            wakeword.clear_caption()
        self.assertIsNone(diags[-1]["stage"])
        self.assertIsNone(diags[-1]["text"])
        clear_shared.assert_called_once()
        stop_window.assert_called_once()

    def test_announce_returns_false_and_logs_on_tts_failure(self):
        with mock.patch.object(wakeword, "speak", side_effect=RuntimeError("offline")), \
                mock.patch.object(wakeword.silent_log, "log") as log:
            self.assertFalse(wakeword.announce("안녕"))
        log.assert_called_once()
        self.assertIn("tts failed", str(log.call_args))

    def test_speak_uses_fallback_and_stops_playback(self):
        fake_sd = SimpleNamespace(play=mock.Mock(), wait=mock.Mock(), stop=mock.Mock())
        fake_speak = SimpleNamespace(
            DEFAULT_VOICE="ko-KR-SunHiNeural",
            synthesize_with_fallback=mock.Mock(return_value=(b"audio", 16000)),
        )
        with mock.patch.dict(sys.modules, {"sounddevice": fake_sd, "speak": fake_speak}):
            wakeword.speak("안녕")
        fake_speak.synthesize_with_fallback.assert_called_once_with("안녕", "ko-KR-SunHiNeural")
        fake_sd.play.assert_called_once_with(b"audio", 16000)
        fake_sd.wait.assert_called_once()
        fake_sd.stop.assert_called_once()

    def test_speak_stops_playback_when_wait_fails(self):
        fake_sd = SimpleNamespace(
            play=mock.Mock(),
            wait=mock.Mock(side_effect=RuntimeError("device gone")),
            stop=mock.Mock(),
        )
        fake_speak = SimpleNamespace(
            DEFAULT_VOICE="ko-KR-SunHiNeural",
            synthesize_with_fallback=mock.Mock(return_value=(b"audio", 16000)),
        )
        with mock.patch.dict(sys.modules, {"sounddevice": fake_sd, "speak": fake_speak}):
            with self.assertRaises(RuntimeError):
                wakeword.speak("안녕")
        fake_sd.stop.assert_called_once()

    def test_transcribe_reports_model_load_failure(self):
        saved = wakeword._recognizer
        wakeword._recognizer = None
        self.addCleanup(setattr, wakeword, "_recognizer", saved)
        with mock.patch.object(stt, "create_recognizer",
                               side_effect=FileNotFoundError("STT model files not found")), \
                mock.patch.object(wakeword.silent_log, "log") as log:
            with self.assertRaises(FileNotFoundError):
                wakeword.transcribe(object())
        self.assertIsNone(wakeword._recognizer)
        self.assertIn("stt model load failed", str(log.call_args))

    def test_cli_rejects_out_of_range_threshold(self):
        for argv in (["--threshold", "2", "--wav", "x.wav"],
                     ["--threshold", "-0.1", "--wav", "x.wav"],
                     ["--vad-threshold", "nan", "--wav", "x.wav"]):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    wakeword.main(argv)
            self.assertEqual(ctx.exception.code, 2, argv)

    def test_cli_rejects_negative_cooldown(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                wakeword.main(["--cooldown", "-1", "--wav", "x.wav"])
        self.assertEqual(ctx.exception.code, 2)


class TriggerVoiceTest(unittest.TestCase):
    def setUp(self):
        self.stages = []
        self.sent = []
        self.server_calls = []
        self.cleared = 0
        self.status = {"running": True, "can_send": True}
        self.reply = "반가워요"
        self.send_error = None
        self.announce_result = True
        saved_stage = dict(wakeword._stage)
        self.addCleanup(lambda: (wakeword._stage.clear(), wakeword._stage.update(saved_stage)))

        patches = [
            mock.patch.object(wakeword.silent_log, "log"),
            mock.patch.object(wakeword, "set_stage", side_effect=self._record_stage),
            mock.patch.object(wakeword, "clear_caption", side_effect=self._record_clear),
            mock.patch.object(wakeword, "profile_config", return_value={"speak_name": "뮤즈"}),
            mock.patch.object(wakeword, "_foreground_window", return_value=None),
            mock.patch.object(wakeword, "_restore_foreground"),
            mock.patch.object(wakeword.core, "write_voice_state"),
            mock.patch.object(wakeword.core, "caption_speech_seconds", return_value=3.0),
            mock.patch.object(wakeword.core, "send_agent_chat", side_effect=self._send),
            mock.patch.object(wakeword, "announce", side_effect=lambda text: self.announce_result),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.server = SimpleNamespace(call_tool=self._call_tool)
        server_patch = mock.patch.dict(sys.modules, {"server": self.server})
        server_patch.start()
        self.addCleanup(server_patch.stop)

    def _record_stage(self, stage, **kwargs):
        self.stages.append((stage, kwargs))
        return {"stage": stage}

    def _record_clear(self):
        self.cleared += 1

    def _call_tool(self, name, args):
        self.server_calls.append((name, args))
        if name == "chat_status":
            return self.status
        if name == "chat_ask":
            return {"reply": self.reply}
        return {"ok": True}

    def _send(self, text):
        self.sent.append(text)
        if self.send_error is not None:
            raise self.send_error
        return {"reply": self.reply, "model": "test-model"}

    def _run_with_transcript(self, text):
        with mock.patch.object(wakeword, "record_utterance", return_value=(object(), True)), \
                mock.patch.object(wakeword, "transcribe",
                                  return_value={"text": text, "elapsed_ms": 5}):
            return wakeword.trigger_voice("muse", False, stream=object())

    def test_cancel_phrase_stops_without_sending_request(self):
        result = self._run_with_transcript(" 취소! ")
        self.assertTrue(result["ok"])
        self.assertTrue(result["cancelled"])
        self.assertEqual(self.sent, [])
        self.assertEqual(self.stages[-1], ("cancelled", {"speaker": "뮤즈", "text": "취소!"}))
        self.assertNotIn("asking", [stage for stage, _ in self.stages])

    def test_normal_reply_speaks_and_clears_caption(self):
        result = self._run_with_transcript("오늘 날씨 어때")
        self.assertEqual(result["ask"]["reply"], "반가워요")
        self.assertEqual(self.sent, ["오늘 날씨 어때"])
        self.assertEqual([stage for stage, _ in self.stages],
                         ["recording", "recognizing", "asking", "speaking"])
        self.assertEqual(self.cleared, 1)

    def test_tts_failure_sets_error_stage_instead_of_clearing(self):
        self.announce_result = False
        result = self._run_with_transcript("오늘 날씨 어때")
        self.assertEqual(result["ask"]["reply"], "반가워요")
        self.assertEqual(self.cleared, 0)
        self.assertEqual(self.stages[-1], ("error", {"speaker": "뮤즈", "text": "오늘 날씨 어때"}))

    def test_stt_failure_returns_clear_error(self):
        with mock.patch.object(wakeword, "record_utterance", return_value=(object(), True)), \
                mock.patch.object(wakeword, "transcribe",
                                  side_effect=FileNotFoundError("STT model files not found")):
            result = wakeword.trigger_voice("muse", False, stream=object())
        self.assertFalse(result["ok"])
        self.assertIn("stt failed", result["error"])
        self.assertIn("STT model files not found", result["error"])
        self.assertEqual(self.sent, [])
        self.assertEqual(self.stages[-1], ("error", {"speaker": "뮤즈"}))

    def test_agent_chat_failure_returns_clear_error(self):
        self.send_error = OSError("bridge down")
        result = self._run_with_transcript("오늘 날씨 어때")
        self.assertFalse(result["ok"])
        self.assertIn("agent chat failed", result["error"])
        self.assertIn("bridge down", result["error"])
        self.assertEqual(self.stages[-1], ("error", {"speaker": "뮤즈", "text": "오늘 날씨 어때"}))

    def test_empty_transcript_is_uncertain(self):
        result = self._run_with_transcript("   ")
        self.assertEqual(result["error"], "empty transcription")
        self.assertEqual(self.sent, [])
        self.assertEqual(self.stages[-1], ("uncertain", {"speaker": "뮤즈"}))

    def test_no_speech_stops_before_stt(self):
        with mock.patch.object(wakeword, "record_utterance", return_value=(object(), False)), \
                mock.patch.object(wakeword, "transcribe") as transcribe:
            result = wakeword.trigger_voice("muse", False, stream=object())
        self.assertEqual(result["error"], "no speech detected")
        transcribe.assert_not_called()
        self.assertEqual(self.sent, [])
        self.assertEqual(self.stages[-1], ("no_speech", {"speaker": "뮤즈"}))

    def test_real_voice_skips_app_status_and_room_select_when_app_unavailable(self):
        self.status = {"running": False, "window_minimized": True}
        result = self._run_with_transcript("오늘 날씨 어때")
        self.assertEqual(self.server_calls, [])
        self.assertEqual(self.sent, ["오늘 날씨 어때"])
        self.assertEqual(result["ask"]["reply"], "반가워요")
        self.assertEqual(self.cleared, 1)

    def test_dummy_message_still_blocks_when_app_unavailable(self):
        self.status = {"running": False}
        result = wakeword.trigger_voice("muse", False, dummy_message=True)
        self.assertIs(result["ok"], False)
        self.assertIs(result["unavailable"], True)
        self.assertIn("chat_status", [name for name, _ in self.server_calls])

    def test_unavailable_still_clears_caption_when_tts_fails(self):
        # 앱 상태 차단은 더미 메시지(앱 UI 경유) 경로에만 남는다.
        self.status = {"running": False}
        self.announce_result = False
        result = wakeword.trigger_voice("muse", False, dummy_message=True)
        self.assertTrue(result["unavailable"])
        self.assertEqual(self.cleared, 1)
        self.assertEqual(self.stages, [("unavailable", {"speaker": "뮤즈"})])


class _FakeMicStream:
    def __init__(self, read_behavior):
        self._read = read_behavior
        self.exited = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.exited = True
        return False

    def read(self, frames):
        return self._read()


def _mic_args():
    return SimpleNamespace(
        model="ok_nabu", vad_threshold=0.75, threshold=0.5, cooldown=5.0,
        profile="muse", dry_run=True, dummy_message=False,
    )


class RunMicGuardTests(unittest.TestCase):
    def _run(self, stream, model=None):
        model = model or SimpleNamespace(predict=lambda x: {}, reset=mock.Mock())
        fake_sd = SimpleNamespace(InputStream=lambda **kwargs: stream)
        states = []
        set_stage = mock.Mock()
        log = mock.Mock()
        with mock.patch.dict(sys.modules, {"sounddevice": fake_sd}), \
                mock.patch.object(wakeword, "load_model", return_value=model), \
                mock.patch.object(wakeword, "set_stage", set_stage), \
                mock.patch.object(wakeword, "speak_name", return_value="뮤즈"), \
                mock.patch.object(wakeword, "write_voice_level"), \
                mock.patch.object(wakeword.silent_log, "log", log), \
                mock.patch.object(wakeword.core, "write_voice_state", side_effect=states.append), \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            rc = wakeword.run_mic(_mic_args())
        return rc, states, set_stage, log, err.getvalue()

    def test_mic_read_failure_logs_error_stage_and_resets_state(self):
        stream = _FakeMicStream(lambda: (_ for _ in ()).throw(OSError("device disconnected")))
        rc, states, set_stage, log, _ = self._run(stream)
        self.assertEqual(rc, 1)
        self.assertTrue(stream.exited)
        self.assertEqual(states[-1], "IDLE")
        set_stage.assert_called_once_with("error", speaker="뮤즈")
        self.assertTrue(any("mic read failed" in str(call) for call in log.call_args_list))

    def test_mic_stream_open_failure_reports_clear_message(self):
        class _BrokenSd:
            @staticmethod
            def InputStream(**kwargs):
                raise OSError("no default input device")

        states = []
        set_stage = mock.Mock()
        model = SimpleNamespace(predict=lambda x: {}, reset=mock.Mock())
        with mock.patch.dict(sys.modules, {"sounddevice": _BrokenSd}), \
                mock.patch.object(wakeword, "load_model", return_value=model), \
                mock.patch.object(wakeword, "set_stage", set_stage), \
                mock.patch.object(wakeword, "speak_name", return_value="뮤즈"), \
                mock.patch.object(wakeword.silent_log, "log"), \
                mock.patch.object(wakeword.core, "write_voice_state", side_effect=states.append), \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            rc = wakeword.run_mic(_mic_args())
        self.assertEqual(rc, 1)
        self.assertIn("microphone unavailable", err.getvalue())
        self.assertEqual(states[-1], "IDLE")
        set_stage.assert_called_once_with("error", speaker="뮤즈")

    def test_keyboard_interrupt_shuts_down_cleanly(self):
        stream = _FakeMicStream(lambda: (_ for _ in ()).throw(KeyboardInterrupt()))
        rc, states, set_stage, _, _ = self._run(stream)
        self.assertEqual(rc, 0)
        self.assertTrue(stream.exited)
        self.assertEqual(states[-1], "IDLE")
        set_stage.assert_not_called()


if __name__ == "__main__":
    unittest.main()
