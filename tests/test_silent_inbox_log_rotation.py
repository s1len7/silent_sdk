"""silent-inbox JSONL(messages.jsonl, logs/arrivals.jsonl) 회전 상한 회귀 테스트."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "devices" / "ds218plus" / "projects" / "silent-inbox"

SCRIPT = """
import json, pathlib, server
data = pathlib.Path(server.DATA)
data.write_bytes(b"x" * server.silent_log.MAX_LOG_BYTES)
server._append_jsonl(data, {"from": "me", "text": "hi"})
logs = pathlib.Path(server.ARRIVALS)
logs.parent.mkdir(parents=True, exist_ok=True)
logs.write_bytes(b"y" * server.silent_log.MAX_LOG_BYTES)
server.record_arrival("code", "host", "user", "", "", "saved.enc", "")
lines = data.read_text(encoding="utf-8").splitlines()
arrivals = logs.read_text(encoding="utf-8").splitlines()
print(json.dumps({
    "data_rotated": pathlib.Path(str(data) + ".1").exists(),
    "data_size": pathlib.Path(str(data) + ".1").stat().st_size,
    "data_entry": json.loads(lines[0]),
    "arrivals_rotated": pathlib.Path(str(logs) + ".1").exists(),
    "arrivals_entry": json.loads(arrivals[0]),
}))
"""


class SilentInboxLogRotationTest(unittest.TestCase):
    def test_messages_and_arrivals_jsonl_rotate_at_silent_log_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("server.py", "silent_log.py"):
                shutil.copy2(SOURCE_DIR / name, Path(tmp) / name)
            proc = subprocess.run(
                [sys.executable, "-c", SCRIPT], cwd=tmp,
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            result = json.loads(proc.stdout.splitlines()[-1])
            self.assertTrue(result["data_rotated"])
            self.assertEqual(result["data_size"], 1_000_000)
            self.assertEqual(result["data_entry"], {"from": "me", "text": "hi"})
            self.assertTrue(result["arrivals_rotated"])
            self.assertEqual(result["arrivals_entry"]["receipt"], "code")


if __name__ == "__main__":
    unittest.main()
