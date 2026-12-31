"""스펙트럼 실측 레벨 공급 테스트: record_utterance(P0) · MicFrameReader(P1).

wakeword.py가 STT 녹음 중에도 tmp/voice-level.json을 매 프레임 갱신하는지,
리더 스레드가 소비자가 멈춰 있어도 레벨을 계속 쓰고 큐가 밀리면 가장 오래된
프레임부터 버리는지 확인한다.
"""
import sys
import tempfile
import threading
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

    def __init__(self, amplitudes, interval=0.0):
        self._frames = [tone_frame(a) for a in amplitudes]
        self._index = 0
        self._interval = interval
        self.frames_read = 0

    def read(self, n):
        if n != FRAME:
            raise AssertionError(f"unexpected frame size: {n}")
        if self._interval:
            time.sleep(self._interval)
        frame = self._frames[min(self._index, len(self._frames) - 1)]
        self._index += 1
        self.frames_read += 1
        return frame, None


class TickingStream:
    """프레임마다 읽은 횟수를 첫 샘플에 표식으로 넣는 끝없는 가짜 스트림."""

    def __init__(self, interval=0.01, amplitude=6000):
        self.interval = interval
        self.amplitude = amplitude
        self.sequence = 0

    def read(self, n):
        if n != FRAME:
            raise AssertionError(f"unexpected frame size: {n}")
        time.sleep(self.interval)
        self.sequence += 1
        frame = tone_frame(self.amplitude)
        frame[0, 0] = self.sequence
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

    def test_record_utterance_consumes_reader_queue(self):
        stream = FakeStream([6000] * 4 + [0] * 20, interval=0.005)
        reader = wakeword.MicFrameReader(stream).start()
        try:
            audio, spoke = wakeword.record_utterance(reader, max_seconds=3.0, silence_seconds=0.4)
        finally:
            reader.stop()
        self.assertTrue(spoke)
        self.assertGreater(len(audio), 0)
        self.assertFalse(reader.is_alive())
        live = core.read_voice_level()
        self.assertIsNotNone(live)
        self.assertEqual(len(live["bands"]), wakeword.VOICE_LEVEL_BANDS)

    def test_reader_thread_keeps_level_fresh_while_consumer_pauses(self):
        stream = TickingStream(interval=0.02)
        reader = wakeword.MicFrameReader(stream, max_frames=4).start()
        self.addCleanup(reader.stop)
        # 소비자(웨이크워드 루프)가 TTL보다 오래 아무것도 읽지 않아도 레벨이 계속 새로워진다.
        time.sleep(core.VOICE_LEVEL_MAX_AGE + 0.3)
        live = core.read_voice_level()
        self.assertIsNotNone(live)
        self.assertGreater(live["level"], 0.1)
        self.assertLess(time.time() - live["ts"], 0.5)
        reader.stop()
        self.assertFalse(reader.is_alive())

        remaining = []
        while True:
            frame = reader.read_frame(timeout=0.01)
            if frame is None:
                break
            remaining.append(int(frame[0, 0]))
        # 큐에는 가장 최신 4프레임만 남는다(오래된 프레임부터 버림).
        self.assertEqual(len(remaining), 4)
        self.assertEqual(remaining, list(range(stream.sequence - 3, stream.sequence + 1)))

    def test_reader_stops_cleanly_when_stream_raises(self):
        class BrokenStream:
            def read(self, n):
                raise OSError("mic unplugged")

        reader = wakeword.MicFrameReader(BrokenStream()).start()
        self.addCleanup(reader.stop)
        deadline = time.time() + 2.0
        while reader.is_alive() and time.time() < deadline:
            time.sleep(0.01)
        self.assertFalse(reader.is_alive())
        self.assertIsNone(reader.read_frame(timeout=0.01))
        # 대기 중인 record_utterance는 리더가 끝난 것을 보고 멈춘다.
        audio, spoke = wakeword.record_utterance(reader, max_seconds=3.0, silence_seconds=0.4)
        self.assertEqual(len(audio), 0)
        self.assertFalse(spoke)

    def test_stop_during_blocked_read_joins_thread(self):
        release = threading.Event()

        class BlockingStream:
            def read(self, n):
                release.wait(timeout=1.0)
                return tone_frame(1000), None

        reader = wakeword.MicFrameReader(BlockingStream()).start()
        time.sleep(0.02)
        started = time.time()
        release.set()
        reader.stop()
        self.assertFalse(reader.is_alive())
        self.assertLess(time.time() - started, wakeword.MIC_READER_JOIN_SECONDS)


if __name__ == "__main__":
    unittest.main()
