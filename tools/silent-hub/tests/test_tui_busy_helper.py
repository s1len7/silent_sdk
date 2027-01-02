"""TUI 공용 busy 헬퍼(`tui_busy.BusyTracker`) 회귀 테스트(이슈 #209 Batch 0).

- 스피너 문자 집합은 `tui_style.SPINNER_FRAMES` 정본을 쓰고, 80ms 프레임·3초
  경과 표시·중복 key skip 로그·`{metric}_ms` 완료 로그·오류 정본
  (`core.record_error`/`core.clear_error`)을 사용하는지 눈으로/단위로 검증한다.
- `tui.py`는 헬퍼를 re-export하고 메인 루프에서 완료 drain·상태줄 표시·
  키 대기 80ms 조건에 연결하지만, 기존 `run_bg`/`pending` 호출부는 그대로 둔다.
"""
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import tui_busy  # noqa: E402
from tui_style import SPINNER_FRAMES  # noqa: E402

TUI_SRC = (HERE / "tui.py").read_text(encoding="utf-8")
BUSY_SRC = (HERE / "tui_busy.py").read_text(encoding="utf-8")


def _wait_idle(tracker, timeout=2.0):
    deadline = time.monotonic() + timeout
    while tracker.active and time.monotonic() < deadline:
        time.sleep(0.005)
    return not tracker.active


class TuiBusyStaticTest(unittest.TestCase):
    def test_tui_wires_tracker_into_main_loop_without_touching_run_bg(self):
        self.assertIn("from tui_busy import BusyTracker, busy_done_text", TUI_SRC)
        self.assertIn("busy = BusyTracker()", TUI_SRC)
        self.assertIn("for busy_done in busy.drain():", TUI_SRC)
        self.assertIn("message = busy_done_text(busy_done)", TUI_SRC)
        self.assertIn("message = busy.status_text()", TUI_SRC)
        self.assertIn(
            "key = _read_key(timeout=0.08 if (pending or refreshing or page_loading or busy.active) else 0.5)",
            TUI_SRC,
        )
        # 기존 호출부는 그대로 둔다.
        self.assertIn("def run_bg(fn, label=None):", TUI_SRC)
        self.assertIn("run_bg(fn, svc_name)", TUI_SRC)

    def test_helper_uses_spinner_frames_and_error_canonical(self):
        self.assertIn("from tui_style import SPINNER_FRAMES", BUSY_SRC)
        self.assertIn("core.record_error(name, err)", BUSY_SRC)
        self.assertIn("core.clear_error(name)", BUSY_SRC)
        self.assertIn("silent_log.log(level, msg, **fields)", BUSY_SRC)
        self.assertIn("class BusyTracker:", BUSY_SRC)
        self.assertIn("def run_busy(self, label, fn, *, key=None, metric=None):", BUSY_SRC)
        self.assertIn("def drain(self):", BUSY_SRC)
        self.assertIn("def status_text(self, now=None):", BUSY_SRC)
        self.assertIn("daemon=True", BUSY_SRC)
        self.assertIn("BUSY_FRAME_SECONDS = 0.08", BUSY_SRC)
        self.assertIn("BUSY_SLOW_SECONDS = 3.0", BUSY_SRC)
        self.assertIn('_ms"', BUSY_SRC)
        self.assertIn('"tui-busy-skip"', BUSY_SRC)
        self.assertIn('"already-running"', BUSY_SRC)
        # 새 헬퍼는 print를 쓰지 않는다(화면 보호 + silent-log 사용).
        self.assertNotIn("print(", BUSY_SRC)


class TuiBusyFormatTest(unittest.TestCase):
    def test_format_busy_text_spins_and_adds_elapsed_after_three_seconds(self):
        first = tui_busy.format_busy_text("음성 백엔드 전환", 0, 0.0)
        self.assertEqual(first, f"{SPINNER_FRAMES[0]} 음성 백엔드 전환…")
        second = tui_busy.format_busy_text("음성 백엔드 전환", 1, 1.0)
        self.assertEqual(second, f"{SPINNER_FRAMES[1]} 음성 백엔드 전환…")
        wrapped = tui_busy.format_busy_text("x", len(SPINNER_FRAMES), 0.0)
        self.assertTrue(wrapped.startswith(SPINNER_FRAMES[0]))
        slow = tui_busy.format_busy_text("x", 0, 3.4)
        self.assertTrue(slow.endswith("(3s)"))
        self.assertFalse(tui_busy.format_busy_text("x", 0, 2.9).endswith("s)"))

    def test_done_text_and_metric_name(self):
        self.assertEqual(tui_busy.busy_done_text({"label": "매크로 실행", "ok": True}), "매크로 실행 완료")
        self.assertEqual(
            tui_busy.busy_done_text({"label": "매크로 실행", "ok": False, "error": "boom"}),
            "매크로 실행 실패: boom",
        )
        self.assertEqual(tui_busy._metric_name("voice-switch"), "voice_switch")
        self.assertEqual(tui_busy._metric_name("m11 write"), "m11_write")
        self.assertEqual(tui_busy._metric_name("음성 전환"), "busy")


class TuiBusyTrackerTest(unittest.TestCase):
    def _tracker(self, clock, logs):
        return tui_busy.BusyTracker(
            clock=clock,
            logger=lambda level, msg, fields: logs.append((level, msg, dict(fields))),
        )

    def test_success_runs_in_thread_shows_spinner_logs_ms_and_clears_error(self):
        now = [10.0]
        logs = []
        tracker = self._tracker(lambda: now[0], logs)
        entered, release = threading.Event(), threading.Event()
        calls = []

        def fn():
            calls.append(1)
            entered.set()
            release.wait(2.0)
            return 42

        with mock.patch.object(tui_busy.core, "record_error") as rec, \
                mock.patch.object(tui_busy.core, "clear_error") as clr:
            self.assertTrue(tracker.run_busy("음성 백엔드 전환", fn, key="voice-switch", metric="voice_switch"))
            self.assertTrue(entered.wait(2.0))
            self.assertTrue(tracker.active)
            self.assertTrue(tracker.is_busy("voice-switch"))
            spin0 = tracker.status_text()
            self.assertEqual(spin0, f"{SPINNER_FRAMES[0]} 음성 백엔드 전환…")
            now[0] += 0.09
            spin1 = tracker.status_text()
            self.assertEqual(spin1, f"{SPINNER_FRAMES[1]} 음성 백엔드 전환…")
            now[0] += 3.0
            self.assertTrue(tracker.status_text().endswith("(3s)"))
            now[0] = 14.25
            release.set()
            self.assertTrue(_wait_idle(tracker))
        self.assertFalse(tracker.active)
        self.assertEqual(tracker.status_text(), "")
        # 다른 TUI 테스트가 남긴 백그라운드 스레드 호출은 걸러 이 작업의 키만 본다.
        self.assertEqual([c for c in clr.call_args_list if c.args[:1] == ("voice-switch",)],
                         [mock.call("voice-switch")])
        self.assertEqual([c for c in rec.call_args_list if c.args[:1] == ("voice-switch",)], [])
        done = tracker.drain()
        self.assertEqual(len(done), 1)
        self.assertEqual(done[0]["key"], "voice-switch")
        self.assertTrue(done[0]["ok"])
        self.assertEqual(done[0]["result"], 42)
        self.assertEqual(done[0]["elapsed_ms"], 4250)
        self.assertEqual(tracker.drain(), [])
        done_logs = [f for lvl, msg, f in logs if msg == "tui-busy-done"]
        self.assertEqual(len(done_logs), 1)
        self.assertEqual(done_logs[0]["voice_switch_ms"], 4250)
        self.assertEqual(done_logs[0]["total_ms"], 4250)
        self.assertEqual(done_logs[0]["ok"], 1)
        self.assertEqual(calls, [1])

    def test_failure_records_error_canonical_and_reports_error_text(self):
        now = [20.0]
        logs = []
        tracker = self._tracker(lambda: now[0], logs)
        boom = ValueError("boom")

        def fn():
            now[0] = 20.5
            raise boom

        with mock.patch.object(tui_busy.core, "record_error", return_value="ValueError: boom") as rec, \
                mock.patch.object(tui_busy.core, "clear_error") as clr:
            self.assertTrue(tracker.run_busy("M11 작업", fn, key="m11-op"))
            self.assertTrue(_wait_idle(tracker))
        self.assertEqual([c for c in rec.call_args_list if c.args[:1] == ("m11-op",)],
                         [mock.call("m11-op", boom)])
        self.assertEqual([c for c in clr.call_args_list if c.args[:1] == ("m11-op",)], [])
        done = tracker.drain()
        self.assertEqual(len(done), 1)
        self.assertFalse(done[0]["ok"])
        self.assertEqual(done[0]["error"], "ValueError: boom")
        self.assertEqual(done[0]["elapsed_ms"], 500)
        self.assertEqual(tui_busy.busy_done_text(done[0]), "M11 작업 실패: ValueError: boom")
        done_logs = [f for lvl, msg, f in logs if msg == "tui-busy-done"]
        self.assertEqual(done_logs[0]["m11_op_ms"], 500)
        self.assertEqual(done_logs[0]["ok"], 0)

    def test_duplicate_key_is_skipped_and_logged(self):
        now = [30.0]
        logs = []
        tracker = self._tracker(lambda: now[0], logs)
        entered, release = threading.Event(), threading.Event()
        calls = []

        def fn():
            calls.append(1)
            entered.set()
            release.wait(2.0)
            return "ok"

        with mock.patch.object(tui_busy.core, "record_error"), \
                mock.patch.object(tui_busy.core, "clear_error"):
            self.assertTrue(tracker.run_busy("작업", fn, key="dup"))
            self.assertTrue(entered.wait(2.0))
            logs.clear()
            self.assertFalse(tracker.run_busy("작업", fn, key="dup"))
            self.assertEqual(calls, [1])
            self.assertTrue(any(msg == "tui-busy-skip" and f.get("key") == "dup"
                                and f.get("reason") == "already-running" for _, msg, f in logs))
            release.set()
            self.assertTrue(_wait_idle(tracker))
        done = tracker.drain()
        self.assertEqual(len(done), 1)

    def test_multiple_tasks_show_count_suffix(self):
        now = [40.0]
        tracker = self._tracker(lambda: now[0], [])
        entered_a, entered_b, release = threading.Event(), threading.Event(), threading.Event()

        def make(entered):
            def fn():
                entered.set()
                release.wait(2.0)
                return 1
            return fn

        with mock.patch.object(tui_busy.core, "record_error"), \
                mock.patch.object(tui_busy.core, "clear_error"):
            self.assertTrue(tracker.run_busy("A", make(entered_a), key="a"))
            self.assertTrue(tracker.run_busy("B", make(entered_b), key="b"))
            self.assertTrue(entered_a.wait(2.0))
            self.assertTrue(entered_b.wait(2.0))
            self.assertIn("+1", tracker.status_text())
            release.set()
            self.assertTrue(_wait_idle(tracker))
        self.assertEqual(len(tracker.drain()), 2)

    def test_configure_log_enables_file_only_silent_log(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "logs" / "tui-events.log"
            with mock.patch.object(tui_busy.silent_log, "configure") as cfg:
                got = tui_busy.configure_log(target)
            self.assertEqual(got, str(target))
            self.assertTrue(target.parent.is_dir())
            cfg.assert_called_once_with(module="silent-hub", file=str(target), console=False)


if __name__ == "__main__":
    unittest.main()
