# build_status의 include_overview 처리 검사.
# [R] 새로고침(include_overview=True)은 10초 캐시를 기다리지 않고 overview를 지금
# 다시 조회하고, 일반 폴링(include_overview=False)은 캐시값을 바로 돌려준다.
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import core_status  # noqa: E402

OLD = {"tasks": [{"name": "old-task", "state": "Ready"}],
       "processes": [{"name": "old.exe", "pid": 1, "mem": 1, "summary": ""}]}
NEW = {"tasks": [{"name": "new-task", "state": "Running"}],
       "processes": [{"name": "new.exe", "pid": 2, "mem": 2, "summary": ""}]}


class OverviewRefreshTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.config = self.dir / "tray-config.json"
        self.config.write_text(json.dumps({"appName": "silent-hub", "services": []}),
                               encoding="utf-8")
        core_status._cache.update({"at": 0.0, "data": None})
        saved = dict(core_status._overview)
        self.addCleanup(core_status._overview.update, saved)
        # 캐시는 방금 갱신된 상태(10초 안)로 둔다
        core_status._overview.update(
            {"at": time.monotonic(), "data": dict(OLD), "refreshing": False})
        for patcher in (
            mock.patch.object(core, "list_processes", return_value=[]),
            mock.patch.object(core_status, "task_states", return_value={}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def _build(self, include_overview):
        return core.build_status(str(self.config), force=True, base_dir=str(self.dir),
                                 include_overview=include_overview)

    def _wait_refresh_idle(self):
        for _ in range(100):
            with core_status._lock:
                if not core_status._overview["refreshing"]:
                    return True
            time.sleep(0.02)
        return False

    def test_include_overview_refreshes_cached_overview_now(self):
        with mock.patch.object(core_status, "refresh_overview",
                               return_value=dict(NEW)) as refresh:
            status = self._build(include_overview=True)
        refresh.assert_called_once_with()
        self.assertEqual([t["name"] for t in status["overview"]["tasks"]],
                         ["new-task"])

    def test_polling_without_overview_keeps_cache_and_skips_refresh(self):
        with mock.patch.object(core_status, "refresh_overview",
                               return_value=dict(NEW)) as refresh:
            status = self._build(include_overview=False)
        refresh.assert_not_called()
        self.assertEqual(status["overview"]["tasks"], OLD["tasks"])

    def test_polling_refreshes_stale_overview_in_background(self):
        core_status._overview.update({"at": 0.0, "data": dict(OLD)})
        called = threading.Event()

        def fake_refresh():
            called.set()
            return dict(NEW)

        with mock.patch.object(core_status, "refresh_overview",
                               side_effect=fake_refresh):
            status = self._build(include_overview=False)
            self.assertTrue(called.wait(2))
        # 폴링 응답은 기다리지 않고 이전 캐시값을 돌려준다
        self.assertEqual(status["overview"]["tasks"], OLD["tasks"])
        # 워커가 데이터를 출판한 뒤 refreshing을 내려놓을 때까지 기다린다
        self.assertTrue(self._wait_refresh_idle())
        with core_status._lock:
            self.assertEqual(core_status._overview["data"]["tasks"], NEW["tasks"])

    def test_background_result_older_than_forced_does_not_overwrite(self):
        core_status._overview.update({"at": 0.0, "data": dict(OLD)})
        started = threading.Event()
        release = threading.Event()
        older = {"tasks": [{"name": "stale-task", "state": "Ready"}],
                 "processes": [{"name": "stale.exe", "pid": 3, "mem": 3, "summary": ""}]}

        def slow_refresh():
            started.set()
            release.wait()
            return dict(older)

        try:
            with mock.patch.object(core_status, "refresh_overview", side_effect=slow_refresh):
                # 폴링이 오래된 상태를 읽는 백그라운드 갱신을 시작한다
                self._build(include_overview=False)
                self.assertTrue(started.wait(2))
                # 백그라운드 갱신이 끝나기 전에 [R] 새로고침이 새 값을 저장한다
                with mock.patch.object(core_status, "refresh_overview",
                                       return_value=dict(NEW)):
                    status = self._build(include_overview=True)
                self.assertEqual(status["overview"]["tasks"], NEW["tasks"])
                # 백그라운드 갱신을 이제 풀어 준다 (뒤늦은 결과는 버려져야 한다)
                release.set()
        finally:
            release.set()
            self.assertTrue(self._wait_refresh_idle())
        with core_status._lock:
            self.assertEqual(core_status._overview["data"]["tasks"], NEW["tasks"])

    def test_include_overview_failure_keeps_cached_overview(self):
        with mock.patch.object(core_status, "refresh_overview",
                               side_effect=OSError("PowerShell is only available on Windows")):
            status = self._build(include_overview=True)
        self.assertEqual(status["overview"]["tasks"], OLD["tasks"])


if __name__ == "__main__":
    unittest.main()
