"""GLaSSIST 상태 구독 루프 가드·백오프 회귀 테스트.

- 활성 음성 백엔드가 glassist일 때만 연결하고, builtin이면 연결을 시도하지 않는다.
- 연결 실패는 5초→60초 백오프로 재시도하고, 소켓은 실패 시 닫는다.
- monitor-server가 config 경로를 넘겨 실행 중 백엔드 전환도 반영한다.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import glassist_state  # noqa: E402


class GlassistStateGuardTest(unittest.TestCase):
    def test_backend_active_reads_voice_backend(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "tray-config.json"
            cfg.write_text(json.dumps({"services": [], "voice": {"backend": "builtin"}}), encoding="utf-8")
            self.assertFalse(glassist_state._backend_active(cfg))
            cfg.write_text(json.dumps({"services": [], "voice": {"backend": "glassist"}}), encoding="utf-8")
            self.assertTrue(glassist_state._backend_active(cfg))

    def test_backend_active_missing_or_broken_config_is_inactive(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(glassist_state._backend_active(Path(tmp) / "missing.json"))
            bad = Path(tmp) / "bad.json"
            bad.write_text("not json", encoding="utf-8")
            self.assertFalse(glassist_state._backend_active(bad))

    def test_backend_active_without_config_path_keeps_legacy_true(self):
        self.assertTrue(glassist_state._backend_active(None))

    def test_next_backoff_doubles_and_caps(self):
        self.assertEqual(glassist_state.next_backoff(5), 10)
        self.assertEqual(glassist_state.next_backoff(10), 20)
        self.assertEqual(glassist_state.next_backoff(40), 60)
        self.assertEqual(glassist_state.next_backoff(60), 60)

    def test_loop_skips_connect_while_backend_inactive(self):
        with mock.patch.object(glassist_state, "_backend_active", return_value=False), \
                mock.patch.object(glassist_state, "_connect",
                                  side_effect=AssertionError("must not connect")), \
                mock.patch.object(glassist_state.time, "sleep", side_effect=StopIteration) as sleep:
            with self.assertRaises(StopIteration):
                glassist_state._loop(8766, "cfg")
        sleep.assert_called_once_with(glassist_state.IDLE_CHECK_SECONDS)

    def test_loop_backs_off_connect_failures(self):
        delays = []

        def fake_sleep(seconds):
            delays.append(seconds)
            if len(delays) >= 3:
                raise StopIteration

        with mock.patch.object(glassist_state, "_backend_active", return_value=True), \
                mock.patch.object(glassist_state, "_connect",
                                  side_effect=ConnectionError("down")) as connect, \
                mock.patch.object(glassist_state.time, "sleep", side_effect=fake_sleep):
            with self.assertRaises(StopIteration):
                glassist_state._loop(8766, "cfg")
        self.assertEqual(delays, [5, 10, 20])
        self.assertEqual(connect.call_count, 3)

    def test_loop_closes_socket_and_resets_backoff_after_disconnect(self):
        sock = mock.Mock()
        delays = []

        def fake_sleep(seconds):
            delays.append(seconds)
            raise StopIteration

        with mock.patch.object(glassist_state, "_backend_active", return_value=True), \
                mock.patch.object(glassist_state, "_connect", return_value=sock), \
                mock.patch.object(glassist_state, "_read_frame",
                                  side_effect=ConnectionError("closed")), \
                mock.patch.object(glassist_state.time, "sleep", side_effect=fake_sleep):
            with self.assertRaises(StopIteration):
                glassist_state._loop(8766, "cfg")
        sock.close.assert_called_once()
        self.assertEqual(delays, [5])

    def test_monitor_server_passes_config_path_to_glassist_loop(self):
        server = (HERE / "monitor-server.py").read_text(encoding="utf-8")
        self.assertIn("glassist_state.start_glassist_state_loop(config_path=args.config)", server)


if __name__ == "__main__":
    unittest.main()
