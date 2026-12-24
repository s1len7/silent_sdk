import json
import pathlib
import sys
import threading
import unittest
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from acp_adapter import AcpClientSession, handle_permission_request
from approvals import ApprovalConflictError, ApprovalStore, ToolPolicy
import middleware


class TestToolPolicyAndApprovalStore(unittest.TestCase):
    def test_policy_allow_ask_deny_and_protected_paths(self):
        policy = ToolPolicy()
        self.assertEqual(policy.evaluate("read_file", "docs/README.md"), "allow")
        self.assertEqual(policy.evaluate("read_file", "AGENTS.md"), "ask")
        self.assertEqual(policy.evaluate("read_file", "sub/dir/AGENTS.md"), "ask")
        self.assertEqual(policy.evaluate("patch", "src/app.py"), "ask")
        self.assertEqual(policy.evaluate("rm_rf_root", "/"), "deny")
        self.assertEqual(policy.evaluate("unknown_tool", "x"), "ask")

    def test_approve_deny_and_conflict(self):
        now = [1000.0]
        store = ApprovalStore(clock=lambda: now[0])
        rec = store.create(run_id="run_1", model="hermes", tool="patch", target="AGENTS.md")
        self.assertEqual(rec.status, "pending")
        self.assertEqual(len(store.list_approvals("pending")), 1)

        decided = store.decide(rec.id, decision="allow", scope="once", actor="silent")
        self.assertEqual(decided.status, "allowed")
        self.assertEqual(decided.actor, "silent")
        self.assertEqual(store.list_approvals("pending"), [])

        with self.assertRaises(ApprovalConflictError):
            store.decide(rec.id, decision="deny", scope="once", actor="silent")

    def test_ttl_expiry(self):
        now = [1000.0]
        store = ApprovalStore(ToolPolicy(approval_ttl_sec=60), clock=lambda: now[0])
        rec = store.create(run_id="run_2", model="hermes", tool="write_file", target="a.txt")
        now[0] = 1061.0
        fetched = store.get(rec.id)
        self.assertEqual(fetched.status, "expired")
        with self.assertRaises(ApprovalConflictError):
            store.decide(rec.id, decision="allow", scope="once", actor="silent")


class TestAcpAdapter(unittest.TestCase):
    def test_permission_request_allow_and_deny_by_policy(self):
        store = ApprovalStore()
        allow_res = handle_permission_request(
            approvals=store,
            run_id="run_p",
            model="hermes",
            params={"toolCall": {"kind": "read_file", "title": "README.md"}},
        )
        self.assertEqual(allow_res["outcome"]["optionId"], "allow_once")

        deny_res = handle_permission_request(
            approvals=store,
            run_id="run_p",
            model="hermes",
            params={"toolCall": {"kind": "rm_rf_root", "title": "/"}},
        )
        self.assertEqual(deny_res["outcome"]["optionId"], "reject_once")

    def test_acp_session_pauses_for_approval_and_resumes(self):
        store = ApprovalStore()
        sent = []
        replies = [
            json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"protocolVersion": 1}}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "result": {"sessionId": "sess_1"}}),
            json.dumps({
                "jsonrpc": "2.0",
                "id": 99,
                "method": "session/request_permission",
                "params": {"toolCall": {"kind": "patch", "locations": [{"path": "AGENTS.md"}]}},
            }),
            json.dumps({"jsonrpc": "2.0", "id": 3, "result": {"text": "patched AGENTS.md"}}),
        ]
        idx = [0]

        def recv_line():
            if idx[0] >= len(replies):
                return ""
            line = replies[idx[0]]
            idx[0] += 1
            return line

        def approve_soon():
            for _ in range(100):
                pending = store.list_approvals("pending")
                if pending:
                    store.decide(pending[0]["id"], decision="allow", scope="once", actor="silent")
                    return
                threading.Event().wait(0.01)

        t = threading.Thread(target=approve_soon, daemon=True)
        t.start()

        session = AcpClientSession(send_line=sent.append, recv_line=recv_line, approvals=store, model="hermes")
        out = session.prompt("fix typo", cwd=".")
        t.join(timeout=2)

        self.assertEqual(out, "patched AGENTS.md")
        perm_replies = [json.loads(s) for s in sent if json.loads(s).get("id") == 99]
        self.assertEqual(len(perm_replies), 1)
        self.assertEqual(perm_replies[0]["result"]["outcome"]["optionId"], "allow_once")


class TestApprovalsHttpEndpoints(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(__import__("tempfile").TemporaryDirectory())
        cfg = middleware.AppConfig(
            host="127.0.0.1",
            port=0,
            token="test-secret-token",
            max_concurrent=2,
            usage_log=str(pathlib.Path(self.tmp) / "usage.log"),
            models={},
        )
        self.approvals = ApprovalStore()
        self.server = middleware.create_server(
            cfg,
            adapters={},
            usage_logger=middleware.UsageLogger(cfg.usage_log),
            approval_store=self.approvals,
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def _req(self, method, path, body=None, token="test-secret-token"):
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_get_and_post_approvals(self):
        rec = self.approvals.create(run_id="run_http", model="hermes", tool="patch", target="AGENTS.md")

        status, _ = self._req("GET", "/v1/approvals?status=pending", token="")
        self.assertEqual(status, 401)

        status, payload = self._req("GET", "/v1/approvals?status=pending")
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["items"]), 1)
        self.assertEqual(payload["items"][0]["id"], rec.id)

        status, payload = self._req(
            "POST",
            f"/v1/approvals/{rec.id}",
            {"decision": "allow", "scope": "once", "actor": "silent"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "allowed")

        status, _ = self._req(
            "POST",
            f"/v1/approvals/{rec.id}",
            {"decision": "deny", "scope": "once", "actor": "silent"},
        )
        self.assertEqual(status, 409)

    def test_runs_endpoint_with_fake_acp_subprocess_and_approval(self):
        fake_acp = (
            "import json, sys\n"
            "for line in sys.stdin:\n"
            "    msg = json.loads(line)\n"
            "    m = msg.get('method')\n"
            "    if m == 'initialize':\n"
            "        print(json.dumps({'jsonrpc':'2.0','id':msg['id'],'result':{'protocolVersion':1}}), flush=True)\n"
            "    elif m == 'session/new':\n"
            "        print(json.dumps({'jsonrpc':'2.0','id':msg['id'],'result':{'sessionId':'s1'}}), flush=True)\n"
            "    elif m == 'session/prompt':\n"
            "        print(json.dumps({'jsonrpc':'2.0','id':50,'method':'session/request_permission',"
            "'params':{'toolCall':{'kind':'patch','locations':[{'path':'AGENTS.md'}]}}}), flush=True)\n"
            "        reply = json.loads(sys.stdin.readline())\n"
            "        opt = reply['result']['outcome']['optionId']\n"
            "        print(json.dumps({'jsonrpc':'2.0','id':msg['id'],'result':{'text':f'done:{opt}'}}), flush=True)\n"
            "        break\n"
        )
        status, run = self._req(
            "POST",
            "/v1/runs",
            {"model": "hermes", "prompt": "fix AGENTS.md", "command": [sys.executable, "-c", fake_acp]},
        )
        self.assertEqual(status, 202)
        run_id = run["run_id"]

        # Wait until waiting_approval
        import time
        pending_id = None
        for _ in range(100):
            s, cur = self._req("GET", f"/v1/runs/{run_id}")
            self.assertEqual(s, 200)
            if cur["status"] == "waiting_approval" and cur["pending_approvals"]:
                pending_id = cur["pending_approvals"][0]["id"]
                break
            time.sleep(0.02)
        self.assertIsNotNone(pending_id)

        s, decided = self._req("POST", f"/v1/approvals/{pending_id}", {"decision": "allow", "scope": "once", "actor": "silent"})
        self.assertEqual(s, 200)
        self.assertEqual(decided["status"], "allowed")

        # Wait until completed
        final = None
        for _ in range(100):
            s, cur = self._req("GET", f"/v1/runs/{run_id}")
            self.assertEqual(s, 200)
            if cur["status"] == "completed":
                final = cur
                break
            time.sleep(0.02)
        self.assertIsNotNone(final)
        self.assertEqual(final["result"], "done:allow_once")


if __name__ == "__main__":
    unittest.main()
