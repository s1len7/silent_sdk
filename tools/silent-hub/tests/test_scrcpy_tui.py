"""scrcpy TUI·웹 공용 페이지 회귀 테스트.

실제 adb·scrcpy·폰 없이 주입한 runner와 가짜 스냅샷으로 검증한다.
- core_scrcpy: JSON 목록 파싱, 시리얼 토큰 정규식 거부, Windows/POSIX 명령 구성(shell=False),
  목록 캐시·비동기 연결 상태, 오류 안내
- tui_pages: page_items("scrcpy") 공통 항목([x]/[ ]), Space/Enter/a/r 키 동작,
  단일·다중·전체 연결 대상, 80×24·60칼럼 렌더
- TUI 배선(tui.py)과 웹 렌더·POST /api/page/action 인증/Origin 검사(웹 전용 연결 로직 없음)
"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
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
import web.tui_page as tui_page  # noqa: E402
from page_source import page_source  # noqa: E402

DEVICES_JSON = """[
  {
    "serial": "adb-R3KLAAA-abcde",
    "kind": "wireless",
    "address": "192.168.0.11:37001",
    "adbTarget": "adb-R3KLAAA-abcde._adb-tls-connect._tcp",
    "connected": false,
    "scrcpyRunning": false
  },
  {
    "serial": "R5CM1234",
    "kind": "usb",
    "address": "R5CM1234",
    "adbTarget": "R5CM1234",
    "connected": true,
    "scrcpyRunning": false
  }
]"""

DEVICES = [
    {"serial": "adb-R3KLAAA-abcde", "kind": "wireless", "address": "192.168.0.11:37001",
     "adbTarget": "adb-R3KLAAA-abcde._adb-tls-connect._tcp", "connected": False,
     "scrcpyRunning": False},
    {"serial": "R5CM1234", "kind": "usb", "address": "R5CM1234",
     "adbTarget": "R5CM1234", "connected": True, "scrcpyRunning": False},
]

STATUS = {"services": [], "sandbox": None, "ssh": {"devices": []}, "overview": {},
          "scrcpy": {"devices": DEVICES, "error": "", "ok": True, "loading": False}}


def _proc(stdout="", stderr="", returncode=0):
    return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)


class FakeRunner:
    """subprocess.run 대체: 호출 argv/kwargs를 기록하고 정해진 결과를 돌려준다."""

    def __init__(self, result=None, error=None):
        self.calls = []
        self.result = result if result is not None else _proc()
        self.error = error

    def __call__(self, argv, **kwargs):
        self.calls.append((list(argv), dict(kwargs)))
        if self.error is not None:
            raise self.error
        return self.result


class SerialValidationTest(unittest.TestCase):
    def test_valid_serials(self):
        for value in ("adb-R3KLAAA-abcde", "R5CM1234", "192.168.0.11:37001",
                      "adb-W1AAA-11111._adb-tls-connect._tcp", "abc_DEF.1:2"):
            self.assertEqual(core.validate_serial(value), value)

    def test_rejects_injection_and_malformed(self):
        bad = ["", " ", "abc def", "abc;rm -rf /", "abc&&x", "$(id)", "`id`",
               "a|b", "a'b", 'a"b', "a\nb", "a\tb", "-Serial", "--list", "a,b",
               "a/b", "a\\b", "가나다", None, 5, "a" * 129]
        for value in bad:
            with self.subTest(value=value):
                with self.assertRaises(core.ScrcpyError):
                    core.validate_serial(value)

    def test_validate_serials_dedupes_and_rejects_any_bad_token(self):
        self.assertEqual(core.validate_serials(None), [])
        self.assertEqual(core.validate_serials("R3KL"), ["R3KL"])
        self.assertEqual(core.validate_serials(["R3KL", "R3KL", "U3CCC"]), ["R3KL", "U3CCC"])
        with self.assertRaises(core.ScrcpyError):
            core.validate_serials(["R3KL", "bad;rm"])
        with self.assertRaises(core.ScrcpyError):
            core.validate_serials([f"dev{i}" for i in range(core.MAX_SERIALS + 1)])


class DeviceListParsingTest(unittest.TestCase):
    def test_parses_readme_json_shape(self):
        devices = core.parse_device_list(DEVICES_JSON)
        self.assertEqual(devices, DEVICES)

    def test_bom_whitespace_empty_and_single_object(self):
        self.assertEqual(core.parse_device_list("\ufeff" + DEVICES_JSON + "\n"), DEVICES)
        self.assertEqual(core.parse_device_list(" [] "), [])
        single = core.parse_device_list(json.dumps(DEVICES[1]))
        self.assertEqual(single, [DEVICES[1]])

    def test_defaults_and_drops_invalid_serials(self):
        rows = json.dumps([
            {"serial": "OK1"},
            {"serial": "bad;rm", "kind": "usb"},
            {"serial": "OK1", "kind": "usb", "connected": True},
            {"serial": "W1", "kind": "wireless"},  # adbTarget 없음 → 기본값 생성
        ])
        devices = core.parse_device_list(rows)
        self.assertEqual([d["serial"] for d in devices], ["OK1", "W1"])
        self.assertEqual(devices[0]["adbTarget"], "OK1")
        self.assertEqual(devices[1]["adbTarget"], "W1._adb-tls-connect._tcp")

    def test_invalid_payloads_raise(self):
        for raw in ("", "not json", '"text"', "42", '[1, 2]'):
            with self.subTest(raw=raw):
                with self.assertRaises(core.ScrcpyError):
                    core.parse_device_list(raw)


class CommandConstructionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scrcpy-tui-test-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, True))

    def test_posix_list_connect_single_multi_and_all(self):
        sh = str(self.tmp / "scrcpy" / "connect-scrcpy.sh")
        self.assertEqual(
            core.build_command(list_only=True, platform="posix", base_dir=self.tmp),
            [sh, "--list"])
        self.assertEqual(
            core.build_command(platform="posix", base_dir=self.tmp),
            [sh])
        self.assertEqual(
            core.build_command(["R3KL"], platform="posix", base_dir=self.tmp),
            [sh, "--serial", "R3KL"])
        self.assertEqual(
            core.build_command(["adb-W1AAA-11111", "U3CCC"], platform="posix", base_dir=self.tmp),
            [sh, "--serial", "adb-W1AAA-11111,U3CCC"])

    def test_win32_prefers_pwsh_and_falls_back_to_powershell(self):
        ps1 = str(self.tmp / "scrcpy" / "connect-scrcpy.ps1")

        def has_both(name):
            return {"pwsh": "C:/Tools/pwsh.exe", "powershell": "C:/ps.exe"}.get(name)

        argv = core.build_command(list_only=True, platform="win32", base_dir=self.tmp, which=has_both)
        self.assertEqual(argv, ["C:/Tools/pwsh.exe", "-NoProfile", "-NonInteractive",
                                "-ExecutionPolicy", "Bypass", "-File", ps1, "-ListOnly"])
        argv = core.build_command(["R3KL", "U3CCC"], platform="win32", base_dir=self.tmp,
                                  which=lambda name: "C:/ps.exe" if name == "powershell" else None)
        self.assertEqual(argv, ["C:/ps.exe", "-NoProfile", "-NonInteractive",
                                "-ExecutionPolicy", "Bypass", "-File", ps1,
                                "-Serial", "R3KL,U3CCC"])
        argv = core.build_command(platform="win32", base_dir=self.tmp,
                                  which=lambda name: "C:/ps.exe" if name == "powershell" else None)
        self.assertEqual(argv[-1], ps1)
        self.assertNotIn("-Serial", argv)
        with self.assertRaises(core.ScrcpyError):
            core.build_command(platform="win32", base_dir=self.tmp, which=lambda name: None)

    def test_command_rejects_bad_serial_before_building(self):
        with self.assertRaises(core.ScrcpyError):
            core.build_command(["--list; rm"], platform="posix", base_dir=self.tmp)

    def test_list_devices_runs_shell_false_and_parses(self):
        runner = FakeRunner(_proc(stdout=DEVICES_JSON))
        res = core.list_devices(runner=runner, platform="posix", base_dir=self.tmp)
        self.assertTrue(res["ok"])
        self.assertEqual(res["devices"], DEVICES)
        self.assertEqual(len(runner.calls), 1)
        argv, kwargs = runner.calls[0]
        self.assertEqual(argv[0], str(self.tmp / "scrcpy" / "connect-scrcpy.sh"))
        self.assertEqual(argv[1:], ["--list"])
        self.assertIs(kwargs["shell"], False)
        self.assertNotIn("bash -c", " ".join(argv))

    def test_connect_devices_single_multi_and_all_commands(self):
        runner = FakeRunner(_proc(stdout="scrcpy window opened for Phone\n"))
        res = core.connect_devices(["R3KL"], runner=runner, platform="posix", base_dir=self.tmp)
        self.assertTrue(res["ok"])
        self.assertEqual(res["serials"], ["R3KL"])
        self.assertIn("Phone", res["message"])
        argv, kwargs = runner.calls[0]
        self.assertEqual(argv[1:], ["--serial", "R3KL"])
        self.assertIs(kwargs["shell"], False)

        res = core.connect_devices(["R3KL", "U3CCC"], runner=runner, platform="posix", base_dir=self.tmp)
        self.assertEqual(runner.calls[1][0][1:], ["--serial", "R3KL,U3CCC"])

        res = core.connect_devices(None, runner=FakeRunner(_proc()), platform="posix",
                                   base_dir=self.tmp)
        self.assertTrue(res["ok"])
        self.assertIn("전체", res["message"])
        self.assertEqual(res["serials"], [])
        res = core.connect_devices(None, runner=runner, platform="posix", base_dir=self.tmp)
        self.assertEqual(runner.calls[2][0][1:], [])

    def test_connect_rejects_bad_serial_without_running(self):
        runner = FakeRunner()
        res = core.connect_devices(["R3KL; rm -rf /"], runner=runner, platform="posix",
                                   base_dir=self.tmp)
        self.assertFalse(res["ok"])
        self.assertEqual(runner.calls, [])
        self.assertIn("invalid serial", res["message"])

    def test_friendly_errors_for_missing_adb_bad_output_timeout_and_missing_file(self):
        runner = FakeRunner(_proc(stderr="adb not found. Install Android platform-tools first", returncode=1))
        res = core.list_devices(runner=runner, platform="posix", base_dir=self.tmp)
        self.assertFalse(res["ok"])
        self.assertIn("adb를 찾을 수 없습니다", res["error"])

        ps_err = ("At line:1 char:1\n+ throw 'adb or scrcpy not found. Run setup'\n"
                  "CategoryInfo : OperationStopped: (adb or scrcpy not found)\n")
        runner = FakeRunner(_proc(stderr=ps_err, returncode=1))
        res = core.list_devices(runner=runner, platform="posix", base_dir=self.tmp)
        self.assertFalse(res["ok"])
        self.assertIn("adb를 찾을 수 없습니다", res["error"])

        runner = FakeRunner(_proc(stdout="garbage", returncode=0))
        res = core.list_devices(runner=runner, platform="posix", base_dir=self.tmp)
        self.assertFalse(res["ok"])
        self.assertIn("JSON", res["error"])

        import subprocess
        runner = FakeRunner(error=subprocess.TimeoutExpired("x", 1))
        res = core.list_devices(runner=runner, platform="posix", base_dir=self.tmp)
        self.assertFalse(res["ok"])
        self.assertIn("시간이 초과", res["error"])

        runner = FakeRunner(error=FileNotFoundError("missing"))
        res = core.connect_devices(["R3KL"], runner=runner, platform="posix", base_dir=self.tmp)
        self.assertFalse(res["ok"])
        self.assertIn("찾을 수 없습니다", res["message"])


class CacheAndConnectStateTest(unittest.TestCase):
    def setUp(self):
        core._reset_cache()
        self.tmp = Path(tempfile.mkdtemp(prefix="scrcpy-cache-test-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, True))
        self.addCleanup(core._reset_cache)

    def test_cached_list_force_reads_once_and_returns_copy(self):
        runner = FakeRunner(_proc(stdout=DEVICES_JSON))
        first = core.cached_list(force=True, runner=runner, platform="posix", base_dir=self.tmp)
        self.assertTrue(first["ok"])
        self.assertFalse(first["loading"])
        self.assertEqual(len(runner.calls), 1)
        first["devices"][0]["serial"] = "MUTATED"
        second = core.cached_list(runner=runner, platform="posix", base_dir=self.tmp)
        self.assertEqual(len(runner.calls), 1)  # 캐시가 신선하면 다시 실행하지 않는다
        self.assertEqual(second["devices"][0]["serial"], "adb-R3KLAAA-abcde")

    def test_cached_list_marks_connect_failure_only_for_attempted_serial(self):
        core_scrcpy._connect.update({"running": False, "message": "연결 실패",
                                     "serials": ["R5CM1234"], "ok": False})
        res = core.cached_list(force=True,
                               runner=FakeRunner(_proc(stdout=DEVICES_JSON)),
                               platform="posix", base_dir=self.tmp)
        by_serial = {d["serial"]: d for d in res["devices"]}
        self.assertTrue(by_serial["R5CM1234"]["connectFailed"])
        self.assertFalse(by_serial["adb-R3KLAAA-abcde"]["connectFailed"])
        # 캐시 원본은 건드리지 않고 사본에만 상태를 붙인다.
        cached = core_scrcpy._list_cache["data"]["devices"][1]
        self.assertNotIn("connectFailed", cached)

    def test_cached_list_clears_connect_failure_after_success(self):
        core_scrcpy._connect.update({"running": False, "message": "connected",
                                     "serials": ["R5CM1234"], "ok": True})
        res = core.cached_list(force=True,
                               runner=FakeRunner(_proc(stdout=DEVICES_JSON)),
                               platform="posix", base_dir=self.tmp)
        self.assertFalse(res["devices"][1]["connectFailed"])

    def test_cached_list_background_refresh_marks_loading(self):
        done = threading.Event()

        def runner(argv, **kwargs):
            try:
                return _proc(stdout=DEVICES_JSON)
            finally:
                done.set()

        first = core.cached_list(runner=runner, platform="posix", base_dir=self.tmp)
        self.assertTrue(first["loading"])
        self.assertEqual(first["devices"], [])
        self.assertTrue(done.wait(5))
        deadline = time.time() + 5
        cur = first
        while time.time() < deadline:
            cur = core.cached_list(runner=lambda *a, **k: (_ for _ in ()).throw(
                AssertionError("cache should be fresh")), platform="posix", base_dir=self.tmp)
            if not cur["loading"]:
                break
            time.sleep(0.02)
        self.assertFalse(cur["loading"])
        self.assertEqual([d["serial"] for d in cur["devices"]],
                         ["adb-R3KLAAA-abcde", "R5CM1234"])

    def test_start_connect_runs_in_background_and_reports_status(self):
        gate = threading.Event()
        seen = []

        def fake_connect(serials=None, **kwargs):
            seen.append(serials)
            gate.wait(2)
            return {"ok": True, "serials": serials or [], "message": "연결 완료"}

        refreshed = []
        with mock.patch.object(core_scrcpy, "connect_devices", side_effect=fake_connect), \
                mock.patch.object(core_scrcpy, "refresh_async",
                                  side_effect=lambda **kw: refreshed.append(True) or True):
            started, msg = core.start_connect(["R5CM1234"])
            self.assertTrue(started)
            self.assertEqual(msg, "연결 중...")
            self.assertTrue(core.connect_status()["running"])
            again, msg2 = core.start_connect(["R5CM1234"])
            self.assertFalse(again)
            self.assertIn("이미 연결 중", msg2)
            gate.set()
            deadline = time.time() + 5
            while time.time() < deadline and core.connect_status()["running"]:
                time.sleep(0.02)
        status = core.connect_status()
        self.assertFalse(status["running"])
        self.assertEqual(status["message"], "연결 완료")
        self.assertEqual(seen, [["R5CM1234"]])
        self.assertEqual(core.connect_status()["serials"], ["R5CM1234"])
        self.assertTrue(refreshed)

    def test_start_connect_rejects_invalid_serial_immediately(self):
        started, msg = core.start_connect(["bad;rm"])
        self.assertFalse(started)
        self.assertIn("invalid serial", msg)
        self.assertFalse(core.connect_status()["running"])


class PageModelTest(unittest.TestCase):
    def test_page_items_marks_checked_without_mutating_status(self):
        items = tui_pages.page_items("scrcpy", STATUS, checked={"R5CM1234"})
        self.assertEqual([i["serial"] for i in items],
                         ["adb-R3KLAAA-abcde", "R5CM1234"])
        self.assertEqual([i["checked"] for i in items], [False, True])
        self.assertNotIn("checked", STATUS["scrcpy"]["devices"][0])
        plain = tui_pages.page_items("scrcpy", STATUS)
        self.assertEqual([i["checked"] for i in plain], [False, False])

    def test_render_checkbox_state_kind_and_connection_text(self):
        frame = tui_pages.render_page_frame(
            "scrcpy", STATUS, width=80, height=14, color=False, selected=0,
            checked={"R5CM1234"})
        lines = frame.split("\n")
        self.assertEqual(len(lines), 14)
        self.assertIn("[안드로이드 폰 연결]", lines[0])
        plain = tui.ANSI_RE.sub("", frame)
        self.assertIn("[ ] [무선] adb-R3KLAAA-abcde", plain)
        self.assertIn("192.168.0.11:37001", plain)
        self.assertIn("[x] [USB] R5CM1234", plain)
        self.assertIn("미연결", plain)
        # adb에만 붙어 있는 USB 폰은 "연결됨"이 아니라 "adb 연결됨"이다.
        self.assertIn("adb 연결됨", plain)
        self.assertIn("폰 2대 · 선택 1대", plain)
        self.assertIn(tui_pages.SCRCPY_PAGE_HINT, plain)
        self.assertIn("[Space] 선택", plain)
        self.assertIn("[Enter] 연결", plain)
        self.assertIn("[A] 전체 연결", plain)
        self.assertIn("[R] 새로고침", plain)
        marked = [ln for ln in lines if ln.startswith("> ")]
        self.assertEqual(len(marked), 1)
        self.assertIn("adb-R3KLAAA-abcde", marked[0])

    def test_render_labels_distinguish_scrcpy_session_adb_and_failure(self):
        status = {"scrcpy": {"error": "", "loading": False, "devices": [
            {"serial": "W1", "kind": "wireless", "address": "192.168.0.11:37001",
             "connected": True, "scrcpyRunning": True, "connectFailed": False},
            {"serial": "U1", "kind": "usb", "address": "U1",
             "connected": True, "scrcpyRunning": False, "connectFailed": False},
            {"serial": "U2", "kind": "usb", "address": "U2",
             "connected": True, "scrcpyRunning": False, "connectFailed": True},
            {"serial": "U3", "kind": "usb", "address": "U3",
             "connected": False, "scrcpyRunning": False, "connectFailed": False},
        ]}}
        frame = tui_pages.render_page_frame("scrcpy", status, width=100, height=14, color=False)
        lines = frame.split("\n")
        w1 = next(ln for ln in lines if "[무선] W1" in ln)
        self.assertIn("· 연결됨", w1)
        self.assertNotIn("adb 연결됨", w1)
        u1 = next(ln for ln in lines if "[USB] U1" in ln)
        self.assertIn("· adb 연결됨", u1)
        u2 = next(ln for ln in lines if "[USB] U2" in ln)
        self.assertIn("· 연결 실패", u2)
        self.assertNotIn("연결됨", u2)
        u3 = next(ln for ln in lines if "[USB] U3" in ln)
        self.assertIn("· 미연결", u3)

    def test_render_60_columns_stays_in_bounds_with_color(self):
        long_status = {"scrcpy": {"devices": [
            {"serial": "adb-" + "W" * 40, "kind": "wireless",
             "address": "192.168.100.200:55555", "connected": False},
            {"serial": "U" * 30, "kind": "usb", "address": "U" * 30, "connected": True},
        ], "error": "", "loading": False}}
        for width, height in ((60, 12), (80, 24)):
            frame = tui_pages.render_page_frame(
                "scrcpy", long_status, width=width, height=height, color=True, selected=1)
            lines = frame.split("\n")
            self.assertEqual(len(lines), height)
            for ln in lines:
                self.assertLessEqual(tui._disp_width(ln), width, (width, ln))

    def test_empty_loading_and_error_states(self):
        empty = tui_pages.render_page_frame(
            "scrcpy", {"scrcpy": {"devices": [], "error": "", "loading": False}},
            width=80, height=10, color=False)
        self.assertIn("발견된 폰 없음", empty)
        self.assertNotIn("> ", empty)
        loading = tui_pages.render_page_frame(
            "scrcpy", {"scrcpy": {"devices": [], "error": "", "loading": True}},
            width=80, height=10, color=False)
        # 첫 로딩은 새 문구 대신 첫 실행 로딩 화면(render_loading_frame)을 재사용한다.
        self.assertIn("LOADING", loading)
        self.assertEqual(loading, tui.render_loading_frame(80, 10, frame_no=0, spinner_frame=0,
                                                           color=False))
        err = tui_pages.render_page_frame(
            "scrcpy", {"scrcpy": {"devices": [], "error": "adb를 찾을 수 없습니다.",
                                  "loading": False}},
            width=80, height=10, color=False)
        self.assertIn("adb를 찾을 수 없습니다.", err)
        self.assertNotIn("> ", err)


class KeyLogicTest(unittest.TestCase):
    def test_space_toggles_mark_action_on_current_device(self):
        self.assertEqual(tui_pages.handle_page_key("scrcpy", " ", 1, STATUS),
                         (1, ("mark", "R5CM1234")))
        self.assertEqual(tui_pages.handle_page_key("scrcpy", "space", 0, STATUS),
                         (0, ("mark", "adb-R3KLAAA-abcde")))

    def test_enter_connects_checked_devices_or_single_cursor(self):
        self.assertEqual(tui_pages.handle_page_key("scrcpy", "enter", 1, STATUS),
                         (1, ("connect", ["R5CM1234"])))
        self.assertEqual(
            tui_pages.handle_page_key("scrcpy", "enter", 1, STATUS,
                                      checked={"adb-R3KLAAA-abcde", "R5CM1234"}),
            (1, ("connect", ["adb-R3KLAAA-abcde", "R5CM1234"])))
        # 목록에 없는 선택 시리얼은 연결 대상에 넣지 않는다
        self.assertEqual(
            tui_pages.handle_page_key("scrcpy", "enter", 0, STATUS, checked={"NOPE"}),
            (0, ("connect", ["adb-R3KLAAA-abcde"])))

    def test_a_connects_all_r_refreshes_even_when_empty(self):
        self.assertEqual(tui_pages.handle_page_key("scrcpy", "a", 0, STATUS),
                         (0, ("connect_all", None)))
        self.assertEqual(tui_pages.handle_page_key("scrcpy", "ㅁ", 1, STATUS),
                         (1, ("connect_all", None)))
        self.assertEqual(tui_pages.handle_page_key("scrcpy", "r", 1, STATUS),
                         (1, ("refresh", None)))
        self.assertEqual(
            tui_pages.handle_page_key("scrcpy", "r", 0, {"scrcpy": {"devices": []}}),
            (0, ("refresh", None)))
        self.assertEqual(
            tui_pages.handle_page_key("scrcpy", "enter", 0, {"scrcpy": {"devices": []}}),
            (0, None))

    def test_navigation_and_wasd_wrap(self):
        sel, action = tui_pages.handle_page_key("scrcpy", "s", 0, STATUS)
        self.assertEqual((sel, action), (1, None))
        sel, action = tui_pages.handle_page_key("scrcpy", "s", 1, STATUS)
        self.assertEqual((sel, action), (0, None))
        sel, action = tui_pages.handle_page_key("scrcpy", "w", 0, STATUS)
        self.assertEqual((sel, action), (1, None))
        sel, action = tui_pages.handle_page_key("scrcpy", "down", 1, STATUS)
        self.assertEqual((sel, action), (0, None))
        # a는 이동(left)이 아니라 전체 연결이다
        self.assertEqual(tui_pages.handle_page_key("scrcpy", "a", 0, STATUS)[0], 0)


class TuiAndWebParityTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(core._reset_cache)

    def test_web_render_and_meta_use_same_page_items_as_tui(self):
        with mock.patch.object(core, "scrcpy_cached_list",
                               return_value={"devices": DEVICES, "error": "",
                                             "ok": True, "loading": False}), \
                mock.patch.object(tui_page, "_status_snapshot", {"services": []}):
            meta = tui_page.page_sel_meta("scrcpy", 1, checked=["R5CM1234"])
            web_frame = tui_page.render("scrcpy", 0, 80, 24, "IDLE",
                                        page_selected=1,
                                        page_checked=["R5CM1234"])
        self.assertEqual(meta["view"], "scrcpy")
        self.assertEqual(meta["count"], 2)
        self.assertEqual(meta["sel"], 1)
        self.assertEqual(meta["item"]["serial"], "R5CM1234")
        self.assertTrue(meta["item"]["checked"])
        web_plain = tui.ANSI_RE.sub("", web_frame)
        tui_frame = tui_pages.render_page_frame(
            "scrcpy", STATUS, width=80, height=24, color=False, selected=1,
            checked=["R5CM1234"])
        self.assertEqual(web_plain, tui_frame)
        self.assertIn("[x]", web_plain)
        self.assertIn("[ ]", web_plain)
        self.assertIn(tui_pages.SCRCPY_PAGE_HINT, web_plain)

    def test_page_action_payload_uses_shared_key_logic(self):
        started = []
        refreshed = []
        with mock.patch.object(tui_page, "_status_snapshot", {"services": []}), \
                mock.patch.object(core, "scrcpy_cached_list",
                                  return_value={"devices": DEVICES, "error": "",
                                                "ok": True, "loading": False}), \
                mock.patch.object(core, "scrcpy_start_connect",
                                  side_effect=lambda serials=None: (
                                      started.append(serials) or (True, "연결 중..."))), \
                mock.patch.object(core, "scrcpy_refresh_async",
                                  side_effect=lambda: refreshed.append(True)):
            data = tui_page.page_action_payload(
                {"view": "scrcpy", "key": "enter", "sel": 0, "checked": []})
            self.assertEqual(data["action"], "connect")
            self.assertEqual(data["serials"], ["adb-R3KLAAA-abcde"])
            data = tui_page.page_action_payload(
                {"view": "scrcpy", "key": "enter", "sel": 1,
                 "checked": ["R5CM1234"]})
            self.assertEqual(data["serials"], ["R5CM1234"])
            data = tui_page.page_action_payload(
                {"view": "scrcpy", "key": "a", "sel": 0, "checked": ["R5CM1234"]})
            self.assertEqual(data["action"], "connect_all")
            self.assertEqual(started[-1], None)
            data = tui_page.page_action_payload(
                {"view": "scrcpy", "key": "r", "sel": 0, "checked": []})
            self.assertEqual(data["action"], "refresh")
            self.assertTrue(refreshed)
            self.assertEqual(
                tui_page.page_action_payload(
                    {"view": "scrcpy", "key": "space", "sel": 1, "checked": []})["checked"],
                True)
            self.assertEqual(
                tui_page.page_action_payload(
                    {"view": "scrcpy", "key": "space", "sel": 1,
                     "checked": ["R5CM1234"]})["checked"],
                False)
        for bad in ({"view": "services", "key": "enter"}, {"view": "scrcpy", "key": "z"},
                    {"view": "scrcpy", "key": "enter", "sel": "x"},
                    {"view": "scrcpy", "key": "enter",
                     "checked": [f"dev{i}" for i in range(core.MAX_SERIALS + 1)]}):
            with self.subTest(body=bad):
                with self.assertRaises(tui_page.PageActionError) as ctx:
                    tui_page.page_action_payload(bad)
                self.assertEqual(ctx.exception.status, 400)

    def test_web_wiring_forwards_keys_to_server_without_duplicate_logic(self):
        page = page_source()
        self.assertIn("SS.pageViews", page)
        self.assertIn("q.set('chk'", page)
        self.assertIn("function pageScrcpyKey", page)
        self.assertIn("fetch('/api/page/action'", page)
        self.assertIn("pageScrcpyKey('enter')", page)
        self.assertIn("pageScrcpyKey('space')", page)
        self.assertIn("pageScrcpyKey('a')", page)
        self.assertIn("pageScrcpyKey('r')", page)
        self.assertNotIn("connect-scrcpy", page)
        self.assertNotIn("scrcpy_start_connect", page)
        html = tui_page.page_html(8777, str(HERE / "tray-config.json"))
        idx = html.index("SS = ") + len("SS = ")
        ss, _ = json.JSONDecoder().raw_decode(html[idx:])
        self.assertEqual(ss["pageViews"], list(tui_pages.PAGE_TITLES))
        self.assertIn("scrcpy", ss["pageViews"])
        self.assertIn('data-view="scrcpy"', html)
        self.assertIn(">Phones</button>", html)

    def test_tui_source_wires_scrcpy_page_state_and_actions(self):
        src = (HERE / "tui.py").read_text(encoding="utf-8")
        self.assertIn("page_checked = set()", src)
        self.assertIn("page_checked.clear()", src)
        self.assertIn('core.scrcpy_cached_list()', src)
        self.assertIn("core.scrcpy_start_connect(value)", src)
        self.assertIn("core.scrcpy_start_connect(None)", src)
        self.assertIn("core.scrcpy_refresh_async()", src)
        self.assertIn("checked=page_checked_marks", src)
        self.assertIn("core.scrcpy_connect_status()", src)
        # scrcpy 페이지도 PAGE_TITLES 하나로 탭 전환·렌더·키 처리가 공유된다
        self.assertIn('"scrcpy"', (HERE / "tui_pages.py").read_text(encoding="utf-8"))
        self.assertIn('"scrcpy": ("Phones", "Phn")',
                      (HERE / "tui_shell.py").read_text(encoding="utf-8"))


class HttpPageActionApiTest(unittest.TestCase):
    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("monitor_server_scrcpy",
                                                      HERE / "monitor-server.py")
        self.server_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.server_mod)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.config = base / "tray-config.json"
        self.config.write_text(json.dumps({
            "appName": "silent-hub",
            "services": [{"name": "svc", "process": "python", "match": "x", "port": 0, "task": ""}],
            "voice": {"backend": "builtin", "backends": {
                "builtin": {"service": "wakeword@control-chat-ui"},
                "glassist": {"service": "glassist"}}},
            "tui": {"theme": "crt-green",
                    "keybindings": {"prevView": "left", "nextView": "right"}},
        }), encoding="utf-8")
        self.token = "test-scrcpy-token"  # secret-ok
        handler = self.server_mod.make_handler(str(self.config), self.token,
                                               str(base / "auth.json"), 0)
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
        data = json.dumps(body).encode("utf-8") if body is not None else None
        hdrs = dict(headers or {})
        if data is not None:
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_frame_and_page_meta_render_scrcpy_with_checked_marks(self):
        listing = {"devices": DEVICES, "error": "", "ok": True, "loading": False}
        with mock.patch.object(core, "scrcpy_cached_list", return_value=listing), \
                mock.patch.object(tui_page, "_status_snapshot", {"services": []}):
            status, data = self._request(
                "GET", "/api/frame?view=scrcpy&w=80&h=24&sel=0&chk=R5CM1234&t=" + self.token)
        self.assertEqual(status, 200)
        plain = tui.ANSI_RE.sub("", data["ansi"])
        self.assertIn("안드로이드 폰 연결", plain)
        self.assertIn("[x] [USB] R5CM1234", plain)
        self.assertIn("adb-R3KLAAA-abcde", plain)
        self.assertEqual(data["page"]["view"], "scrcpy")
        self.assertEqual(data["page"]["count"], 2)
        self.assertEqual(data["page"]["item"]["serial"], "adb-R3KLAAA-abcde")
        self.assertFalse(data["page"]["item"]["checked"])

    def test_post_page_action_requires_auth_and_origin(self):
        status, data = self._request("POST", "/api/page/action",
                                     {"view": "scrcpy", "key": "a", "sel": 0, "checked": []})
        self.assertEqual(status, 401)
        self.assertEqual(data["error"], "unauthorized")
        status, data = self._request(
            "POST", "/api/page/action?t=" + self.token,
            {"view": "scrcpy", "key": "a", "sel": 0, "checked": []},
            headers={"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        self.assertEqual(data["error"], "bad origin")

    def test_post_page_action_connects_through_shared_handler(self):
        listing = {"devices": DEVICES, "error": "", "ok": True, "loading": False}
        started = []
        with mock.patch.object(core, "scrcpy_cached_list", return_value=listing), \
                mock.patch.object(tui_page, "_status_snapshot", {"services": []}), \
                mock.patch.object(core, "scrcpy_start_connect",
                                  side_effect=lambda serials=None: (
                                      started.append(serials) or (True, "연결 중..."))):
            status, data = self._request(
                "POST", "/api/page/action?t=" + self.token,
                {"view": "scrcpy", "key": "enter", "sel": 1, "checked": []},
                headers={"Origin": self.base})
            self.assertEqual(status, 200, data)
            self.assertEqual(data["action"], "connect")
            self.assertEqual(data["serials"], ["R5CM1234"])
            self.assertEqual(data["message"], "연결 중...")
            self.assertEqual(started, [["R5CM1234"]])
            status, data = self._request(
                "POST", "/api/page/action?t=" + self.token,
                {"view": "scrcpy", "key": "a", "sel": 0, "checked": []},
                headers={"Origin": self.base})
            self.assertEqual(status, 200, data)
            self.assertEqual(data["action"], "connect_all")
            self.assertEqual(started[-1], None)
            status, data = self._request(
                "POST", "/api/page/action?t=" + self.token,
                {"view": "scrcpy", "key": "space", "sel": 1, "checked": []},
                headers={"Origin": self.base})
            self.assertEqual(status, 200, data)
            self.assertEqual((data["action"], data["serial"], data["checked"]),
                             ("mark", "R5CM1234", True))

    def test_server_source_orders_origin_then_auth_before_payload(self):
        src = (HERE / "monitor-server.py").read_text(encoding="utf-8")
        block = src[src.index('parsed.path == "/api/page/action"'):]
        block = block[:block.index("return self.send_json(200, data)")]
        self.assertLess(block.index("self._origin_ok()"), block.index("self.authenticated(query)"))
        self.assertIn("tui_page.page_action_payload(body)", block)
        # 프레임 조회는 chk를 검증해 넘긴다
        self.assertIn("tui_page.parse_page_checked", src)
        self.assertIn("page_checked=page_checked", src)


if __name__ == "__main__":
    unittest.main()
