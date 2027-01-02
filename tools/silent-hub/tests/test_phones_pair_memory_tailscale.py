"""이슈 #139·#140 회귀 테스트: 무선 페어링 대상 기억(코드 미저장)과 Tailscale peer 폴백.

- 성공한 `adb pair`의 host:port만 tmp/scrcpy-pair.json에 저장하고 6자리 코드는
  파일·메시지·상태 어디에도 남기지 않는다.
- 저장값 검증(형식·오염된 상태 파일)과 원자적 저장, 실패한 페어링은 저장하지 않는다.
- TUI(`p`)·웹(Phones 페어링 대상 prompt) 입력칸은 마지막 성공 대상(host:port)만 기본값으로
  미리 채우고 6자리 코드는 미리 채우지 않는다.
- `read_device_details`의 Tailscale IPv4: `ip -4 addr show` CGNAT 주소가 없으면
  `tailscale status --json` peer 목록의 HostName·DNSName을 기기명과 맞춰 찾고,
  미매칭은 None(`-`)이다. fixture JSON만 쓰고 실제 네트워크·tailscale 호출은 하지 않는다.
"""
import json
import sys
import tempfile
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
import web.tui_page as tui_page  # noqa: E402


def _proc(stdout="", stderr="", returncode=0):
    return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)


TAILSCALE_FIXTURE = json.dumps({
    "BackendState": "Running",
    "Peer": {
        "nodekey:aaa": {
            "HostName": "galaxy-s23",
            "DNSName": "galaxy-s23.tail-house.ts.net.",
            "TailscaleIPs": ["100.101.102.103", "fd7a:115c:a1e0::1"],  # secret-ok: test fixture
            "OS": "android",
        },
        "nodekey:bbb": {
            "HostName": "pixel-8",
            "DNSName": "pixel-8.tail-house.ts.net.",
            "TailscaleIPs": ["100.64.9.9"],  # secret-ok: test fixture
            "OS": "android",
        },
    },
})


class PairTargetStateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.state = self.root / "tmp" / "scrcpy-pair.json"

    def test_save_and_load_last_pair_target_keeps_only_host_port(self):
        saved = core.save_last_pair_target("192.168.0.5:37000", path=self.state)
        self.assertEqual(saved, "192.168.0.5:37000")
        raw = self.state.read_text(encoding="utf-8")
        self.assertEqual(json.loads(raw), {"lastPairTarget": "192.168.0.5:37000"})
        self.assertEqual(core.load_last_pair_target(path=self.state), "192.168.0.5:37000")
        # 원자적 저장 임시 파일이 남지 않는다
        self.assertEqual(sorted(p.name for p in self.state.parent.iterdir()), ["scrcpy-pair.json"])

    def test_save_rejects_invalid_target_and_writes_nothing(self):
        for bad in ("192.168.0.5", "123456", "host;rm:1", "a b:37000", "999.1.1.1:70000", ""):
            with self.subTest(bad=bad):
                with self.assertRaises(core.ScrcpyError) as ctx:
                    core.save_last_pair_target(bad, path=self.state)
                self.assertNotIn("123456", str(ctx.exception))
        self.assertFalse(self.state.exists())

    def test_load_rejects_missing_or_corrupt_state(self):
        self.assertEqual(core.load_last_pair_target(path=self.root / "missing.json"), "")
        cases = [
            "{not json",
            json.dumps(["192.168.0.5:37000"]),
            json.dumps({"lastPairTarget": "192.168.0.5"}),
            json.dumps({"lastPairTarget": "123456"}),
            json.dumps({"lastPairTarget": "host;rm:1"}),
            json.dumps({"lastPairTarget": None}),
        ]
        for text in cases:
            with self.subTest(text=text):
                self.state.parent.mkdir(parents=True, exist_ok=True)
                self.state.write_text(text, encoding="utf-8")
                self.assertEqual(core.load_last_pair_target(path=self.state), "")

    def test_pair_device_success_records_target_without_code(self):
        with mock.patch.object(core_scrcpy, "pair_state_path", return_value=self.state):
            res = core.pair_device(
                "192.168.0.5:37000", "481516", adb="/opt/adb",
                runner=lambda argv, **kw: _proc(stdout="Successfully paired to 192.168.0.5:37000\n"))
        self.assertTrue(res["ok"])
        self.assertNotIn("481516", str(res))
        raw = self.state.read_text(encoding="utf-8")
        self.assertEqual(json.loads(raw), {"lastPairTarget": "192.168.0.5:37000"})
        self.assertNotIn("481516", raw)
        # record=False면 성공해도 상태 파일을 바꾸지 않는다
        with mock.patch.object(core_scrcpy, "pair_state_path", return_value=self.state):
            skipped = core.pair_device(
                "192.168.0.6:37001", "654321", adb="/opt/adb", record=False,
                runner=lambda argv, **kw: _proc(stdout="Successfully paired to 192.168.0.6:37001\n"))
        self.assertTrue(skipped["ok"])
        self.assertEqual(core.load_last_pair_target(path=self.state), "192.168.0.5:37000")

    def test_failed_pair_does_not_overwrite_last_target(self):
        core.save_last_pair_target("192.168.0.5:37000", path=self.state)
        with mock.patch.object(core_scrcpy, "pair_state_path", return_value=self.state):
            res = core.pair_device(
                "192.168.0.6:37001", "123456", adb="/opt/adb",
                runner=lambda argv, **kw: _proc(stderr="Failed: wrong code 123456\n", returncode=1))
        self.assertFalse(res["ok"])
        self.assertEqual(core.load_last_pair_target(path=self.state), "192.168.0.5:37000")
        self.assertNotIn("123456", self.state.read_text(encoding="utf-8"))
        self.assertNotIn("123456", str(res))

    def test_start_pair_success_persists_target_only(self):
        core_scrcpy._reset_cache()
        self.addCleanup(core_scrcpy._reset_cache)

        def runner(argv, **kw):
            return _proc(stdout="Successfully paired to 192.168.0.5:37000\n")

        with mock.patch.object(core_scrcpy, "pair_state_path", return_value=self.state), \
                mock.patch.object(core_scrcpy, "refresh_async", return_value=True):
            started, msg = core.start_pair("192.168.0.5:37000", "777888", runner=runner,
                                           adb="/opt/adb")
            self.assertTrue(started)
            self.assertEqual(msg, "페어링 중...")
            deadline = time.time() + 3
            while time.time() < deadline and core.scrcpy_pair_status()["running"]:
                time.sleep(0.01)
        status = core.scrcpy_pair_status()
        self.assertTrue(status["ok"])
        self.assertNotIn("777888", str(status))
        raw = self.state.read_text(encoding="utf-8")
        self.assertEqual(json.loads(raw), {"lastPairTarget": "192.168.0.5:37000"})
        self.assertNotIn("777888", raw)


class TailscalePeerFallbackTest(unittest.TestCase):
    def test_parse_tailscale_peers_extracts_hostnames_and_cgnat_ipv4(self):
        peers = core.parse_tailscale_peers(TAILSCALE_FIXTURE)
        self.assertEqual([p["hostName"] for p in peers], ["galaxy-s23", "pixel-8"])
        self.assertEqual(peers[0]["dnsName"], "galaxy-s23.tail-house.ts.net")
        # IPv6는 버리고 CGNAT IPv4만 남긴다
        self.assertEqual(peers[0]["ips"], ["100.101.102.103"])  # secret-ok: test fixture
        self.assertEqual(peers[1]["ips"], ["100.64.9.9"])  # secret-ok: test fixture
        for bad in ("", None, "not json", "[]", "{}", json.dumps({"Peer": None})):
            with self.subTest(bad=bad):
                self.assertEqual(core.parse_tailscale_peers(bad), [])

    def test_parse_tailscale_peers_drops_non_cgnat_and_handles_shapes(self):
        raw = json.dumps({"Peer": [
            {"HostName": "phone-a", "TailscaleIPs": ["192.168.0.5", "100.200.1.2", "100.64.1.2"]},  # secret-ok: test fixture
            {"HostName": "phone-b", "TailscaleIPs": "100.100.2.3"},  # secret-ok: test fixture
            "garbage",
        ]})
        peers = core.parse_tailscale_peers(raw)
        self.assertEqual(peers[0]["ips"], ["100.64.1.2"])  # secret-ok: test fixture
        self.assertEqual(peers[1]["ips"], ["100.100.2.3"])  # secret-ok: test fixture
        self.assertEqual(len(peers), 2)

    def test_match_tailscale_peer_ip_matches_normalized_device_names(self):
        peers = core.parse_tailscale_peers(TAILSCALE_FIXTURE)
        self.assertEqual(core.match_tailscale_peer_ip(peers, ["Galaxy S23"]), "100.101.102.103")  # secret-ok: test fixture
        self.assertEqual(core.match_tailscale_peer_ip(TAILSCALE_FIXTURE, "galaxy-s23"), "100.101.102.103")  # secret-ok: test fixture
        self.assertEqual(core.match_tailscale_peer_ip(peers, "galaxy-s23.tail-house.ts.net"), "100.101.102.103")  # secret-ok: test fixture
        self.assertEqual(core.match_tailscale_peer_ip(peers, ["Unknown", "pixel 8"]), "100.64.9.9")  # secret-ok: test fixture
        self.assertIsNone(core.match_tailscale_peer_ip(peers, "iPhone 15"))
        self.assertIsNone(core.match_tailscale_peer_ip(peers, ""))
        self.assertIsNone(core.match_tailscale_peer_ip(peers, []))
        self.assertIsNone(core.match_tailscale_peer_ip("not json", ["Galaxy S23"]))

    def _adb_runner(self, calls=None, ip_output="", device_name="Galaxy S23", model="SM-S911N"):
        def runner(argv, **kw):
            if calls is not None:
                calls.append(list(argv))
            if "settings" in argv:
                return _proc(stdout=device_name + "\n")
            if "getprop" in argv and "ro.product.model" in argv:
                return _proc(stdout=model + "\n")
            if "getprop" in argv:
                return _proc(stdout="34\n")
            if "dumpsys" in argv:
                return _proc(stdout="level: 76\n")
            if "ip" in argv:
                return _proc(stdout=ip_output)
            return _proc(stdout="")
        return runner

    def test_read_device_details_falls_back_to_tailscale_peer_list(self):
        calls = []
        details = core.read_device_details(
            "R5CM1234", runner=self._adb_runner(calls), adb="/opt/adb",
            tailscale_status=TAILSCALE_FIXTURE)
        self.assertEqual(details, {"api": 34, "battery": 76, "tailscaleIp": "100.101.102.103"})  # secret-ok: test fixture
        self.assertTrue(any("settings" in argv for argv in calls))
        self.assertTrue(any("ro.product.model" in argv for argv in calls))

    def test_read_device_details_prefers_adb_ip_over_tailscale_peers(self):
        calls = []
        tailscale_calls = []
        details = core.read_device_details(
            "R5CM1234",
            runner=self._adb_runner(calls, ip_output="7: tun0: inet 100.64.1.2/32 scope global tun0\n"),  # secret-ok: test fixture
            adb="/opt/adb", tailscale_status=TAILSCALE_FIXTURE,
            tailscale_runner=lambda argv, **kw: tailscale_calls.append(list(argv)))
        self.assertEqual(details["tailscaleIp"], "100.64.1.2")  # secret-ok: test fixture
        self.assertEqual(tailscale_calls, [])
        self.assertFalse(any("settings" in argv for argv in calls))

    def test_read_device_details_unmatched_peer_is_none_and_renders_dash(self):
        details = core.read_device_details(
            "R5CM1234", runner=self._adb_runner(device_name="Mystery Phone", model="X1"),
            adb="/opt/adb", tailscale_status=TAILSCALE_FIXTURE)
        self.assertIsNone(details["tailscaleIp"])
        self.assertEqual(tui_pages._tailscale_text(details["tailscaleIp"]), "-")

    def test_read_device_details_runs_tailscale_status_json_without_shell(self):
        tailscale_calls = []

        def tailscale_runner(argv, **kw):
            tailscale_calls.append((list(argv), dict(kw)))
            return _proc(stdout=TAILSCALE_FIXTURE)

        details = core.read_device_details(
            "R5CM1234", runner=self._adb_runner(), adb="/opt/adb",
            which=lambda name: "/opt/tailscale" if name == "tailscale" else None,
            tailscale_runner=tailscale_runner)
        self.assertEqual(details["tailscaleIp"], "100.101.102.103")  # secret-ok: test fixture
        self.assertEqual(len(tailscale_calls), 1)
        argv, kwargs = tailscale_calls[0]
        self.assertEqual(argv, ["/opt/tailscale", "status", "--json"])
        self.assertIs(kwargs["shell"], False)
        self.assertIn("timeout", kwargs)

    def test_read_device_details_skips_fallback_when_tailscale_is_unavailable(self):
        calls = []
        tailscale_calls = []
        details = core.read_device_details(
            "R5CM1234", runner=self._adb_runner(calls), adb="/opt/adb",
            which=lambda name: None,
            tailscale_runner=lambda argv, **kw: tailscale_calls.append(list(argv)))
        self.assertIsNone(details["tailscaleIp"])
        self.assertEqual(tailscale_calls, [])
        # tailscale이 없으면 기기명을 묻는 adb 호출을 하지 않는다
        self.assertFalse(any("settings" in argv for argv in calls))
        self.assertFalse(any("ro.product.model" in argv for argv in calls))

    def test_core_facade_reexports_pair_state_and_tailscale_helpers(self):
        for name in ("load_last_pair_target", "save_last_pair_target", "pair_state_path",
                     "parse_tailscale_peers", "match_tailscale_peer_ip"):
            with self.subTest(name=name):
                self.assertIs(getattr(core, name), getattr(core_scrcpy, name))


class PairTargetPrefillTest(unittest.TestCase):
    """이슈 #139 UI 연동: TUI·웹 페어링 입력칸이 마지막 성공 대상만 미리 채우고 코드는 넣지 않는다."""

    TARGET = "192.168.0.5:37000"
    CODE = "123456"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.state = self.root / "tmp" / "scrcpy-pair.json"

    def _write_state(self, value):
        self.state.parent.mkdir(parents=True, exist_ok=True)
        self.state.write_text(json.dumps({"lastPairTarget": value}), encoding="utf-8")

    def _state_patch(self, path=None):
        return mock.patch.object(core_scrcpy, "pair_state_path", return_value=path or self.state)

    def test_tui_pair_input_default_prefills_last_target_only(self):
        core.save_last_pair_target(self.TARGET, path=self.state)
        with self._state_patch():
            seed = tui.pair_input_default()
        self.assertEqual(seed, self.TARGET)
        self.assertNotIn(self.CODE, seed)
        # 저장된 대상이 없으면 빈 기본값
        with self._state_patch(self.root / "missing.json"):
            self.assertEqual(tui.pair_input_default(), "")
        # 상태 파일에 6자리 코드 같은 값이 들어 있어도 host:port 형식이 아니면 미리 채우지 않는다
        self._write_state(self.CODE)
        with self._state_patch():
            self.assertEqual(tui.pair_input_default(), "")

    def test_tui_p_key_opens_pair_input_with_prefill(self):
        src = (HERE / "tui.py").read_text(encoding="utf-8")
        self.assertIn('if page_view == "scrcpy" and kl == "p":', src)
        # 페어링 입력을 열 때만 헬퍼로 기본값을 채운다(코드를 기본값으로 넣는 곳은 없다)
        self.assertEqual(src.count("page_pair_input = pair_input_default()"), 1)

    def test_web_scrcpy_meta_carries_last_target_without_code(self):
        core.save_last_pair_target(self.TARGET, path=self.state)
        listing = {"devices": [], "error": "", "ok": True, "loading": False}
        with self._state_patch(), \
                mock.patch.object(tui_page, "_status_snapshot", {"services": []}), \
                mock.patch.object(core, "scrcpy_cached_list", return_value=listing):
            meta = tui_page.page_sel_meta("scrcpy", 0)
            services_meta = tui_page.page_sel_meta("services", 0)
        self.assertEqual(meta.get("pairTarget"), self.TARGET)
        self.assertNotIn(self.CODE, json.dumps(meta, ensure_ascii=False))
        # 다른 탭 메타에는 페어링 기본값이 실리지 않는다
        self.assertNotIn("pairTarget", services_meta)

    def test_web_scrcpy_meta_omits_prefill_for_tampered_code_state(self):
        self._write_state(self.CODE)
        listing = {"devices": [], "error": "", "ok": True, "loading": False}
        with self._state_patch(), \
                mock.patch.object(tui_page, "_status_snapshot", {"services": []}), \
                mock.patch.object(core, "scrcpy_cached_list", return_value=listing):
            meta = tui_page.page_sel_meta("scrcpy", 0)
        self.assertEqual(meta.get("pairTarget"), "")
        self.assertNotIn(self.CODE, json.dumps(meta, ensure_ascii=False))

    def test_web_pair_prompt_prefills_from_page_meta_and_never_stores_code(self):
        js = (HERE / "web" / "page_monitor.js").read_text(encoding="utf-8")
        start = js.index("function lastPairTarget()")
        end = js.index("async function pageScrcpyKey", start)
        pair_js = js[start:end]
        # 대상 prompt의 두 번째 인자(기본값)로만 마지막 성공 대상을 넘긴다
        self.assertIn("pageMeta.pairTarget", pair_js)
        self.assertIn("prompt('페어링 대상 host:port (예: 192.168.0.10:37000)', lastPairTarget())", pair_js)
        # 코드 prompt에는 기본값을 주지 않고, 코드를 저장·로깅하지 않는다
        self.assertIn("const code = prompt('페어링 코드 (6자리, 저장·로그에 남지 않습니다)');", pair_js)
        self.assertIn("body: JSON.stringify({ view: 'scrcpy', key: 'pair', target, code })", pair_js)
        for forbidden in ("localStorage", "sessionStorage", "document.cookie", "console."):
            self.assertNotIn(forbidden, pair_js)


if __name__ == "__main__":
    unittest.main()
