"""Macros 탭 회귀 테스트: macros.py 요약 함수, API(dry-run·apply 가드), TUI·웹 배선.

- macros.load_summary / list_summary / public_trace / web_apply_enabled
- GET /api/macros, POST /api/macros/<name>/run (Origin·인증·apply 3중 가드·마스킹)
- TUI render_macros_frame(목록·검증 상태·미리보기·오버플로 0)와 run_tui 키 흐름
- 웹 탭 정본(core.VIEW_ORDER → APP_SHELL_TABS → SS.views·버튼·page_macros.js)
"""
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import macros  # noqa: E402
import tui  # noqa: E402
import web.tui_page as tui_page  # noqa: E402

spec = importlib.util.spec_from_file_location("monitor_server_macros", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)

TOKEN = "test-macros-token"  # secret-ok
PAGE = tui_page.page_html(8777, str(HERE / "tray-config.json"))


def _ss(html):
    idx = html.index("SS = ") + len("SS = ")
    ss, _ = json.JSONDecoder().raw_decode(html[idx:])
    return ss


def _write_tray_config(path: Path, **extra):
    cfg = {
        "appName": "silent-hub",
        "services": [],
        "tui": {"theme": "crt-green", "keybindings": {"prevView": "left", "nextView": "right"}},
    }
    cfg.update(extra)
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_macros(path: Path, macros_obj):
    path.write_text(json.dumps({"macros": macros_obj}, ensure_ascii=False), encoding="utf-8")


SAMPLE_MACROS = {
    "example-site-login": {
        "description": "Template login macro",
        "steps": [
            {"type": "text", "value": "alice@example.com"},
            {"type": "key", "key": "tab"},
            {"type": "sleep", "ms": 150},
            {"type": "secret", "ref": "dpapi:EXAMPLE_SITE_PASSWORD"},
            {"type": "key", "key": "enter"},
        ],
    },
    "env-login": {
        "description": "Env secret macro",
        "steps": [
            {"type": "text", "value": "bob@example.com"},
            {"type": "secret", "ref": "env:MACRO_UI_UNSET_VAR"},
        ],
    },
}


class MacroSummaryHelpersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.cfg = self.dir / "macros.local.json"

    def test_list_summary_counts_types_and_never_includes_values_or_refs(self):
        _write_macros(self.cfg, SAMPLE_MACROS)
        loaded = macros.load_macros(self.cfg)
        summary = macros.list_summary(loaded)
        self.assertEqual([m["name"] for m in summary], ["example-site-login", "env-login"])
        first = summary[0]
        self.assertEqual(first["steps"], 5)
        self.assertEqual(first["types"], {"text": 1, "secret": 1, "key": 2, "sleep": 1, "voice": 0})
        self.assertTrue(first["hasSecret"])
        self.assertEqual(first["description"], "Template login macro")
        dumped = json.dumps(summary, ensure_ascii=False)
        for secret in ("alice@example.com", "bob@example.com", "dpapi:", "env:", "EXAMPLE_SITE_PASSWORD"):
            self.assertNotIn(secret, dumped)

    def test_public_trace_removes_secret_length_and_keeps_original(self):
        trace = [
            {"index": 0, "type": "text", "length": 17, "applied": True},
            {"index": 1, "type": "secret", "ref": "env:X", "value": "***", "length": 9, "applied": True},
            {"index": 2, "type": "key", "key": "enter", "applied": True},
        ]
        public = macros.public_trace(trace)
        self.assertEqual(public[1]["value"], "***")
        self.assertNotIn("length", public[1])
        self.assertEqual(public[0]["length"], 17)
        self.assertEqual(trace[1]["length"], 9)  # 원본 불변

    def test_load_summary_reports_missing_parse_and_invalid_without_abs_path(self):
        missing = macros.load_summary(self.cfg)
        self.assertFalse(missing["available"])
        self.assertEqual(missing["error"], "macro config not found")
        self.assertEqual(missing["configFile"], "macros.local.json")
        self.assertEqual(missing["macros"], [])
        self.assertTrue(missing["dryRunDefault"])
        self.assertNotIn(str(self.dir), json.dumps(missing))

        self.cfg.write_text("{not json", encoding="utf-8")
        broken = macros.load_summary(self.cfg)
        self.assertFalse(broken["available"])
        self.assertEqual(broken["error"], "macro config parse error")
        self.assertNotIn(str(self.dir), json.dumps(broken))

        _write_macros(self.cfg, {"bad": {"steps": [{"type": "nope"}]}})
        invalid = macros.load_summary(self.cfg)
        self.assertFalse(invalid["available"])
        self.assertTrue(invalid["error"].startswith("macro config invalid:"))
        self.assertNotIn(str(self.dir), json.dumps(invalid))

        _write_macros(self.cfg, SAMPLE_MACROS)
        good = macros.load_summary(self.cfg)
        self.assertTrue(good["available"])
        self.assertIsNone(good["error"])
        self.assertEqual(len(good["macros"]), 2)

    def test_web_apply_enabled_requires_exact_true(self):
        tray = self.dir / "tray-config.json"
        self.assertFalse(macros.web_apply_enabled(None))
        self.assertFalse(macros.web_apply_enabled(tray))  # 파일 없음
        _write_tray_config(tray)
        self.assertFalse(macros.web_apply_enabled(tray))
        _write_tray_config(tray, macros={"webApply": "true"})
        self.assertFalse(macros.web_apply_enabled(tray))
        _write_tray_config(tray, macros={"webApply": True})
        self.assertTrue(macros.web_apply_enabled(tray))


class MacroApiTest(unittest.TestCase):
    def _start(self, macros_file=None, tray_extra=None):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "tray-config.json"
        self.macros_cfg = self.dir / "macros.local.json"
        _write_tray_config(self.config, **(tray_extra or {}))
        if macros_file is not None:
            self.macros_cfg.write_text(macros_file, encoding="utf-8")
        self.auth = self.dir / "monitor-auth.json"
        handler = monitor_server.make_handler(
            str(self.config), TOKEN, str(self.auth), 0, macros_config=str(self.macros_cfg))
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop)
        host, port = self.httpd.server_address[:2]
        self.base = "http://%s:%d" % (host, port)

    def _stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _request(self, method, path, body=None, headers=None):
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8") if not isinstance(body, bytes) else body
        hdrs = {"Content-Type": "application/json"} if data is not None else {}
        hdrs.update(headers or {})
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def _start_sample(self, tray_extra=None):
        self._start(json.dumps({"macros": SAMPLE_MACROS}, ensure_ascii=False), tray_extra)

    def test_get_macros_returns_summary_without_values_or_refs(self):
        self._start_sample()
        status, data = self._request("GET", "/api/macros")
        self.assertEqual(status, 200)
        self.assertTrue(data["available"])
        self.assertTrue(data["dryRunDefault"])
        self.assertFalse(data["webApply"])
        self.assertEqual(data["configFile"], "macros.local.json")
        self.assertEqual([m["name"] for m in data["macros"]], ["example-site-login", "env-login"])
        text = json.dumps(data, ensure_ascii=False)
        for needle in ("alice@example.com", "bob@example.com", "dpapi:", "env:", "EXAMPLE_SITE_PASSWORD"):
            self.assertNotIn(needle, text)
        self.assertNotIn(str(self.dir), text)

    def test_get_macros_missing_and_invalid_config(self):
        self._start(None)
        status, data = self._request("GET", "/api/macros")
        self.assertEqual(status, 200)
        self.assertFalse(data["available"])
        self.assertEqual(data["error"], "macro config not found")
        self.assertNotIn(str(self.dir), json.dumps(data))

        self._stop()
        self._start("{broken")
        status, data = self._request("GET", "/api/macros")
        self.assertEqual(status, 200)
        self.assertFalse(data["available"])
        self.assertEqual(data["error"], "macro config parse error")

    def test_dry_run_default_masks_secret_and_does_not_need_env(self):
        self._start_sample()
        status, data = self._request("POST", "/api/macros/env-login/run", {})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertFalse(data["applied"])
        self.assertTrue(data["dryRun"])
        self.assertEqual([row["type"] for row in data["trace"]], ["text", "secret"])
        secret_row = data["trace"][1]
        self.assertEqual(secret_row["value"], "***")
        self.assertNotIn("length", secret_row)
        self.assertEqual(data["trace"][0]["length"], len("bob@example.com"))
        self.assertNotIn("bob@example.com", json.dumps(data))
        # apply=false 명시도 same dry-run
        status, data = self._request("POST", "/api/macros/example-site-login/run", {"apply": False})
        self.assertEqual(status, 200)
        self.assertTrue(data["dryRun"])

    def test_apply_disabled_by_default_and_not_called(self):
        self._start_sample()
        with mock.patch.object(macros, "run_macro", wraps=macros.run_macro) as spy:
            status, data = self._request("POST", "/api/macros/env-login/run?t=" + TOKEN,
                                         {"apply": True})
        self.assertEqual(status, 403)
        self.assertEqual(data["error"], "apply is disabled on web")
        self.assertFalse(any(call.kwargs.get("apply") for call in spy.call_args_list))

    def test_apply_requires_token_header_and_web_apply(self):
        self._start_sample({"macros": {"webApply": True}})
        # 토큰 없음 → 401 (루프백이어도 apply는 authenticated 필요)
        status, data = self._request("POST", "/api/macros/env-login/run", {"apply": True})
        self.assertEqual(status, 401)
        # 토큰은 있지만 확인 헤더 없음 → 403
        status, data = self._request("POST", "/api/macros/env-login/run?t=" + TOKEN,
                                     {"apply": True})
        self.assertEqual(status, 403)
        self.assertEqual(data["error"], "apply confirmation header missing")
        # webApply false + 토큰 → 403 disabled
        self._stop()
        self._start_sample({"macros": {"webApply": False}})
        status, data = self._request("POST", "/api/macros/env-login/run?t=" + TOKEN,
                                     {"apply": True},
                                     headers={"X-Silent-Tray-Action": "macros-apply"})
        self.assertEqual(status, 403)
        self.assertEqual(data["error"], "apply is disabled on web")

    def test_apply_full_guard_runs_with_apply_true_and_strips_secret_length(self):
        self._start_sample({"macros": {"webApply": True}})
        captured = []

        def fake_run(name, loaded, *, apply=False, **kw):
            captured.append((name, apply, sorted(loaded)))
            return [
                {"index": 0, "type": "text", "length": 4, "applied": True},
                {"index": 1, "type": "secret", "ref": "env:X", "value": "***",
                 "length": 8, "applied": True},
            ]

        with mock.patch.object(macros, "run_macro", side_effect=fake_run):
            status, data = self._request(
                "POST", "/api/macros/env-login/run?t=" + TOKEN, {"apply": True},
                headers={"X-Silent-Tray-Action": "macros-apply"})
        self.assertEqual(status, 200)
        self.assertTrue(data["applied"])
        self.assertFalse(data["dryRun"])
        self.assertEqual(captured, [("env-login", True, ["env-login", "example-site-login"])])
        self.assertEqual(data["trace"][1]["value"], "***")
        self.assertNotIn("length", data["trace"][1])

    @unittest.skipIf(sys.platform == "win32", "비 Windows에서만 SendInput 실패를 확인한다")
    def test_apply_macro_error_maps_to_409(self):
        self._start_sample({"macros": {"webApply": True}})
        status, data = self._request(
            "POST", "/api/macros/env-login/run?t=" + TOKEN, {"apply": True},
            headers={"X-Silent-Tray-Action": "macros-apply"})
        self.assertEqual(status, 409)
        self.assertIn("SendInput", data["error"])

    def test_apply_must_be_boolean(self):
        self._start_sample()
        status, data = self._request("POST", "/api/macros/env-login/run", {"apply": "true"})
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "apply must be boolean")

    def test_unknown_and_invalid_names(self):
        self._start_sample()
        status, data = self._request("POST", "/api/macros/nope/run", {})
        self.assertEqual(status, 404)
        self.assertEqual(data["error"], "macro not found")
        for bad in ("..%2F..%2Fetc", "a%2Fb", "%20", "bad%20name", ".hidden"):
            with self.subTest(bad=bad):
                status, data = self._request("POST", "/api/macros/" + bad + "/run", {})
                self.assertEqual(status, 400, bad)
                self.assertEqual(data["error"], "invalid macro name")
        status, data = self._request("POST", "/api/macros//run", {})
        self.assertEqual(status, 400)

    def test_origin_mismatch_rejected_and_same_origin_allowed(self):
        self._start_sample()
        status, data = self._request("POST", "/api/macros/env-login/run", {},
                                     headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        self.assertEqual(data["error"], "bad origin")
        status, data = self._request("POST", "/api/macros/env-login/run", {},
                                     headers={"Origin": self.base})
        self.assertEqual(status, 200)
        # apply 경로도 Origin 검사가 먼저다
        status, data = self._request("POST", "/api/macros/env-login/run", {"apply": True},
                                     headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        self.assertEqual(data["error"], "bad origin")

    def test_missing_config_run_returns_409(self):
        self._start(None)
        status, data = self._request("POST", "/api/macros/env-login/run", {})
        self.assertEqual(status, 409)
        self.assertEqual(data["error"], "macro config not available")

    def test_long_text_dry_run_only_exposes_length(self):
        long_value = "S" * 2000
        payload = {"macros": {"long-text": {"description": "big", "steps": [
            {"type": "text", "value": long_value}]}}}
        self._start(json.dumps(payload))
        status, data = self._request("POST", "/api/macros/long-text/run", {})
        self.assertEqual(status, 200)
        self.assertEqual(data["trace"][0]["length"], 2000)
        self.assertNotIn("SSSSSSSSSS", json.dumps(data))

    def test_server_source_wiring_order(self):
        src = (HERE / "monitor-server.py").read_text(encoding="utf-8")
        get_block = src[src.index('parsed.path == "/api/macros"'):]
        get_block = get_block[:get_block.index('parsed.path == "/api/settings"')]
        self.assertIn("self.read_allowed(query)", get_block)
        self.assertIn("macros.load_summary(macros_path)", get_block)
        self.assertIn("def _origin_ok", src)
        post_start = src.index("def do_POST")
        post_block = src[post_start:src.index('parsed.path == "/api/muse-send"', post_start)]
        self.assertLess(post_block.index("self._origin_ok()"),
                        post_block.index("self.authenticated(query)"))
        self.assertLess(post_block.index("self.authenticated(query)"),
                        post_block.index("self.read_allowed(query)"))
        self.assertLess(post_block.index("macros.web_apply_enabled(config_path)"),
                        post_block.index("X-Silent-Tray-Action"))
        self.assertLess(post_block.index("X-Silent-Tray-Action"),
                        post_block.index("macros.load_macros(macros_path)"))
        self.assertLess(post_block.index("macros.public_trace"),
                        post_block.index("return self.send_json(200"))


class MacrosTuiRenderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.cfg = self.dir / "macros.local.json"
        _write_macros(self.cfg, SAMPLE_MACROS)
        self.summary = macros.load_summary(self.cfg)
        loaded = macros.load_macros(self.cfg)
        self.trace = macros.run_macro("example-site-login", loaded, apply=False)

    def _plain(self, frame):
        return tui.ANSI_RE.sub("", frame)

    def test_list_and_validation_status_render(self):
        frame = tui.render_macros_frame(self.summary, width=100, height=24, cursor=1, color=False)
        plain = self._plain(frame)
        self.assertIn("Macros · DRY-RUN ONLY", plain)
        self.assertIn("검증 OK · 2개", plain)
        self.assertIn("example-site-login (5 steps)", plain)
        self.assertIn("[secret]", plain)
        self.assertIn("Template login macro", plain)
        self.assertIn("> env-login (2 steps)", plain)  # 커서 강조
        self.assertIn("[Esc/q] 복귀", plain)
        for secret in ("alice@example.com", "dpapi:EXAMPLE_SITE_PASSWORD", "env:MACRO_UI_UNSET_VAR"):
            self.assertNotIn(secret, plain)

    def test_trace_preview_masks_secret_and_shows_steps(self):
        frame = tui.render_macros_frame(self.summary, width=100, height=28, cursor=0,
                                        trace=self.trace, preview_name="example-site-login",
                                        message="미리보기 완료 (키 입력 없음)")
        plain = self._plain(frame)
        self.assertEqual(plain.count("미리보기: example-site-login (DRY-RUN)"), 1)
        self.assertIn("미리보기: example-site-login (DRY-RUN)", plain)
        self.assertIn("미리보기 완료 (키 입력 없음)", plain)
        self.assertIn("0: text (len=17)", plain)
        self.assertIn("1: key tab", plain)
        self.assertIn("2: sleep 150ms", plain)
        self.assertIn("3: secret dpapi:EXAMPLE_SITE_PASSWORD -> ***", plain)
        self.assertNotIn("alice@example.com", plain)

    def test_missing_config_render_shows_reason_and_no_abs_path(self):
        missing = macros.load_summary(self.dir / "absent.json")
        frame = tui.render_macros_frame(missing, width=90, height=20, color=False)
        plain = self._plain(frame)
        self.assertIn("macro config not found", plain)
        self.assertIn("absent.json", plain)
        self.assertIn("macros.example.json", plain)
        self.assertNotIn(str(self.dir), plain)

    def test_overflow_zero_across_sizes_and_themes(self):
        for width in (40, 60, 80, 120, 200):
            for height in (10, 12, 24, 50):
                for color in (False, True):
                    frame = tui.render_macros_frame(
                        self.summary, width=width, height=height, cursor=0,
                        trace=self.trace, preview_name="example-site-login",
                        message="미리보기", error="", theme="crt-green", color=color)
                    lines = frame.split("\n")
                    self.assertEqual(len(lines), height, f"{width}x{height}")
                    for line in lines:
                        self.assertLessEqual(tui._disp_width(line), width,
                                             f"{width}x{height} color={color}")
        for theme in core.THEME_NAMES:
            frame = tui.render_macros_frame(self.summary, width=80, height=24, theme=theme,
                                            color=True)
            self.assertEqual(len(frame.split("\n")), 24)

    def test_tui_source_wiring_reuses_macros_module(self):
        files = [HERE / "tui.py"] + sorted(HERE.glob("tui_*.py"))
        src = "\n".join(p.read_text(encoding="utf-8") for p in files)
        for needle in ("macros.load_macros(macros_config_path)", "macros.list_summary(loaded)",
                       "macros.load_summary(macros_config_path)",
                       "macros.run_macro(name, macros_loaded, apply=False)",
                       "macros.run_macro(name, macros_loaded or {}, apply=True)",
                       "macros.public_trace(trace)", "render_macros_frame("):
            self.assertIn(needle, src, needle)
        # 매크로 검증·파싱·실행 로직을 TUI 쪽에 다시 구현하지 않는다
        self.assertNotIn("def validate_macro", src)
        self.assertNotIn("ALLOWED_KEYS", src)
        self.assertNotIn("SendInput", src)
        tui_src = (HERE / "tui.py").read_text(encoding="utf-8")
        self.assertIn('macros_view = view_name == "macros"', tui_src)
        self.assertIn("core.VIEW_ORDER", tui_src[tui_src.index("def _switch_tab_view"):
                                                 tui_src.index("old_attrs = None")])
        self.assertIn('elif macros_view:', tui_src)


class MacrosTuiLoopTest(unittest.TestCase):
    def test_run_tui_lists_previews_and_applies_only_after_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "tray-config.json"
            mac_cfg = Path(tmp) / "macros.local.json"
            _write_tray_config(cfg)
            _write_macros(mac_cfg, SAMPLE_MACROS)
            ts = os.terminal_size((90, 28))
            vw, vh = tui._viewport_size(ts)
            lay = tui.app_shell_layout(vw, vh, show_menu_bar=True, show_tab_bar=True,
                                       show_status_bar=True)
            macro_tab = next(t for t in lay["tabs"] if t["view"] == "macros")
            click_x = (macro_tab["x0"] + macro_tab["x1"]) // 2 + 1
            click_y = lay["tab_row"] + 1
            keys = ["click", "j", "k", "enter", "a", "n", "a", "y", "esc", "q"]
            it = iter(keys)
            written = io.StringIO()

            class FakeOut:
                def write(self, s):
                    return written.write(s)

                def flush(self):
                    pass

                def isatty(self):
                    return True

            status_stub = {"services": [], "ssh": {}, "version": {"label": "v1"},
                           "appName": "silent-hub"}
            upd_stub = {"update_available": False, "fetch_error": None,
                        "running": {"label": "v1"}, "remote": {"label": "v1"}}
            calls = []
            real_run = macros.run_macro

            def spy_run(name, loaded, *, apply=False, **kw):
                calls.append((name, apply))
                if apply:
                    return real_run(name, loaded, apply=True,
                                    sender_text=lambda s: None, sender_key=lambda k: None,
                                    sleeper=lambda s: None, secret_resolver=lambda r: "s3cr3t")
                return real_run(name, loaded, apply=apply)

            with mock.patch.object(tui, "_read_key", side_effect=lambda timeout=0.0: next(it)), \
                    mock.patch.object(tui, "last_mouse_position", return_value=(click_x, click_y)), \
                    mock.patch.object(tui, "_detect_ime_lang", return_value="EN"), \
                    mock.patch.object(tui.shutil, "get_terminal_size", return_value=ts), \
                    mock.patch.object(core, "build_status", return_value=status_stub), \
                    mock.patch.object(core, "check_update", return_value=upd_stub), \
                    mock.patch.object(core, "read_voice_state", return_value="IDLE"), \
                    mock.patch.object(core, "get_system_resources", return_value=None), \
                    mock.patch.object(macros, "run_macro", side_effect=spy_run), \
                    mock.patch.object(sys, "stdout", FakeOut()), \
                    mock.patch.object(sys, "stdin", io.StringIO()):
                tui.run_tui(str(cfg), macros_config=str(mac_cfg))
            out = tui.ANSI_RE.sub("", written.getvalue())
            self.assertIn("Macros · DRY-RUN ONLY", out)
            self.assertIn("example-site-login (5 steps)", out)
            self.assertIn("검증 OK · 2개", out)
            self.assertIn("0: text (len=17)", out)
            self.assertIn("실제 키 입력: example-site-login — 현재 포커스 창에 입력됩니다. y 확인", out)
            self.assertIn("DRY-RUN", out)
            self.assertIn("APPLIED", out)
            # Enter는 dry-run 1번, a→n 취소는 실행 없음, a→y 확인 뒤에만 apply=True 1번
            self.assertEqual(calls, [("example-site-login", False), ("example-site-login", True)])

    def _run_loop(self, steps, spy_run):
        """('click', 탭 view)·('key', 키) 목록을 run_tui 입력으로 재생하고 화면 출력을 돌려준다."""
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "tray-config.json"
            mac_cfg = Path(tmp) / "macros.local.json"
            _write_tray_config(cfg)
            _write_macros(mac_cfg, SAMPLE_MACROS)
            ts = os.terminal_size((90, 28))
            vw, vh = tui._viewport_size(ts)
            lay = tui.app_shell_layout(vw, vh, show_menu_bar=True, show_tab_bar=True,
                                       show_status_bar=True)
            tab_points = {t["view"]: ((t["x0"] + t["x1"]) // 2 + 1, lay["tab_row"] + 1)
                          for t in lay["tabs"]}
            keys, click_points = [], []
            for kind, value in steps:
                if kind == "click":
                    keys.append("click")
                    click_points.append(tab_points[value])
                else:
                    keys.append(value)
            key_iter, click_iter = iter(keys), iter(click_points)
            written = io.StringIO()

            class FakeOut:
                def write(self, s):
                    return written.write(s)

                def flush(self):
                    pass

                def isatty(self):
                    return True

            status_stub = {"services": [], "ssh": {}, "version": {"label": "v1"},
                           "appName": "silent-hub"}
            upd_stub = {"update_available": False, "fetch_error": None,
                        "running": {"label": "v1"}, "remote": {"label": "v1"}}
            self.frames = []
            real_render = tui._FrameDiffer.render

            def spy_render(differ_self, frame, size=None):
                self.frames.append(frame)
                return real_render(differ_self, frame, size=size)

            with mock.patch.object(tui, "_read_key", side_effect=lambda timeout=0.0: next(key_iter)), \
                    mock.patch.object(tui, "last_mouse_position",
                                      side_effect=lambda: next(click_iter, (0, 0))), \
                    mock.patch.object(tui, "_detect_ime_lang", return_value="EN"), \
                    mock.patch.object(tui.shutil, "get_terminal_size", return_value=ts), \
                    mock.patch.object(core, "build_status", return_value=status_stub), \
                    mock.patch.object(core, "check_update", return_value=upd_stub), \
                    mock.patch.object(core, "read_voice_state", return_value="IDLE"), \
                    mock.patch.object(core, "get_system_resources", return_value=None), \
                    mock.patch.object(macros, "run_macro", side_effect=spy_run), \
                    mock.patch.object(tui._FrameDiffer, "render", spy_render), \
                    mock.patch.object(sys, "stdout", FakeOut()), \
                    mock.patch.object(sys, "stdin", io.StringIO()):
                tui.run_tui(str(cfg), macros_config=str(mac_cfg))
            return tui.ANSI_RE.sub("", written.getvalue())

    def test_run_tui_apply_timeout_and_os_error_show_reason_without_crashing(self):
        real_run = macros.run_macro
        failures = iter([subprocess.TimeoutExpired(cmd=["secret-store"], timeout=15),
                         OSError(2, "No such file or directory", "secret-store")])
        calls = []

        def spy_run(name, loaded, *, apply=False, **kw):
            calls.append((name, apply))
            if apply:
                raise next(failures)
            return real_run(name, loaded, apply=False)

        steps = [("click", "macros"), ("key", "a"), ("key", "y"),
                 ("key", "a"), ("key", "y"), ("key", "esc"), ("key", "q")]
        out = self._run_loop(steps, spy_run)
        self.assertEqual(calls, [("example-site-login", True), ("example-site-login", True)])
        self.assertIn("실행 실패: 제한 시간 초과 (비밀값 조회)", out)
        self.assertIn("No such file or directory", out)
        # 두 번의 실패 뒤에도 TUI는 Macros 화면을 그린 채 계속 돌다가 q로 종료한다
        self.assertIn("Macros · DRY-RUN ONLY", out)

    def test_run_tui_leaving_macros_view_discards_pending_confirm(self):
        real_run = macros.run_macro
        calls = []

        def spy_run(name, loaded, *, apply=False, **kw):
            calls.append((name, apply))
            if apply:
                return real_run(name, loaded, apply=True,
                                sender_text=lambda s: None, sender_key=lambda k: None,
                                sleeper=lambda s: None, secret_resolver=lambda r: "s3cr3t")
            return real_run(name, loaded, apply=False)

        # a(확인 대기) → Services 탭 → Macros 탭 복귀 → a → y.
        # 복귀 후 첫 a가 남아 있던 확인 대기 응답으로 삼켜지면 실행이 안 된다.
        steps = [("click", "macros"), ("key", "a"), ("click", "services"),
                 ("click", "macros"), ("key", "a"), ("key", "y"), ("key", "esc"), ("key", "q")]
        out = self._run_loop(steps, spy_run)
        self.assertEqual(calls, [("example-site-login", True)])
        self.assertIn("APPLIED", out)

    def test_run_tui_returning_to_macros_discards_armed_prompt(self):
        def spy_run(name, loaded, *, apply=False, **kw):
            return []

        # a(확인 대기) → Services 탭 → Macros 탭 복귀 → Esc → q
        steps = [("click", "macros"), ("key", "a"), ("click", "services"),
                 ("click", "macros"), ("key", "esc"), ("key", "q")]
        self._run_loop(steps, spy_run)
        macro_frames = [tui.ANSI_RE.sub("", f) for f in self.frames
                        if "Macros · DRY-RUN ONLY" in tui.ANSI_RE.sub("", f)]
        self.assertTrue(macro_frames)
        # a를 누른 직후에는 확인 안내가 보인다
        self.assertTrue(any("실제 키 입력:" in f for f in macro_frames))
        # 돌아온 뒤 마지막 Macros 화면에는 남은 확인 안내가 없다
        self.assertNotIn("실제 키 입력:", macro_frames[-1])
        self.assertNotIn("다른 키 취소", macro_frames[-1])


class MacrosWebWiringTest(unittest.TestCase):
    def test_view_order_is_canonical_for_tui_and_web(self):
        expected = ["nexus", "services", "storage", "ssh", "tasks", "agents", "reason", "scrcpy", "m11", "macros", "settings"]
        self.assertEqual(list(core.VIEW_ORDER), expected)
        self.assertEqual([t["view"] for t in tui.APP_SHELL_TABS], expected)
        labels = {t["view"]: t["label"] for t in tui.APP_SHELL_TABS}
        self.assertEqual(labels["macros"], "Macros")
        ss = _ss(tui_page.page_html(8777))
        web_views = list(expected)
        self.assertEqual(ss["views"], web_views)
        buttons = re.findall(r'<button[^>]*data-view="([^"]+)"[^>]*>([^<]+)</button>', PAGE)
        self.assertEqual([b[0] for b in buttons], web_views)
        self.assertEqual([b[1] for b in buttons], [labels[v] for v in expected])
        # 매크로 탭은 M11 뒤·Settings 앞
        self.assertLess(web_views.index("m11"), web_views.index("macros"))
        self.assertLess(web_views.index("macros"), web_views.index("settings"))
        # 상태바 탭 수는 APP_SHELL_TABS 길이에서 계산하되, TUI 숫자키가 동작하는 1~9로 묶는다
        status = tui.render_app_shell(120, 24, active_view="macros", body_lines=["x"], color=False)
        self.assertIn(f"1-{min(9, len(tui.APP_SHELL_TABS))} 탭", status)
        self.assertNotIn("1-11 탭", status)
        src = (HERE / "tui_shell.py").read_text(encoding="utf-8")
        self.assertNotIn("1-4 탭", src)
        self.assertIn("len(APP_SHELL_TABS)", src)
        self.assertIn("min(9, len(APP_SHELL_TABS))", src)

    def test_web_macros_section_and_script_wiring(self):
        self.assertIn('<div id="macros">', PAGE)
        self.assertIn('id="macBadge"', PAGE)
        self.assertIn('id="macList"', PAGE)
        self.assertIn('id="macTrace"', PAGE)
        self.assertIn('data-view="macros"', PAGE)
        self.assertIn("page_macros.js", tui_page.PAGE_JS_FILES)
        self.assertLess(tui_page.PAGE_JS_FILES.index("page_m11.js"),
                        tui_page.PAGE_JS_FILES.index("page_macros.js"))
        self.assertLess(tui_page.PAGE_JS_FILES.index("page_macros.js"),
                        tui_page.PAGE_JS_FILES.index("page_boot.js"))
        core_js = (HERE / "web" / "page_core.js").read_text(encoding="utf-8")
        self.assertIn("v !== 'macros'", core_js)
        self.assertIn("view === 'macros' ? 'block' : 'none'", core_js)
        self.assertIn("if (view === 'macros') refreshMacros();", core_js)
        mac_js = (HERE / "web" / "page_macros.js").read_text(encoding="utf-8")
        for needle in ("fetch('/api/macros'", "encodeURIComponent(name) + '/run'",
                       "method: 'POST'", "apply: !!apply", "X-Silent-Tray-Action",
                       "macros-apply", "textContent", "confirm("):
            self.assertIn(needle, mac_js, needle)
        self.assertNotIn("innerHTML", mac_js)
        # 적용 버튼은 webApply가 true일 때만 그린다
        self.assertIn("if (armed)", mac_js)
        self.assertIn("macrosData.webApply === true", mac_js)

    def test_page_html_injects_macros_web_apply_flag(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "tray-config.json"
            _write_tray_config(cfg)
            self.assertFalse(_ss(tui_page.page_html(8777, str(cfg)))["macros"]["webApply"])
            _write_tray_config(cfg, macros={"webApply": True})
            self.assertTrue(_ss(tui_page.page_html(8777, str(cfg)))["macros"]["webApply"])
        self.assertFalse(_ss(tui_page.page_html(8777, str(HERE / "tray-config.json")))["macros"]["webApply"])

    def test_page_macros_js_uses_only_textcontent_for_config_values(self):
        mac_js = (HERE / "web" / "page_macros.js").read_text(encoding="utf-8")
        # 설정·응답 값을 innerHTML/insertAdjacentHTML로 넣는 곳이 없다
        self.assertNotIn("innerHTML", mac_js)
        self.assertNotIn("insertAdjacentHTML", mac_js)
        self.assertNotIn("document.write", mac_js)


if __name__ == "__main__":
    unittest.main()
