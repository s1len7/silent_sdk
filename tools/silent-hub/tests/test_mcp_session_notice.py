"""MCP 연결·해제 트레이 알림(정본 Show-TrayNotice 풍선, Windows 알림음) 배선 회귀 테스트."""
import re
import sys
import unittest
from pathlib import Path

TRAY_DIR = Path(__file__).resolve().parents[1]
if str(TRAY_DIR) not in sys.path:
    sys.path.insert(0, str(TRAY_DIR))

import core  # noqa: E402

REPO_ROOT = TRAY_DIR.parents[1]
TRAY = TRAY_DIR / "platform-windows" / "tray-status.ps1"
SERVER = TRAY_DIR / "remote-mcp" / "server.py"
MCP_CAPTION = TRAY_DIR / "remote-mcp" / "mcp_caption.py"


def _read(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return fh.read()


def _normalized(path):
    return _read(path).replace("\r\n", "\n")


def _function_body(text, name):
    start = text.index(f"function {name} {{")
    return text[start:text.index("\n}\n", start) + 3]


class McpSessionNoticeWiringTest(unittest.TestCase):
    def setUp(self):
        self.text = _normalized(TRAY)
        self.body = _function_body(self.text, "Invoke-McpSessionNotice")

    def test_tray_timer_polls_event_file_every_tick_through_canonical_notice(self):
        self.assertIn("        Invoke-TrayNoticeQueue\n        Invoke-McpSessionNotice\n", self.text)
        self.assertIn("mcp-session-event.json", self.body)
        self.assertIn("Show-TrayNotice -Text $text -TipIcon 'Info'", self.body)
        # 풍선 API는 정본 Show-TrayNotice 안에만 둔다(새 알림 경로가 직접 띄우지 않는다).
        self.assertEqual(self.text.count("ShowBalloonTip"), 1)
        self.assertNotIn("ShowBalloonTip", self.body)
        self.assertNotIn("MessageBox", self.body)
        # seq가 지난 이벤트만 알리고, 같은 seq를 반복 재생하지 않는다.
        self.assertIn("if ($seq -le $script:lastMcpSessionEventSeq)", self.body)
        self.assertIn("$script:lastMcpSessionEventSeq = $seq", self.body)
        # connected/disconnected 전환만 알린다.
        self.assertIn("$kind -ne 'connected' -and $kind -ne 'disconnected'", self.body)

    def test_tray_seeds_baseline_seq_before_timer_starts(self):
        seed = self.text.index("$mcpEventSeed = Get-Content -LiteralPath $script:mcpSessionEventPath")
        baseline = self.text.index("$script:lastMcpSessionEventSeq = [int64]$mcpEventSeed.seq")
        timer = self.text.index("$timer = New-Object System.Windows.Forms.Timer", baseline)
        timer_start = self.text.index("$timer.Start()", timer)
        self.assertLess(seed, baseline)
        self.assertLess(baseline, timer)
        self.assertLess(timer, timer_start)
        # 기준선은 트레이 시작 시 한 번만 잡고, 타이머 틱에서는 파일을 다시 시드하지 않는다.
        self.assertNotIn("$mcpEventSeed", self.body)

    def test_python_contract_and_tray_share_event_filename_and_kinds(self):
        self.assertEqual(core.MCP_SESSION_EVENT_FILENAME, "mcp-session-event.json")
        self.assertIn("tmp\\mcp-session-event.json", self.text)
        self.assertEqual(tuple(core.MCP_SESSION_EVENT_KINDS), ("connected", "disconnected"))
        for kind in core.MCP_SESSION_EVENT_KINDS:
            self.assertIn(kind, self.body)

    def test_writer_only_notifies_on_new_initialize_and_known_session_delete(self):
        server = _normalized(SERVER)
        caption = _normalized(MCP_CAPTION)
        self.assertIn("caption.connected(client, source=source, since=since, notify=not session_known)", server)
        self.assertIn("notify=bool(session_info)", server)
        # tools/call 종료 경로는 notify를 켜지 않는다(기본 False).
        self.assertIn("caption.disconnected(client, source=source, since=since)", server)
        self.assertIn("def disconnected(self, client, source=\"\", since=None, notify=False):", caption)
        self.assertIn("notify=\"connected\" if notify else None", caption)
        self.assertIn("notify=\"disconnected\" if notify else None", caption)
        # 이벤트 쓰기는 _write의 notify 분기 한 곳(_emit_event)에서만 파일을 쓴다.
        self.assertEqual(caption.count("core.write_mcp_session_event("), 1)

    def test_tray_script_keeps_bom_and_crlf(self):
        raw = TRAY.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
        # 새 함수는 빈 줄로 다음 최상위 문장과 떨어져 있어야 한다(함수 본문 추출 규칙).
        self.assertIn("function Invoke-McpSessionNotice {\n", self.text)
        self.assertIsNotNone(re.search(r"\n\}\n\n\$script:updating = \$false\n", self.text))


if __name__ == "__main__":
    unittest.main()
