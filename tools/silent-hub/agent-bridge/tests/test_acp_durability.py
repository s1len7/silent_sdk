import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from acp_adapter import AcpSubprocessAdapter, RunStore  # noqa: E402
from approvals import ApprovalStore, ToolPolicy  # noqa: E402
import middleware  # noqa: E402


FAKE_ACP_TEMPLATE = '''import json, sys, time
mode = {mode!r}
if mode == "flood":
    for i in range(4000):
        sys.stderr.write("acp noise %d %s\\n" % (i, "y" * 80))
    sys.stderr.flush()
if mode == "silent":
    sys.stderr.write("stuck on prompt\\n")
    sys.stderr.flush()
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    if "id" not in msg:
        continue
    method = msg.get("method")
    if method == "initialize":
        result = {{"protocolVersion": 1}}
    elif method == "session/new":
        result = {{"sessionId": "s1"}}
    elif method == "session/prompt":
        if mode == "silent":
            time.sleep(60)
            continue
        result = {{"text": "done"}}
    else:
        result = {{}}
    print(json.dumps({{"jsonrpc": "2.0", "id": msg["id"], "result": result}}), flush=True)
'''


class AcpSubprocessDurabilityTests(unittest.TestCase):
    def _run(self, mode: str, timeout_sec: float):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "fake_acp.py"
            script.write_text(FAKE_ACP_TEMPLATE.format(mode=mode), encoding="utf-8")
            adapter = AcpSubprocessAdapter(
                command=[sys.executable, str(script)],
                approvals=ApprovalStore(),
                model="hermes",
            )
            return adapter.run_prompt("hi", cwd=tmp, timeout_sec=timeout_sec)

    def test_stderr_flood_is_drained_without_deadlock(self):
        self.assertEqual(self._run("flood", timeout_sec=10), "done")

    def test_silent_agent_times_out_with_stderr_tail(self):
        started = time.monotonic()
        with self.assertRaises(TimeoutError) as ctx:
            self._run("silent", timeout_sec=0.4)
        self.assertLess(time.monotonic() - started, 5.0)
        message = str(ctx.exception)
        self.assertIn("timed out after 0.4s", message)
        self.assertIn("stuck on prompt", message)


class _DoneAdapter:
    def run_prompt(self, prompt, *, cwd=".", run_id=None, timeout_sec=300.0):
        return "ok:" + prompt


class RunStorePruneTests(unittest.TestCase):
    def test_finished_runs_are_pruned_to_history_limit(self):
        store = RunStore(ApprovalStore(), history_limit=2)
        ids = [
            store.start(adapter=_DoneAdapter(), model="hermes", prompt=str(i))["run_id"]
            for i in range(4)
        ]
        deadline = time.time() + 5
        while time.time() < deadline:
            if all(
                (store._runs.get(run_id) or {}).get("status") != "running"
                for run_id in ids
            ):
                break
            time.sleep(0.01)
        self.assertLessEqual(len(store._runs), 2)
        self.assertEqual(store._runs[ids[-1]]["status"], "completed")


class ApprovalStorePruneTests(unittest.TestCase):
    def test_finished_approvals_are_pruned_after_retention(self):
        now = [1000.0]
        store = ApprovalStore(
            ToolPolicy(approval_ttl_sec=60),
            clock=lambda: now[0],
            retention_sec=30.0,
        )
        rec = store.create(run_id="run_1", model="hermes", tool="patch", target="AGENTS.md")
        store.decide(rec.id, decision="allow", scope="once", actor="silent")
        now[0] = 1000.0 + 60 + 30 + 1
        self.assertIsNone(store.get(rec.id))
        self.assertEqual(store.list_approvals(), [])

    def test_expired_approval_stays_until_retention_passes(self):
        now = [1000.0]
        store = ApprovalStore(
            ToolPolicy(approval_ttl_sec=60),
            clock=lambda: now[0],
            retention_sec=30.0,
        )
        rec = store.create(run_id="run_2", model="hermes", tool="patch", target="AGENTS.md")
        now[0] = 1000.0 + 61
        fetched = store.get(rec.id)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.status, "expired")
        now[0] = 1000.0 + 60 + 30 + 1
        self.assertIsNone(store.get(rec.id))


def _process_alive(pid: int) -> bool:
    """Zombie(컨테이너 PID 1이 거두지 않은 종료 프로세스)는 죽은 것으로 본다."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    stat = Path(f"/proc/{pid}/stat")
    if stat.exists():
        try:
            state = stat.read_text().rsplit(")", 1)[1].split()[0]
            return state != "Z"
        except (OSError, IndexError):
            return True
    return True


class GenericCliTimeoutTreeTests(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "probes the POSIX process group with os.kill")
    def test_timeout_kills_spawned_child_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            pid_file = Path(tmp) / "child.pid"
            script = (
                "import pathlib, subprocess, sys, time; "
                "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
                f"pathlib.Path({str(pid_file)!r}).write_text(str(child.pid)); "
                "time.sleep(60)"
            )
            route = middleware.ModelRoute(
                adapter="cli",
                working_directory=tmp,
                enabled=True,
                model="demo-model",
                command=(sys.executable, "-c", script),
                prompt_mode="arg",
            )
            request = middleware.ChatRequest(
                model="demo",
                messages=[{"role": "user", "content": "hi"}],
                route=route,
            )
            with self.assertRaises(TimeoutError):
                middleware.GenericCliAdapter().complete(request, timeout_seconds=1.5)
            self.assertTrue(pid_file.exists(), "child process did not start before timeout")
            child_pid = int(pid_file.read_text())
            deadline = time.time() + 3
            alive = True
            while time.time() < deadline:
                if not _process_alive(child_pid):
                    alive = False
                    break
                time.sleep(0.05)
            self.assertFalse(alive, "child process survived the CLI timeout")


if __name__ == "__main__":
    unittest.main()
