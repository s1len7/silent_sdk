"""탭 통합 회귀 테스트: GUI Monitor 삭제 → Monitor·Settings 흡수, M11 읽기 전용 탭, Settings 통합.

- web/page.html: 최종 탭 5개(Nexus·Monitor·Repo Size·M11·Settings)와 SS["views"] 1:1, 독립 Chat 탭 없음
- 윈도우 트레이 구 `Repository size` 서브메뉴 없음(core_repo_size.py 본체는 유지)
- TUI M11 탭은 터미널에서 읽기 전용 듀얼 패널로 실제 렌더되고, 웹 m11_payload 스키마와 page.html JS가 일치
- GUI Monitor(data-view="monitor")·#monitor DOM 잔재 없음, TUI Monitor 버튼 라벨 → Monitor
- Monitor 탭: 서비스 제어·업데이트·SSH·예약 작업·에이전트 프로세스·미인증 배너
- Settings 탭: 테마·음성·화면 전환키·저사양 코드레인 기본값·인증 + GET/POST /api/settings
- core.get_tui_rain / get_tui_settings / save_tui_settings 원자적 UTF-8 저장·검증
- M11: tools/m11-opentui/src/theme.ts 색 정본 일치, /api/m11/list 읽기 전용 목록·정렬·경계(400/403/404)
"""
import importlib.util
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import web.tui_page as tui_page  # noqa: E402

spec = importlib.util.spec_from_file_location("monitor_server_tabs", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)

TOKEN = "test-tabs-token"  # secret-ok
PAGE = tui_page.build_page_source()
FINAL_VIEWS = ["nexus", "services", "storage", "ssh", "tasks", "agents", "reason", "scrcpy", "m11", "macros", "settings"]


def _tui_source(base):
    """tui.py 진입점과 화면 모듈(tui_*.py)의 소스를 합친다.

    화면 렌더링이 모듈로 나뉘어도 같은 회귀 검사를 유지하려고 계층 전체를 읽는다.
    """
    files = [base / "tui.py"] + sorted(base.glob("tui_*.py"))
    return "\n".join(path.read_text(encoding="utf-8") for path in files)
FINAL_LABELS = ["Nexus", "Services", "Storage", "SSH", "Tasks", "Agents", "Reason", "Phones", "M11", "Macros", "Settings"]


def _ss(html):
    idx = html.index("SS = ") + len("SS = ")
    ss, _ = json.JSONDecoder().raw_decode(html[idx:])
    return ss


def _write_config(path: Path, **tui):
    cfg = {
        "appName": "silent-hub",
        "services": [{"name": "svc", "process": "python", "match": "x", "port": 0, "task": ""}],
        "voice": {"backend": "builtin", "backends": {
            "builtin": {"service": "wakeword@control-chat-ui"},
            "glassist": {"service": "glassist"},
        }},
        "tui": {"theme": "crt-green", "keybindings": {"prevView": "left", "nextView": "right"}},
    }
    if tui:
        cfg["tui"].update(tui)
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


class TabLayoutTest(unittest.TestCase):
    def test_ss_views_match_final_tab_buttons_in_order(self):
        html = tui_page.page_html(8777, str(HERE / "tray-config.json"))
        ss = _ss(html)
        self.assertEqual(ss["views"], FINAL_VIEWS)
        buttons = re.findall(r'<button[^>]*data-view="([^"]+)"[^>]*>([^<]+)</button>', html)
        self.assertEqual([b[0] for b in buttons], FINAL_VIEWS)
        self.assertEqual([b[1] for b in buttons], FINAL_LABELS)
        import tui
        self.assertEqual(FINAL_LABELS, [t["label"] for t in tui.APP_SHELL_TABS])
        self.assertEqual(FINAL_VIEWS, list(core.VIEW_ORDER))
        self.assertEqual(FINAL_LABELS, [t["label"] for t in tui.APP_SHELL_TABS])

    def test_gui_monitor_tab_is_removed_everywhere(self):
        self.assertNotIn('data-view="monitor"', PAGE)
        self.assertNotIn('id="monitor"', PAGE)
        self.assertNotIn("GUI Monitor", PAGE)
        self.assertNotIn("'monitor'", PAGE)
        ss = _ss(tui_page.page_html(8777))
        self.assertNotIn("monitor", ss["views"])

    def test_number_keys_1_to_4_safe(self):
        self.assertIn("e.key <= String(VIEWS.length)", PAGE)
        self.assertNotIn("e.key <= '5'", PAGE)
        self.assertNotIn("e.key <= '6'", PAGE)
        self.assertEqual(len(FINAL_VIEWS), len(core.VIEW_ORDER))

    def test_chat_tab_is_removed_everywhere(self):
        ss = _ss(tui_page.page_html(8777, str(HERE / "tray-config.json")))
        self.assertNotIn("chat", ss["views"])
        self.assertNotIn('data-view="chat"', PAGE)
        self.assertNotIn(">Chatting<", PAGE)
        # Nexus 채팅 패널(#chat DOM·chatInput)은 그대로 남고 독립 뷰 조건만 없다
        self.assertIn('id="chat"', PAGE)
        self.assertNotIn("view === 'chat'", PAGE)
        self.assertNotIn("'chat',", PAGE)
        self.assertNotIn("'chat', 'nexus'", PAGE)
        # TUI 앱 쉘 탭에도 chat이 없다
        import tui
        views = [t["view"] for t in tui.APP_SHELL_TABS]
        self.assertEqual(views, list(core.VIEW_ORDER))
        self.assertNotIn("chat", views)
        self.assertNotIn('{"view": "chat"', (HERE / "tui.py").read_text(encoding="utf-8"))
        for doc in ((HERE / "README.md"), (HERE / "web" / "README.md"), (HERE / "AGENTS.md")):
            text = doc.read_text(encoding="utf-8")
            self.assertNotIn("Chatting", text, doc.name)
            self.assertNotIn("1~6", text, doc.name)
            self.assertNotIn("1-6", text, doc.name)

    def test_legacy_windows_tray_repository_size_menu_removed(self):
        ps1 = (HERE / "platform-windows" / "tray-status.ps1").read_text(encoding="utf-8")
        self.assertNotIn("Repository size", ps1)
        self.assertNotIn("$sizeMenu", ps1)
        self.assertNotIn("Depth 1", ps1)
        self.assertNotIn("TrayWindowPos", ps1)
        # core_repo_size.py 본체와 이를 쓰는 TUI·웹은 그대로다
        self.assertTrue((HERE / "core_repo_size.py").is_file())
        self.assertIn("tui_page.repo_size_payload", (HERE / "monitor-server.py").read_text(encoding="utf-8"))
        self.assertIn("core_repo_size.py", _tui_source(HERE))
        self.assertIn("tui_page.m11_payload", (HERE / "monitor-server.py").read_text(encoding="utf-8"))

    def test_main_script_declares_ss_before_reading_ss_rain(self):
        # 회귀: SS 선언 전에 SS.rain을 읽으면 TDZ ReferenceError로 무한 로딩·키 바인딩 미등록
        blocks = re.findall(r"<script>(.*?)</script>", PAGE, re.S)
        main = next(b for b in blocks if "SS = __SS_JSON__" in b)
        decl = "const RAIN = __RAIN_GLYPHS_JSON__, SS = __SS_JSON__;"
        self.assertEqual(main.count(decl), 1)
        decl_pos = main.index(decl)
        first_ref = re.search(r"(?:\bSS\.|\bRAIN\[)", main)
        self.assertIsNotNone(first_ref)
        self.assertLess(decl_pos, first_ref.start(), main[first_ref.start() - 60:first_ref.start() + 40])
        self.assertLess(decl_pos, main.index("let rain ="))

    def test_monitor_tab_holds_folded_gui_monitor_features(self):
        main = PAGE[PAGE.index('<div id="services">'):PAGE.index('<div id="storage">')]
        for needle in ('id="tuiAuthBanner"', 'id="monUpd"', 'id="monUpdBtn"', 'id="monUpdMsg"'):
            self.assertIn(needle, main, needle)
        # 서비스·SSH·예약 작업·프로세스 표는 별도 TUI 페이지(tui_pages.py)가 그린다
        import tui
        import tui_pages
        self.assertEqual(tui_pages.PAGE_TITLES, {
            "services": "서비스 제어", "ssh": "장비별 SSH 상태",
            "tasks": "예약 작업", "agents": "에이전트 프로세스",
            "reason": "Reason 네트워크",
            "scrcpy": "안드로이드 폰 연결"})
        status = {
            "services": [{"name": "svc-a", "alive": True, "port": 8080, "portOk": True, "pids": [11]}],
            "ssh": {"state": "fresh", "devices": [{"name": "desktop", "ok": True, "ms": 12}]},
            "overview": {
                "tasks": [{"name": "nightly", "state": "Running", "last": "1m"}],
                "processes": [{"name": "proc-a", "pid": 2, "mem": 3}],
            },
        }
        for view, title in tui_pages.PAGE_TITLES.items():
            self.assertIn(f"[{title}]", tui.ANSI_RE.sub(
                "", tui_pages.render_page_frame(view, status, width=100, height=20, color=False)))
        self.assertIn("svc-a", tui.ANSI_RE.sub(
            "", tui_pages.render_page_frame("services", status, color=False)))
        self.assertIn("desktop", tui.ANSI_RE.sub(
            "", tui_pages.render_page_frame("ssh", status, color=False)))
        self.assertIn("nightly", tui.ANSI_RE.sub(
            "", tui_pages.render_page_frame("tasks", status, color=False)))
        self.assertIn("proc-a", tui.ANSI_RE.sub(
            "", tui_pages.render_page_frame("agents", status, color=False)))
        # tui.py 메인 루프가 page_view를 render_page_frame으로 그린다
        src = _tui_source(HERE)
        self.assertIn("render_page_frame(page_view, page_status,", src)
        self.assertIn("page_view = view_name if view_name in PAGE_TITLES else None", src)
        self.assertIn("Settings 탭에서 로그인", PAGE)
        self.assertIn("fetch('/api/status')", PAGE)
        self.assertIn("fetch('/api/update-check')", PAGE)
        self.assertIn("fetch('/api/update'", PAGE)
        self.assertIn("monAct", PAGE)
        # 구 #monitor 블록 안에만 있던 중복 렌더 코드가 남아 있지 않다
        self.assertNotIn("refreshTuiCtl", PAGE)

    def test_settings_tab_holds_all_unified_controls(self):
        # 테마 버튼은 page_html()이 __THEME_BUTTONS__ 자리표시자에 채운다
        html = tui_page.page_html(8777)
        settings = html[html.index('<div id="settings">'):html.index("<script>", html.index('<div id="settings">'))]
        for needle in ('id="setThemes"', 'data-set-theme="crt-green"', 'data-set-theme="ega"',
                       'data-set-theme="codec"', 'id="setVoice"', 'data-voice="builtin"',
                       'data-voice="glassist"', 'id="setPrevView"', 'id="setNextView"',
                       'id="setKeysSave"', 'id="setRain"', 'id="setLogin"', 'id="setUid"',
                       'id="setUpw"', 'id="setLoginBtn"', 'id="setToken"', 'id="setTokenBtn"',
                       'id="setLogoutBtn"'):
            self.assertIn(needle, settings, needle)
        self.assertIn("fetch('/api/settings'", PAGE)
        self.assertIn("fetch('/api/login'", PAGE)
        self.assertIn("fetch('/api/logout'", PAGE)
        self.assertIn("fetch('/api/theme'", PAGE)
        self.assertIn("fetch('/api/voice'", PAGE)

    def test_page_html_injects_rain_default(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "tray-config.json"
            _write_config(cfg, rain=False)
            ss = _ss(tui_page.page_html(8777, str(cfg)))
            self.assertFalse(ss["rain"])
            _write_config(cfg, rain=True)
            self.assertTrue(_ss(tui_page.page_html(8777, str(cfg)))["rain"])


class RainSettingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = Path(self.tmp.name) / "tray-config.json"
        _write_config(self.config)

    def test_default_is_true_and_bool_only(self):
        self.assertTrue(core.get_tui_rain(config_path=str(self.config)))
        _write_config(self.config, rain=False)
        self.assertFalse(core.get_tui_rain(config_path=str(self.config)))
        _write_config(self.config, rain="no")
        self.assertTrue(core.get_tui_rain(config_path=str(self.config)))
        self.assertTrue(core.get_tui_rain(config_path=str(Path(self.tmp.name) / "absent.json")))

    def test_repo_config_declares_rain_true(self):
        cfg = json.loads((HERE / "tray-config.json").read_text(encoding="utf-8-sig"))
        self.assertIs(cfg["tui"]["rain"], True)


class SettingsCoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = Path(self.tmp.name) / "tray-config.json"
        _write_config(self.config)

    def test_get_tui_settings_bundle(self):
        data = core.get_tui_settings(config_path=str(self.config))
        self.assertEqual(data["theme"], "crt-green")
        self.assertEqual(data["themes"], ["crt-green", "ega", "codec"])
        self.assertEqual(data["keybindings"], {"prevView": "left", "nextView": "right"})
        self.assertTrue(data["rain"])
        self.assertIn("themeLabels", data)

    def test_save_tui_settings_persists_all_and_keeps_other_keys(self):
        out = core.save_tui_settings({
            "theme": "codec",
            "keybindings": {"prevView": "h", "nextView": "l"},
            "rain": False,
        }, config_path=str(self.config))
        self.assertEqual(out["theme"], "codec")
        self.assertEqual(out["keybindings"], {"prevView": "h", "nextView": "l"})
        self.assertFalse(out["rain"])
        # 설정 변경은 추적 설정이 아니라 tmp/tui-state.json에 남는다(자동 pull dirty 방지)
        state = json.loads((Path(self.tmp.name) / "tmp" / "tui-state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["theme"], "codec")
        self.assertEqual(state["keybindings"], {"prevView": "h", "nextView": "l"})
        self.assertIs(state["rain"], False)
        raw = json.loads(self.config.read_text(encoding="utf-8"))
        # 다른 섹션(services·voice·기존 tui 값)은 그대로 보존된다
        self.assertEqual(raw["tui"]["theme"], "crt-green")
        self.assertEqual(raw["services"][0]["name"], "svc")
        self.assertEqual(raw["voice"]["backend"], "builtin")
        # 남은 .tmp 파일이 없어야 원자적 저장이다
        self.assertFalse((Path(self.tmp.name) / "tmp" / "tui-state.json.tmp").exists())

    def test_save_partial_keybindings_merges_with_existing(self):
        out = core.save_tui_settings({"keybindings": {"prevView": "k"}}, config_path=str(self.config))
        self.assertEqual(out["keybindings"], {"prevView": "k", "nextView": "right"})

    def test_save_rejects_invalid_and_leaves_file_untouched(self):
        before = self.config.read_text(encoding="utf-8")
        bad_payloads = [
            {"theme": "bogus"},
            {"theme": ""},
            {"rain": "yes"},
            {"rain": 0},
            {"keybindings": {"prevView": "", "nextView": "right"}},
            {"keybindings": {"prevView": 5}},
            {"keybindings": "left"},
            {"keybindings": {"prevView": "h", "other": "x"}},
            {"unknown": 1},
            {},
            "not a dict",
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                with self.assertRaises(ValueError):
                    core.save_tui_settings(payload, config_path=str(self.config))
        self.assertEqual(self.config.read_text(encoding="utf-8"), before)

    def test_saved_theme_visible_to_existing_theme_reader(self):
        core.save_tui_settings({"theme": "ega"}, config_path=str(self.config))
        self.assertEqual(core.get_tui_theme(config_path=str(self.config)), "ega")
        core.save_tui_settings({"rain": False}, config_path=str(self.config))
        self.assertFalse(core.get_tui_rain(config_path=str(self.config)))


class TabsApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "tray-config.json"
        _write_config(self.config)
        self.auth = self.dir / "monitor-auth.json"
        handler = monitor_server.make_handler(str(self.config), TOKEN, str(self.auth), 0)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)
        host, port = self.httpd.server_address[:2]
        self.base = "http://%s:%d" % (host, port)

    def _stop_server(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _request(self, method, path, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_get_settings_returns_bundle_and_auth_flag(self):
        status, data = self._request("GET", "/api/settings")
        self.assertEqual(status, 200)
        for key in ("theme", "themes", "keybindings", "rain", "authenticated"):
            self.assertIn(key, data)
        self.assertFalse(data["authenticated"])
        self.assertEqual(data["keybindings"], {"prevView": "left", "nextView": "right"})

    def test_post_settings_requires_auth(self):
        status, data = self._request("POST", "/api/settings", {"rain": False})
        self.assertEqual(status, 401)
        self.assertEqual(data["error"], "unauthorized")
        self.assertTrue(core.get_tui_rain(config_path=str(self.config)))

    def test_post_settings_with_token_persists_and_validates(self):
        status, data = self._request("POST", "/api/settings?t=" + TOKEN,
                                     {"theme": "ega", "keybindings": {"prevView": "h", "nextView": "l"}, "rain": False})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["theme"], "ega")
        self.assertEqual(data["keybindings"], {"prevView": "h", "nextView": "l"})
        self.assertFalse(data["rain"])
        status, bad = self._request("POST", "/api/settings?t=" + TOKEN, {"theme": "bogus"})
        self.assertEqual(status, 400)
        self.assertIn("unsupported tui.theme", bad["error"])
        status, bad = self._request("POST", "/api/settings?t=" + TOKEN, {})
        self.assertEqual(status, 400)
        # 변경 내용이 실제로 런타임 상태 파일에 남고, 추적 설정 tray-config.json은 그대로다
        state = json.loads((Path(self.tmp.name) / "tmp" / "tui-state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["theme"], "ega")
        self.assertIs(state["rain"], False)
        raw = json.loads(self.config.read_text(encoding="utf-8"))
        self.assertEqual(raw["tui"]["theme"], "crt-green")

    def test_server_wires_auth_and_single_source_for_settings_and_m11(self):
        src = (HERE / "monitor-server.py").read_text(encoding="utf-8")
        get_block = src[src.index('parsed.path == "/api/settings"'):]
        get_block = get_block[:get_block.index('parsed.path == "/api/frame"')]
        self.assertIn("self.read_allowed(query)", get_block)
        self.assertIn("core.get_tui_settings", get_block)
        post_block = src[src.index('parsed.path == "/api/settings"', src.index("def do_POST")):]
        post_block = post_block[:1200]
        self.assertIn("self.authenticated(query)", post_block)
        self.assertIn("core.save_tui_settings", post_block)
        m11_block = src[src.index('parsed.path == "/api/m11/list"'):]
        m11_block = m11_block[:700]
        self.assertIn("self.read_allowed(query)", m11_block)
        self.assertIn("tui_page.m11_payload(query, root=repo_root)", m11_block)


class ThemeColorSourceTest(unittest.TestCase):
    def test_m11_colors_match_opentui_theme_ts(self):
        theme_ts = (REPO / "tools" / "m11-opentui" / "src" / "theme.ts").read_text(encoding="utf-8")
        vga = dict(re.findall(r'^\s*(\w+):\s*"(#[0-9A-Fa-f]{6})"', theme_ts, re.M))
        self.assertEqual(vga["ltGreen"], "#55FF55")
        ext_block = theme_ts[theme_ts.index("EXTENSION_COLORS"):theme_ts.index("DIR_COLOR")]
        ext_map = {}
        for key, vga_name in re.findall(r'^\s*(\w+):\s*VGA\.(\w+)', ext_block, re.M):
            ext_map[key] = vga[vga_name]
        self.assertTrue(ext_map)
        self.assertEqual(tui_page.M11_EXT_COLORS, ext_map)
        self.assertEqual(tui_page.M11_DIR_COLOR, vga["brown"])
        self.assertEqual(tui_page.M11_DEFAULT_FILE_COLOR, vga["gray"])
        # theme.ts 원본 확장자색 지정 그대로
        self.assertEqual(tui_page.M11_EXT_COLORS["exe"], "#55FF55")
        self.assertEqual(tui_page.M11_EXT_COLORS["com"], "#55FF55")
        self.assertEqual(tui_page.M11_EXT_COLORS["bat"], "#FFFF55")
        self.assertEqual(tui_page.M11_EXT_COLORS["cmd"], "#FFFF55")
        for ext in ("doc", "txt", "md", "hlp"):
            self.assertEqual(tui_page.M11_EXT_COLORS[ext], "#00AAAA")
        self.assertEqual(tui_page.M11_DIR_COLOR, "#AA5500")
        self.assertEqual(tui_page.M11_DEFAULT_FILE_COLOR, "#AAAAAA")

    def test_ss_m11_colors_match_theme_ts(self):
        ss = _ss(tui_page.page_html(8777))
        self.assertEqual(ss["m11"]["extColors"], tui_page.M11_EXT_COLORS)
        self.assertEqual(ss["m11"]["dirColor"], "#AA5500")
        self.assertEqual(ss["m11"]["defaultFileColor"], "#AAAAAA")
        self.assertEqual(ss["m11"]["sortDefault"], "name")


class M11ListingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "repo"
        (self.root / "tools" / "sub").mkdir(parents=True)
        (self.root / "docs").mkdir()
        (self.root / ".hidden").write_text("h", encoding="utf-8")
        (self.root / "README.md").write_bytes(b"a" * 2048)
        (self.root / "run.exe").write_bytes(b"b" * 50)
        (self.root / "make.bat").write_bytes(b"c" * 10)
        (self.root / "tools" / "main.go").write_bytes(b"d" * 5000)
        (self.root / "tools" / "sub" / "deep.txt").write_bytes(b"e" * 7)
        # 경계 밖 디렉터리와 그리로 향하는 심볼릭 링크
        self.outside = self.base / "outside"
        self.outside.mkdir()
        (self.outside / "secret.txt").write_text("nope", encoding="utf-8")
        self.link = self.root / "escape"
        try:
            os.symlink(str(self.outside), str(self.link))
            self.has_symlink = True
        except (OSError, NotImplementedError):
            self.has_symlink = False

    def test_root_listing_format_and_dirs_first(self):
        data = tui_page.m11_listing("", root=str(self.root))
        self.assertTrue(data["read_only"])
        self.assertEqual(data["path"], "")
        self.assertIsNone(data["parent"])
        names = [e["name"] for e in data["entries"] if e["name"] != "escape"]
        # 디렉터리가 파일보다 먼저, 숨김 파일은 기본 숨김, 루트에는 .. 없음
        self.assertEqual(names[:2], ["docs", "tools"])
        self.assertNotIn("..", names)
        self.assertNotIn(".hidden", names)
        by_name = {e["name"]: e for e in data["entries"]}
        readme = by_name["README.md"]
        self.assertEqual(readme["ext"], "MD")
        self.assertEqual(readme["size_text"], "2K")
        self.assertEqual(readme["color"], "#00AAAA")
        self.assertRegex(readme["time"], r"^\d{2}-\d{2}-\d{2} \d{2}:\d{2}$")
        self.assertEqual(by_name["run.exe"]["color"], "#55FF55")
        self.assertEqual(by_name["make.bat"]["color"], "#FFFF55")
        self.assertEqual(by_name["docs"]["size_text"], "[ SubDir ]")
        self.assertEqual(by_name["docs"]["color"], "#AA5500")
        self.assertEqual(data["counts"]["files"], 3)
        # dirs: docs, tools, 그리고 경계 밖을 가리키는 심볼릭 링크 escape(접근은 403으로 막힘)
        self.assertGreaterEqual(data["counts"]["dirs"], 2)
        self.assertTrue(data["display_path"].startswith("Path "))
        self.assertTrue(data["display_path"].endswith("*.*"))
        # 크기 표기는 fs.ts 규칙(1024 단위)
        self.assertEqual(tui_page.m11_format_size(999), "999")
        self.assertEqual(tui_page.m11_format_size(1024), "1K")
        self.assertEqual(tui_page.m11_format_size(1536), "1.5K")
        self.assertEqual(tui_page.m11_format_size(1024 * 1024), "1M")
        self.assertIn(data["volume"], ("Volume [ROOT]", "Volume [C_DRIVE]"))

    def test_subdir_has_up_entry_and_parent(self):
        data = tui_page.m11_listing("tools", root=str(self.root))
        self.assertEqual(data["path"], "tools")
        self.assertEqual(data["parent"], "")
        first = data["entries"][0]
        self.assertTrue(first["is_up"])
        self.assertEqual(first["name"], "..")
        self.assertEqual(first["size_text"], "[ Up-Dir ]")
        self.assertEqual(first["rel"], "")
        self.assertEqual(first["color"], "#AA5500")
        names = [e["name"] for e in data["entries"]]
        self.assertIn("sub", names)
        self.assertIn("main.go", names)

    def test_sort_modes_and_reverse(self):
        by_size = tui_page.m11_listing("", root=str(self.root), sort="size")
        files = [e for e in by_size["entries"] if not e["is_dir"]]
        # 디렉터리는 방향과 무관하게 먼저, 파일은 크기 오름차순
        dir_names = [e["name"] for e in by_size["entries"] if e["is_dir"]]
        self.assertEqual(dir_names[0], "docs")
        self.assertIn("tools", dir_names)
        self.assertEqual([e["size"] for e in files], sorted(e["size"] for e in files))
        rev = tui_page.m11_listing("", root=str(self.root), sort="size", reverse=True)
        # fs.ts와 같이 reverse는 동률 이름 비교까지 뒤집는다(디렉터리는 여전히 먼저)
        self.assertEqual([e["name"] for e in rev["entries"] if e["is_dir"]][0], "tools")
        self.assertFalse(rev["entries"][0]["is_dir"] is False)
        rfiles = [e for e in rev["entries"] if not e["is_dir"]]
        self.assertEqual([e["size"] for e in rfiles], sorted((e["size"] for e in rfiles), reverse=True))
        by_ext = tui_page.m11_listing("tools", root=str(self.root), sort="ext")
        names_after_up = [e["name"] for e in by_ext["entries"][1:]]
        self.assertEqual(names_after_up[-1], "main.go")  # GO 확장자가 TXT보다 뒤
        by_none = tui_page.m11_listing("", root=str(self.root), sort="none")
        self.assertTrue(set(by_none["sort"]) >= {"n"})
        self.assertEqual(by_none["sort"], "none")

    def test_hidden_toggle(self):
        data = tui_page.m11_listing("", root=str(self.root), show_hidden=True)
        names = [e["name"] for e in data["entries"]]
        self.assertIn(".hidden", names)
        self.assertTrue(data["show_hidden"])

    def test_invalid_sort_falls_back_to_name(self):
        data = tui_page.m11_listing("", root=str(self.root), sort="bogus")
        self.assertEqual(data["sort"], "name")

    def test_path_boundary_rejections(self):
        root = tui_page.m11_root(str(self.root))
        with self.assertRaises(tui_page.M11PathError) as ctx:
            tui_page.m11_validate_path("../outside", root)
        self.assertEqual(ctx.exception.status, 400)
        with self.assertRaises(tui_page.M11PathError) as ctx:
            tui_page.m11_validate_path(os.path.join("tools", "..", "..", "outside"), root)
        self.assertEqual(ctx.exception.status, 400)
        with self.assertRaises(tui_page.M11PathError) as ctx:
            tui_page.m11_validate_path(str(self.outside), root)
        self.assertEqual(ctx.exception.status, 403)
        with self.assertRaises(tui_page.M11PathError) as ctx:
            tui_page.m11_validate_path("does-not-exist", root)
        self.assertEqual(ctx.exception.status, 404)
        with self.assertRaises(tui_page.M11PathError) as ctx:
            tui_page.m11_validate_path("README.md", root)
        self.assertEqual(ctx.exception.status, 400)
        if self.has_symlink:
            with self.assertRaises(tui_page.M11PathError) as ctx:
                tui_page.m11_validate_path("escape", root)
            self.assertEqual(ctx.exception.status, 403)


class M11ApiTest(M11ListingTest):
    def setUp(self):
        super().setUp()
        self.config = self.base / "tray-config.json"
        _write_config(self.config)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), monitor_server.make_handler(
            str(self.config), TOKEN, str(self.base / "auth.json"), 0, repo_root=str(self.root)))
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)
        host, port = self.httpd.server_address[:2]
        self.api = "http://%s:%d" % (host, port)

    def _stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _get(self, path):
        try:
            with urllib.request.urlopen(self.api + path, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_api_list_root_and_subdir_with_token(self):
        status, data = self._get("/api/m11/list?t=" + TOKEN)
        self.assertEqual(status, 200)
        self.assertTrue(data["read_only"])
        self.assertEqual([e["name"] for e in data["entries"] if e["name"] != "escape"][:2], ["docs", "tools"])
        status, sub = self._get("/api/m11/list?t=" + TOKEN + "&path=tools&sort=size&reverse=1&hidden=1")
        self.assertEqual(status, 200)
        self.assertEqual(sub["path"], "tools")
        self.assertEqual(sub["sort"], "size")
        self.assertTrue(sub["reverse"])
        self.assertTrue(sub["show_hidden"])
        self.assertTrue(sub["entries"][0]["is_up"])

    def test_api_rejects_traversal_and_escape(self):
        status, data = self._get("/api/m11/list?path=../outside")
        self.assertEqual(status, 400)
        self.assertIn("parent traversal", data["error"])
        status, data = self._get("/api/m11/list?path=" + urllib.request.quote(str(self.outside)))
        self.assertEqual(status, 403)
        status, data = self._get("/api/m11/list?path=nope")
        self.assertEqual(status, 404)
        status, data = self._get("/api/m11/list?path=README.md")
        self.assertEqual(status, 400)
        if self.has_symlink:
            status, data = self._get("/api/m11/list?path=escape")
            self.assertEqual(status, 403)


class M11PageWiringTest(unittest.TestCase):
    def _section(self):
        return PAGE[PAGE.index('<div id="m11">'):PAGE.index('<div id="settings">')]

    def test_m11_tab_is_safe_write_with_confirmed_delete(self):
        sec = self._section()
        self.assertIn("SAFE WRITE", sec)
        self.assertIn("확인 후", sec)
        self.assertIn('id="m11Op"', sec)
        # m11 컨트롤 버튼은 정렬 5개 + 방향·숨김·새로고침 + 에이전트 모달 + 작업 모달 확인/취소 + 에이전트 모달·결과 닫기 버튼뿐이다
        buttons = re.findall(r"<button([^>]*)>([^<]*)</button>", sec)
        self.assertEqual(len(buttons), 14)
        for attrs, label in buttons:
            self.assertRegex(attrs.strip(),
                             r'^(data-m11-sort="[a-z]+"|id="m11(Rev|Hidden|Refresh|OpOk|OpCancel|AgSend|AgCancel|AgOutClose)"|id="m11AgentBtn" title="[^"]*")$',
                             label)
        # 안내 문구에 2단계 파일 조작 키와 루트 경계를 적는다
        self.assertIn("c · F5", sec)
        self.assertIn("d · F8", sec)
        self.assertIn("루트 경계", sec)

    def test_m11_wiring_uses_single_api_and_theme_colors(self):
        # data-view 버튼은 page_html()이 __VIEW_TABS__ 자리표시자에 채운다
        self.assertIn('data-view="m11"', tui_page.page_html(8777))
        self.assertIn("fetch('/api/m11/list?'", PAGE)
        self.assertIn("m11SwitchPanel", PAGE)
        self.assertIn("e.key === 'Tab'", PAGE)
        self.assertIn("m11Key(e)", PAGE)
        self.assertIn("m11Parent", PAGE)
        self.assertIn("m11Open", PAGE)
        self.assertIn("SS.m11", PAGE)
        self.assertIn("m11ToggleSelect", PAGE)
        self.assertIn("m11SelectAll", PAGE)
        self.assertIn("m11InvertSelect", PAGE)
        self.assertIn("data-row", PAGE)
        self.assertIn("m11TopLeft", PAGE)
        self.assertIn("m11TopRight", PAGE)
        self.assertIn("d0.volume", PAGE)
        readme = (HERE / "README.md").read_text(encoding="utf-8")
        self.assertIn("Volume [ROOT]", readme)
        self.assertIn("m11Status", PAGE)
        self.assertIn("m11Menu", PAGE)

    def test_readme_documents_m11_and_settings(self):
        readme = (HERE / "README.md").read_text(encoding="utf-8")
        for needle in ("M11", "Settings", "Macros", "READ-ONLY", "/api/m11/list", "/api/settings",
                       "tui.rain", "REPO_ROOT",
                       "`Nexus` · `Services` · `Storage` · `SSH` · `Tasks` · `Agents` · `Reason` · `Phones` · `M11` · `Macros` · `Settings`"):
            self.assertIn(needle, readme, needle)
        web_readme = (HERE / "web" / "README.md").read_text(encoding="utf-8")
        for needle in ("M11", "Settings", "/api/m11/list", "/api/settings", "Monitor"):
            self.assertIn(needle, web_readme, needle)



class M11TuiAndWebSchemaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "repo"
        (self.root / "docs").mkdir(parents=True)
        (self.root / "tools" / "sub").mkdir(parents=True)
        (self.root / "README.md").write_text("hello", encoding="utf-8")

    def test_tui_m11_panel_renders_listing_without_web_only_block(self):
        import tui
        src = _tui_source(HERE)
        self.assertNotIn("웹 전용", src)
        self.assertIn("def launch_m11(", src)
        self.assertIn("m11_view = view_name == \"m11\"", src)
        block = src[src.index("def _switch_tab_view"):]
        block = block[:block.index("old_attrs = None")]
        self.assertIn("core.VIEW_ORDER", block)
        self.assertIn("APP_SHELL_VIEW_ALIASES", block)
        self.assertNotIn("웹 전용", block)

        data = tui_page.m11_listing("", root=str(self.root))
        for width, height in ((100, 24), (60, 16), (40, 12)):
            frame = tui.render_m11_frame(data, width=width, height=height, cursor=1)
            lines = frame.split("\n")
            self.assertEqual(len(lines), height, f"{width}x{height}")
            for ln in lines:
                self.assertLessEqual(tui._disp_width(ln), width)
            plain = tui.ANSI_RE.sub("", frame)
            self.assertIn("M11", plain)
            self.assertIn("WRITE", plain)
            self.assertIn("README", plain)
            self.assertIn("MD", plain)
            self.assertIn("docs", plain)
        # 좌/우 듀얼 패널을 없앤 단일 창 다중 열 그리드다
        wide = tui.render_m11_frame(data, width=100, height=20)
        wide_plain = tui.ANSI_RE.sub("", wide)
        self.assertNotIn("Left", wide_plain)
        self.assertNotIn("Right", wide_plain)
        self.assertIn("M11 · Mdir III", wide_plain)
        self.assertIn("[F10] MCD", wide_plain)
        # 오류 상태도 안내 문구만 남기지 않고 렌더된다
        err = tui.render_m11_frame(None, width=80, height=16, error="path not found")
        self.assertIn("path not found", err)
        self.assertEqual(len(err.split("\n")), 16)

    def test_tui_launch_m11_finds_go_binary_and_falls_back_to_none(self):
        import tui
        self.assertIsNone(tui.find_m11_launcher(self.root))
        self.assertIsNone(tui.launch_m11(self.root))
        exe = self.root / "tools" / "m11" / ("m11.exe" if os.name == "nt" else "m11")
        exe.parent.mkdir(parents=True)
        exe.write_text("stub", encoding="utf-8")
        spec = tui.launch_m11(self.root)
        self.assertIsNotNone(spec)
        self.assertEqual(spec["kind"], "m11-go")
        self.assertEqual(spec["cmd"][0], str(exe))

    def test_web_m11_payload_http_schema_matches_page_js_fields(self):
        config = self.base / "tray-config.json"
        _write_config(config)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), monitor_server.make_handler(
            str(config), TOKEN, str(self.base / "auth.json"), 0, repo_root=str(self.root)))
        httpd.daemon_threads = True
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (httpd.shutdown(), httpd.server_close(), thread.join(timeout=5)))
        host, port = httpd.server_address[:2]
        with urllib.request.urlopen("http://%s:%d/api/m11/list?t=%s" % (host, port, TOKEN), timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
        self.assertTrue(data["read_only"])
        for key in ("entries", "path", "parent", "abs", "display_path", "volume",
                    "sort", "counts", "show_hidden", "read_only"):
            self.assertIn(key, data, key)
        entry = next(e for e in data["entries"] if e["name"] == "README.md")
        for key in ("name", "is_up", "is_dir", "ext", "size_text", "time", "rel", "color"):
            self.assertIn(key, entry, key)
        for key in ("files", "dirs", "bytes_text", "free_text"):
            self.assertIn(key, data["counts"], key)
        # page.html M11 JS가 실제로 읽는 필드가 모두 페이로드에 있다
        m11_js = PAGE[PAGE.index("// M11 탭: Mdir III"):PAGE.index("// 페이지 공통 목록 선택")]
        for needle in ("d0.display_path", "d0.volume", "d0.counts", "d0.sort",
                       "counts.files", "counts.dirs", "counts.bytes_text", "counts.free_text",
                       "entry.is_up", "entry.is_dir", "entry.name", "entry.ext",
                       "entry.size_text", "entry.time", "entry.rel", "d.entries", "d.path"):
            self.assertIn(needle, m11_js, needle)
        # HTTP 200과 m11_payload 직접 호출 결과 스키마가 같다
        direct = tui_page.m11_payload({}, root=str(self.root))
        self.assertEqual(sorted(direct), sorted(data))
        self.assertEqual(sorted(direct["entries"][0]), sorted(data["entries"][0]))


if __name__ == "__main__":
    unittest.main()
