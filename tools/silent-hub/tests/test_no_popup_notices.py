"""오류·알림 정본 회귀 테스트.

정책: 로그 기록 + 트레이 풍선 알림을 함께 한다. 풍선은 정본 함수
Show-TrayNotice 한 곳에서만 띄우고, 포커스를 뺏는 창(메시지 박스·
오류 폼)은 어디에도 두지 않는다. 트레이 밖 오류는 큐 파일을 거쳐
같은 정본으로 표시된다.
"""
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
REPO_ROOT = HERE.parents[1]
TRAY = HERE / "platform-windows" / "tray-status.ps1"
FORBIDDEN = ("MessageBox", "ShowDialog", "Write-TrayNotice")
TARGETS = [
    TRAY,
    REPO_ROOT / "tools" / "silent-log" / "show-silent-error.ps1",
    HERE / "agent-bridge" / "reason" / "run.ps1",
    HERE / "agent-bridge" / "slack" / "run-profile-bridge.ps1",
]


def _read(path):
    return path.read_text(encoding="utf-8-sig")


class NoticePolicyTest(unittest.TestCase):
    def test_no_focus_stealing_window_api(self):
        for target in TARGETS:
            text = _read(target)
            for token in FORBIDDEN:
                self.assertNotIn(token, text, f"{target}: {token}")

    def test_balloon_only_in_canonical_notice_function(self):
        text = _read(TRAY)
        self.assertEqual(text.count("ShowBalloonTip"), 1)
        start = text.index("function Show-TrayNotice {")
        end = text.index("function Invoke-TrayNoticeQueue {", start)
        self.assertIn("ShowBalloonTip", text[start:end])
        # 로그 기록도 같은 정본 안에 있다.
        self.assertIn("'tray-notice'", text[start:end])
        self.assertIn("tray-events.log", text[start:end])
        for target in TARGETS[1:]:
            self.assertNotIn("ShowBalloonTip", _read(target), str(target))

    def test_external_errors_go_through_notice_queue(self):
        tray = _read(TRAY)
        self.assertIn("tray-notice-queue.jsonl", tray)
        self.assertIn("Invoke-TrayNoticeQueue", tray)
        err = _read(REPO_ROOT / "tools" / "silent-log" / "show-silent-error.ps1")
        self.assertIn("tray-notice-queue.jsonl", err)
        self.assertIn("Write-LogfmtFile", err)
        self.assertIn("silent-error.log", err)
        self.assertNotIn("gh issue", err)
        self.assertNotIn("Set-Clipboard", err)

    def test_failure_sites_notify_through_canonical_function(self):
        text = _read(TRAY)
        # 자동 pull·업데이트, 작업 재시작 실패, 음성 전환 실패, 핸들러 오류.
        self.assertGreaterEqual(text.count("Show-TrayNotice"), 10)
        self.assertIn("task-restart:$taskName", text)
        self.assertIn("음성 백엔드 전환 실패", text)
        self.assertIn("Show-TrayNotice \"오류 ($Where): $msg\" 'Error'", text)


if __name__ == "__main__":
    unittest.main()
