# CLI / core separation tests for tools/silent-tray.
import io
import json
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import cli  # noqa: E402
import core  # noqa: E402
import tui  # noqa: E402


class CliCoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.config = self.dir / "tray-config.json"
        self.config.write_text(
            json.dumps({
                "services": [
                    {
                        "name": "Dummy Service",
                        "process": "python",
                        "match": "nonexistent_dummy_match",
                        "port": 0,
                        "task": "DummyTask",
                    }
                ],
                "sshStatus": {"file": "ssh-status.json", "staleSeconds": 180},
            }),
            encoding="utf-8",
        )
        (self.dir / "ssh-status.json").write_text(
            json.dumps({
                "updatedAt": int(time.time()) - 10,
                "devices": [{"name": "desktop", "ok": True, "ms": 42, "error": ""}],
            }),
            encoding="utf-8",
        )

    def test_load_config_and_ssh_status(self):
        services = core.load_config(str(self.config))
        self.assertEqual(len(services), 1)
        self.assertEqual(services[0]["name"], "Dummy Service")
        ssh = core.read_ssh_status(str(self.config), base_dir=str(self.dir))
        self.assertEqual(ssh["state"], "fresh")
        self.assertEqual(ssh["devices"][0]["name"], "desktop")

    def test_cli_status_json(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--config", str(self.config), "--json", "status"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["services"][0]["name"], "Dummy Service")
        self.assertEqual(data["ssh"]["state"], "fresh")

    def test_cli_ssh_text(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--config", str(self.config), "ssh"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("SSH status: fresh", out)
        self.assertIn("desktop", out)

    def test_version_from_git_calver(self):
        info = core.get_version(str(HERE))
        self.assertIn("version", info)
        self.assertIn("label", info)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--json", "version"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["label"], info["label"])

    def test_check_update_detects_different_running_commit(self):
        same = core.check_update(str(HERE), fetch=False, running_commit=core.get_version(str(HERE))["commit"])
        self.assertFalse(same["local_differs"])
        diff = core.check_update(str(HERE), fetch=False, running_commit="0000000")
        self.assertTrue(diff["local_differs"])
        self.assertTrue(diff["update_available"])
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--json", "check-update", "--running-commit", "0000000"])
        self.assertEqual(rc, 0)
        parsed = json.loads(buf.getvalue())
        self.assertTrue(parsed["update_available"])

    def test_tui_render_frame_and_once(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = tui.main(["--config", str(self.config), "--once"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn(core.load_meta(str(self.config))["appName"], out)
        self.assertIn("Dummy Service", out)
        self.assertIn("SSH: fresh", out)
        self.assertIn("[q] Quit", out)

    def test_no_hardcoded_app_name_in_code(self):
        """Regression guard: legacy display title must live only in tray-config.json."""
        legacy_title = "Silent " + "Tray"
        code_files = [
            "core.py",
            "cli.py",
            "tui.py",
            "monitor-server.py",
            "tray-status.ps1",
        ]
        offenders = []
        for rel in code_files:
            text = (HERE / rel).read_text(encoding="utf-8-sig")
            if legacy_title in text:
                offenders.append(rel)
        self.assertEqual(offenders, [], f"Hardcoded '{legacy_title}' found in: {offenders}")

    def test_no_reference_product_names_in_tui(self):
        """Regression guard: avoid naming reference products in tui.py."""
        banned = ["claude" + " code", "open" + "ultron", "mdir" + " iii", "mat" + "rix"]
        text = (HERE / "tui.py").read_text(encoding="utf-8-sig").lower()
        found = [name for name in banned if name in text]
        self.assertEqual(found, [], f"Reference product names found in tui.py: {found}")

    def test_tui_respects_max_width_on_resize(self):
        status = core.build_status(str(self.config), force=True, base_dir=str(self.tmp), include_overview=False)
        for w, h in ((40, 14), (56, 24), (200, 40)):
            frame = tui.render_frame(status, color=False, max_width=w, max_height=h)
            lines = frame.splitlines()
            max_seen = max(tui._disp_width(ln) for ln in lines)
            self.assertLessEqual(max_seen, w, f"Frame line exceeded {w} cells (got {max_seen})")
            self.assertLessEqual(len(lines), h, f"Frame exceeded {h} lines (got {len(lines)})")

    def test_all_views_share_terminal_bounds(self):
        status = core.build_status(str(self.config), force=True, base_dir=str(self.tmp), include_overview=False)
        for w, h in ((20, 8), (300, 80)):
            exp_w, exp_h = tui._clamp_size(w, h)
            self.assertEqual((exp_w, exp_h), (max(w, tui.MIN_TERM_W), max(h, tui.MIN_TERM_H)))  # 상한 없음: 터미널 크기 그대로
            for name, out in (
                ("main", tui.render_frame(status, color=False, max_width=w, max_height=h)),
                ("screensaver", tui.render_screensaver_frame(width=w, height=h, color=False)),
                ("voice", tui.render_voice_frame(width=w, height=h, color=False)),
            ):
                lines = out.splitlines()
                max_seen = max(tui._disp_width(ln) for ln in lines)
                content_w = max(tui._disp_width(ln.strip()) for ln in lines)
                self.assertLessEqual(content_w, exp_w, f"{name} content width {content_w} > {exp_w}")
                self.assertLessEqual(max_seen, max(w, exp_w), f"{name} width {max_seen} > {max(w, exp_w)}")
                self.assertLessEqual(len(lines), exp_h, f"{name} height {len(lines)} > {exp_h}")

    def test_clip_keeps_ansi_intact(self):
        # 색상 코드 중간이 잘리면 "~[38;2;..." 조각이 화면에 보인다
        out = tui._clip("UP \x1b[38;2;94;229;148;1m7\x1b[0m/10  |  \x1b[38;2;112;214;255m[EN]\x1b[0m", 12)
        plain = tui.ANSI_RE.sub("", out)
        self.assertNotIn("38;2", plain)
        self.assertNotIn("~[", plain)

    def test_no_terminal_size_cap(self):
        # 화면 크기 상한 금지: 큰 터미널에서도 프레임이 크기를 그대로 채운다.
        self.assertFalse(hasattr(tui, "MAX_TERM_W"))
        self.assertFalse(hasattr(tui, "MAX_TERM_H"))
        self.assertEqual(tui._clamp_size(300, 80), (300, 80))
        frame = tui.render_screensaver_frame(width=300, height=80, color=False)
        lines = frame.splitlines()
        self.assertEqual(len(lines), 80)
        self.assertGreaterEqual(max(tui._disp_width(ln) for ln in lines), 290)

    def test_screensaver_moves_silhouette_every_cycle(self):
        # 주기는 시간 기준이다: 기준 프레임 28개 분량만큼 지난 프레임과 비교
        cycle_frames = int(tui.SS_CYCLE_LEN * tui.SS_BASE_INTERVAL / tui.SS_FRAME_INTERVAL) + 5
        f1 = tui.render_screensaver_frame(width=100, height=30, frame_no=5, color=False, show_orb=False)
        f2 = tui.render_screensaver_frame(width=100, height=30, frame_no=cycle_frames, color=False, show_orb=False)
        pos1 = next((r, c.find("▓")) for r, c in enumerate(f1.splitlines()) if "▓" in c)
        pos2 = next((r, c.find("▓")) for r, c in enumerate(f2.splitlines()) if "▓" in c)
        self.assertNotEqual(pos1, pos2, "Silhouette should move to a new position after ~5s cycle")

    def test_screensaver_orb_uses_background_green_palette(self):
        # 오브는 배경 코드레인과 같은 그린 톤이어야 하고 붉은 색이 남으면 안 된다
        red_codes = ("255;232;210", "255;92;62", "180;72;64", "200;72;56", "110;52;48")
        for state, body in (("PROCESSING", "96;255;144"), ("IDLE", "44;162;78")):
            frame = tui.render_screensaver_frame(
                width=100, height=30, frame_no=5, color=True, voice_state=state
            )
            self.assertIn(f"38;2;{body}", frame, f"{state} orb body is not background green")
            for code in red_codes:
                self.assertNotIn(code, frame, f"{state} frame still has red orb color {code}")
            # 배경 코드레인은 오브보다 어둡게 톤다운돼야 오브가 부각된다
            for code in ("72;138;88", "22;92;44", "9;48;22"):
                self.assertIn(f"38;2;{code}", frame, f"{state} background rain is not toned down ({code})")
        # 비 속도는 프레임률과 무관하게 초당 12.5행이다
        self.assertEqual(tui._rain_head_offset(30), 20)  # 1초에 20행

    def test_fps_tag_shown_on_all_frames(self):
        # 콘솔 화면 세 종류 모두 오른쪽 위에 fps가 보여야 한다
        import re as _re
        ss = tui.render_screensaver_frame(width=78, height=24, frame_no=3, fps=30.0, color=False)
        self.assertIn("30fps", ss.splitlines()[0])
        voice = tui.render_voice_frame(width=78, height=24, frame_no=3, fps=30.0, color=False)
        self.assertIn("30fps", voice.splitlines()[0])
        status = {"services": [], "ssh": {}, "version": {"label": "v0"}, "appName": "silent-tray"}
        main = tui.render_frame(status, max_width=80, max_height=24, fps=1.0, color=False)
        self.assertIn("1fps", _re.sub(r"\x1b\[[0-9;]*m", "", main).splitlines()[0])
        self.assertNotIn("fps", tui.render_screensaver_frame(width=78, height=24, color=False).splitlines()[0])

    def test_screensaver_loads_custom_txt_art(self):
        art_file = Path(self.tmp.name) / "custom_art.txt"
        art_file.write_text("  /\\\\ \n (@@)\n", encoding="utf-8")
        loaded = tui.load_screensaver_art(str(art_file))
        self.assertEqual(loaded, ["  /\\\\ ", " (@@)"])
        frame = tui.render_screensaver_frame(width=60, height=20, frame_no=5, color=False, art_lines=loaded, show_orb=False)
        self.assertIn("(@@)", frame)
        self.assertIsNone(tui.load_screensaver_art(str(Path(self.tmp.name) / "missing.png")))

    def test_korean_hotkey_mapping_and_ime_indicator(self):
        self.assertEqual(tui.normalize_hotkey("ㅓ"), "j")
        self.assertEqual(tui.normalize_hotkey("ㅏ"), "k")
        self.assertEqual(tui.normalize_hotkey("ㄴ"), "s")
        self.assertEqual(tui.normalize_hotkey("ㅌ"), "x")
        self.assertEqual(tui.normalize_hotkey("ㄱ"), "r")
        self.assertEqual(tui.normalize_hotkey("ㅕ"), "u")
        self.assertEqual(tui.normalize_hotkey("ㅣ"), "l")
        self.assertEqual(tui.normalize_hotkey("ㅍ"), "v")
        self.assertEqual(tui.normalize_hotkey("ㅡ"), "m")
        self.assertEqual(tui.normalize_hotkey("ㅂ"), "q")
        status = core.build_status(str(self.config), force=True, base_dir=str(self.tmp), include_overview=False)
        self.assertIn("[한]", tui.render_frame(status, color=False, ime_lang="한"))
        self.assertIn("[EN]", tui.render_frame(status, color=False, ime_lang="EN"))

    def test_pair_urls_and_apply_update_dry_run(self):
        urls = core.get_pair_urls(port=8777, token="abc123", tailscale_ip="203.0.113.10", lan_ip="192.0.2.5")
        self.assertEqual([u["kind"] for u in urls], ["tailscale", "lan"])
        self.assertEqual(urls[0]["url"], "http://203.0.113.10:8777/?t=abc123")
        self.assertEqual(urls[1]["url"], "http://192.0.2.5:8777/?t=abc123")
        no_tok = core.get_pair_urls(port=8777, token=None, tailscale_ip="203.0.113.10", lan_ip="127.0.0.1")
        self.assertEqual(len(no_tok), 1)
        self.assertEqual(no_tok[0]["url"], "http://203.0.113.10:8777/")
        res = core.apply_update(str(Path(core.HERE)), dry_run=True)
        self.assertIn("ok", res)
        self.assertIn("message", res)


if __name__ == "__main__":
    unittest.main()
