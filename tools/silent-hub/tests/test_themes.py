"""TUI·웹·CLI 공통 테마(crt-green·ega·codec) 단위 테스트.

- core.THEMES / THEME_NAMES / EGA 16색 엄격 검증 / get·set·palette 헬퍼
- tui 렌더 4종(스크린세이버·넥서스·모니터·음성)의 테마별 ANSI 색상 차이와 codec 무전 바이브
- /theme 슬래시 명령 해석
- CLI theme / theme-set, monitor-server GET·POST /api/theme, /api/frame?theme=
- web/page.html themeSel 과 tui_page.page_html 주입값
"""
import importlib.util
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import cli  # noqa: E402
import core  # noqa: E402
import tui  # noqa: E402
from page_source import page_source  # noqa: E402
import web.tui_page as tui_page  # noqa: E402

spec = importlib.util.spec_from_file_location("monitor_server", HERE / "monitor-server.py")
monitor_server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor_server)

TOKEN = "test-theme-token"

EGA_16 = {
    (0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170),
    (170, 0, 0), (170, 0, 170), (170, 85, 0), (170, 170, 170),
    (85, 85, 85), (85, 85, 255), (85, 255, 85), (85, 255, 255),
    (255, 85, 85), (255, 85, 255), (255, 255, 85), (255, 255, 255),
}

REQUIRED_ROLES = (
    "bg", "border", "border_bright", "accent", "ok", "warn", "off", "down",
    "text", "text_dim", "text_bright", "top_bg", "sel_bg", "sel_fg",
    "key_bg", "key_fg", "label_bg", "label_fg", "subtitle", "message",
    "orb_core", "orb_body", "orb_body_idle", "orb_ring", "orb_ring_idle",
    "orb_shades", "orb_shades_idle", "rain_head", "rain_body", "rain_tail",
    "sil_eye", "sil_body", "clock", "hint",
    "voice_states", "voice_header", "voice_sub", "voice_footer",
)


def collect_rgb(node, out):
    """팔레트에서 RGB 튜플/리스트만 재귀 수집한다 (메타 문자열은 건너뛴다)."""
    if isinstance(node, tuple) and len(node) == 3 and all(isinstance(v, int) for v in node):
        out.append(tuple(node))
    elif isinstance(node, list):
        if node and all(isinstance(v, int) for v in node):
            out.append(tuple(node))
        else:
            for item in node:
                collect_rgb(item, out)
    elif isinstance(node, dict):
        for value in node.values():
            collect_rgb(value, out)
    return out


def ansi_codes(frame):
    return set(tui.ANSI_RE.findall(frame))


def write_theme_config(path: Path, theme=None) -> None:
    cfg = {
        "appName": "silent-hub",
        "services": [],
        "tui": {"keybindings": {"prevView": "left", "nextView": "right"}},
    }
    if theme is not None:
        cfg["tui"]["theme"] = theme
    path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def sample_status():
    return {
        "services": [
            {"name": "svc-ok", "alive": True, "port": 8000, "portOk": True,
             "taskState": "Running", "expectedOff": False, "pending": False},
            {"name": "svc-warn", "alive": True, "port": 8001, "portOk": False,
             "taskState": "Running", "expectedOff": False, "pending": False},
            {"name": "svc-pending", "alive": False, "port": 0, "portOk": False,
             "taskState": "", "expectedOff": False, "pending": True},
            {"name": "svc-down", "alive": False, "port": 0, "portOk": False,
             "taskState": "", "expectedOff": False, "pending": False},
            {"name": "svc-off", "alive": False, "port": 0, "portOk": False,
             "taskState": "", "expectedOff": True, "pending": False},
        ],
        "ssh": {"state": "fresh", "ageSeconds": 10},
        "version": {"label": "v1"},
        "appName": "silent-hub",
    }


class ThemeRegistryTest(unittest.TestCase):
    def test_theme_names_and_default(self):
        self.assertEqual(core.THEME_NAMES, ("crt-green", "ega", "codec"))
        self.assertEqual(tuple(core.THEMES.keys()), core.THEME_NAMES)
        self.assertEqual(core.DEFAULT_TUI_THEME, "crt-green")

    def test_every_theme_has_all_roles_with_valid_rgb(self):
        for name, pal in core.THEMES.items():
            for role in REQUIRED_ROLES:
                self.assertIn(role, pal, f"{name} missing role {role}")
            rgbs = collect_rgb(pal, [])
            self.assertTrue(rgbs, name)
            for rgb in rgbs:
                self.assertEqual(len(rgb), 3, f"{name} bad rgb {rgb}")
                for v in rgb:
                    self.assertTrue(0 <= v <= 255, f"{name} out of range {rgb}")
            shades = pal["orb_shades"]
            self.assertEqual(len(shades), 5, f"{name} orb_shades")
            self.assertEqual(len(pal["orb_shades_idle"]), 5, f"{name} orb_shades_idle")
            self.assertEqual(len(pal["banner"]), 4, f"{name} banner")
            for state in ("LISTENING", "IDLE", "default"):
                self.assertIn(state, pal["voice_states"], f"{name} voice_states {state}")
                for key in ("core", "mid", "ring", "dot"):
                    self.assertIn(key, pal["voice_states"][state])

    def test_ega_palette_is_strictly_ibm_ega_16(self):
        self.assertEqual(set(core.EGA_16), EGA_16)
        self.assertEqual(len(core.EGA_16), 16)
        rgbs = collect_rgb(core.THEMES["ega"], [])
        self.assertTrue(rgbs)
        outside = sorted({rgb for rgb in rgbs if rgb not in EGA_16})
        self.assertEqual(outside, [], f"non-EGA colors in ega palette: {outside}")
        # 16색 중 실제로 충분히 쓴다 (단색 테마가 아님)
        self.assertGreaterEqual(len(set(rgbs)), 8)

    def test_crt_green_preserves_legacy_palette(self):
        pal = core.THEMES["crt-green"]
        self.assertEqual(pal["orb_core"], (240, 255, 240))
        self.assertEqual(pal["rain_head"], (72, 138, 88))
        self.assertEqual(pal["rain_body"], (22, 92, 44))
        self.assertEqual(pal["rain_tail"], (9, 48, 22))
        self.assertEqual(pal["clock"], (165, 255, 190))
        self.assertEqual(pal["hint"], (120, 245, 155))
        self.assertEqual(pal["border"], (35, 133, 64))
        self.assertEqual(pal["ok"], (94, 229, 148))
        self.assertEqual(pal["warn"], (255, 196, 92))
        self.assertEqual(pal["down"], (255, 104, 107))
        self.assertEqual(pal["voice_header"], (255, 78, 60))
        # 하위 호환 별칭도 같은 정본을 본다
        self.assertIs(tui.SS_COLORS, core.THEMES["crt-green"])
        self.assertIs(tui.VOICE_PALETTES, core.THEMES["crt-green"]["voice_states"])

    def test_codec_palette_matches_requested_tones(self):
        pal = core.THEMES["codec"]
        self.assertEqual(pal["ok"], (90, 242, 176))
        self.assertEqual(pal["warn"], (245, 200, 75))
        self.assertEqual(pal["down"], (235, 72, 72))
        self.assertEqual(pal["clock"], (185, 255, 232))
        for tone in ((5, 19, 19), (12, 42, 42), (22, 68, 66)):
            self.assertIn(tone, collect_rgb(pal, []))
        for tone in ((90, 242, 176), (42, 176, 138), (170, 255, 224)):
            self.assertIn(tone, collect_rgb(pal, []))
        for tone in ((140, 255, 230), (40, 210, 175), (18, 120, 108)):
            self.assertIn(tone, collect_rgb(pal, []))
        self.assertEqual(pal["label"], "CODEC")
        self.assertEqual(pal["freq"], "140.85")
        self.assertEqual(pal["prefix"], "TX")
        self.assertEqual(pal["bannerStyle"], "codec")
        self.assertIn("140.85", pal["headerTag"])
        # 다른 테마에는 무전 태그가 없다
        self.assertNotIn("headerTag", core.THEMES["crt-green"])
        self.assertNotIn("headerTag", core.THEMES["ega"])
        # 상표·캐릭터 이름은 쓰지 않는다
        blob = json.dumps(core.THEMES["codec"], ensure_ascii=False).lower()
        for banned in ("metal gear", "foxhound", "snake", "solid"):
            self.assertNotIn(banned, blob)
        page = page_source().lower()
        for banned in ("metal gear", "foxhound", "snake"):
            self.assertNotIn(banned, page)


class ThemeConfigHelpersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "tray-config.json"

    def test_get_defaults_when_missing_or_invalid(self):
        # 파일 없음
        self.assertEqual(core.get_tui_theme(config_path=str(self.dir / "absent.json")), "crt-green")
        # tui.theme 없음
        write_theme_config(self.config)
        self.assertEqual(core.get_tui_theme(config_path=str(self.config)), "crt-green")
        # 잘못된 값
        for bad in ("nope", "", 123, None, ["ega"]):
            write_theme_config(self.config, bad)
            self.assertEqual(core.get_tui_theme(config_path=str(self.config)), "crt-green", repr(bad))
        # base_dir 해석
        write_theme_config(self.config, "codec")
        self.assertEqual(core.get_tui_theme(base_dir=str(self.dir)), "codec")

    def test_set_persists_and_keeps_other_keys(self):
        write_theme_config(self.config)
        self.assertEqual(core.set_tui_theme("ega", config_path=str(self.config)), "ega")
        self.assertEqual(core.get_tui_theme(config_path=str(self.config)), "ega")
        # 설정 변경은 추적 설정이 아니라 tmp/tui-state.json에 남는다(자동 pull dirty 방지)
        state = json.loads((self.dir / "tmp" / "tui-state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["theme"], "ega")
        raw = json.loads(self.config.read_text(encoding="utf-8"))
        self.assertNotIn("theme", raw["tui"])
        self.assertEqual(raw["tui"]["keybindings"], {"prevView": "left", "nextView": "right"})
        self.assertEqual(raw["appName"], "silent-hub")
        # 대소문자·공백 정규화
        self.assertEqual(core.set_tui_theme("  CODEC ", config_path=str(self.config)), "codec")
        self.assertEqual(core.get_tui_theme(config_path=str(self.config)), "codec")
        # base_dir 로도 저장
        self.assertEqual(core.set_tui_theme("crt-green", base_dir=str(self.dir)), "crt-green")
        self.assertEqual(core.get_tui_theme(config_path=str(self.config)), "crt-green")

    def test_set_invalid_raises_and_leaves_config_untouched(self):
        write_theme_config(self.config, "ega")
        before = self.config.read_text(encoding="utf-8")
        for bad in ("bogus", "", None, "metalgear"):
            with self.assertRaises(ValueError):
                core.set_tui_theme(bad, config_path=str(self.config))
        self.assertEqual(self.config.read_text(encoding="utf-8"), before)
        self.assertFalse((self.dir / "tmp" / "tui-state.json").exists())
        self.assertEqual(core.get_tui_theme(config_path=str(self.config)), "ega")

    def test_get_theme_palette_resolution(self):
        write_theme_config(self.config, "codec")
        self.assertIs(core.get_theme_palette(config_path=str(self.config)), core.THEMES["codec"])
        self.assertIs(core.get_theme_palette("ega"), core.THEMES["ega"])
        self.assertIs(core.get_theme_palette("unknown"), core.THEMES["crt-green"])
        pal = {"marker": True}
        self.assertIs(core.get_theme_palette(pal), pal)

    def test_repo_config_has_valid_theme(self):
        repo_cfg = json.loads((HERE / "tray-config.json").read_text(encoding="utf-8-sig"))
        self.assertIn(repo_cfg["tui"]["theme"], core.THEME_NAMES)
        self.assertIn("keybindings", repo_cfg["tui"])


class ThemeRenderTest(unittest.TestCase):
    def test_every_renderer_accepts_theme_and_differs(self):
        status = sample_status()
        frames = {}
        for name in core.THEME_NAMES:
            frames[name] = {
                "ss": tui.render_screensaver_frame(width=90, height=24, frame_no=17, color=True,
                                                   voice_state="PROCESSING", theme=name),
                "nexus": tui.render_nexus_frame(width=90, height=24, frame_no=5, color=True,
                                                chat_log=["hi"], chat_input="ab", theme=name),
                "main": tui.render_frame(status, selected=0, color=True, max_width=100,
                                         max_height=32, theme=name),
                "voice": tui.render_voice_frame(width=80, height=24, frame_no=3, state="PROCESSING",
                                                color=True, theme=name),
            }
        for view in ("ss", "nexus", "main", "voice"):
            self.assertNotEqual(ansi_codes(frames["crt-green"][view]),
                                ansi_codes(frames["ega"][view]), view)
            self.assertNotEqual(ansi_codes(frames["crt-green"][view]),
                                ansi_codes(frames["codec"][view]), view)
            self.assertNotEqual(ansi_codes(frames["ega"][view]),
                                ansi_codes(frames["codec"][view]), view)

    def test_ega_frames_only_use_ega_colors(self):
        status = sample_status()
        ega = core.THEMES["ega"]
        # 배지·테두리 등 ega가 그릴 수 있는 색 집합
        allowed = {tuple(rgb) for rgb in collect_rgb(ega, [])}
        frames = [
            tui.render_screensaver_frame(width=90, height=24, frame_no=17, color=True, theme="ega"),
            tui.render_nexus_frame(width=90, height=24, frame_no=5, color=True, chat_log=["hi"], theme="ega"),
            tui.render_frame(status, selected=0, message="m", update_info={"update_available": True},
                             color=True, max_width=100, max_height=32, theme="ega", ime_lang="한"),
            tui.render_voice_frame(width=80, height=24, frame_no=3, state="LISTENING", color=True, theme="ega"),
        ]
        seen = set()
        for frame in frames:
            for code in ansi_codes(frame):
                parts = code.replace("\x1b[", "").replace("m", "").split(";")
                for i, val in enumerate(parts):
                    if val in ("38", "48") and i + 4 < len(parts) + 0 and parts[i + 1] == "2":
                        seen.add(tuple(int(x) for x in parts[i + 2:i + 5]))
        self.assertTrue(seen)
        self.assertTrue(seen <= allowed, sorted(seen - allowed))

    def test_ega_main_frame_shows_requested_status_badge_colors(self):
        status = sample_status()
        frame = tui.render_frame(status, selected=0, color=True, max_width=100,
                                 max_height=32, theme="ega")
        self.assertIn("38;2;85;255;85", frame)    # OK / WARN green (ega)
        self.assertIn("38;2;255;255;85", frame)   # WARN / pending yellow
        self.assertIn("38;2;255;85;85", frame)    # DOWN red
        self.assertIn("38;2;170;170;170", frame)  # OFF light gray
        self.assertIn("48;2;0;0;170;", frame)     # top bar / selection blue bg

    def test_codec_frames_carry_radio_frequency_vibe_only_for_codec(self):
        status = sample_status()
        for theme in ("crt-green", "ega"):
            ss = tui.render_screensaver_frame(width=100, height=24, frame_no=3, color=True, theme=theme)
            plain = tui.ANSI_RE.sub("", ss)
            self.assertNotIn("140.85", plain, theme)
            self.assertNotIn("PTT", plain, theme)
            nexus = tui.ANSI_RE.sub("", tui.render_nexus_frame(width=100, height=24, frame_no=3,
                                                              color=True, theme=theme))
            self.assertNotIn("140.85", nexus, theme)
            main = tui.ANSI_RE.sub("", tui.render_frame(status, color=True, max_width=110,
                                                        max_height=30, theme=theme))
            self.assertNotIn("140.85", main, theme)
        codec = tui.render_screensaver_frame(width=100, height=24, frame_no=3, color=True, theme="codec")
        plain = tui.ANSI_RE.sub("", codec)
        self.assertIn("140.85 · PTT", plain.splitlines()[0])
        self.assertIn("● PROCESSING", plain.splitlines()[0])
        nexus = tui.render_nexus_frame(width=100, height=24, frame_no=3, color=True, theme="codec")
        self.assertIn("140.85 · PTT", tui.ANSI_RE.sub("", nexus))
        main = tui.render_frame(status, color=True, max_width=110, max_height=30, theme="codec")
        self.assertIn("140.85 · PTT", tui.ANSI_RE.sub("", main))
        # codec 고유 색(민트 인광)이 실제로 나온다
        self.assertIn("38;2;90;242;176", codec)
        self.assertIn("38;2;185;255;232", codec)

    def test_codec_main_frame_status_badge_colors(self):
        status = sample_status()
        frame = tui.render_frame(status, selected=0, color=True, max_width=100,
                                 max_height=32, theme="codec", ime_lang="한")
        self.assertIn("38;2;90;242;176", frame)   # OK mint
        self.assertIn("38;2;245;200;75", frame)   # WARN amber / [한]
        self.assertIn("38;2;235;72;72", frame)    # DOWN alert red

    def test_theme_none_keeps_legacy_default(self):
        a = tui.render_screensaver_frame(width=80, height=24, frame_no=9, color=True)
        b = tui.render_screensaver_frame(width=80, height=24, frame_no=9, color=True, theme="crt-green")
        self.assertEqual(a, b)
        n_a = tui.render_nexus_frame(width=80, height=24, frame_no=9, color=True)
        n_b = tui.render_nexus_frame(width=80, height=24, frame_no=9, color=True, theme="crt-green")
        self.assertEqual(n_a, n_b)
        status = sample_status()
        self.assertEqual(
            tui.render_frame(status, color=True, max_width=90, max_height=30),
            tui.render_frame(status, color=True, max_width=90, max_height=30, theme="crt-green"))

    def test_theme_render_keeps_layout_widths(self):
        for theme in core.THEME_NAMES:
            frame = tui.render_nexus_frame(width=90, height=24, frame_no=5, color=True,
                                           chat_log=["hi"], chat_input="ab", theme=theme)
            lines = tui.ANSI_RE.sub("", frame).split("\n")
            self.assertEqual(len(lines), 24, theme)
            self.assertEqual(tui._disp_width(lines[19]), 90, theme)


class ThemeSlashCommandTest(unittest.TestCase):
    def test_theme_command_parsing(self):
        self.assertEqual(tui.nexus_chat_command("/theme"), "theme")
        self.assertEqual(tui.nexus_chat_command("/theme ega"), "theme")
        self.assertEqual(tui.nexus_chat_command("  /THEME   Codec "), "theme")
        self.assertEqual(tui.nexus_chat_command("/테마 ega"), "theme")
        self.assertIsNone(tui.nexus_chat_command("/themes"))
        self.assertEqual(tui.nexus_theme_command("/theme"), ("list", None))
        self.assertEqual(tui.nexus_theme_command("/theme ega"), ("set", "ega"))
        self.assertEqual(tui.nexus_theme_command("/theme CODEC"), ("set", "codec"))
        self.assertIsNone(tui.nexus_theme_command("/monitor"))

    def test_enter_on_theme_command_sets_command_without_sending(self):
        r = tui.nexus_handle_key("enter", "/theme ega", False, True, 80, 24)
        self.assertEqual(r["command"], "theme")
        self.assertEqual(r["theme_action"], "set")
        self.assertEqual(r["theme"], "ega")
        self.assertEqual(r["chat_input"], "")
        self.assertNotIn("send", r)
        r = tui.nexus_handle_key("enter", "/theme", False, True, 80, 24)
        self.assertEqual(r["command"], "theme")
        self.assertEqual(r["theme_action"], "list")

    def test_theme_command_switches_and_persists_via_core(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "tray-config.json"
            write_theme_config(cfg)
            active = core.get_tui_theme(config_path=str(cfg))
            self.assertEqual(active, "crt-green")
            for target in ("ega", "codec", "crt-green"):
                r = tui.nexus_handle_key("enter", f"/theme {target}", False, True, 80, 24)
                action, arg = r["theme_action"], r["theme"]
                self.assertEqual(action, "set")
                if arg in core.THEMES:
                    active = core.set_tui_theme(arg, config_path=str(cfg))
                self.assertEqual(active, target)
                self.assertEqual(core.get_tui_theme(config_path=str(cfg)), target)


    def test_run_tui_loop_switches_theme_at_runtime_and_persists(self):
        # run_tui 루프에서 채팅 슬래시 명령이 실제로 테마를 바꾸고 저장·재렌더하는지 확인
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "tray-config.json"
            write_theme_config(cfg, "crt-green")
            keys = list("/theme ega") + ["enter"] + [""] * 8
            keys += list("/theme nope") + ["enter"] + [""] * 8
            keys += list("/theme") + ["enter"] + [""] * 8
            keys += list("/theme codec") + ["enter"] + [""] * 8
            keys += ["esc"] * 10 + [""] * 200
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
            seen_themes = []
            real_set = core.set_tui_theme

            def spy_set(theme, *a, **kw):
                res = real_set(theme, *a, **kw)
                seen_themes.append(res)
                return res

            with mock.patch.object(tui, "_read_key", side_effect=lambda timeout=0.0: next(it, "")), \
                    mock.patch.object(core, "build_status", return_value=status_stub), \
                    mock.patch.object(core, "check_update", return_value=upd_stub), \
                    mock.patch.object(core, "read_voice_state", return_value="IDLE"), \
                    mock.patch.object(tui, "_detect_ime_lang", return_value="EN"), \
                    mock.patch.object(tui.shutil, "get_terminal_size",
                                      return_value=os.terminal_size((90, 28))), \
                    mock.patch.object(core, "set_tui_theme", side_effect=spy_set), \
                    mock.patch.object(sys, "stdout", FakeOut()), \
                    mock.patch.object(sys, "stdin", io.StringIO()):
                tui.run_tui(str(cfg))
            self.assertEqual(seen_themes, ["ega", "codec"])
            self.assertEqual(core.get_tui_theme(config_path=str(cfg)), "codec")
            out = written.getvalue()
            self.assertIn("테마 전환: ega", out)
            self.assertIn("알 수 없는 테마: nope", out)
            self.assertIn("테마: crt-green, ega, codec", out)
            self.assertIn("테마 전환: codec", out)
            # 실제로 테마 색이 바뀍 나타난다
            self.assertIn("38;2;85;255;255", out)      # ega 밝은 시안
            self.assertIn("38;2;90;242;176", out)      # codec 민트


class ThemeCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = Path(self.tmp.name) / "tray-config.json"
        write_theme_config(self.config)

    def test_theme_json_text(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--config", str(self.config), "theme", "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["theme"], "crt-green")
        self.assertEqual(data["themes"], ["crt-green", "ega", "codec"])
        self.assertIn("palette", data)
        self.assertEqual(data["palette"]["label"], "CRT GREEN")

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--config", str(self.config), "theme"])
        self.assertEqual(rc, 0)
        self.assertIn("tui theme: crt-green", buf.getvalue())
        self.assertIn("crt-green, ega, codec", buf.getvalue())

    def test_theme_set_json_persists(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--config", str(self.config), "--json", "theme-set", "ega"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertTrue(data["ok"])
        self.assertEqual(data["theme"], "ega")
        self.assertEqual(data["themes"], ["crt-green", "ega", "codec"])
        self.assertEqual(core.get_tui_theme(config_path=str(self.config)), "ega")

    def test_theme_set_text_codec(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--config", str(self.config), "theme-set", "codec"])
        self.assertEqual(rc, 0)
        self.assertIn("theme switched: codec", buf.getvalue())
        self.assertEqual(core.get_tui_theme(config_path=str(self.config)), "codec")

    def test_theme_set_invalid_fails_cleanly(self):
        err = io.StringIO()
        with redirect_stderr(err):
            rc = cli.main(["--config", str(self.config), "theme-set", "vaporwave"])
        self.assertEqual(rc, 2)
        self.assertIn("unsupported tui.theme", err.getvalue())
        self.assertEqual(core.get_tui_theme(config_path=str(self.config)), "crt-green")


class ThemeApiAndPageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "tray-config.json"
        write_theme_config(self.config, "crt-green")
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

    def test_get_theme_returns_theme_themes_palette(self):
        status, data = self._request("GET", "/api/theme")
        self.assertEqual(status, 200)
        self.assertEqual(data["theme"], "crt-green")
        self.assertEqual(data["themes"], ["crt-green", "ega", "codec"])
        self.assertEqual(data["palette"]["label"], "CRT GREEN")
        self.assertFalse(data["authenticated"])

    def test_post_theme_requires_auth(self):
        status, data = self._request("POST", "/api/theme", {"theme": "ega"})
        self.assertEqual(status, 401)
        self.assertEqual(data["error"], "unauthorized")
        self.assertEqual(core.get_tui_theme(config_path=str(self.config)), "crt-green")

    def test_post_theme_with_token_persists(self):
        for target in ("ega", "codec", "crt-green"):
            status, data = self._request("POST", "/api/theme?t=" + TOKEN, {"theme": target})
            self.assertEqual(status, 200, target)
            self.assertTrue(data["ok"])
            self.assertEqual(data["theme"], target)
            self.assertEqual(data["themes"], ["crt-green", "ega", "codec"])
            self.assertEqual(core.get_tui_theme(config_path=str(self.config)), target)
            status, info = self._request("GET", "/api/theme?t=" + TOKEN)
            self.assertEqual(info["theme"], target)
            self.assertTrue(info["authenticated"])

    def test_post_theme_invalid_400(self):
        for body in ({"theme": "bogus"}, {}, {"theme": ""}):
            status, data = self._request("POST", "/api/theme?t=" + TOKEN, body)
            self.assertEqual(status, 400, body)
            self.assertIn("unsupported tui.theme", data["error"])
        self.assertEqual(core.get_tui_theme(config_path=str(self.config)), "crt-green")

    def test_frame_uses_configured_theme_and_query_override(self):
        tui_page._status_snapshot = sample_status()
        core.set_tui_theme("ega", config_path=str(self.config))
        orig_snapshot = tui_page._status_snapshot
        self.addCleanup(setattr, tui_page, "_status_snapshot", orig_snapshot)
        # 화면별 ega 대표 색: 스크린세이버·넥서스는 밝은 시안(링·시계), 모니터는 테두리 시안
        markers = {"screensaver": "38;2;85;255;255", "nexus": "38;2;85;255;255", "main": "38;2;0;170;170"}
        for view, marker in markers.items():
            status, data = self._request("GET", f"/api/frame?view={view}&w=90&h=24&frame=3")
            self.assertEqual(status, 200, view)
            self.assertIn(marker, data["ansi"], f"ega cyan missing in {view}")
            self.assertNotIn("140.85", data["ansi"], view)
            self.assertNotIn("38;2;90;242;176", data["ansi"], view)  # codec mint 없음
        # ?theme=codec 오버라이드 — 설정은 ega 그대로
        status, data = self._request("GET", "/api/frame?view=screensaver&w=90&h=24&frame=3&theme=codec")
        self.assertEqual(status, 200)
        self.assertIn("140.85 · PTT", data["ansi"])
        self.assertIn("38;2;90;242;176", data["ansi"])
        self.assertEqual(core.get_tui_theme(config_path=str(self.config)), "ega")
        # 알 수 없는 theme 쿼리는 설정 테마로 폴백
        status, data = self._request("GET", "/api/frame?view=screensaver&w=90&h=24&frame=3&theme=nope")
        self.assertEqual(status, 200)
        self.assertNotIn("140.85", data["ansi"])
        self.assertIn("38;2;85;255;255", data["ansi"])

    def test_page_html_carries_theme_state(self):
        html = tui_page.page_html(8777, str(self.config))
        self.assertIn('id="themeSel"', html)
        self.assertIn('"themeName": "crt-green"', html)
        self.assertIn('"themeNames": ["crt-green", "ega", "codec"]', html)
        self.assertIn("CODEC", html)
        core.set_tui_theme("codec", config_path=str(self.config))
        html = tui_page.page_html(8777, str(self.config))
        self.assertIn('"themeName": "codec"', html)

    def test_page_has_theme_select_and_api_wiring(self):
        page = page_source()
        self.assertIn('id="themeSel"', page)
        self.assertIn("SS.themeNames", page)
        self.assertIn("SS.themeName", page)
        self.assertIn("fetch('/api/theme'", page)
        self.assertIn("themeSel.onchange", page)
        self.assertIn("parts[0] === '/theme'", page)
        self.assertLess(page.index('id="themeSel"'), page.index('id="scr"'))
        # 선택지는 SS.themeNames 로 채우므로 하드코딩 <option> 목록이 없다
        self.assertNotIn('<option value="ega"', page)
        self.assertNotIn('<option value="codec"', page)


if __name__ == "__main__":
    unittest.main()
