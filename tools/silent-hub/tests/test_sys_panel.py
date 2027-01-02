"""Nexus SYS 리소스 패널(CPU·RAM·Disk·UP) 단위 테스트.

- core.get_system_resources(): 반환 스키마·범위·psutil 우선·psutil 부재 폴백 안전성
- tui.nexus_sys_layout()/nexus_sys_click_action(): 넓은/좁은 화면·펼침/접힘 오버플로 없음
- tui.render_nexus_frame(..., sys_info=..., sys_minimized=...): 표시 내용·1줄 접힘
- tui.nexus_handle_key(): /sys·/리소스 명령과 SYS [_]/[□] 클릭 토글
- monitor-server.py GET /api/resources, /api/frame sys_btn, web/tui_page.py, page.html, README
"""
import importlib.util
import json
import sys
import tempfile
import threading
import types
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import core  # noqa: E402
import platform_ops  # noqa: E402
import tui  # noqa: E402
import web.tui_page as tui_page  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "monitor_server_sys_panel", ROOT / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)

TOKEN = "test-sys-panel-token"  # secret-ok

SAMPLE = {
    "cpu_pct": 42.3,
    "ram_pct": 71.0,
    "ram_used_gb": 11.4,
    "ram_total_gb": 16.0,
    "disk_pct": 38.0,
    "disk_used_gb": 190.0,
    "disk_total_gb": 500.0,
    "uptime_s": 3 * 86400 + 4 * 3600 + 5 * 60,
    "source": "psutil",
}


def plain(frame_or_line):
    return tui.ANSI_RE.sub("", frame_or_line)


# ---------------------------------------------------------------------------
# core.get_system_resources
# ---------------------------------------------------------------------------
class GetSystemResourcesTest(unittest.TestCase):
    def _assert_schema(self, info):
        self.assertEqual(set(info.keys()), set(core.SYSTEM_RESOURCE_KEYS))
        self.assertIn(info["source"], ("psutil", "proc", "stdlib"))
        for key in ("cpu_pct", "ram_pct", "disk_pct"):
            if info[key] is not None:
                self.assertIsInstance(info[key], float)
                self.assertGreaterEqual(info[key], 0.0)
                self.assertLessEqual(info[key], 100.0)
        for key in ("ram_used_gb", "ram_total_gb", "disk_used_gb", "disk_total_gb"):
            if info[key] is not None:
                self.assertGreaterEqual(info[key], 0.0)
        if info["uptime_s"] is not None:
            self.assertIsInstance(info["uptime_s"], int)
            self.assertGreaterEqual(info["uptime_s"], 0)

    def test_schema_and_ranges_real_call(self):
        info = core.get_system_resources()
        self._assert_schema(info)

    def test_psutil_cpu_uses_nonblocking_primed_sample(self):
        fake = types.ModuleType("psutil")
        fake.cpu_percent = mock.Mock(side_effect=[0.0, 42.5])
        fake.virtual_memory = mock.Mock(return_value=types.SimpleNamespace(
            total=16 * 1024 ** 3, available=4.64 * 1024 ** 3))
        fake.disk_usage = mock.Mock(return_value=types.SimpleNamespace(
            total=500 * 1024 ** 3, used=190 * 1024 ** 3, percent=38.0))
        fake.boot_time = mock.Mock(return_value=1000.0)
        with mock.patch.object(platform_ops, "_psutil_module", return_value=fake):
            with mock.patch.object(platform_ops.time, "time", return_value=1000.0 + 90.0):
                first = core.get_system_resources()
                info = core.get_system_resources()
        self._assert_schema(first)
        self.assertIsNone(first["cpu_pct"])  # 첫 호출은 기준점만 잡고 의미 없는 값을 버린다
        self._assert_schema(info)
        self.assertEqual(info["source"], "psutil")
        self.assertEqual(info["cpu_pct"], 42.5)
        self.assertEqual(info["ram_pct"], 71.0)
        self.assertEqual(info["ram_total_gb"], 16.0)
        self.assertEqual(info["ram_used_gb"], 11.4)
        self.assertEqual(info["disk_pct"], 38.0)
        self.assertEqual(info["disk_total_gb"], 500.0)
        self.assertEqual(info["disk_used_gb"], 190.0)
        self.assertEqual(info["uptime_s"], 90)
        self.assertEqual(fake.cpu_percent.call_args_list,
                         [mock.call(interval=None), mock.call(interval=None)])

    def test_missing_psutil_falls_back_without_crashing(self):
        with mock.patch.object(platform_ops, "_psutil_module", return_value=None):
            info = core.get_system_resources()
        self._assert_schema(info)
        self.assertIn(info["source"], ("proc", "stdlib"))

    def test_stdlib_fallback_when_proc_unavailable_and_loadavg_fails(self):
        with mock.patch.object(platform_ops, "_psutil_module", return_value=None), \
                mock.patch.object(platform_ops, "_read_proc_stat_cpu_pct", return_value=None), \
                mock.patch.object(platform_ops, "_read_proc_meminfo", return_value=None), \
                mock.patch.object(platform_ops, "_read_proc_uptime", return_value=None), \
                mock.patch.object(platform_ops.os, "getloadavg",
                                  side_effect=OSError("no loadavg"), create=True):
            info = core.get_system_resources()
        self._assert_schema(info)
        self.assertEqual(info["source"], "stdlib")
        self.assertIsNone(info["cpu_pct"])
        self.assertIsNone(info["ram_pct"])
        self.assertIsNone(info["uptime_s"])

    def test_stdlib_loadavg_approximates_cpu_and_disk_failure_is_none(self):
        with mock.patch.object(platform_ops, "_psutil_module", return_value=None), \
                mock.patch.object(platform_ops, "_read_proc_stat_cpu_pct", return_value=None), \
                mock.patch.object(platform_ops, "_read_proc_meminfo", return_value=None), \
                mock.patch.object(platform_ops, "_read_proc_uptime", return_value=None), \
                mock.patch.object(platform_ops.os, "getloadavg",
                                  return_value=(0.5, 0.4, 0.3), create=True), \
                mock.patch.object(platform_ops.os, "cpu_count", return_value=4), \
                mock.patch.object(platform_ops.shutil, "disk_usage",
                                  side_effect=OSError("boom")):
            info = core.get_system_resources()
        self._assert_schema(info)
        self.assertEqual(info["source"], "stdlib")
        self.assertEqual(info["cpu_pct"], 12.5)  # 0.5 / 4 * 100
        self.assertIsNone(info["disk_pct"])
        self.assertIsNone(info["disk_total_gb"])

    def test_proc_readers_handle_missing_files(self):
        with mock.patch("builtins.open", side_effect=OSError("missing")):
            self.assertIsNone(platform_ops._read_proc_stat_cpu_pct(sample_gap=0))
            self.assertIsNone(platform_ops._read_proc_meminfo())
            self.assertIsNone(platform_ops._read_proc_uptime())


# ---------------------------------------------------------------------------
# nexus_sys_layout / 클릭 히트박스
# ---------------------------------------------------------------------------
class NexusSysLayoutTest(unittest.TestCase):
    SIZES = [(36, 12), (60, 18), (71, 24), (72, 24), (78, 24), (100, 30),
             (132, 43), (200, 60)]

    def test_wide_and_narrow_modes(self):
        self.assertEqual(tui.nexus_sys_layout(78, 24)["mode"], "wide")
        self.assertEqual(tui.nexus_sys_layout(72, 24)["mode"], "wide")
        self.assertEqual(tui.nexus_sys_layout(71, 24)["mode"], "narrow")
        self.assertEqual(tui.nexus_sys_layout(60, 18)["mode"], "narrow")
        self.assertEqual(tui.nexus_sys_layout(36, 12)["mode"], "narrow")

    def test_no_overflow_for_every_size_state(self):
        for w, h in self.SIZES:
            for minimized in (False, True):
                for sys_minimized in (False, True):
                    with self.subTest(w=w, h=h, minimized=minimized, sys_minimized=sys_minimized):
                        lay = tui.nexus_sys_layout(w, h, minimized, sys_minimized)
                        chat = tui.nexus_chat_layout(w, h, minimized)
                        self.assertGreaterEqual(lay["row"], 0)
                        self.assertGreaterEqual(lay["col"], 0)
                        self.assertGreaterEqual(lay["w"], tui.NEXUS_SYS_MIN_BOX_W)
                        self.assertGreaterEqual(lay["h"], 1)
                        self.assertLessEqual(lay["row"] + lay["h"], lay["vui_h"])
                        self.assertLessEqual(lay["col"] + lay["w"], lay["width"])
                        self.assertEqual(lay["button_row"], lay["row"])
                        self.assertEqual(lay["button_col"] + lay["button_w"] + 2,
                                         lay["col"] + lay["w"])
                        self.assertGreaterEqual(lay["button_col"], lay["col"])
                        self.assertEqual(lay["vui_h"], chat["vui_h"])
                        label = "[□]" if sys_minimized else "[_]"
                        self.assertEqual(lay["button_label"], label)
                        self.assertEqual(lay["action"],
                                         "restore" if sys_minimized else "minimize")
                        if sys_minimized:
                            self.assertEqual(lay["h"], 1)

    def test_wide_box_stays_right_of_vui_orb(self):
        for w, h in self.SIZES:
            lay = tui.nexus_sys_layout(w, h)
            if lay["mode"] != "wide":
                continue
            orb_right = tui._orb_free_right_col(w, max(tui.MIN_TERM_H, lay["vui_h"]))
            with self.subTest(w=w, h=h):
                self.assertEqual(lay["col"], w - lay["w"])
                self.assertGreaterEqual(lay["col"], orb_right)
                self.assertLessEqual(lay["w"], tui.NEXUS_SYS_WIDE_BOX_W)

    def test_narrow_bar_sits_directly_above_chat_panel(self):
        for w, h in ((60, 18), (71, 24), (36, 12)):
            for minimized in (False, True):
                lay = tui.nexus_sys_layout(w, h, minimized)
                chat = tui.nexus_chat_layout(w, h, minimized)
                self.assertEqual(lay["mode"], "narrow")
                self.assertEqual(lay["row"], chat["vui_h"] - 1)
                self.assertEqual(lay["col"], 0)
                self.assertEqual(lay["w"], w)
                self.assertEqual(lay["h"], 1)

    def test_click_hitbox_only_on_button_cells(self):
        for w, h in ((78, 24), (60, 18)):
            for sys_minimized in (False, True):
                lay = tui.nexus_sys_layout(w, h, False, sys_minimized)
                row1 = lay["button_row"] + 1
                for c in range(lay["button_col"], lay["button_col"] + lay["button_w"]):
                    self.assertEqual(
                        tui.nexus_sys_click_action(c + 1, row1, w, h, False, sys_minimized),
                        lay["action"])
                self.assertIsNone(tui.nexus_sys_click_action(
                    lay["button_col"], row1, w, h, False, sys_minimized))
                self.assertIsNone(tui.nexus_sys_click_action(
                    lay["button_col"] + lay["button_w"] + 1, row1, w, h, False, sys_minimized))
                self.assertIsNone(tui.nexus_sys_click_action(
                    lay["button_col"] + 1, row1 + 1, w, h, False, sys_minimized))

    def test_layout_wide_collapsed_stays_collapsed_one_line(self):
        lay = tui.nexus_sys_layout(100, 30, sys_minimized=True)
        self.assertEqual(lay["mode"], "wide")
        self.assertEqual(lay["h"], 1)
        self.assertEqual(lay["button_label"], "[□]")


# ---------------------------------------------------------------------------
# render_nexus_frame
# ---------------------------------------------------------------------------
class RenderNexusSysTest(unittest.TestCase):
    def _frame(self, w=78, h=24, **kw):
        kw.setdefault("chat_log", ["hello"])
        kw.setdefault("chat_input", "ab")
        return tui.render_nexus_frame(width=w, height=h, color=False, **kw)

    def test_renders_cpu_ram_disk_uptime_and_title(self):
        frame = self._frame(sys_info=SAMPLE)
        lines = plain(frame).split("\n")
        self.assertEqual(len(lines), 24)
        lay = tui.nexus_sys_layout(78, 24)
        box = [lines[r][lay["col"]:lay["col"] + lay["w"]]
               for r in range(lay["row"], lay["row"] + lay["h"])]
        text = "\n".join(box)
        self.assertIn("SYS", box[0])
        self.assertIn("[_]", box[0])
        self.assertIn("CPU", text)
        self.assertIn("RAM", text)
        self.assertIn("DISK", text)
        self.assertIn("42%", text)
        self.assertIn("71%", text)
        self.assertIn("38%", text)
        self.assertIn("UP", text)
        self.assertIn("3d 04h", text)
        self.assertIn("█", text)
        self.assertIn("░", text)
        self.assertTrue(box[-1].startswith("└") and box[-1].endswith("┘"))
        for ln in lines:
            self.assertLessEqual(tui._disp_width(ln), 78)
        # 모든 박스 줄의 표시 폭은 레이아웃 폭과 정확히 같다
        for row in box:
            self.assertEqual(tui._disp_width(row), lay["w"])

    def test_wide_detail_full_on_tall_wide_screen(self):
        frame = self._frame(200, 60, sys_info=SAMPLE)
        text = plain(frame)
        self.assertIn("(11.4/16.0G)", text)
        self.assertIn("(190/500G)", text)

    def test_minimized_is_single_title_line(self):
        full = self._frame(sys_info=SAMPLE, show_rain=False, show_orb=False)
        mini = self._frame(sys_info=SAMPLE, sys_minimized=True, show_rain=False, show_orb=False)
        lay = tui.nexus_sys_layout(78, 24, sys_minimized=True)
        self.assertEqual(lay["h"], 1)
        mini_lines = plain(mini).split("\n")
        row = mini_lines[lay["row"]]
        box = row[lay["col"]:lay["col"] + lay["w"]]
        self.assertIn("SYS", box)
        self.assertIn("[□]", box)
        self.assertNotIn("[_]", box)
        self.assertNotIn("CPU", mini)
        self.assertNotIn("RAM", mini)
        self.assertNotIn("DISK", mini)
        # 접혀도 프레임 높이와 나머지 레이아웃(채팅창)은 그대로다
        self.assertEqual(len(plain(full).split("\n")), 24)
        self.assertEqual(len(mini_lines), 24)
        chat_row = tui.nexus_chat_layout(78, 24)["button_row"]
        self.assertEqual(plain(full).split("\n")[chat_row],
                         plain(mini).split("\n")[chat_row])

    def test_narrow_screen_shows_compact_bar_above_chat(self):
        frame = self._frame(60, 18, sys_info=SAMPLE)
        lines = plain(frame).split("\n")
        chat = tui.nexus_chat_layout(60, 18)
        bar = lines[chat["vui_h"] - 1]
        self.assertIn("SYS", bar)
        self.assertIn("CPU", bar)
        self.assertIn("42%", bar)
        self.assertIn("RAM", bar)
        self.assertIn("DISK", bar)
        self.assertIn("[_]", bar)
        self.assertEqual(tui._disp_width(bar), 60)
        self.assertEqual(lines[chat["vui_h"]][0], "┌")
        self.assertIn("silent-hub chat", lines[chat["vui_h"]])

    def test_missing_values_render_placeholders(self):
        empty = {"cpu_pct": None, "ram_pct": None, "ram_used_gb": None, "ram_total_gb": None,
                 "disk_pct": None, "disk_used_gb": None, "disk_total_gb": None,
                 "uptime_s": None, "source": "stdlib"}
        frame = self._frame(sys_info=empty)
        text = plain(frame)
        self.assertIn("--%", text)
        self.assertIn("CPU", text)
        self.assertIn("UP", text)
        self.assertIn("--", text)

    def test_colored_render_keeps_widths_for_every_theme(self):
        for theme in core.THEMES:
            for w, h in ((78, 24), (60, 18), (100, 30)):
                frame = tui.render_nexus_frame(
                    width=w, height=h, color=True, chat_log=["hi"], chat_input="x",
                    sys_info=SAMPLE, theme=theme)
                self.assertIn("\x1b[", frame)
                lines = plain(frame).split("\n")
                self.assertEqual(len(lines), h)
                lay = tui.nexus_sys_layout(w, h)
                for ln in lines:
                    self.assertLessEqual(tui._disp_width(ln), w)
                for r in range(lay["row"], lay["row"] + lay["h"]):
                    seg = lines[r][lay["col"]:lay["col"] + lay["w"]]
                    self.assertEqual(tui._disp_width(seg), lay["w"], (theme, w, h, r))

    def test_sys_info_none_keeps_legacy_frame_unchanged(self):
        base = tui.render_nexus_frame(width=78, height=24, color=False,
                                      chat_log=["hi"], show_rain=False, show_orb=False)
        same = tui.render_nexus_frame(width=78, height=24, color=False,
                                      chat_log=["hi"], show_rain=False, show_orb=False,
                                      sys_info=None, sys_minimized=False)
        self.assertEqual(base, same)


# ---------------------------------------------------------------------------
# nexus_handle_key: /sys · /리소스 · 클릭
# ---------------------------------------------------------------------------
class NexusSysKeyTest(unittest.TestCase):
    def test_slash_sys_commands_return_sys_command(self):
        for cmd in ("/sys", "/SYS", "/리소스", " /sys ", "  /리소스 "):
            self.assertEqual(tui.nexus_chat_command(cmd), "sys", cmd)
            r = tui.nexus_handle_key("enter", cmd, False, True, 80, 24)
            self.assertEqual(r["command"], "sys", cmd)
            self.assertEqual(r["chat_input"], "", cmd)
            self.assertEqual(r["append"], [], cmd)
            self.assertNotIn("send", r, cmd)
        for other in ("/sysx", "sys", "hello /sys"):
            self.assertIsNone(tui.nexus_chat_command(other), other)

    def test_normal_message_still_sends(self):
        r = tui.nexus_handle_key("enter", "cpu usage?", False, True, 80, 24)
        self.assertIsNone(r["command"])
        self.assertEqual(r["send"], "cpu usage?")
        self.assertEqual(r["append"], ["silent> cpu usage?"])

    def test_click_on_sys_button_toggles_sys_minimized_only(self):
        w, h = 80, 24
        lay = tui.nexus_sys_layout(w, h)
        bx, by = lay["button_col"] + 1, lay["button_row"] + 1
        r = tui.nexus_handle_key("click", "", False, True, w, h, bx, by, False)
        self.assertTrue(r["sys_minimized"])
        self.assertFalse(r["minimized"])
        self.assertTrue(r["focused"])
        self.assertIsNone(r["command"])
        lay_m = tui.nexus_sys_layout(w, h, sys_minimized=True)
        r2 = tui.nexus_handle_key("click", "", False, True, w, h,
                                  lay_m["button_col"] + 1, lay_m["button_row"] + 1, True)
        self.assertFalse(r2["sys_minimized"])
        self.assertFalse(r2["minimized"])

    def test_chat_button_click_and_state_unchanged_when_not_on_sys_button(self):
        w, h = 80, 24
        chat = tui.nexus_chat_layout(w, h)
        r = tui.nexus_handle_key("click", "", False, True, w, h,
                                 chat["button_col"] + 1, chat["button_row"] + 1, False)
        self.assertTrue(r["minimized"])
        self.assertFalse(r["sys_minimized"])

    def test_tui_wiring_uses_background_poll_and_toggles(self):
        src = (ROOT / "tui.py").read_text(encoding="utf-8")
        self.assertIn("nexus_sys_minimized = False", src)
        self.assertIn("nexus_sys_minimized = not nexus_sys_minimized", src)
        self.assertIn('r["command"] == "sys"', src)
        self.assertIn("core.get_system_resources(base_dir)", src)
        self.assertIn("NEXUS_SYS_POLL_SECONDS", src)
        self.assertIn("sys_info=sys_info, sys_minimized=nexus_sys_minimized", src)
        self.assertIn("threading.Thread(target=work, daemon=True).start()", src)
        # 매 프레임 조회 금지: 렌더 호출부는 캐시(sys_cache)만 읽는다
        idx = src.index("sys_info=sys_info, sys_minimized=nexus_sys_minimized")
        window = src[max(0, idx - 900):idx]
        self.assertIn("sys_cache", window)
        self.assertNotIn("get_system_resources", window)


# ---------------------------------------------------------------------------
# 웹 패리티: /api/resources · /api/frame · page.html · README
# ---------------------------------------------------------------------------
class SysPanelApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        tmp_dir = Path(self.tmp.name)
        config = tmp_dir / "tray-config.json"
        config.write_text(json.dumps({"services": []}), encoding="utf-8")
        handler = monitor_server.make_handler(
            str(config), TOKEN, str(tmp_dir / "monitor-auth.json"), 0)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)
        host, port = self.httpd.server_address[:2]
        self.base = "http://%s:%d" % (host, port)
        # 캐시 스냅샷을 채워 둔다(렌더는 캐시만 읽는다)
        tui_page.refresh_sys_snapshot(str(ROOT))

    def _stop_server(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    def _get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_api_resources_returns_single_source_schema(self):
        status, data = self._get("/api/resources")
        self.assertEqual(status, 200)
        self.assertEqual(set(data.keys()), set(core.SYSTEM_RESOURCE_KEYS))
        self.assertIn(data["source"], ("psutil", "proc", "stdlib"))
        for key in ("cpu_pct", "ram_pct", "disk_pct"):
            if data[key] is not None:
                self.assertGreaterEqual(data[key], 0.0)
                self.assertLessEqual(data[key], 100.0)

    def test_api_resources_requires_read_allowed_and_uses_tui_page(self):
        server = (ROOT / "monitor-server.py").read_text(encoding="utf-8")
        idx = server.index('parsed.path == "/api/resources"')
        block = server[idx:idx + 500]
        self.assertIn("self.read_allowed(query)", block)
        self.assertIn("tui_page.sys_payload(", block)
        page_src = (ROOT / "web" / "tui_page.py").read_text(encoding="utf-8")
        self.assertIn("core.get_system_resources(", page_src)
        # 서버가 리소스 계산을 다시 구현하지 않는다
        self.assertNotIn("psutil", server)
        self.assertNotIn("/proc/stat", server)
        # 구현 정본은 platform_ops.py 한 곳이고 core는 재노출만 한다
        core_src = (ROOT / "core.py").read_text(encoding="utf-8")
        self.assertIn("get_system_resources = platform_ops.get_system_resources", core_src)
        self.assertNotIn("def get_system_resources", core_src)
        self.assertIn("def get_system_resources", platform_ops.__file__ and
                      (ROOT / "platform_ops.py").read_text(encoding="utf-8"))

    def test_api_frame_nexus_includes_sys_panel_and_button_geometry(self):
        status, data = self._get("/api/frame?view=nexus&w=78&h=24&state=IDLE&orb=1&rain=1")
        self.assertEqual(status, 200)
        self.assertIn("sys_btn", data)
        btn = data["sys_btn"]
        lay = tui.nexus_sys_layout(78, 24)
        self.assertEqual(btn["row"], lay["button_row"])
        self.assertEqual(btn["col"], lay["button_col"])
        self.assertEqual(btn["w"], lay["button_w"])
        self.assertEqual(btn["mode"], "wide")
        text = plain(data["ansi"])
        self.assertIn("SYS", text)
        self.assertIn("CPU", text)
        self.assertIn("[_]", text)
        # 접힌 상태(sysmin=1)면 제목줄 [□]만 남고 sys_btn.action이 restore가 된다
        status, mini = self._get(
            "/api/frame?view=nexus&w=78&h=24&state=IDLE&orb=0&rain=0&sysmin=1")
        self.assertEqual(status, 200)
        self.assertEqual(mini["sys_btn"]["action"], "restore")
        self.assertIn("[□]", plain(mini["ansi"]))
        self.assertNotIn("CPU", plain(mini["ansi"]))

    def test_tui_page_render_reads_cached_snapshot_not_core_per_frame(self):
        with mock.patch.object(core, "get_system_resources",
                               side_effect=AssertionError("must not query per frame")):
            ansi = tui_page.render("nexus", 0, 78, 24, "IDLE")
            mini = tui_page.render("nexus", 0, 78, 24, "IDLE", sys_minimized=True)
        self.assertIn("SYS", plain(ansi))
        self.assertIn("CPU", plain(ansi))
        self.assertIn("[□]", plain(mini))

    def test_tui_page_sys_button_matches_layout(self):
        btn = tui_page.nexus_sys_button(78, 24, minimized=False, sys_minimized=False)
        lay = tui.nexus_sys_layout(78, 24)
        self.assertEqual(btn["row"], lay["button_row"])
        self.assertEqual(btn["col"], lay["button_col"])
        self.assertEqual(btn["box_w"], lay["w"])
        self.assertEqual(btn["mode"], lay["mode"])

    def test_page_html_wires_sys_slash_click_and_query(self):
        page = tui_page.build_page_source()
        for needle in ("'/sys'", "'/리소스'", "sysmin", "sys_btn", "nexusSysMin",
                       "nexusSysBtn", "nexusSysHit", "toggleNexusSys"):
            self.assertIn(needle, page)
        # 채팅 [_] 토글과 같은 자리에서 SYS 버튼 클릭을 먼저 확인한다
        click_block = page[page.index("el === scr && view === 'nexus'"):]
        click_block = click_block[:click_block.index("nexusInChat(e)")]
        self.assertIn("nexusSysHit(e)", click_block)
        self.assertLess(click_block.index("nexusSysHit(e)"), click_block.index("nexusHit(e)"))

    def test_readme_documents_sys_panel(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for needle in ("SYS", "CPU", "RAM", "DISK", "/sys", "/리소스",
                       "/api/resources", "[_]", "[□]", "psutil"):
            self.assertIn(needle, readme)
        self.assertIn("get_system_resources", readme)


if __name__ == "__main__":
    unittest.main()
