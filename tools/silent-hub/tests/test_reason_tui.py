# Reason Network TUI·웹 공용 페이지 회귀 테스트.
# 실제 reason CLI·MCP·네트워크 없이 모의 러너로만 검증한다.
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import core  # noqa: E402
import core_reason  # noqa: E402
import tui  # noqa: E402
import tui_pages  # noqa: E402
from tui_style import _disp_width  # noqa: E402


def _proc(stdout="", stderr="", returncode=0):
    return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)


def _status_from_members(members):
    return {"ok": True, "installed": True, "state": "ok", "source": "mcp list_team",
            "error": "", "message": "", "loading": False, "members": members}


class ReasonCoreTest(unittest.TestCase):
    def setUp(self):
        core_reason._reset_cache()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)

    def tearDown(self):
        core_reason._reset_cache()

    def test_missing_cli_returns_clean_missing_state_without_crash(self):
        def no_which(name):
            return None

        res = core_reason.list_team(runner=lambda *a, **k: self.fail("must not run"),
                                    which=no_which, home=self.home)
        self.assertFalse(res["ok"])
        self.assertFalse(res["installed"])
        self.assertEqual(res["state"], "missing")
        self.assertIn("설치", res["error"])
        self.assertEqual(res["members"], [])

        cached = core_reason.cached_status(force=True, which=no_which, home=self.home)
        self.assertEqual(cached["state"], "missing")
        self.assertFalse(cached["installed"])
        # page 계약: 멤버 0개, 렌더 크래시 없음, 선택 행 없음
        status = {"reason": cached}
        self.assertEqual(tui_pages.page_items("reason", status), [])
        frame = tui_pages.render_page_frame("reason", status, width=80, height=12,
                                            color=False)
        plain = tui.ANSI_RE.sub("", frame)
        self.assertIn("[Reason 네트워크]", plain)
        self.assertIn("설치", plain)
        self.assertNotIn("> ", plain)

    def test_parse_cli_who_json_mixed_online_unreachable_and_tiers(self):
        calls = []

        def runner(argv, **kwargs):
            calls.append((argv, kwargs))
            return _proc(stdout=(
                '[{"name":"duckapi","status":"online","unreachable":0,"tier":"push"},'
                '{"name":"desktop-2","status":"offline","unreachable":3,"tier":"pull"}]'
            ))

        which = lambda name: {"reason": "/opt/reason"}.get(name)
        res = core_reason.list_team(runner=runner, which=which, home=self.home)
        self.assertTrue(res["ok"])
        self.assertEqual(res["state"], "ok")
        self.assertEqual(res["source"], "reason network who")
        self.assertEqual([m["name"] for m in res["members"]], ["duckapi", "desktop-2"])
        self.assertEqual(res["members"][0], {
            "name": "duckapi", "status": "online", "unreachable": 0,
            "tier": "push", "online": None})
        self.assertEqual(res["members"][1], {
            "name": "desktop-2", "status": "offline", "unreachable": 3,
            "tier": "pull", "online": None})
        # shell=False, 타임아웃 5초, 허용 목록 argv만 사용
        self.assertEqual(calls[0][0], ["/opt/reason", "network", "who"])
        self.assertIs(calls[0][1]["shell"], False)
        self.assertEqual(calls[0][1]["timeout"], core_reason.REASON_TIMEOUT_SECONDS)
        self.assertEqual(core_reason.REASON_TIMEOUT_SECONDS, 5)

    def test_parse_mcp_list_team_stdio_response(self):
        seen = {}

        def runner(argv, **kwargs):
            seen["argv"] = argv
            seen["kwargs"] = kwargs
            text = ('{"members":[{"agent":"claude","status":"online","unreachable":0,"tier":"push"},'
                    '{"agent":"codex","status":"active","unreachable":2,"tier":"pull"}]}')
            lines = [
                '{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2025-06-18"}}',
                '{"jsonrpc":"2.0","id":2,"result":{"content":[{"type":"text","text":'
                + core_reason.json.dumps(text) + '}]}}',
            ]
            return _proc(stdout="\n".join(lines))

        which = lambda name: {"reason-network": "/opt/reason-network"}.get(name)
        res = core_reason.list_team(runner=runner, which=which, home=self.home)
        self.assertTrue(res["ok"])
        self.assertEqual(res["source"], "mcp list_team")
        self.assertEqual([m["name"] for m in res["members"]], ["claude", "codex"])
        self.assertEqual(res["members"][1]["unreachable"], 2)
        self.assertEqual(res["members"][1]["tier"], "pull")
        self.assertEqual(seen["argv"], ["/opt/reason-network", "mcp"])
        self.assertIs(seen["kwargs"]["shell"], False)
        self.assertIn('"name": "list_team"', seen["kwargs"]["input"])
        self.assertEqual(seen["kwargs"]["timeout"], 5)

    def test_parse_text_output_is_tolerant(self):
        raw = "\n".join([
            "● online",
            "NAME      STATUS    UNREACHABLE  TIER",
            "● duckapi online unreachable=0 push",
            "  desktop-2  offline  unreachable=3  pull",
            "noise",
            "----------",
        ])
        members = core_reason.parse_reason_who(raw)
        by_name = {m["name"]: m for m in members}
        self.assertIn("duckapi", by_name)
        self.assertEqual(by_name["duckapi"]["status"], "online")
        self.assertEqual(by_name["duckapi"]["unreachable"], 0)
        self.assertEqual(by_name["duckapi"]["tier"], "push")
        self.assertEqual(by_name["desktop-2"]["status"], "offline")
        self.assertEqual(by_name["desktop-2"]["unreachable"], 3)
        self.assertEqual(by_name["desktop-2"]["tier"], "pull")
        # 이름에 push/online 같은 단어가 들어가도 상태·tier로 오인하지 않는다
        only = core_reason.parse_reason_who("push-online-bot")
        self.assertEqual(only[0]["name"], "push-online-bot")
        self.assertEqual(only[0]["tier"], "")
        self.assertEqual(only[0]["status"], "")
        self.assertEqual(core_reason.parse_reason_who("[]"), [])
        self.assertEqual(core_reason.parse_reason_who("No members."), [])

    def test_text_table_ignores_prose_footer_lines_as_fake_members(self):
        # 실제 화면과 같은 표 + 설명 문장 꼬리: 예전에는 'no'·'To'·'push'가 가짜 멤버로 잡혔다.
        raw = "\n".join([
            "NAME                STATUS     UNREACHABLE  TIER",
            "silent              -          -            -",
            "microsoft-vs-code-  -          -            pull",
            "silent-agent        -          -            pull",
            "silent-agent-2      -          -            pull",
            "silent-sdk-agent    -          -            pull",
            "system32-agent      -          -            pull",
            "no offline devices are listed right now.",
            "To inspect a member, run reason network who.",
            "push messages are delivered to away devices on the pull tier.",
        ])
        members = core_reason.parse_reason_who(raw)
        self.assertEqual([m["name"] for m in members], [
            "silent", "microsoft-vs-code-", "silent-agent", "silent-agent-2",
            "silent-sdk-agent", "system32-agent"])
        self.assertEqual([m["tier"] for m in members], ["", "pull", "pull", "pull", "pull", "pull"])
        for m in members:
            self.assertEqual(m["status"], "")
            self.assertIsNone(m["unreachable"])
        # 마크다운 파이프 표도 같은 규칙으로 읽고 주변 설명 문장은 버린다.
        piped = "\n".join([
            "Intro sentence about the team.",
            "| name | status | unreachable | tier |",
            "| --- | --- | --- | --- |",
            "| silent | - | - | - |",
            "| agent-b | away | 2 | pull |",
            "push away pull",
        ])
        got = core_reason.parse_reason_who(piped)
        self.assertEqual([m["name"] for m in got], ["silent", "agent-b"])
        self.assertEqual(got[1]["status"], "away")
        self.assertEqual(got[1]["tier"], "pull")
        # 머리글 없는 한 줄 이름 목록은 그대로 동작한다.
        self.assertEqual(core_reason.parse_reason_who("silent\nsilent-agent")[1]["name"], "silent-agent")
        # 설명 문장만 있는 출력은 멤버 0개다.
        self.assertEqual(core_reason.parse_reason_who("no offline devices are listed now."), [])
        self.assertEqual(core_reason.parse_reason_who("To inspect a member, run reason who."), [])

    def test_timeout_and_error_outputs_are_friendly(self):
        def timeout_runner(argv, **kwargs):
            raise subprocess.TimeoutExpired(argv, 5)

        res = core_reason.list_team_cli(binary="reason", runner=timeout_runner)
        self.assertFalse(res["ok"])
        self.assertEqual(res["state"], "timeout")
        self.assertIn("초과", res["error"])
        self.assertIn("5초", res["error"])

        def os_error_runner(argv, **kwargs):
            raise OSError("boom")

        res = core_reason.list_team_cli(binary="reason", runner=os_error_runner)
        self.assertEqual(res["state"], "error")
        self.assertIn("실행할 수 없", res["error"])

        offline = lambda argv, **kw: _proc(stderr="Error: agent_network_offline", returncode=1)
        res = core_reason.list_team_cli(binary="reason", runner=offline)
        self.assertEqual(res["state"], "offline")
        self.assertIn("연결할 수 없", res["error"])
        self.assertIn("오프라인", res["error"])

        unauth = lambda argv, **kw: _proc(stderr="HTTP 401 unauthorized", returncode=1)
        res = core_reason.list_team_cli(binary="reason", runner=unauth)
        self.assertEqual(res["state"], "auth")
        self.assertIn("로그인", res["error"])

        garbage = lambda argv, **kw: _proc(stdout="\x01\x02###", returncode=0)
        res = core_reason.list_team_cli(binary="reason", runner=garbage)
        self.assertFalse(res["ok"])
        self.assertEqual(res["state"], "error")

        bad_json = lambda argv, **kw: _proc(stdout='{"error":"permission denied"}', returncode=0)
        res = core_reason.list_team_cli(binary="reason", runner=bad_json)
        self.assertFalse(res["ok"])
        self.assertIn("권한", res["error"])

    def test_fallback_to_cli_when_mcp_fails(self):
        def runner(argv, **kwargs):
            if argv[-1] == "mcp":
                return _proc(stderr="unknown subcommand", returncode=2)
            return _proc(stdout='[{"name":"duckapi","status":"online"}]')

        which = lambda name: {"reason-network": "/opt/reason-network",
                              "reason": "/opt/reason"}.get(name)
        res = core_reason.list_team(runner=runner, which=which, home=self.home)
        self.assertTrue(res["ok"])
        self.assertEqual(res["source"], "reason network who")
        self.assertEqual(res["members"][0]["name"], "duckapi")

    def test_cached_status_reuses_cache_until_reset(self):
        res = _status_from_members([{"name": "duckapi", "status": "online",
                                     "unreachable": 0, "tier": "push", "online": None}])
        with mock.patch.object(core_reason, "list_team", return_value=res) as lt:
            first = core_reason.cached_status(force=True)
            self.assertTrue(first["ok"])
            self.assertEqual(first["members"][0]["name"], "duckapi")
            self.assertEqual(lt.call_count, 1)
            again = core_reason.cached_status()
            self.assertEqual(again["members"][0]["name"], "duckapi")
            self.assertEqual(lt.call_count, 1)
            # 반환값은 복사본이라 호출자가 바꿔도 캐시가 오염되지 않는다
            again["members"][0]["name"] = "hacked"
            self.assertEqual(core_reason.cached_status()["members"][0]["name"], "duckapi")

    def test_local_only_security_boundary(self):
        # 원격 OAuth·HTTP 클라이언트·셸 실행 경로가 없다(로컬 CLI/MCP stdio만 호출)
        src = (HERE / "core_reason.py").read_text(encoding="utf-8")
        for forbidden in ("urllib", "http.client", "requests", "https://", "http://",
                          "mcp.reason.bot", "oauth/authorize", "oauth/token",
                          "shell=True"):
            self.assertNotIn(forbidden, src, forbidden)
        # 기본으로 켜지는 TUI·웹 경로는 core_reason 캐시만 읽는다
        tui_src = (HERE / "tui.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(tui_src.count("core.reason_cached_status()"), 1)
        self.assertIn("core.reason_refresh_async()", tui_src)
        web_src = (HERE / "web" / "tui_page.py").read_text(encoding="utf-8")
        self.assertIn('if view == "reason":', web_src)
        self.assertIn("core.reason_cached_status()", web_src)
        js = (HERE / "web" / "page_monitor.js").read_text(encoding="utf-8")
        self.assertIn("v === 'reason'", js)
        self.assertIn("view === 'reason'", js)
        # core.py가 공개 이름을 재수출한다
        self.assertEqual(core.parse_reason_who, core_reason.parse_reason_who)
        self.assertIn("reason", core.VIEW_ORDER)
        self.assertIn("reason", tui_pages.PAGE_TITLES)


class ReasonPageContractTest(unittest.TestCase):
    def setUp(self):
        self.members = [
            {"name": "duckapi", "status": "online", "unreachable": 0,
             "tier": "push", "online": None},
            {"name": "desktop-agent-long", "status": "offline", "unreachable": 3,
             "tier": "pull", "online": None},
            {"name": "lab", "status": "", "unreachable": None, "tier": "",
             "online": True},
        ]
        self.status = {"reason": _status_from_members(self.members)}

    def test_page_items_contract_and_keys(self):
        items = tui_pages.page_items("reason", self.status)
        self.assertEqual([i["name"] for i in items],
                         ["duckapi", "desktop-agent-long", "lab"])
        # 공용 계약: 항목 dict 복사본, 선택 이동·R 새로고침·Enter 상세
        items[0]["name"] = "mutated"
        self.assertEqual(tui_pages.page_items("reason", self.status)[0]["name"], "duckapi")
        sel, action = tui_pages.handle_page_key("reason", "s", 0, self.status)
        self.assertEqual((sel, action), (1, None))
        sel, action = tui_pages.handle_page_key("reason", "enter", 1, self.status)
        self.assertEqual(sel, 1)
        self.assertEqual(action[0], "detail")
        self.assertIn("desktop-agent-long", action[1])
        self.assertIn("offline", action[1])
        self.assertIn("unreachable 3", action[1])
        self.assertIn("pull", action[1])
        self.assertEqual(tui_pages.handle_page_key("reason", "r", 0, self.status)[1],
                         ("refresh", None))
        self.assertEqual(tui_pages.page_items("reason", {}), [])
        self.assertEqual(tui_pages.page_items("reason", {"reason": {"members": "bad"}}), [])

    def test_render_reason_columns_and_selection(self):
        frame = tui_pages.render_page_frame("reason", self.status, width=80, height=14,
                                           color=False, selected=1)
        plain = tui.ANSI_RE.sub("", frame)
        lines = plain.split("\n")
        self.assertEqual(len(lines), 14)
        for line in lines:
            self.assertLessEqual(_disp_width(line), 80)
        self.assertIn("[Reason 네트워크]", plain)
        # 헤더·열 제목·멤버 행·선택 표시
        self.assertIn("장비/에이전트", plain)
        self.assertIn("unreachable", plain)
        selected = [ln for ln in lines if ln.startswith("> ")]
        self.assertEqual(len(selected), 1)
        self.assertIn("desktop-agent-long", selected[0])
        self.assertIn("x DOWN", selected[0])
        # 상태·unreachable·tier 열이 모든 행에서 같은 열에 정렬된다
        member_lines = [ln for ln in lines if any(m["name"] in ln for m in self.members)]
        self.assertEqual(len(member_lines), 3)
        status_cols = []
        for name, status_text in (("duckapi", "online"),
                                  ("desktop-agent-long", "offline"),
                                  ("lab", "온라인")):
            row = next(ln for ln in lines if name in ln)
            status_cols.append(_disp_width(row[:row.index(status_text)]))
        self.assertEqual(len(set(status_cols)), 1, (status_cols, member_lines))
        tier_cols = []
        for name, tier in (("duckapi", "push"), ("desktop-agent-long", "pull")):
            row = next(ln for ln in lines if name in ln)
            tier_cols.append(_disp_width(row[:row.index(tier)]))
        self.assertEqual(len(set(tier_cols)), 1, tier_cols)
        # 체크박스 성격 필드가 없어도 online=True는 온라인으로 표시
        self.assertIn("온라인", plain)

    def test_reason_long_name_is_clipped_to_cap(self):
        long_name = "very-long-agent-session-name-over-cap"
        status = {"reason": _status_from_members([
            {"name": long_name, "status": "online", "unreachable": 0, "tier": "push"}]),
            "services": [], "ssh": {}, "overview": {}}
        frame = tui_pages.render_page_frame("reason", status, width=60, height=12, color=False)
        plain = tui.ANSI_RE.sub("", frame)
        self.assertNotIn(long_name, plain)
        self.assertIn("very-long-agent-se", plain)
        for line in plain.split("\n"):
            self.assertLessEqual(_disp_width(line), 60)


class PageColumnAlignmentTest(unittest.TestCase):
    """services·ssh·tasks·agents 페이지가 가장 긴 이름 폭에 맞춰 _pad로 열 정렬되는지."""

    def setUp(self):
        self.status = {
            "services": [
                {"name": "a", "alive": True, "port": 0, "portOk": False,
                 "expectedOff": False, "pids": [1]},
                {"name": "long-service-name", "alive": False, "port": 8080,
                 "portOk": False, "expectedOff": False, "pids": []},
            ],
            "sandbox": {"name": "Sandbox", "alive": False, "port": 0,
                        "portOk": False, "expectedOff": False},
            "ssh": {"state": "fresh", "ageSeconds": 5, "devices": [
                {"name": "d1", "ok": True, "ms": 12},
                {"name": "desktop-long", "ok": False, "error": "timeout"},
            ]},
            "overview": {
                "tasks": [
                    {"name": "t1", "state": "Ready"},
                    {"name": "nightly-task", "state": "Running", "last": "1m"},
                ],
                "processes": [
                    {"name": "p1", "pid": 7, "mem": 2},
                    {"name": "proc-long", "pid": 8, "mem": 3},
                ],
            },
        }

    def _columns(self, view, needles):
        frame = tui_pages.render_page_frame(view, self.status, width=80, height=14,
                                           color=False)
        lines = tui.ANSI_RE.sub("", frame).split("\n")
        cols = []
        for needle in needles:
            row = next(ln for ln in lines if needle in ln)
            cols.append(_disp_width(row[:row.index(needle)]))
        return cols

    def test_sub_columns_start_at_same_display_column_and_long_names_clip(self):
        cases = [
            ("services", ["켜짐 · PID 1", "꺼짐 · 포트 8080 무응답"]),
            ("services", ["켜짐 · PID 1", "꺼짐 · [Enter] 실행"]),
            ("ssh", ["SSH 연결됨 · 12ms", "SSH 실패 · timeout"]),
            ("tasks", ["Ready", "Running · 마지막 1m"]),
            ("agents", ["PID 7 · 2MB", "PID 8 · 3MB"]),
        ]
        for view, needles in cases:
            with self.subTest(view=view, needles=needles):
                cols = self._columns(view, needles)
                self.assertEqual(len(set(cols)), 1, (view, cols))
        # 상한(_NAME_CAP=28)보다 긴 이름은 잘라서 같은 이름 열 폭을 유지한다
        long_status = {"services": [
            {"name": "a", "alive": True, "port": 0, "portOk": False,
             "expectedOff": False, "pids": [1]},
            {"name": "x" * 60, "alive": True, "port": 0, "portOk": False,
             "expectedOff": False, "pids": [2]},
        ]}
        frame = tui_pages.render_page_frame("services", long_status, width=80, height=12,
                                            color=False)
        plain = tui.ANSI_RE.sub("", frame)
        self.assertNotIn("x" * 60, plain)
        rows = [ln for ln in plain.split("\n") if "켜짐" in ln]
        cols = [_disp_width(ln[:ln.index("켜짐")]) for ln in rows]
        self.assertEqual(cols[0], cols[1])
        self.assertEqual(cols[0], 2 + 6 + 1 + tui_pages._NAME_CAP + 2)

    def test_ssh_summary_row_does_not_shift_selection(self):
        frame = tui_pages.render_page_frame("ssh", self.status, width=80, height=12,
                                           color=False, selected=1)
        plain = tui.ANSI_RE.sub("", frame)
        selected = [ln for ln in plain.split("\n") if ln.startswith("> ")]
        self.assertEqual(len(selected), 1)
        self.assertIn("desktop-long", selected[0])


class ReasonWebAndTabsTest(unittest.TestCase):
    def test_web_frame_and_meta_use_shared_reason_cache(self):
        import web.tui_page as tui_page
        status = {"ok": True, "installed": True, "state": "ok", "source": "mcp list_team",
                  "error": "", "loading": False, "members": [
                      {"name": "duckapi", "status": "online", "unreachable": 0,
                       "tier": "push", "online": None}]}
        old = tui_page._status_snapshot
        tui_page._status_snapshot = {"services": []}
        try:
            with mock.patch.object(tui.core, "reason_cached_status", return_value=status):
                frame = tui_page.render("reason", 0, 80, 20, "IDLE", page_selected=0)
                meta = tui_page.page_sel_meta("reason", 0)
        finally:
            tui_page._status_snapshot = old
        plain = tui.ANSI_RE.sub("", frame)
        self.assertIn("[Reason 네트워크]", plain)
        self.assertIn("duckapi", plain)
        self.assertTrue(any(ln.startswith("> ") for ln in plain.split("\n")))
        self.assertEqual(meta["view"], "reason")
        self.assertEqual(meta["count"], 1)
        self.assertEqual(meta["item"]["name"], "duckapi")

    def test_reason_tab_is_wired_into_view_order_and_labels(self):
        self.assertIn("reason", core.VIEW_ORDER)
        idx = core.VIEW_ORDER.index("reason")
        self.assertEqual(core.VIEW_ORDER[idx - 1], "agents")
        self.assertEqual(core.VIEW_ORDER[idx + 1], "scrcpy")
        tabs = {t["view"]: (t["label"], t["short"]) for t in tui.APP_SHELL_TABS}
        self.assertEqual(tabs["reason"], ("Reason", "Rsn"))
        import web.tui_page as tui_page
        ss = tui_page.page_html(8777)
        self.assertIn('data-view="reason"', ss)
        self.assertIn(">Reason</button>", ss)
        self.assertEqual(tui_pages.PAGE_TITLES["reason"], "Reason 네트워크")


if __name__ == "__main__":
    unittest.main()
