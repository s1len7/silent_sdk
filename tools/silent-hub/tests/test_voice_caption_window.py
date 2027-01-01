"""공용 캡션 윈도우 헬퍼(core_voice.py) 테스트: PID 파일·이전 창 종료·OS 분기."""

import subprocess
import sys
import tempfile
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

    def test_spawn_launches_window_with_state_path_and_records_pid(self):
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

    def test_spawn_closes_previous_pid_before_launching_new_window(self):
        self.pid_path.parent.mkdir(parents=True, exist_ok=True)
        self.pid_path.write_text("1111\n", encoding="utf-8")
        events = []

        def fake_run(cmd, **kwargs):
            events.append(("taskkill", cmd, kwargs))

        def fake_popen(cmd, **kwargs):
            events.append(("popen", cmd, kwargs))
            return mock.Mock(pid=2222)

        with mock.patch.object(core_voice, "_is_windows", return_value=True), \
                mock.patch.object(core_voice.subprocess, "run", side_effect=fake_run), \
                mock.patch.object(core_voice.subprocess, "Popen", side_effect=fake_popen):
            proc = core.spawn_caption_window(base_dir=self.tray)
        self.assertEqual([event[0] for event in events], ["taskkill", "popen"])
        self.assertEqual(events[0][1], ["taskkill", "/PID", "1111", "/T", "/F"])
        self.assertEqual(events[0][2]["creationflags"], getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual(proc.pid, 2222)
        self.assertEqual(self.pid_path.read_text(encoding="utf-8").strip(), "2222")

    def test_stop_closes_pid_and_removes_file(self):
        self.pid_path.parent.mkdir(parents=True, exist_ok=True)
        self.pid_path.write_text("555\n", encoding="utf-8")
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
        self.pid_path.parent.mkdir(parents=True, exist_ok=True)
        self.pid_path.write_text("777\n", encoding="utf-8")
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


if __name__ == "__main__":
    unittest.main()
