"""Services 탭 흡수 보강 + Storage 독립 탭 부활 회귀 테스트.

- core.VIEW_ORDER: monitor 제거, storage 독립 탭, 11탭 순서
- Services 페이지가 구 Monitor의 상단 요약(UP/WARN/DOWN·CPU/RAM·SSH·IME·업데이트 배지)·
  필터(/query)·로그 꼬리 5줄(L)·SSH 한 줄 요약을 흡수했는지
- filter_services_status: 이름·포트 필터, 요약 집계는 필터 전 전체 목록 기준
- Storage 탭: TUI render_repo_size_frame, 웹 #storage 저장소 브라우저, `d`/슬래시 명령/`?view=repo` 호환
- 전환 호환 별칭(main·monitor → services, repo·repo_size → storage)을 TUI·웹·API가 공유
- TUI 루프: Services 키(`/` 필터·`l` 로그·`d` Storage·Esc 복귀/종료)와 탭 강조
"""
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import tui  # noqa: E402
import tui_pages  # noqa: E402
import web.tui_page as tui_page  # noqa: E402

spec = importlib.util.spec_from_file_location("monitor_server_services_storage", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)

TOKEN = "test-services-storage-token"  # secret-ok

STATUS = {
    "services": [
        {"name": "svc-a", "alive": True, "port": 8080, "portOk": True, "task": "", "taskState": "Running",
         "expectedOff": False, "pids": [11], "dependsOn": "", "dependencyDown": False},
        {"name": "slack@svc-a", "alive": True, "port": 0, "portOk": True, "task": "", "taskState": "Running",
         "expectedOff": False, "pids": [12], "dependsOn": "svc-a", "dependencyDown": True},
        {"name": "svc-b", "alive": False, "port": 9090, "portOk": False, "task": "", "taskState": "Ready",
         "expectedOff": False, "pids": []},
        {"name": "svc-off", "alive": False, "port": 0, "portOk": True, "task": "", "taskState": "-",
         "expectedOff": True, "pids": []},
    ],
    "sandbox": {"name": "Windows Sandbox", "alive": False, "port": 0, "portOk": True,
                "expectedOff": False, "sandbox": True, "pids": [], "task": "T"},
    "ssh": {"state": "fresh", "ageSeconds": 3, "devices": [{"name": "desk", "ok": True, "ms": 12}]},
    "overview": {"tasks": [], "processes": []},
    "version": {"label": "v1"},
    "appName": "silent-hub",
}


def _plain(frame):
    return tui.ANSI_RE.sub("", frame)


class ServicesPageAbsorbTest(unittest.TestCase):
    """구 Monitor 탭 기능이 Services 페이지(tui_pages.render_page_frame)로 흡수됐는지."""

    def test_summary_has_ok_warn_down_cpu_ram_ssh_ime_and_update_badge(self):
        frame = _plain(tui_pages.render_page_frame(
            "services", STATUS, width=140, height=24, color=False, selected=0,
            update_info={"update_available": True}, sys_info={"cpu_pct": 12.4, "ram_pct": 41.0},
            ime_lang="EN"))
        summary = frame.splitlines()[2]
        self.assertIn("desk", summary)
        self.assertIn("UP 1/5", summary)       # svc-a 만 정상(슬랙은 상위 꺼짐 WARN, svc-off 는 의도적 OFF)
        self.assertIn("WARN 1", summary)       # slack@svc-a(살아 있지만 상위 svc-a 꺼짐)
        self.assertIn("DOWN 2", summary)       # svc-b + Windows Sandbox (svc-off 는 의도적 OFF 라 제외)
        self.assertIn("CPU 12%", summary)
        self.assertIn("RAM 41%", summary)
        self.assertIn("SSH: fresh (3s)", summary)
        self.assertIn("[EN]", summary)
        self.assertIn("^ UPDATE", summary)
        uptodate = _plain(tui_pages.render_page_frame(
            "services", STATUS, width=140, height=24, color=False,
            update_info={"update_available": False}))
        self.assertIn("* UP TO DATE", uptodate)

    def test_rows_keep_badges_and_dependency_parent_note(self):
        frame = _plain(tui_pages.render_page_frame("services", STATUS, width=120, height=24, color=False))
        child = next(ln for ln in frame.splitlines() if "slack@svc-a" in ln)
        self.assertIn("! WARN", child)
        self.assertIn("상위 꺼짐 (svc-a)", child)
        self.assertIn("x DOWN", next(ln for ln in frame.splitlines() if "svc-b" in ln))
        self.assertIn("- OFF", next(ln for ln in frame.splitlines() if "svc-off" in ln))

    def test_filter_query_shows_filter_marker_and_filtered_rows(self):
        filtered = tui_pages.filter_services_status(STATUS, "svc-b")
        frame = _plain(tui_pages.render_page_frame(
            "services", filtered, width=120, height=20, color=False,
            query="svc-b", filtering=True, full_status=STATUS))
        lines = frame.splitlines()
        # 필터 표시와 요약 집계(전체 목록 기준)가 함께 나온다
        self.assertIn("FILTER /svc-b_", lines[2])
        self.assertIn("UP 1/5", lines[2])
        self.assertTrue(any("svc-b" in ln for ln in lines))
        self.assertFalse(any("svc-a" in ln for ln in lines))
        # 페이지 항목도 필터된 목록 하나만 남는다(선택 인덱스·Enter 대상 일치)
        names = [s["name"] for s in tui_pages.page_items("services", filtered)]
        self.assertEqual(names, ["svc-b"])

    def test_filter_keeps_matching_sandbox_and_drops_non_matching(self):
        sandbox_only = tui_pages.filter_services_status(STATUS, "sandbox")
        self.assertEqual(sandbox_only["services"], [])
        self.assertEqual(sandbox_only["sandbox"]["name"], "Windows Sandbox")
        self.assertEqual([s["name"] for s in tui_pages.page_items("services", sandbox_only)],
                         ["Windows Sandbox"])
        none = tui_pages.filter_services_status(STATUS, "no-such-service")
        self.assertIsNone(none["sandbox"])
        frame = _plain(tui_pages.render_page_frame(
            "services", none, width=100, height=12, color=False, query="zzz", full_status=STATUS))
        self.assertIn("(필터 'zzz' 결과 없음)", frame)
        # 빈 필터는 원본 스냅샷을 그대로 돌려준다
        self.assertIs(tui_pages.filter_services_status(STATUS, ""), STATUS)

    def test_log_tail_shows_last_five_lines_only_when_toggled(self):
        logs = [f"log-line-{i:02d}" for i in range(1, 30)]
        hidden = _plain(tui_pages.render_page_frame(
            "services", STATUS, width=100, height=24, color=False, log_lines=logs))
        self.assertNotIn("Logs", hidden)
        shown = _plain(tui_pages.render_page_frame(
            "services", STATUS, width=100, height=24, color=False, log_lines=logs, show_logs=True))
        self.assertIn("Logs", shown)
        for i in range(25, 30):
            self.assertIn(f"log-line-{i:02d}", shown)
        self.assertNotIn("log-line-24", shown)
        self.assertNotIn("log-line-01", shown)
        # 로그가 없을 때도 패널은 안내를 보여 준다
        empty = _plain(tui_pages.render_page_frame(
            "services", STATUS, width=100, height=24, color=False, show_logs=True))
        self.assertIn("(표시할 로그 없음)", empty)

    def test_services_hint_lists_absorbed_keys_and_fits_80_columns(self):
        console = tui_pages.page_hint("services", web=False, width=80)
        self.assertLessEqual(tui._disp_width(console), 80)
        for token in ("[Enter] 실행", "[R] 새로고침", "[/] 필터", "[L] 로그", "[U] 업데이트", "[D] Storage"):
            self.assertIn(token, console)
        wide = tui_pages.page_hint("services", web=False, width=120)
        self.assertIn("[Esc/Q] 종료", wide)
        web = tui_pages.page_hint("services", web=True)
        self.assertIn("[Enter] 실행", web)
        self.assertIn("[L] 로그", web)
        self.assertIn("[D] Storage", web)
        self.assertNotIn("[R]", web)  # 웹의 R은 코드레인 토글


class StorageTabTest(unittest.TestCase):
    def test_view_order_has_storage_and_no_monitor(self):
        self.assertEqual(core.VIEW_ORDER,
                         ("nexus", "services", "storage", "ssh", "tasks", "agents",
                          "reason", "scrcpy", "m11", "macros", "settings"))
        labels = {t["view"]: (t["label"], t["short"]) for t in tui.APP_SHELL_TABS}
        self.assertEqual(labels["services"], ("Services", "Svc"))
        self.assertEqual(labels["storage"], ("Storage", "Stg"))
        self.assertNotIn("monitor", labels)

    def test_storage_frame_hint_returns_to_services(self):
        tree = (1000, {"tools": (900, {}), "(files)": (100, {})})
        for w in (80, 90, 140):
            frame = _plain(tui.render_repo_size_frame(
                tree, repo_name="demo", fmt_fn=lambda n: f"{n}B", width=w, height=20))
            self.assertIn("silent-hub · Storage", frame)
            self.assertIn("[Esc/q] Services", frame, w)
            self.assertTrue(all(tui._disp_width(ln) <= w for ln in frame.split("\n")), w)

    def test_storage_frame_is_bound_empty_small_sizes(self):
        for w, h in ((40, 12), (80, 24), (140, 40)):
            frame = tui.render_repo_size_frame(None, scanning=True, width=w, height=h)
            lines = frame.split("\n")
            self.assertEqual(len(lines), h)
            self.assertTrue(all(tui._disp_width(ln) <= w for ln in lines))


class WebAliasAndRenderTest(unittest.TestCase):
    def setUp(self):
        self._old = tui_page._status_snapshot
        tui_page._status_snapshot = STATUS

    def tearDown(self):
        tui_page._status_snapshot = self._old

    def test_legacy_view_names_alias_to_services_and_storage(self):
        for legacy in ("main", "monitor"):
            frame = _plain(tui_page.render(legacy, 0, 100, 24, "IDLE"))
            self.assertIn("[서비스 제어]", frame)
            self.assertIn("SSH: fresh (3s)", frame)
            meta = tui_page.page_sel_meta(legacy, 0)
            self.assertEqual(meta["view"], "services")
        for legacy in ("repo", "repo_size"):
            frame = _plain(tui_page.render(legacy, 0, 100, 24, "IDLE"))
            self.assertIn("silent-hub · Storage", frame)
            self.assertIsNone(tui_page.page_sel_meta(legacy, 0))

    def test_services_web_frame_uses_web_hint_and_no_console_refresh(self):
        frame = _plain(tui_page.render("services", 0, 100, 30, "IDLE", page_selected=0))
        self.assertIn("[Enter] 실행", frame)
        self.assertIn("[L] 로그", frame)
        self.assertNotIn("[R] 새로고침", frame)
        self.assertIn("UP 1/5", frame)

    def test_page_html_has_services_storage_tabs_and_no_legacy_main(self):
        html = tui_page.page_html(8777)
        buttons = re.findall(r'<button[^>]*data-view="([^"]+)"[^>]*>([^<]+)</button>', html)
        self.assertEqual([b[0] for b in buttons], list(core.VIEW_ORDER))
        idx = html.index("SS = ") + len("SS = ")
        ss, _ = json.JSONDecoder().raw_decode(html[idx:])
        self.assertEqual(ss["views"], list(core.VIEW_ORDER))
        self.assertEqual(ss["viewAliases"], core.VIEW_ALIASES)
        self.assertNotIn("<div id=\"main\">", html)
        self.assertIn('<div id="services">', html)
        self.assertIn('<div id="storage">', html)
        for needle in ('id="storageBar"', 'id="repoList"', 'id="repoRescan"',
                       'id="tuiAuthBanner"', 'id="monUpd"'):
            self.assertIn(needle, html, needle)
        page = tui_page.build_page_source()
        self.assertIn("const VIEW_ALIASES = SS.viewAliases", page)
        self.assertIn("view === 'storage' ? 'block' : 'none'", page)
        self.assertIn("if (view === 'storage') refreshRepo(false);", page)


class WebApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name)
        cls.config = base / "tray-config.json"
        cls.config.write_text(json.dumps({"appName": "silent-hub", "services": []}), encoding="utf-8")
        handler = monitor_server.make_handler(str(cls.config), TOKEN, str(base / "monitor-auth.json"), 0)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.httpd.daemon_threads = True
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        host, port = cls.httpd.server_address[:2]
        cls.api = f"http://{host}:{port}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=5)
        cls.tmp.cleanup()

    def _get(self, path):
        with urllib.request.urlopen(self.api + path, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_api_frame_serves_legacy_view_aliases(self):
        old = tui_page._status_snapshot
        tui_page._status_snapshot = STATUS
        try:
            for view, expect in (("main", "[서비스 제어]"), ("monitor", "[서비스 제어]"),
                                 ("services", "[서비스 제어]"),
                                 ("repo", "silent-hub · Storage"), ("storage", "silent-hub · Storage")):
                status, data = self._get(f"/api/frame?view={view}&w=90&h=24&frame=1")
                self.assertEqual(status, 200, view)
                self.assertIn(expect, _plain(data["ansi"]), view)
                if view in ("main", "monitor", "services"):
                    self.assertIn("page", data)
                    self.assertEqual(data["page"]["view"], "services")
                else:
                    self.assertNotIn("page", data)
            # ?logs=1이면 Services 프레임에 로그 블록이 붙는다(로그 파일이 없으면 안내)
            _, with_logs = self._get("/api/frame?view=services&w=100&h=30&frame=1&logs=1")
            plain = _plain(with_logs["ansi"])
            self.assertIn("Logs", plain)
            self.assertIn("(표시할 로그 없음)", plain)
            _, without_logs = self._get("/api/frame?view=services&w=100&h=30&frame=1")
            self.assertNotIn("Logs", _plain(without_logs["ansi"]))
        finally:
            tui_page._status_snapshot = old


class ServicesTuiLoopTest(unittest.TestCase):
    """TUI 메인 루프에서 Services 키(로그·필터·Storage 이동·복귀·종료)와 탭 강조를 재생한다."""

    def _run(self, steps):
        status_stub = STATUS
        upd_stub = {"update_available": False, "fetch_error": None,
                    "running": {"label": "v1"}, "remote": {"label": "v1"}}
        frames = []
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "tray-config.json"
            cfg.write_text(json.dumps({"appName": "silent-hub", "services": [],
                                       "tui": {"theme": "crt-green"}}), encoding="utf-8")
            # Storage 스캔 대상은 작은 임시 폴더로 고정한다(실제 저장소 스캔 방지)
            repo = Path(tmp) / "repo"
            (repo / "tools").mkdir(parents=True)
            (repo / "tools" / "a.txt").write_bytes(b"x" * 100)
            # 실행 로그 정본은 저장소 tmp/logs/*.log다(옛 tray-status.log는 읽지 않는다)
            logs_dir = repo / "tmp" / "logs"
            logs_dir.mkdir(parents=True)
            (logs_dir / "tray-events.log").write_text(
                "\n".join(f"tray log {i}" for i in range(1, 9)) + "\n", encoding="utf-8")
            (Path(tmp) / "tray-status.log").write_text("legacy log should not be read\n",
                                                         encoding="utf-8")
            ts = os.terminal_size((100, 30))
            vw, vh = tui._viewport_size(ts)
            lay = tui.app_shell_layout(vw, vh, show_menu_bar=True, show_tab_bar=True, show_status_bar=True)
            tab_points = {t["view"]: ((t["x0"] + t["x1"]) // 2 + 1, lay["tab_row"] + 1)
                          for t in lay["tabs"]}
            keys, clicks = [], []
            for kind, value in steps:
                if kind == "click":
                    keys.append("click")
                    clicks.append(tab_points[value])
                else:
                    keys.append(value)
            key_it, click_it = iter(keys), iter(clicks + [(0, 0)] * 20)

            class FakeOut:
                def write(self, s):
                    return len(s)

                def flush(self):
                    pass

                def isatty(self):
                    return True

            real_render = tui._FrameDiffer.render

            def spy_render(differ_self, frame, size=None):
                frames.append(frame)
                return real_render(differ_self, frame, size=size)

            with mock.patch.object(tui, "_read_key", side_effect=lambda timeout=0.0: next(key_it)), \
                    mock.patch.object(tui, "last_mouse_position", side_effect=lambda: next(click_it)), \
                    mock.patch.object(tui, "repo_size_root", return_value=repo), \
                    mock.patch.object(core, "_runtime_tmp_dir", return_value=repo / "tmp"), \
                    mock.patch.object(tui, "_detect_ime_lang", return_value="EN"), \
                    mock.patch.object(tui.shutil, "get_terminal_size", return_value=ts), \
                    mock.patch.object(core, "build_status", return_value=status_stub), \
                    mock.patch.object(core, "check_update", return_value=upd_stub), \
                    mock.patch.object(core, "read_voice_state", return_value="IDLE"), \
                    mock.patch.object(core, "get_system_resources", return_value=None), \
                    mock.patch.object(tui._FrameDiffer, "render", spy_render), \
                    mock.patch.object(sys, "stdout", FakeOut()), \
                    mock.patch.object(sys, "stdin", io.StringIO()):
                tui.run_tui(str(cfg))
        return [_plain(f) for f in frames]

    def test_services_keys_filter_logs_storage_jump_and_quit(self):
        frames = self._run([
            ("click", "services"),  # 탭 클릭으로 Services 진입
            ("key", "l"),           # 로그 꼬리 5줄 켜기
            ("key", "/"),           # 필터 입력 시작
            ("key", "s"), ("key", "v"), ("key", "c"), ("key", "-"), ("key", "b"),
            ("key", "enter"),       # 필터 확정
            ("key", "d"),           # Storage 탭으로 이동
            ("key", "esc"),         # Services로 복귀
            ("key", "esc"),         # Services에서 종료
        ])
        self.assertTrue(frames, "no frames rendered")
        services_frames = [f for f in frames if "[서비스 제어]" in f]
        self.assertTrue(services_frames)
        # 탭 바에서 Services가 활성으로 강조된다
        self.assertTrue(any("[Services]" in f.splitlines()[1] for f in services_frames))
        # 요약과 로그 꼬리 5줄(마지막 5줄만)
        after_log = next(f for f in services_frames if "Logs" in f)
        for i in range(4, 9):
            self.assertIn(f"tray log {i}", after_log)
        self.assertNotIn("tray log 3", after_log)
        # tmp/logs/*.log에서 읽고 옛 tray-status.log는 무시한다
        self.assertIn("[tray-events.log]", after_log)
        self.assertNotIn("legacy log should not be read", after_log)
        # 필터 적용: FILTER /svc-b 표시 + svc-b만 남고 svc-a는 사라진다
        filtered = [f for f in services_frames if "FILTER /svc-b" in f and "필터 적용" in f]
        self.assertTrue(filtered)
        self.assertIn("svc-b", filtered[-1])
        self.assertNotIn("svc-a", filtered[-1])
        # d 키 → Storage 탭 활성 + Storage 프레임, Esc → Services 강조로 복귀
        storage_frames = [f for f in frames if "silent-hub · Storage" in f]
        self.assertTrue(storage_frames)
        self.assertTrue(any("[Storage]" in f.splitlines()[1] for f in storage_frames))
        last_services = services_frames[-1]
        self.assertIn("[Services]", last_services.splitlines()[1])
        # 종료는 Esc로 끝났다: 마지막으로 렌더된 화면이 Services이고 루프가 정상 종료됨
        self.assertTrue(services_frames[-1].splitlines()[1].count("[Services]") == 1)


if __name__ == "__main__":
    unittest.main()
