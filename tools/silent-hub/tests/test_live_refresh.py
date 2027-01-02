"""실시간 반영 개선 회귀 테스트.

- core_refresh: 탭별 갱신 주기 정책(보이는 탭만·폴링 필수 소스는 짧은 주기)
- core_status: overview max_age/overview_stale, build_status overview_max_age 인자,
  ssh-status.json mtime 캐시(파일 변경 즉시 반영, 같은 파일은 재파싱 생략)
- tui.py: 보이는 탭만 탭별 주기로 상태 폴링(안 보는 탭·storage/m11 등은 폴링 중지)
- web: 보고 있는 탭(active_view)만 스냅샷 갱신, 탭별 주기, 같은 프레임 재렌더 생략
"""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import core_refresh  # noqa: E402
import core_status  # noqa: E402
import tui  # noqa: E402
import web.tui_page as tui_page  # noqa: E402


class RefreshPolicyTest(unittest.TestCase):
    def test_per_view_intervals_match_the_agreed_ranges(self):
        self.assertGreaterEqual(core.view_refresh_seconds("services"), 2.0)
        self.assertLessEqual(core.view_refresh_seconds("services"), 3.0)
        self.assertGreaterEqual(core.view_refresh_seconds("agents"), 2.0)
        self.assertLessEqual(core.view_refresh_seconds("agents"), 3.0)
        for view in ("tasks", "ssh", "reason", "scrcpy"):
            with self.subTest(view=view):
                self.assertGreaterEqual(core.view_refresh_seconds(view), 5.0)
                self.assertLessEqual(core.view_refresh_seconds(view), 10.0)
        for view in ("storage", "m11", "macros", "settings"):
            with self.subTest(view=view):
                self.assertIsNone(core.view_refresh_seconds(view))
                self.assertFalse(core.view_needs_status(view))
        for view in ("services", "agents", "ssh", "tasks", "nexus"):
            self.assertTrue(core.view_needs_status(view), view)
        # Reason·Phones는 자체 캐시 TTL로 갱신하므로 상태 스냅샷 폴링 대상이 아니다
        self.assertFalse(core.view_needs_status("reason"))
        self.assertFalse(core.view_needs_status("scrcpy"))
        self.assertEqual(core.view_overview_max_age("agents"), core.AGENTS_OVERVIEW_SECONDS)
        self.assertEqual(core.view_overview_max_age("tasks"), core.OVERVIEW_CACHE_SECONDS)
        # core 파사드가 정책을 재수출한다
        self.assertEqual(core.VIEW_REFRESH_SECONDS, core_refresh.VIEW_REFRESH_SECONDS)
        self.assertEqual(core.REASON_CACHE_SECONDS, 5.0)

    def test_refresh_due_obeys_interval(self):
        self.assertFalse(core.refresh_due(None, 0.0, 100.0))
        self.assertFalse(core.refresh_due(0, 0.0, 100.0))
        self.assertTrue(core.refresh_due(2.0, 0.0, 100.0))
        self.assertFalse(core.refresh_due(2.0, 100.0, 101.0))
        self.assertTrue(core.refresh_due(2.0, 100.0, 102.0))


class OverviewCachePolicyTest(unittest.TestCase):
    def setUp(self):
        self.old = dict(core_status._overview)

    def tearDown(self):
        with core_status._lock:
            core_status._overview.clear()
            core_status._overview.update(self.old)

    def _set_overview_age(self, age, data=None):
        with core_status._lock:
            core_status._overview.update({
                "at": time.monotonic() - age,
                "data": data or {"tasks": [{"name": "t"}], "processes": [{"name": "p"}]},
                "refreshing": False,
            })

    def test_overview_stale_and_max_age(self):
        self._set_overview_age(3.0)
        self.assertTrue(core.overview_stale(2.5))
        self.assertFalse(core.overview_stale(5.0))
        # max_age가 지나면 캐시를 바로 돌려주고 백그라운드 갱신을 시작한다
        with mock.patch.object(core_status, "refresh_overview",
                               return_value={"tasks": [], "processes": []}) as ro:
            data = core.overview(force=False, max_age=2.5)
            self.assertEqual(data["tasks"][0]["name"], "t")
            ro.assert_called_once()
        self._set_overview_age(1.0)
        with mock.patch.object(core_status, "refresh_overview") as ro:
            core.overview(force=False, max_age=2.5)
            ro.assert_not_called()

    def test_build_status_accepts_overview_max_age(self):
        src = (HERE / "core_status.py").read_text(encoding="utf-8")
        self.assertIn("overview_max_age=None", src)
        self.assertIn("overview(force=include_overview, max_age=overview_max_age)", src)
        import inspect
        self.assertIn("overview_max_age", inspect.signature(core.build_status).parameters)


class SshFileEventTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = self.root / "tray-config.json"
        self.config.write_text(json.dumps({"sshStatus": {"file": "ssh-status.json", "staleSeconds": 180}}),
                               encoding="utf-8")
        self.file = self.root / "ssh-status.json"

    def _write(self, name, mtime_ns):
        data = {"updatedAt": int(time.time()), "devices": [{"name": name, "ok": True, "ms": 12}]}
        self.file.write_text(json.dumps(data), encoding="utf-8")
        os.utime(self.file, ns=(mtime_ns, mtime_ns))
        return data

    def test_file_change_reflects_immediately_and_unchanged_file_reuses_cache(self):
        mtime = 1_700_000_000_000_000_000
        self._write("desk-A", mtime)
        first = core.read_ssh_status(str(self.config), base_dir=str(self.root))
        self.assertEqual(first["devices"][0]["name"], "desk-A")
        self.assertEqual(first["state"], "fresh")
        # 같은 크기·같은 mtime이면 캐시된 파싱 결과를 쓴다(파일을 다시 읽지 않는다)
        self._write("desk-B", mtime)
        cached = core.read_ssh_status(str(self.config), base_dir=str(self.root))
        self.assertEqual(cached["devices"][0]["name"], "desk-A")
        # 파일이 바뀌면(mtime 변경) 즉시 새 내용이 반영된다
        self._write("desk-C", mtime + 1_000_000)
        fresh = core.read_ssh_status(str(self.config), base_dir=str(self.root))
        self.assertEqual(fresh["devices"][0]["name"], "desk-C")
        # 파일이 없어지면 none
        self.file.unlink()
        self.assertEqual(core.read_ssh_status(str(self.config), base_dir=str(self.root))["state"], "none")


class TuiLiveRefreshWiringTest(unittest.TestCase):
    def test_tui_polls_only_visible_view_with_policy_interval(self):
        src = (HERE / "tui.py").read_text(encoding="utf-8")
        self.assertIn("last_status_polls = {}", src)
        self.assertIn("if core.view_needs_status(view_now):", src)
        self.assertIn("interval = core.view_refresh_seconds(view_now)", src)
        self.assertIn("core.refresh_due(interval, last_status_polls.get(view_now, 0.0), now_poll)", src)
        self.assertIn("overview_max_age=max_age", src)
        self.assertIn('if view_name in ("tasks", "agents") and core.overview_stale(max_age):', src)
        self.assertIn("core.overview(force=True)", src)
        # 예전 고정 1.5초 폴링은 없앴다
        self.assertNotIn("time.monotonic() - last_status_poll >= 1.5", src)


class WebLiveRefreshTest(unittest.TestCase):
    def setUp(self):
        self.old_snapshot = tui_page._status_snapshot
        tui_page._view_activity.update(view=None, at=0.0)

    def tearDown(self):
        tui_page._status_snapshot = self.old_snapshot
        tui_page._view_activity.update(view=None, at=0.0)

    def test_active_view_tracks_last_frame_request_with_idle_timeout(self):
        tui_page.note_view_request("services", now=100.0)
        self.assertEqual(tui_page.active_view(now=101.0), "services")
        self.assertEqual(tui_page.active_view(now=100.0 + core.WEB_VIEW_IDLE_SECONDS - 1), "services")
        self.assertIsNone(tui_page.active_view(now=100.0 + core.WEB_VIEW_IDLE_SECONDS + 1))
        # 옛 화면 별칭도 정본 view로 기록된다
        tui_page.note_view_request("main", now=200.0)
        self.assertEqual(tui_page.active_view(now=201.0), "services")

    def test_refresh_snapshot_only_for_visible_view_and_policy_interval(self):
        last = {}
        with mock.patch.object(core, "build_status", return_value={"services": []}) as bs:
            # 보는 화면이 없으면 폴링하지 않는다
            self.assertFalse(tui_page.refresh_snapshot_for_view(None, "cfg", "base", last, 100.0))
            # 폴링 없는 탭도 상태 조회를 하지 않는다
            self.assertFalse(tui_page.refresh_snapshot_for_view("storage", "cfg", "base", last, 100.0))
            self.assertFalse(tui_page.refresh_snapshot_for_view("m11", "cfg", "base", last, 100.0))
            self.assertFalse(bs.called)
            # Services는 처음엔 즉시, 다음엔 주기(2초)가 지나야 부른다
            self.assertTrue(tui_page.refresh_snapshot_for_view("services", "cfg", "base", last, 100.0))
            self.assertEqual(bs.call_args.kwargs["overview_max_age"], core.OVERVIEW_CACHE_SECONDS)
            self.assertFalse(tui_page.refresh_snapshot_for_view("services", "cfg", "base", last, 101.0))
            self.assertTrue(tui_page.refresh_snapshot_for_view("services", "cfg", "base", last, 102.5))
            self.assertEqual(bs.call_count, 2)

    def test_agents_refreshes_stale_overview_in_background_thread_path(self):
        last = {}
        with mock.patch.object(core, "build_status", return_value={"overview": {}}) as bs, \
                mock.patch.object(core, "overview_stale", return_value=True) as stale, \
                mock.patch.object(core, "overview", return_value={"tasks": [], "processes": []}) as ov:
            self.assertTrue(tui_page.refresh_snapshot_for_view("agents", "cfg", "base", last, 50.0))
        stale.assert_called_once_with(core.AGENTS_OVERVIEW_SECONDS)
        ov.assert_called_once_with(force=True)
        self.assertEqual(bs.call_args.kwargs["overview_max_age"], core.AGENTS_OVERVIEW_SECONDS)

    def test_reason_and_phones_use_own_cache_ttl_not_status_snapshot(self):
        last = {}
        with mock.patch.object(core, "build_status") as bs, \
                mock.patch.object(core, "reason_cached_status", return_value={}) as rs, \
                mock.patch.object(core, "scrcpy_cached_list", return_value={}) as sl:
            self.assertTrue(tui_page.refresh_snapshot_for_view("reason", "cfg", "base", last, 10.0))
            self.assertTrue(tui_page.refresh_snapshot_for_view("scrcpy", "cfg", "base", last, 10.0))
            rs.assert_called_once()
            sl.assert_called_once()
            bs.assert_not_called()

    def test_web_page_injects_view_refresh_policy_and_skips_same_frame_redraw(self):
        html = tui_page.page_html(8777)
        self.assertIn('"viewRefreshMs"', html)
        self.assertIn('"services": 2000', html)
        self.assertIn('"storage": null', html)
        core_js = (HERE / "web" / "page_core.js").read_text(encoding="utf-8")
        self.assertIn("let lastAnsi = null;", core_js)
        self.assertIn("if (s !== lastAnsi) {", core_js)
        mon_js = (HERE / "web" / "page_monitor.js").read_text(encoding="utf-8")
        self.assertIn("SS.viewRefreshMs", mon_js)
        self.assertIn("function scheduleMonitorRefresh()", mon_js)
        server = (HERE / "monitor-server.py").read_text(encoding="utf-8")
        self.assertIn("tui_page.note_view_request(view)", server)

    def test_web_polling_stops_when_tab_hidden_and_resumes_on_visibilitychange(self):
        mon_js = (HERE / "web" / "page_monitor.js").read_text(encoding="utf-8")
        # 숨김/표시 전환을 document.visibilitychange로 감지한다
        self.assertIn("document.addEventListener('visibilitychange', refreshMonitorOnVisible);", mon_js)
        self.assertIn("function stopMonitorRefresh()", mon_js)
        self.assertIn("function refreshMonitorOnVisible()", mon_js)
        # 숨겨지면 상태 폴링·저장소 스캔 타이머를 모두 멈춘다
        self.assertIn("if (document.hidden) { stopMonitorRefresh(); return; }", mon_js)
        self.assertIn("if (monTimer) { clearTimeout(monTimer); monTimer = null; }", mon_js)
        self.assertIn("if (repoTimer) { clearTimeout(repoTimer); repoTimer = null; }", mon_js)
        # 숨김 중에는 다음 폴링을 예약하지 않고, 보이면 즉시 1회 갱신 후 주기 폴링을 다시 건다
        self.assertIn("if (document.hidden) { monTimer = null; return; }", mon_js)
        self.assertIn("refreshMonitor();\n  scheduleMonitorRefresh();", mon_js)
        self.assertIn("document.addEventListener('visibilitychange'", mon_js)
        self.assertNotIn("if (!document.hidden) refreshMonitor();", mon_js)
        # 타이머 변수는 함수보다 먼저 선언되어 TDZ 오류가 없다
        self.assertLess(mon_js.index("let monTimer = null;"), mon_js.index("function stopMonitorRefresh()"))
        self.assertLess(mon_js.index("repoTimer = null;"), mon_js.index("function stopMonitorRefresh()"))
        # 초기 예약은 파일 끝(들여쓰기 없는 줄)에서 한 번만 한다
        self.assertEqual(sum(1 for line in mon_js.splitlines() if line == "scheduleMonitorRefresh();"), 1)


if __name__ == "__main__":
    unittest.main()
