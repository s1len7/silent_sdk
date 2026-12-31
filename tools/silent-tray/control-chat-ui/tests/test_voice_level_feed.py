"""스펙트럼 실측 레벨 공급 테스트: record_utterance(P0).

wakeword.py가 STT 녹음 중에도 tmp/voice-level.json을 매 프레임 갱신하는지,
레벨 기록이 실패해도 녹음이 멈추지 않는지 확인한다.
"""
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

try:
    import numpy as np
except ImportError:  # CI의 의존성 없는 unittest 실행 환경에는 numpy가 없다
    np = None

TOOL_DIR = Path(__file__).resolve().parents[1]
TRAY_DIR = TOOL_DIR.parent
for _path in (str(TOOL_DIR), str(TRAY_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import core  # noqa: E402
import wakeword  # noqa: E402

FRAME = wakeword.FRAME
SAMPLE_RATE = wakeword.SAMPLE_RATE


def tone_frame(amplitude):
    """440Hz 사인파를 담은 int16 마이크 프레임 하나를 만든다."""
    t = np.arange(FRAME) / SAMPLE_RATE
    samples = np.sin(2 * np.pi * 440 * t) * amplitude
    return samples.astype(np.int16).reshape(-1, 1)


class FakeStream:
    """정해진 진폭 순서를 차례로 돌려주는 가짜 마이크 스트림."""

    def __init__(self, amplitudes):
        self._frames = [tone_frame(a) for a in amplitudes]
        self._index = 0
        self.frames_read = 0

    def read(self, n):
        if n != FRAME:
            raise AssertionError(f"unexpected frame size: {n}")
        frame = self._frames[min(self._index, len(self._frames) - 1)]
        self._index += 1
        self.frames_read += 1
        return frame, None


@unittest.skipIf(np is None, "numpy is not installed")
class VoiceLevelFeedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tray = self.root / "tools" / "silent-tray"
        self.tray.mkdir(parents=True)
        patcher = mock.patch.object(core, "HERE", str(self.tray))
        patcher.start()
        self.addCleanup(patcher.stop)
        log_patcher = mock.patch.object(wakeword.silent_log, "log")
        log_patcher.start()
        self.addCleanup(log_patcher.stop)

    def test_record_utterance_writes_fresh_live_level_for_every_frame(self):
        writes = []
        original = core.write_voice_level

        def spy(level, bands=None, base_dir=None):
            writes.append((level, list(bands or [])))
            return original(level, bands, base_dir=base_dir)

        # 큰 소리 4프레임 뒤 무음이 이어져 녹음이 끝난다.
        stream = FakeStream([6000] * 4 + [0] * 20)
        with mock.patch.object(core, "write_voice_level", side_effect=spy):
            audio, spoke = wakeword.record_utterance(stream, max_seconds=3.0, silence_seconds=0.4)

        self.assertTrue(spoke)
        self.assertGreater(len(audio), 0)
        self.assertEqual(len(writes), stream.frames_read)
        self.assertTrue(all(level > 0.1 for level, _ in writes[:4]), writes[:4])
        self.assertEqual(len(writes[0][1]), wakeword.VOICE_LEVEL_BANDS)
        self.assertGreater(max(writes[0][1]), 0.0)
        self.assertAlmostEqual(writes[-1][0], 0.0, places=3)

        # 녹음이 끝난 직후에도 파일은 신선하고 16밴드가 들어 있다.
        live = core.read_voice_level()
        self.assertIsNotNone(live)
        self.assertLess(time.time() - live["ts"], core.VOICE_LEVEL_MAX_AGE)
        self.assertEqual(len(live["bands"]), wakeword.VOICE_LEVEL_BANDS)
        _, bands, source = core.resolve_voice_energy("LISTENING", 7, num_bars=16)
        self.assertEqual(source, "live")
        self.assertEqual(len(bands), 16)

    def test_record_utterance_keeps_recording_when_level_write_fails(self):
        stream = FakeStream([6000] * 3 + [0] * 20)
        with mock.patch.object(core, "write_voice_level", side_effect=OSError("disk full")):
            audio, spoke = wakeword.record_utterance(stream, max_seconds=3.0, silence_seconds=0.4)
        self.assertTrue(spoke)
        self.assertGreater(len(audio), 0)


if __name__ == "__main__":
    unittest.main()
