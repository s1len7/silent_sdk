"""PR4 회귀 테스트: 헤더 버전·일시 이동, Phones 페어링·Tailscale 표시, Sandbox 실행 수정.

- 버전·현재 일시는 상위 메뉴바 헤더에만 표시하고 탭/VUI 안에는 표시하지 않는다(좁은 창 클립).
- 무선 디버깅 페어링: 검증·argv(shell=False)·성공/실패 메시지 가시화, 페어링 코드 비노출(마스킹),
  TUI 입력 모드와 웹 page action 연결.
- Phones 기기 정보의 Tailscale IP 파싱·표시(미확인은 `-`).
- Windows Sandbox OFF에서 실행: 예약 작업 시작 실패(액세스 거부 등) 시 같은 런처로 직접 연다.
  (Windows 실기 실행은 미검증)
"""
import sys
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import core_scrcpy  # noqa: E402
import tui  # noqa: E402
import tui_pages  # noqa: E402
import core_service  # noqa: E402
import web.tui_page as tui_page  # noqa: E402


def _proc(stdout="", stderr="", returncode=0):
    return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)


def _plain(frame):
    return tui.ANSI_RE.sub("", frame)


class HeaderVersionTimeTest(unittest.TestCase):
    VERSION = "v2027.01.02.1000"

    def _render(self, width=120, show_menu=True):
        return tui.render_app_shell(
            width, 24, active_view="services", body_lines=["body"], version=self.VERSION,
            state="IDLE", theme="crt-green", voice_backend="builtin", color=False,
            show_menu_bar=show_menu)

    def test_header_shows_version_and_datetime_and_tab_has_no_version(self):
        lines = _plain(self._render()).split("\n")
        header = lines[0]
        self.assertIn("File  View  Theme  Voice  Help", header)
        self.assertIn(self.VERSION, header)
        self.assertRegex(header, r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}")
        self.assertLess(header.index("Help"), header.index(self.VERSION))
        self.assertNotIn(self.VERSION, lines[1])

    def test_vui_and_nexus_frames_have_no_version(self):
        for frame in (
            tui.render_vui_frame(width=100, height=24, frame_no=1, color=False, version=self.VERSION),
            tui.render_nexus_frame(width=100, height=24, frame_no=1, color=False, version=self.VERSION),
        ):
            self.assertNotIn(self.VERSION, _plain(frame))

    def test_narrow_header_clips_within_width(self):
        for width in (20, 30, 40, 50, 60, 78):
            lines = _plain(self._render(width)).split("\n")
            for ln in lines:
                self.assertLessEqual(tui._disp_width(ln), width, (width, ln))
            # 자리가 있으면 일시는 남고, 버전은 자리가 될 때만 붙는다
            if width >= 50:
                self.assertRegex(lines[0], r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}")
            if width < 78:
                self.assertNotIn(self.VERSION, lines[0])


class PairingCoreTest(unittest.TestCase):
    def setUp(self):
        core_scrcpy._reset_cache()

    def tearDown(self):
        core_scrcpy._reset_cache()

    def test_validate_target_and_code_without_echoing_code(self):
        self.assertEqual(core.validate_pair_target("192.168.0.5:37000"), "192.168.0.5:37000")
        self.assertEqual(core.validate_pair_target("phone.local:5555"), "phone.local:5555")
        for bad in ("192.168.0.5", "192.168.0.5:0", "192.168.0.5:70000", "a b:1", "host;rm:1", "-x:1"):
            with self.subTest(bad=bad):
                with self.assertRaises(core.ScrcpyError):
                    core.validate_pair_target(bad)
        self.assertEqual(core.validate_pair_code("123456"), "123456")
        for bad in ("12345", "1234567", "12ab56", "", "123 456"):
            with self.subTest(bad=bad):
                with self.assertRaises(core.ScrcpyError) as ctx:
                    core.validate_pair_code(bad)
                if bad:
                    self.assertNotIn(bad, str(ctx.exception))

    def test_build_pair_command_is_shell_less_argv(self):
        argv = core.build_pair_command("192.168.0.5:37000", "123456", adb="/opt/adb")
        self.assertEqual(argv, ["/opt/adb", "pair", "192.168.0.5:37000", "123456"])
        with mock.patch.object(core_scrcpy, "_find_adb", return_value=None):
            with self.assertRaises(core.ScrcpyError):
                core.build_pair_command("192.168.0.5:37000", "123456")

    def test_pair_device_success_and_failure_masks_code(self):
        calls = []

        def ok_runner(argv, **kwargs):
            calls.append((argv, kwargs))
            return _proc(stdout="Successfully paired to 192.168.0.5:37000 [guid=adb-abc]\n")

        res = core.pair_device("192.168.0.5:37000", "123456", runner=ok_runner, adb="/opt/adb",
                               record=False)
        self.assertTrue(res["ok"])
        self.assertEqual(res["message"], "페어링됨: 192.168.0.5:37000")
        self.assertNotIn("123456", res["message"])
        self.assertEqual(calls[0][0], ["/opt/adb", "pair", "192.168.0.5:37000", "123456"])
        self.assertIs(calls[0][1]["shell"], False)

        def fail_runner(argv, **kwargs):
            return _proc(stderr="Failed: wrong code 123456 for target\n", returncode=1)

        bad = core.pair_device("192.168.0.5:37000", "123456", runner=fail_runner, adb="/opt/adb")
        self.assertFalse(bad["ok"])
        self.assertIn("Failed", bad["message"])
        self.assertNotIn("123456", bad["message"])  # adb 출력에 섞여도 가린다
        self.assertIn("***", bad["message"])

    def test_start_pair_runs_in_background_and_status_has_no_code(self):
        gate = threading.Event()
        seen = {}

        def fake_pair_device(target, code, **kw):
            seen["target"], seen["code"] = target, code
            gate.wait(3)
            return {"ok": True, "message": f"페어링됨: {target}", "target": target}

        with mock.patch.object(core_scrcpy, "pair_device", side_effect=fake_pair_device), \
                mock.patch.object(core_scrcpy, "refresh_async",
                                  side_effect=lambda **kw: True) as refreshed:
            started, msg = core.start_pair("192.168.0.5:37000", "654321")
            self.assertTrue(started)
            self.assertEqual(msg, "페어링 중...")
            self.assertTrue(core.scrcpy_pair_status()["running"])
            self.assertNotIn("654321", core.scrcpy_pair_status()["message"])
            again, msg2 = core.start_pair("192.168.0.5:37000", "654321")
            self.assertFalse(again)
            self.assertIn("이미 페어링 중", msg2)
            gate.set()
            deadline = time.time() + 3
            while time.time() < deadline and core.scrcpy_pair_status()["running"]:
                time.sleep(0.01)
        status = core.scrcpy_pair_status()
        self.assertFalse(status["running"])
        self.assertTrue(status["ok"])
        self.assertEqual(status["message"], "페어링됨: 192.168.0.5:37000")
        self.assertEqual(seen["code"], "654321")
        self.assertNotIn("654321", str(status))
        self.assertTrue(refreshed.called)

    def test_invalid_pair_does_not_start(self):
        started, msg = core.start_pair("bad host", "123456")
        self.assertFalse(started)
        self.assertIn("형식", msg)
        self.assertNotIn("123456", msg)
        self.assertFalse(core.scrcpy_pair_status()["running"])

    def test_web_page_action_pair_and_ui_wiring(self):
        with mock.patch.object(core, "scrcpy_start_pair", return_value=(True, "페어링 중...")) as pair:
            data = tui_page.page_action_payload(
                {"view": "scrcpy", "key": "pair", "target": "192.168.0.5:37000", "code": "123456"})
        pair.assert_called_once_with("192.168.0.5:37000", "123456")
        self.assertEqual(data, {"ok": True, "action": "pair", "message": "페어링 중..."})
        self.assertNotIn("123456", str(data))
        js = (HERE / "web" / "page_monitor.js").read_text(encoding="utf-8")
        self.assertIn("pageScrcpyPair", js)
        controls = (HERE / "web" / "page_controls.js").read_text(encoding="utf-8")
        self.assertIn("k === 'p'", controls)
        tui_src = (HERE / "tui.py").read_text(encoding="utf-8")
        self.assertIn("page_pair_mode", tui_src)
        self.assertIn("core.scrcpy_start_pair(parts[0], parts[1])", tui_src)
        self.assertIn("controls_blocked = bool(page_pair_mode or m11_modal or (m11_view and inner_focus))", tui_src)
        self.assertIn("blocked=controls_blocked", tui_src)
        self.assertIn('page_view == "scrcpy" and kl == "p"', tui_src)
        self.assertIn("[P] 페어링", tui_pages.SCRCPY_PAGE_HINT)

    def test_web_scrcpy_frame_shows_pair_progress_and_result_without_code(self):
        listing = {"devices": [], "error": "", "ok": True, "loading": False}

        def ok_runner(argv, **kwargs):
            return _proc(stdout="Successfully paired to 192.168.0.5:37000 [guid=adb-abc]\n")

        def fail_runner(argv, **kwargs):
            return _proc(stderr="Failed: wrong code 123456 for target\n", returncode=1)

        # record=False: 테스트가 실제 런타임 상태 파일(tmp/scrcpy-pair.json)을 만들거나 덮어쓰지 않게 한다
        with mock.patch.object(core_scrcpy, "save_last_pair_target") as save_state:
            done = core.pair_device("192.168.0.5:37000", "123456", runner=ok_runner, adb="/opt/adb",
                                    record=False)
            failed = core.pair_device("192.168.0.5:37000", "123456", runner=fail_runner, adb="/opt/adb",
                                      record=False)
        save_state.assert_not_called()
        frames = {}
        with mock.patch.object(tui_page, "_status_snapshot", {"services": []}), \
                mock.patch.object(core, "scrcpy_cached_list", return_value=listing):
            for name, state in (
                    ("running", {"running": True, "message": "페어링 중...", "ok": None,
                                 "target": "192.168.0.5:37000"}),
                    ("done", {"running": False, "message": done["message"], "ok": done["ok"],
                              "target": "192.168.0.5:37000"}),
                    ("failed", {"running": False, "message": failed["message"],
                                "ok": failed["ok"], "target": "192.168.0.5:37000"})):
                with self.subTest(state=name), \
                        mock.patch.object(core, "scrcpy_pair_status", return_value=state):
                    frames[name] = _plain(tui_page.render("scrcpy", 0, 100, 24, "IDLE"))
        # TUI처럼 진행 중·완료·실패 메시지가 웹 프레임에 보인다
        self.assertIn("페어링 중...", frames["running"])
        self.assertIn("페어링됨: 192.168.0.5:37000", frames["done"])
        self.assertIn("Failed", frames["failed"])
        self.assertIn("***", frames["failed"])  # adb 출력에 섞인 코드는 가려진다
        for frame in frames.values():
            self.assertNotIn("123456", frame)


class TailscaleDisplayTest(unittest.TestCase):
    def test_parse_tailscale_ip_only_accepts_cgnat_range(self):
        out = ("1: lo: <LOOPBACK> inet 127.0.0.1/8 scope host lo\n"
               "3: wlan0: <BROADCAST> inet 192.168.0.20/24 brd 192.168.0.255\n"
               "7: tun0: <POINTOPOINT> inet 100.101.102.103/32 scope global tun0\n")  # secret-ok: test fixture
        self.assertEqual(core.parse_tailscale_ip(out), "100.101.102.103")  # secret-ok: test fixture
        self.assertIsNone(core.parse_tailscale_ip("inet 192.168.0.20/24"))
        self.assertIsNone(core.parse_tailscale_ip(""))
        self.assertIsNone(core.parse_tailscale_ip(None))

    def test_device_details_reads_tailscale_ip_and_rows_show_dash_when_unknown(self):
        seen = []

        def runner(argv, **kwargs):
            seen.append(argv)
            args = argv[-3:]
            if "getprop" in argv:
                return _proc(stdout="34\n")
            if "dumpsys" in argv:
                return _proc(stdout="level: 80\n")
            if "ip" in argv:
                return _proc(stdout="7: tun0: <POINTOPOINT> inet 100.64.1.2/32 scope global tun0\n")  # secret-ok: test fixture
            return _proc(stdout="")

        details = core.read_device_details("R5CM1234", runner=runner, adb="/opt/adb")
        self.assertEqual(details["api"], 34)
        self.assertEqual(details["battery"], 80)
        self.assertEqual(details["tailscaleIp"], "100.64.1.2")  # secret-ok: test fixture
        self.assertTrue(any("addr" in a for cmd in seen for a in cmd))

        status = {"scrcpy": {"error": "", "loading": False, "devices": [
            {"serial": "W1", "kind": "wireless", "address": "192.168.0.11:37001",
             "connected": True, "scrcpyRunning": False, "tailscaleIp": "100.64.1.2"},  # secret-ok: test fixture
            {"serial": "U2", "kind": "usb", "address": "U2", "connected": False,
             "scrcpyRunning": False, "tailscaleIp": None},
        ]}}
        frame = _plain(tui_pages.render_page_frame("scrcpy", status, width=120, height=14, color=False))
        row_w1 = next(ln for ln in frame.split("\n") if "[무선] W1" in ln)
        self.assertIn("Tailscale 100.64.1.2", row_w1)  # secret-ok: test fixture
        row_u2 = next(ln for ln in frame.split("\n") if "[USB] U2" in ln)
        self.assertIn("Tailscale -", row_u2)


class SandboxStartTest(unittest.TestCase):
    def test_fallback_called_when_task_start_fails_and_error_visible(self):
        sentinel = {"called": False}

        def fake_direct(popen=None):
            sentinel["called"] = True
            return "started"

        with mock.patch.object(core, "list_processes", return_value=[]), \
                mock.patch.object(core, "start_service", side_effect=RuntimeError("Access is denied")), \
                mock.patch.object(core_service, "_launch_sandbox_direct", side_effect=fake_direct):
            self.assertEqual(core.start_sandbox(), "started")
        self.assertTrue(sentinel["called"])

    def test_fallback_called_when_task_start_returns_error_string(self):
        with mock.patch.object(core, "list_processes", return_value=[]), \
                mock.patch.object(core, "start_service", return_value="task failed"), \
                mock.patch.object(core_service, "_launch_sandbox_direct", return_value="started") as direct:
            self.assertEqual(core.start_sandbox(), "started")
        direct.assert_called_once()

    def test_both_failures_raise_visible_error(self):
        with mock.patch.object(core, "list_processes", return_value=[]), \
                mock.patch.object(core, "start_service", side_effect=RuntimeError("Access is denied")), \
                mock.patch.object(core_service, "_launch_sandbox_direct",
                                  side_effect=RuntimeError("launcher missing")):
            with self.assertRaises(RuntimeError) as ctx:
                core.start_sandbox(popen=None)
        self.assertIn("Access is denied", str(ctx.exception))
        self.assertIn("launcher missing", str(ctx.exception))

    def test_direct_launcher_uses_same_open_sandbox_script_headless(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sandbox_dir = root / "tmp" / "sandbox"
            sandbox_dir.mkdir(parents=True)
            launcher = sandbox_dir / "open-sandbox.ps1"
            launcher.write_text("# launcher\n", encoding="utf-8")
            calls = []

            def fake_popen(argv, **kwargs):
                calls.append((argv, kwargs))

            with mock.patch.object(core, "_runtime_tmp_dir", return_value=root / "tmp"), \
                    mock.patch.object(core_service.os, "name", "nt"):
                result = core_service._launch_sandbox_direct(popen=fake_popen)
            self.assertEqual(result, "started")
            argv, kwargs = calls[0]
            self.assertEqual(argv[0], "conhost.exe")
            self.assertIn("--headless", argv)
            self.assertEqual(argv[-1], str(launcher))
            self.assertEqual(kwargs["creationflags"], 0x08000000)

    def test_setup_scripts_share_task_fa_acl_grant(self):
        root = HERE.parents[1]
        setup = (root / "devices" / "desktop" / "scripts" / "setup-silent-hub.ps1").read_text(
            encoding="utf-8-sig")
        sandbox = (root / "devices" / "desktop" / "scripts" / "setup-sandbox.ps1").read_text(
            encoding="utf-8-sig")
        lib = (root / "tools" / "shared" / "lib-autostart.ps1").read_text(
            encoding="utf-8-sig")
        # 공용 헬퍼 하나가 FR→FA ACE 교체를 맡고 두 셋업이 같은 헬퍼를 쓴다
        self.assertIn("function Grant-AutostartTaskAccess", lib)
        self.assertIn('$full.Replace("(A;;FR;;;$sid)", "(A;;FA;;;$sid)")', lib)
        self.assertIn("SetSecurityDescriptor($new, 0)", lib)
        self.assertIn("if ($full -notlike \"*FA;;;$sid*\")", lib)
        self.assertIn("$names += @('Sandbox')", setup)
        self.assertIn("Grant-AutostartTaskAccess -TaskName $names -Module 'setup-silent-hub'", setup)
        # setup-sandbox.ps1 단독 실행(준비 완료로 건너뛰는 경로 포함)에서도 Sandbox 작업에 FA를 준다
        self.assertIn("Grant-AutostartTaskAccess -TaskName @($taskName) -Module 'setup-sandbox'", sandbox)
        self.assertGreaterEqual(sandbox.count("Grant-AutostartTaskAccess"), 2)


if __name__ == "__main__":
    unittest.main()
