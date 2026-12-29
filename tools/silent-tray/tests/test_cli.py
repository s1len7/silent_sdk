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
        self.assertIn("[q] 종료", out)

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
            self.assertEqual((exp_w, exp_h), (tui.MIN_TERM_W, tui.MIN_TERM_H) if w < tui.MIN_TERM_W else (tui.MAX_TERM_W, tui.MAX_TERM_H))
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

    def test_screensaver_moves_silhouette_every_cycle(self):
        f1 = tui.render_screensaver_frame(width=100, height=30, frame_no=5, color=False, show_orb=False)
        f2 = tui.render_screensaver_frame(width=100, height=30, frame_no=33, color=False, show_orb=False)
        pos1 = next((r, c.find("▓")) for r, c in enumerate(f1.splitlines()) if "▓" in c)
        pos2 = next((r, c.find("▓")) for r, c in enumerate(f2.splitlines()) if "▓" in c)
        self.assertNotEqual(pos1, pos2, "Silhouette should move to a new position after ~5s cycle")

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
