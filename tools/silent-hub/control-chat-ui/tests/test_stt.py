import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

TOOL_DIR = Path(__file__).resolve().parent.parent
if str(TOOL_DIR) not in sys.path:
    sys.path.insert(0, str(TOOL_DIR))

import stt


class _FakeStream:
    def __init__(self, text: str) -> None:
        self.accepted = None
        self.result = SimpleNamespace(text=text)

    def accept_waveform(self, sample_rate: int, samples: list[float]) -> None:
        self.accepted = (sample_rate, samples)


class _FakeRecognizer:
    def __init__(self, text: str) -> None:
        self.stream = _FakeStream(text)
        self.decoded = False

    def create_stream(self) -> _FakeStream:
        return self.stream

    def decode_stream(self, stream: _FakeStream) -> None:
        self.decoded = stream is self.stream


class SttTests(unittest.TestCase):
    def test_resolve_model_files_missing_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                stt.resolve_model_files(tmp)

    def test_resolve_model_files_ok(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / stt.DEFAULT_MODEL_FILE).write_bytes(b"m")
            (base / stt.DEFAULT_TOKENS_FILE).write_bytes(b"t")
            model_path, tokens_path = stt.resolve_model_files(base)
            self.assertEqual(model_path, base / stt.DEFAULT_MODEL_FILE)
            self.assertEqual(tokens_path, base / stt.DEFAULT_TOKENS_FILE)

    def test_create_recognizer_passes_expected_args(self) -> None:
        captured = {}

        class _FakeOfflineRecognizer:
            @staticmethod
            def from_sense_voice(**kwargs):
                captured.update(kwargs)
                return "REC"

        fake_mod = SimpleNamespace(OfflineRecognizer=_FakeOfflineRecognizer)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / stt.DEFAULT_MODEL_FILE).write_bytes(b"m")
            (base / stt.DEFAULT_TOKENS_FILE).write_bytes(b"t")
            rec = stt.create_recognizer(base, num_threads=2, language="ko", use_itn=False, sherpa_module=fake_mod)
        self.assertEqual(rec, "REC")
        self.assertEqual(captured["num_threads"], 2)
        self.assertEqual(captured["language"], "ko")
        self.assertFalse(captured["use_itn"])

    def test_normalize_audio_samples_stereo_list_to_mono(self) -> None:
        mono, sr = stt.normalize_audio_samples([[0.2, 0.4], [0.6, 0.8]], 16000)
        self.assertEqual(sr, 16000)
        self.assertAlmostEqual(mono[0], 0.3)
        self.assertAlmostEqual(mono[1], 0.7)

    def test_normalize_audio_samples_invalid_rate(self) -> None:
        with self.assertRaises(ValueError):
            stt.normalize_audio_samples([0.1], 0)

    def test_transcribe_samples_empty(self) -> None:
        rec = _FakeRecognizer("ignored")
        out = stt.transcribe_samples(rec, [], 16000)
        self.assertEqual(out["text"], "")
        self.assertEqual(out["samples"], 0)
        self.assertFalse(rec.decoded)

    def test_transcribe_samples_ok(self) -> None:
        rec = _FakeRecognizer("  안녕하세요  ")
        out = stt.transcribe_samples(rec, [0.0, 0.1, -0.1], 16000)
        self.assertTrue(rec.decoded)
        self.assertEqual(out["text"], "안녕하세요")
        self.assertEqual(out["samples"], 3)
        self.assertEqual(out["sample_rate"], 16000)

    def test_transcribe_wav_ok_and_missing(self) -> None:
        rec = _FakeRecognizer("현관문 잠겼는지 확인해 줘")
        fake_sf = SimpleNamespace(read=lambda path, dtype="float32": ([0.1, 0.2], 16000))
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "sample.wav"
            wav.write_bytes(b"fake")
            out = stt.transcribe_wav(rec, wav, sf_module=fake_sf)
            self.assertEqual(out["text"], "현관문 잠겼는지 확인해 줘")
            self.assertEqual(out["wav"], str(wav))
            with self.assertRaises(FileNotFoundError):
                stt.transcribe_wav(rec, Path(tmp) / "nope.wav", sf_module=fake_sf)


if __name__ == "__main__":
    unittest.main()
