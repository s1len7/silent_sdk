"""remote-mcp 감사 JSONL(tmp/remote-mcp-audit.jsonl) 회전·보관 상한 테스트."""
import importlib.util
import json
import os
import tempfile
import time
import unittest
from pathlib import Path

SERVER_PATH = Path(__file__).resolve().parents[1] / "server.py"
SPEC = importlib.util.spec_from_file_location("remote_mcp_server_audit_rotation", SERVER_PATH)
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)

DAY = 24 * 60 * 60


class AuditRotationTest(unittest.TestCase):
    def test_append_audit_rotates_at_silent_log_cap(self):
        self.assertEqual(mod.silent_log.MAX_LOG_BYTES, 1_000_000)
        self.assertEqual(mod.silent_log.LOG_KEEP, 3)
        self.assertEqual(mod.silent_log.LOG_KEEP_DAYS, 14)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            path.write_bytes(b"x" * mod.silent_log.MAX_LOG_BYTES)
            mod.append_audit(path, {"event": "run", "action": "echo-ok"})
            rotated = Path(str(path) + ".1")
            self.assertTrue(rotated.exists())
            self.assertEqual(rotated.stat().st_size, mod.silent_log.MAX_LOG_BYTES)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            self.assertEqual(json.loads(lines[0]), {"event": "run", "action": "echo-ok"})

    def test_append_audit_prunes_expired_rotated_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            path.write_bytes(b"a" * mod.silent_log.MAX_LOG_BYTES)
            stale = Path(str(path) + ".1")
            stale.write_bytes(b"stale")
            old = time.time() - 15 * DAY
            os.utime(stale, (old, old))
            mod.append_audit(path, {"event": "run"})
            # 14일 지난 회전본은 지워지고 현재 파일이 새 .1이 된다
            self.assertEqual(stale.stat().st_size, mod.silent_log.MAX_LOG_BYTES)

    def test_append_audit_keeps_three_backups(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "audit.jsonl"
            for index in range(4):
                path.write_bytes(bytes([65 + index]) * mod.silent_log.MAX_LOG_BYTES)
                mod.append_audit(path, {"event": "run", "seq": index})
            self.assertFalse(Path(str(path) + ".4").exists())
            for index in range(1, 4):
                self.assertTrue(Path(f"{path}.{index}").exists(), index)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            self.assertEqual(json.loads(lines[0])["seq"], 3)


if __name__ == "__main__":
    unittest.main()
