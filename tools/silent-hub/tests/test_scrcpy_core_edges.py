"""core_scrcpy.py 경계·오류 계약 회귀 테스트.

기존 test_scrcpy_tui.py가 다루지 않는 가장자리만 고정한다.
- 시리얼 길이·개수 경계와 반복 불가능한 입력의 fail-closed(ScrcpyError)
- 장치 목록 정규화(대소문자 kind, 알 수 없는 kind, 240자 절단, serial 없는 행)
- _friendly_error의 Exception: 접두 제거·노이즈 줄 건너뛰기·240자 절단·폴백 문구
- list_devices/connect_devices의 OSError·타임아웃·비정상 종료·빈 출력 경로
- 캐시 강제 조회의 예외 흡수, 갱신 중복 방지, connect_status 복사본
"""
import subprocess
import sys
import tempfile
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


def _proc(stdout="", stderr="", returncode=0):
    return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)


class FakeRunner:
    def __init__(self, result=None, error=None):
        self.calls = []
        self.result = result if result is not None else _proc()
        self.error = error

    def __call__(self, argv, **kwargs):
        self.calls.append((list(argv), dict(kwargs)))
        if self.error is not None:
            raise self.error
        return self.result


class SerialBoundaryTest(unittest.TestCase):
    def test_serial_length_boundary_is_128_chars(self):
        self.assertEqual(core.validate_serial("a" * 128), "a" * 128)
        with self.assertRaises(core.ScrcpyError):
            core.validate_serial("a" * 129)

    def test_validate_serials_max_count_and_dedupe_before_limit(self):
        max_count = core.MAX_SERIALS
        serials = [f"dev-{i}" for i in range(max_count)]
        self.assertEqual(core.validate_serials(serials), serials)
        with self.assertRaises(core.ScrcpyError):
            core.validate_serials(serials + ["one-more"])
        # 중복은 개수에 포함하지 않는다
        many_dupes = [f"dev-{i % max_count}" for i in range(max_count * 3)]
        self.assertEqual(len(core.validate_serials(many_dupes)), max_count)

    def test_non_iterable_and_mapping_inputs_fail_closed(self):
        for bad in (123, 4.5, object(), {"R3KL": 1}, {}, b"R3KL", bytearray(b"R3KL")):
            with self.subTest(bad=type(bad).__name__):
                with self.assertRaises(core.ScrcpyError):
                    core.validate_serials(bad)

    def test_generators_tuples_and_sets_are_still_accepted(self):
        self.assertEqual(core.validate_serials(iter(["A1", "B2"])), ["A1", "B2"])
        self.assertEqual(core.validate_serials(("A1", "B2")), ["A1", "B2"])
        self.assertEqual(sorted(core.validate_serials({"A1", "B2"})), ["A1", "B2"])

    def test_build_command_rejects_non_list_serials_with_scrcpy_error(self):
        tmp = Path(tempfile.mkdtemp(prefix="scrcpy-edge-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, True))
        with self.assertRaises(core.ScrcpyError):
            core.build_command(serials=5, platform="posix", base_dir=tmp)

    def test_start_connect_rejects_non_iterable_serials_without_raising(self):
        core._reset_cache()
        self.addCleanup(core._reset_cache)
        started, msg = core_scrcpy.start_connect(123)
        self.assertFalse(started)
        self.assertIn("invalid serial", msg)
        self.assertFalse(core_scrcpy.connect_status()["running"])


class DeviceListEdgeTest(unittest.TestCase):
    def test_kind_is_normalized_and_unknown_kind_falls_back_to_usb(self):
        rows = [
            {"serial": "W1", "kind": "WIRELESS"},
            {"serial": "W2", "kind": "  Wireless  "},
            {"serial": "B1", "kind": "bluetooth"},
            {"serial": "U1"},
            {"serial": "U2", "kind": None},
        ]
        devices = {d["serial"]: d for d in core.parse_device_list(
            __import__("json").dumps(rows))}
        for serial in ("W1", "W2"):
            self.assertEqual(devices[serial]["kind"], "wireless")
            self.assertEqual(devices[serial]["adbTarget"],
                             serial + "._adb-tls-connect._tcp")
        for serial in ("B1", "U1", "U2"):
            self.assertEqual(devices[serial]["kind"], "usb")
            self.assertEqual(devices[serial]["adbTarget"], serial)

    def test_address_and_adb_target_are_capped_at_240_chars(self):
        long_value = "h" * 300
        devices = core.parse_device_list(__import__("json").dumps([{
            "serial": "S1", "kind": "wireless",
            "address": long_value, "adbTarget": long_value,
        }]))
        self.assertEqual(len(devices[0]["address"]), 240)
        self.assertEqual(len(devices[0]["adbTarget"]), 240)
        # address가 없으면 시리얼이 기본 주소가 된다
        defaulted = core.parse_device_list('[{"serial": "S2"}]')[0]
        self.assertEqual(defaulted["address"], "S2")

    def test_rows_without_valid_serial_are_skipped(self):
        rows = [
            {"kind": "usb"},
            {"serial": ""},
            {"serial": " bad"},
            {"serial": "--list"},
            {"serial": "OK1"},
        ]
        devices = core.parse_device_list(__import__("json").dumps(rows))
        self.assertEqual([d["serial"] for d in devices], ["OK1"])
        self.assertEqual(core.parse_device_list('[{"serial": "bad;rm"}]'), [])


class FriendlyErrorEdgeTest(unittest.TestCase):
    def test_exception_prefix_stripped_and_noise_lines_skipped(self):
        text = (
            "At line:1 char:1\r\n"
            "+ throw 'boom'\r\n"
            "~~~\r\n"
            "CategoryInfo : OperationStopped\r\n"
            "Exception: device offline\r\n"
            "second line ignored\r\n"
        )
        self.assertEqual(core_scrcpy._friendly_error(text, 1), "device offline")

    def test_only_noise_or_empty_uses_exit_code_fallback(self):
        for text in ("", "   \n", "At line:1 char:1\n+ x\n~~~\nCategoryInfo : y\n"):
            with self.subTest(text=text):
                self.assertEqual(core_scrcpy._friendly_error(text, 7),
                                 "scrcpy 스크립트 실행 실패 (exit 7)")

    def test_exception_prefix_without_text_is_skipped(self):
        text = "Exception:   \nreal failure\n"
        self.assertEqual(core_scrcpy._friendly_error(text, 1), "real failure")

    def test_first_meaningful_line_is_truncated_to_240_chars(self):
        message = core_scrcpy._friendly_error("x" * 300 + "\nnext", 1)
        self.assertEqual(message, "x" * 240)

    def test_adb_not_found_messages_are_case_insensitive(self):
        self.assertIn("adb를 찾을 수 없습니다", core_scrcpy._friendly_error("ADB NOT FOUND", 1))
        self.assertIn("adb를 찾을 수 없습니다",
                      core_scrcpy._friendly_error("wrapper: adb or scrcpy not found: x", 1))

    def test_powershell7_location_header_is_skipped_for_real_message(self):
        text = (
            "Exception: C:\\repo\\tools\\silent-hub\\scrcpy\\connect-scrcpy.ps1:275\n"
            "Line |\n"
            " 275 | if ($failures.Count -gt 0) { throw ($failures -join '; ') }\n"
            "     | ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~\n"
            "     | Phone adb-R5CWC3255KY-bOnbfx is not paired with this PC.\n"
        )
        message = core_scrcpy._friendly_error(text, 1)
        self.assertEqual(message, "Phone adb-R5CWC3255KY-bOnbfx is not paired with this PC.")
        self.assertNotIn("connect-scrcpy.ps1", message)

    def test_powershell51_location_line_keeps_message_text(self):
        text = (
            "C:\\repo\\connect-scrcpy.ps1 : Phone adb-X is not paired with this PC.\n"
            "At line:1 char:1\n"
            "+ .\\connect-scrcpy.ps1 -Serial adb-X\n"
            "+ ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~\n"
            "    + CategoryInfo          : OperationStopped: (:) [], Exception\n"
        )
        self.assertEqual(core_scrcpy._friendly_error(text, 1),
                         "Phone adb-X is not paired with this PC.")


class ListAndConnectEdgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scrcpy-list-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, True))

    def test_list_devices_generic_oserror_is_reported(self):
        runner = FakeRunner(error=OSError("permission denied"))
        res = core.list_devices(runner=runner, platform="posix", base_dir=self.tmp)
        self.assertFalse(res["ok"])
        self.assertEqual(res["devices"], [])
        self.assertIn("실행할 수 없습니다", res["error"])
        self.assertIn("permission denied", res["error"])

    def test_list_devices_nonzero_uses_stdout_when_stderr_empty(self):
        runner = FakeRunner(_proc(stdout="adb not found", stderr="", returncode=1))
        res = core.list_devices(runner=runner, platform="posix", base_dir=self.tmp)
        self.assertFalse(res["ok"])
        self.assertIn("adb를 찾을 수 없습니다", res["error"])

    def test_list_devices_blank_stdout_is_an_error(self):
        runner = FakeRunner(_proc(stdout="  \n\t", returncode=0))
        res = core.list_devices(runner=runner, platform="posix", base_dir=self.tmp)
        self.assertFalse(res["ok"])
        self.assertIn("비어 있습니다", res["error"])

    def test_timeouts_are_passed_explicitly(self):
        runner = FakeRunner(_proc(stdout="[]"))
        core.list_devices(runner=runner, platform="posix", base_dir=self.tmp)
        core.connect_devices(["R3KL"], runner=runner, platform="posix", base_dir=self.tmp)
        self.assertEqual(runner.calls[0][1]["timeout"], core.LIST_TIMEOUT_SECONDS)
        self.assertEqual(runner.calls[1][1]["timeout"], core.CONNECT_TIMEOUT_SECONDS)
        self.assertIs(runner.calls[0][1]["shell"], False)
        self.assertIs(runner.calls[1][1]["shell"], False)

    def test_connect_devices_failure_keeps_friendly_error_and_serials(self):
        runner = FakeRunner(_proc(stderr="Exception: device offline\n", returncode=2))
        res = core.connect_devices(["R3KL"], runner=runner, platform="posix",
                                   base_dir=self.tmp)
        self.assertFalse(res["ok"])
        self.assertEqual(res["serials"], ["R3KL"])
        self.assertEqual(res["message"], "device offline")
        self.assertEqual(res["error"], "device offline")

    def test_connect_devices_timeout_and_oserror_messages(self):
        for error, expected in (
            (subprocess.TimeoutExpired("x", 1), "시간이 초과"),
            (OSError("cannot exec"), "실행할 수 없습니다"),
            (FileNotFoundError("missing"), "찾을 수 없습니다"),
        ):
            with self.subTest(error=type(error).__name__):
                runner = FakeRunner(error=error)
                res = core.connect_devices(["R3KL"], runner=runner, platform="posix",
                                           base_dir=self.tmp)
                self.assertFalse(res["ok"])
                self.assertEqual(res["serials"], ["R3KL"])
                self.assertIn(expected, res["message"])
                self.assertEqual(res["message"], res["error"])

    def test_connect_message_uses_last_stdout_line_and_caps_at_240(self):
        runner = FakeRunner(_proc(stdout="first line\n\n  last line  \n"))
        res = core.connect_devices(["R3KL"], runner=runner, platform="posix",
                                   base_dir=self.tmp)
        self.assertTrue(res["ok"])
        self.assertEqual(res["message"], "last line")

        long_line = "y" * 300
        runner = FakeRunner(_proc(stdout=long_line + "\n"))
        res = core.connect_devices(["R3KL"], runner=runner, platform="posix",
                                   base_dir=self.tmp)
        self.assertEqual(res["message"], "y" * 240)

    def test_connect_message_when_stdout_empty_mentions_target_count(self):
        runner = FakeRunner(_proc(stdout=""))
        res = core.connect_devices(["A1", "B2"], runner=runner, platform="posix",
                                   base_dir=self.tmp)
        self.assertTrue(res["ok"])
        self.assertEqual(res["message"], "2대 연결 요청 완료")
        res = core.connect_devices(None, runner=runner, platform="posix", base_dir=self.tmp)
        self.assertEqual(res["message"], "전체 연결 요청 완료")


class CacheEdgeTest(unittest.TestCase):
    def setUp(self):
        core._reset_cache()
        self.addCleanup(core._reset_cache)

    def test_force_refresh_captures_unexpected_runner_exception(self):
        runner = FakeRunner(error=RuntimeError("boom"))
        res = core.cached_list(force=True, runner=runner, platform="posix")
        self.assertFalse(res["ok"])
        self.assertEqual(res["devices"], [])
        self.assertEqual(res["error"], "boom")
        self.assertFalse(res["loading"])

    def test_stale_cache_spawns_only_one_background_refresh(self):
        gate = threading.Event()
        started = threading.Event()
        calls = []

        def runner(argv, **kwargs):
            calls.append(argv)
            started.set()
            gate.wait(2)
            return _proc(stdout='[{"serial": "OK1"}]')

        core_scrcpy._list_cache.update({"at": time.monotonic() - 60,
                                 "data": {"ok": True, "devices": [], "error": ""},
                                 "refreshing": False})
        first = core.cached_list(runner=runner, platform="posix")
        self.assertTrue(started.wait(5))
        self.assertFalse(first["loading"])
        # 갱신 중에는 두 번째 호출이 새 스레드를 띄우지 않는다
        second = core.cached_list(runner=runner, platform="posix")
        self.assertEqual(len(calls), 1)
        self.assertFalse(second["loading"])
        gate.set()
        deadline = time.time() + 5
        while time.time() < deadline and core_scrcpy._list_cache["refreshing"]:
            time.sleep(0.02)
        self.assertEqual(len(calls), 1)
        self.assertFalse(core_scrcpy._list_cache["refreshing"])
        self.assertEqual(core_scrcpy._list_cache["data"]["devices"][0]["serial"], "OK1")

    def test_refresh_async_returns_false_while_refreshing(self):
        core_scrcpy._list_cache["refreshing"] = True
        self.assertFalse(core.refresh_async(runner=FakeRunner()))
        core_scrcpy._list_cache["refreshing"] = False
        done = threading.Event()

        def runner(argv, **kwargs):
            done.set()
            return _proc(stdout="[]")

        self.assertTrue(core.refresh_async(runner=runner, platform="posix"))
        self.assertTrue(done.wait(5))

    def test_copy_list_none_is_loading_placeholder(self):
        self.assertEqual(core_scrcpy._copy_list(None),
                         {"ok": True, "devices": [], "error": "", "loading": True})

    def test_start_connect_default_and_failure_messages(self):
        refreshed = []
        for result, expected in (
            ({"ok": True, "serials": [], "message": ""}, "연결 요청 완료"),
            ({"ok": False, "serials": [], "message": ""}, "연결 실패"),
            ({"ok": True, "serials": [], "message": "연결 완료"}, "연결 완료"),
        ):
            with self.subTest(result=result):
                refreshed_done = threading.Event()

                def fake_refresh(**kw):
                    refreshed.append(True)
                    refreshed_done.set()
                    return True

                with mock.patch.object(core_scrcpy, "connect_devices",
                                       return_value=result), \
                        mock.patch.object(core_scrcpy, "refresh_async", side_effect=fake_refresh):
                    started, _msg = core.start_connect(["R5CM1234"])
                    self.assertTrue(started)
                    self.assertTrue(refreshed_done.wait(5))
                    deadline = time.time() + 5
                    while time.time() < deadline and core.connect_status()["running"]:
                        time.sleep(0.02)
                self.assertEqual(core.connect_status()["message"], expected)
        self.assertTrue(refreshed)

    def test_start_connect_exception_is_reported_not_raised(self):
        refreshed_done = threading.Event()

        def fake_refresh(**kw):
            refreshed_done.set()
            return True

        with mock.patch.object(core_scrcpy, "connect_devices",
                               side_effect=RuntimeError("bad state")), \
                mock.patch.object(core_scrcpy, "refresh_async", side_effect=fake_refresh):
            started, _msg = core.start_connect(["R5CM1234"])
            self.assertTrue(started)
            self.assertTrue(refreshed_done.wait(5))
            deadline = time.time() + 5
            while time.time() < deadline and core.connect_status()["running"]:
                time.sleep(0.02)
        self.assertEqual(core.connect_status()["message"], "연결 실패: bad state")

    def test_connect_status_returns_a_copy_of_serials(self):
        core_scrcpy._connect.update({"running": False, "message": "m", "serials": ["A1"]})
        status = core.connect_status()
        status["serials"].append("MUTATED")
        self.assertEqual(core.connect_status()["serials"], ["A1"])


if __name__ == "__main__":
    unittest.main()
