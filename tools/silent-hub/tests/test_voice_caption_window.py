"""공용 캡션 윈도우 헬퍼(core_voice.py) 테스트: PID 파일·하트비트 재사용·OS 분기."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

TRAY_DIR = Path(__file__).resolve().parents[1]
if str(TRAY_DIR) not in sys.path:
    sys.path.insert(0, str(TRAY_DIR))

import core  # noqa: E402
import core_voice  # noqa: E402
import platform_ops  # noqa: E402


class CaptionWindowHelperTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tray = self.root / "tools" / "silent-hub"
        self.tray.mkdir(parents=True)
        self.pid_path = self.root / "tmp" / "voice-caption.pid"
        self.state_path = self.root / "tmp" / "voice-caption.json"

    def _write_pid(self, pid, age_seconds=0.0):
        self.pid_path.parent.mkdir(parents=True, exist_ok=True)
        self.pid_path.write_text(f"{pid}\n", encoding="utf-8")
        if age_seconds:
            old = time.time() - age_seconds
            os.utime(self.pid_path, (old, old))

    def test_pid_and_script_paths_share_base_dir_with_caption_state(self):
        self.assertEqual(core.caption_pid_path(self.tray), self.pid_path)
        self.assertEqual(core.voice_caption_path(self.tray).parent, self.pid_path.parent)
        script = core_voice._caption_script_path(str(self.tray))
        self.assertEqual(script, self.tray / "control-chat-ui" / "caption.ps1")
        self.assertTrue(core_voice._caption_script_path(str(TRAY_DIR)).is_file())
        default_pid = core.caption_pid_path()
        self.assertEqual(default_pid.name, core.VOICE_CAPTION_PID_FILENAME)
        self.assertEqual(default_pid.parent.name, "tmp")
        self.assertNotIn("..", default_pid.parts)

    def test_spawn_returns_none_outside_windows(self):
        with mock.patch.object(core_voice, "_is_windows", return_value=False), \
                mock.patch.object(core_voice.subprocess, "Popen") as popen:
            self.assertIsNone(core.spawn_caption_window(base_dir=self.tray))
        popen.assert_not_called()
        self.assertFalse(self.pid_path.exists())

    def test_spawn_launches_window_with_state_path_parent_pid_and_records_pid(self):
        proc = mock.Mock(pid=4321)
        with mock.patch.object(core_voice, "_is_windows", return_value=True), \
                mock.patch.object(core_voice.subprocess, "Popen", return_value=proc) as popen:
            result = core.spawn_caption_window(base_dir=self.tray)
        self.assertIs(result, proc)
        args, kwargs = popen.call_args
        self.assertEqual(
            args[0],
            [
                "conhost.exe",
                "--headless",
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(self.tray / "control-chat-ui" / "caption.ps1"),
                "-StatePath",
                str(self.state_path),
                "-ParentPid",
                str(os.getpid()),
            ],
        )
        self.assertEqual(kwargs["creationflags"], getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual(self.pid_path.read_text(encoding="utf-8").strip(), "4321")
        self.assertEqual(list(self.pid_path.parent.glob("*.tmp")), [])

    def test_spawn_uses_explicit_state_path_override(self):
        override = self.root / "elsewhere" / "caption.json"
        with mock.patch.object(core_voice, "_is_windows", return_value=True), \
                mock.patch.object(core_voice.subprocess, "Popen",
                                  return_value=mock.Mock(pid=99)) as popen:
            core.spawn_caption_window(base_dir=self.tray, state_path=override)
        args = popen.call_args[0][0]
        self.assertEqual(args[args.index("-StatePath") + 1], str(override))

    def test_spawn_reuses_live_overlay_without_launching_again(self):
        self._write_pid(1111)
        with mock.patch.object(core_voice, "_is_windows", return_value=True), \
                mock.patch.object(core_voice, "_caption_process_alive", return_value=True), \
                mock.patch.object(core_voice.subprocess, "Popen") as popen, \
                mock.patch.object(core_voice.subprocess, "run") as run:
            result = core.spawn_caption_window(base_dir=self.tray)
        self.assertIsNone(result)
        popen.assert_not_called()
        run.assert_not_called()
        self.assertEqual(self.pid_path.read_text(encoding="utf-8").strip(), "1111")

    def test_spawn_replaces_stuck_overlay_asynchronously(self):
        self._write_pid(1111, age_seconds=10.0)
        terminated = []

        def record_terminate(pid):
            terminated.append(pid)

        with mock.patch.object(core_voice, "_is_windows", return_value=True), \
                mock.patch.object(core_voice, "_caption_process_alive", return_value=True), \
                mock.patch.object(core_voice, "_terminate_caption_pid", side_effect=record_terminate), \
                mock.patch.object(core_voice.subprocess, "Popen",
                                  return_value=mock.Mock(pid=2222)) as popen:
            proc = core.spawn_caption_window(base_dir=self.tray)
            self.assertEqual(proc.pid, 2222)
            deadline = time.time() + 2.0
            while not terminated and time.time() < deadline:
                time.sleep(0.01)
        self.assertEqual(terminated, [1111])
        self.assertEqual(popen.call_count, 1)
        self.assertEqual(self.pid_path.read_text(encoding="utf-8").strip(), "2222")

    def test_spawn_does_not_kill_dead_previous_pid(self):
        self._write_pid(1111, age_seconds=10.0)
        with mock.patch.object(core_voice, "_is_windows", return_value=True), \
                mock.patch.object(core_voice, "_caption_process_alive", return_value=False), \
                mock.patch.object(core_voice, "_terminate_caption_pid") as terminate, \
                mock.patch.object(core_voice.subprocess, "Popen",
                                  return_value=mock.Mock(pid=2222)):
            core.spawn_caption_window(base_dir=self.tray)
            time.sleep(0.05)
        terminate.assert_not_called()
        self.assertEqual(self.pid_path.read_text(encoding="utf-8").strip(), "2222")

    def test_overlay_alive_requires_fresh_heartbeat_and_live_process(self):
        self._write_pid(1111)
        with mock.patch.object(core_voice, "_is_windows", return_value=True), \
                mock.patch.object(core_voice, "_caption_process_alive", return_value=True):
            self.assertTrue(core.caption_overlay_alive(base_dir=self.tray))
            self._write_pid(1111, age_seconds=core_voice.CAPTION_HEARTBEAT_STALE_SECONDS + 1)
            self.assertFalse(core.caption_overlay_alive(base_dir=self.tray))
        with mock.patch.object(core_voice, "_is_windows", return_value=True), \
                mock.patch.object(core_voice, "_caption_process_alive", return_value=False):
            self._write_pid(1111)
            self.assertFalse(core.caption_overlay_alive(base_dir=self.tray))

    def test_stop_closes_pid_and_removes_file(self):
        self._write_pid(555)
        with mock.patch.object(core_voice, "_is_windows", return_value=True), \
                mock.patch.object(core_voice.subprocess, "run") as run:
            core.stop_caption_window(base_dir=self.tray)
        run.assert_called_once()
        self.assertEqual(run.call_args[0][0], ["taskkill", "/PID", "555", "/T", "/F"])
        self.assertFalse(self.pid_path.exists())
        # 이미 지워진 PID 파일로 다시 불러도 조용히 넘어간다.
        with mock.patch.object(core_voice, "_is_windows", return_value=True), \
                mock.patch.object(core_voice.subprocess, "run") as run:
            core.stop_caption_window(base_dir=self.tray)
        run.assert_not_called()

    def test_stop_skips_taskkill_outside_windows_but_cleans_pid(self):
        self._write_pid(777)
        # POSIX stop은 platform_ops.iter_processes()로 PID의 명령줄을 확인한다(psutil 또는 `ps` 폴백).
        # 조회 결과를 고정해 psutil 설치 여부와 무관하게 taskkill 호출이 없음을 검증한다.
        with mock.patch.object(core_voice, "_is_windows", return_value=False), \
                mock.patch.object(platform_ops, "iter_processes", return_value=iter(())) as iter_procs, \
                mock.patch.object(core_voice.os, "kill") as kill, \
                mock.patch.object(core_voice.subprocess, "run") as run:
            core.stop_caption_window(base_dir=self.tray)
        run.assert_not_called()
        iter_procs.assert_called_once_with()
        kill.assert_not_called()
        self.assertFalse(self.pid_path.exists())

    def test_stop_ignores_corrupt_pid_file(self):
        self.pid_path.parent.mkdir(parents=True, exist_ok=True)
        self.pid_path.write_text("not-a-pid\n", encoding="utf-8")
        with mock.patch.object(core_voice, "_is_windows", return_value=True), \
                mock.patch.object(core_voice.subprocess, "run") as run:
            core.stop_caption_window(base_dir=self.tray)
        run.assert_not_called()
        self.assertFalse(self.pid_path.exists())

    def test_spawn_failure_returns_none_without_pid(self):
        with mock.patch.object(core_voice, "_is_windows", return_value=True), \
                mock.patch.object(core_voice.subprocess, "Popen", side_effect=OSError("no powershell")):
            self.assertIsNone(core.spawn_caption_window(base_dir=self.tray))
        self.assertFalse(self.pid_path.exists())

    def test_wakeword_and_mcp_share_the_helper(self):
        wakeword_src = (TRAY_DIR / "control-chat-ui" / "wakeword.py").read_text(encoding="utf-8")
        mcp_src = (TRAY_DIR / "remote-mcp" / "mcp_caption.py").read_text(encoding="utf-8")
        self.assertIn("core.spawn_caption_window()", wakeword_src)
        self.assertIn("core.stop_caption_window()", wakeword_src)
        self.assertIn("core.spawn_caption_window(base_dir=self.base_dir)", mcp_src)
        for src in (wakeword_src, mcp_src):
            self.assertNotIn("_caption_proc", src)
            self.assertNotIn("conhost", src)

    def test_overlay_scripts_watch_state_file_instead_of_closing_at_first_read(self):
        ps1 = (TRAY_DIR / "control-chat-ui" / "caption.ps1").read_text(encoding="utf-8-sig")
        posix = (TRAY_DIR / "control-chat-ui" / "caption_posix.py").read_text(encoding="utf-8")
        self.assertIn("ParentPid", ps1)
        self.assertIn("voice-caption.pid", ps1)
        self.assertIn("--parent-pid", posix)
        self.assertIn("root.after(", posix)


class McpSessionEventStoreTest(unittest.TestCase):
    """tmp/mcp-session-event.json 공유 계약: 경로·seq 증가·검증·정규화."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.tray = self.root / "tools" / "silent-hub"
        self.tray.mkdir(parents=True)
        self.event_path = self.root / "tmp" / "mcp-session-event.json"

    def test_path_and_seq_increment_roundtrip(self):
        self.assertEqual(core.mcp_session_event_path(self.tray), self.event_path)
        self.assertEqual(core.MCP_SESSION_EVENT_FILENAME, "mcp-session-event.json")
        self.assertEqual(core.MCP_SESSION_EVENT_KINDS, ("connected", "disconnected"))
        first = core.write_mcp_session_event(
            "connected", "Pickle MCP 연결됨 · 로컬 127.0.0.1 · 0s", now=1000.0, base_dir=self.tray
        )
        self.assertEqual(first["seq"], 1)
        second = core.write_mcp_session_event(
            "disconnected", "Pickle MCP 연결 해제 · 로컬 127.0.0.1 · 3m 20s", now=1200.0, base_dir=self.tray
        )
        self.assertEqual(second["seq"], 2)
        self.assertEqual(
            core.read_mcp_session_event(self.tray),
            {
                "seq": 2,
                "kind": "disconnected",
                "text": "Pickle MCP 연결 해제 · 로컬 127.0.0.1 · 3m 20s",
                "ts": 1200.0,
            },
        )

    def test_validation_and_text_normalization(self):
        with self.assertRaises(ValueError):
            core.write_mcp_session_event("running", "x", base_dir=self.tray)
        self.assertIsNone(core.write_mcp_session_event("connected", " \n\t ", base_dir=self.tray))
        record = core.write_mcp_session_event(
            "connected", "line1\nline2\x07" + "가" * 80, base_dir=self.tray
        )
        self.assertNotIn("\n", record["text"])
        self.assertNotIn("\x07", record["text"])
        self.assertEqual(len(record["text"]), core.CAPTION_MAX_CHARS)
        self.assertEqual(core.read_mcp_session_event(self.tray)["seq"], 1)

    def test_corrupt_or_invalid_file_reads_as_none(self):
        self.event_path.parent.mkdir(parents=True, exist_ok=True)
        self.event_path.write_text("{bad", encoding="utf-8")
        self.assertIsNone(core.read_mcp_session_event(self.tray))
        self.event_path.write_text(json.dumps({"seq": 0, "kind": "connected", "text": "x"}), encoding="utf-8")
        self.assertIsNone(core.read_mcp_session_event(self.tray))
        self.event_path.write_text(json.dumps({"seq": 3, "kind": "running", "text": "x"}), encoding="utf-8")
        self.assertIsNone(core.read_mcp_session_event(self.tray))
        self.event_path.write_text(json.dumps({"seq": 3, "kind": "connected", "text": " "}), encoding="utf-8")
        self.assertIsNone(core.read_mcp_session_event(self.tray))

    def test_core_reexports_event_contract(self):
        for name in ("MCP_SESSION_EVENT_FILENAME", "MCP_SESSION_EVENT_KINDS",
                     "mcp_session_event_path", "read_mcp_session_event", "write_mcp_session_event"):
            self.assertTrue(hasattr(core, name), name)


if __name__ == "__main__":
    unittest.main()
