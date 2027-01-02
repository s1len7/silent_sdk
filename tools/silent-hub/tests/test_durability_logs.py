"""로그 회전 정적 계약: safe-pull-receiver.ps1 실행 중 로그 회전."""
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


class SafePullReceiverRotationContractTest(unittest.TestCase):
    def test_safe_pull_receiver_log_rotates_while_running(self):
        path = HERE / "run-safe-pull-receiver.ps1"
        src = path.read_text(encoding="utf-8-sig")
        # 공용 silent-log 회전(1 MB × 3개 보관, 회전본 14일)을 매 출력 줄마다 적용한다
        self.assertIn("Invoke-LogRotation -FullPath $logFull", src)
        self.assertIn("function Write-ReceiverLogLine([string]$Line)", src)
        self.assertIn("& $py @receiverArgs 2>&1 | ForEach-Object { Write-ReceiverLogLine ([string]$_) }", src)
        # 셸 리다이렉트로 무한히 덧붙이지 않는다
        self.assertNotIn(">> `\"$log`\"", src)
        self.assertNotIn("cmd.exe /c", src)

    def test_powershell_file_keeps_bom_and_crlf(self):
        raw = (HERE / "run-safe-pull-receiver.ps1").read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))


if __name__ == "__main__":
    unittest.main()
