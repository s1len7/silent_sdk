import dataclasses
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import middleware
from middleware import AppConfig, save_config, ChatRequest, FreebuffAdapter, JunieAdapter, KiloAdapter, ModelRoute, SessionStore, _make_config, _model_response, create_server, format_model_id, resolve_model_alias


class FakeAdapter:
    def __init__(self):
        self.requests = []

    def complete(self, request, timeout_seconds):
        self.requests.append(request)
        return "Hello from fake adapter"

    def stream(self, request, timeout_seconds):
        self.requests.append(request)
        yield "Hello"
        yield " from fake adapter"


class MiddlewareTests(unittest.TestCase):
    def setUp(self):
        self.adapter = FakeAdapter()
        self.settings = AppConfig(
            host="127.0.0.1",
            port=0,
            token="test-token",
            models={
                "junie": ModelRoute(
                    adapter="fake",
                    working_directory=".",
                    enabled=True,
                )
            },
            max_concurrent=1,
            request_timeout_seconds=5,
        )
        self.adapters = {"fake": self.adapter}
        self.server = create_server(
            self.settings,
            self.adapters,
        )
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.addCleanup(self.stop_server)

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def request(self, path, body=None, token="test-token", method="POST"):
        connection = HTTPConnection("127.0.0.1", self.server.server_port)
        headers = {}
        encoded_body = None
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        if body is not None:
            encoded_body = json.dumps(body)
            headers["Content-Type"] = "application/json"
        connection.request(method, path, body=encoded_body, headers=headers)
        response = connection.getresponse()
        payload = response.read()
        connection.close()
        return response.status, response.getheader("Content-Type"), payload

    def test_server_rejects_lan_binding(self):
        lan_config = dataclasses.replace(self.settings, host="192.168.1.20")

        with self.assertRaisesRegex(ValueError, "127.0.0.1"):
            create_server(lan_config, self.adapters)

    def test_routes_model_and_preserves_full_conversation_history(self):
        messages = [
            {"role": "system", "content": "Be concise."},
            {"role": "user", "content": "First turn."},
            {"role": "assistant", "content": "Earlier answer."},
            {"role": "user", "content": "Follow-up."},
        ]
        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "junie", "messages": messages},
        )

        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(payload)["choices"][0]["message"]["content"],
            "Hello from fake adapter",
        )
        self.assertEqual(self.adapter.requests[0].messages, messages)
        self.assertEqual(self.adapter.requests[0].route.adapter, "fake")

    def test_junie_prompt_compacts_serialization_without_dropping_history(self):
        messages = [
            {"role": "system", "content": "Keep this instruction."},
            {"role": "user", "content": "First turn."},
            {"role": "assistant", "content": "Earlier answer."},
            {"role": "user", "content": "Follow-up."},
        ]

        prompt = JunieAdapter._prompt(messages)
        compact_history = json.dumps(messages, ensure_ascii=False, separators=(",", ":"))

        self.assertIn(compact_history, prompt)
        self.assertLess(
            len(compact_history.encode("utf-8")),
            len(json.dumps(messages, ensure_ascii=False).encode("utf-8")),
        )
        for message in messages:
            self.assertIn(message["role"], prompt)
            self.assertIn(message["content"], prompt)

    def test_junie_prompt_requests_plain_chat_and_user_language(self):
        prompt = JunieAdapter._prompt([{"role": "user", "content": "안녕하세요."}])

        self.assertIn("plain chat assistant", prompt)
        self.assertIn(
            "Do not add Changes or Verification report sections unless you actually changed files.",
            prompt,
        )
        self.assertIn("in the user's language", prompt)

    def test_junie_clean_response_removes_unrequested_sections_regardless_of_wording(self):
        greeting = "안녕하세요! 반갑습니다."
        boilerplate_response = (
            f"{greeting}\n\n### Changes\n- 요청하신 짧은 한국어 인사를 전했습니다.\n\n"
            "### Verification\n- 인사말의 자연스러움을 확인했습니다."
        )
        messages = [{"role": "user", "content": "한국어로 인사해 주세요."}]

        self.assertEqual(
            JunieAdapter._clean_response(boilerplate_response, messages),
            greeting,
        )

    def test_junie_clean_response_preserves_sections_when_latest_user_requests_report(self):
        response = "Answer.\n\n### Changes\n- Detail.\n\n### Verification\n- Checked."

        for request in (
            "Please include a Changes and Verification report.",
            "Report the changes and verification.",
        ):
            with self.subTest(request=request):
                messages = [{"role": "user", "content": request}]
                self.assertEqual(
                    JunieAdapter._clean_response(response, messages),
                    response,
                )

    def test_junie_clean_response_ignores_earlier_report_requests(self):
        greeting = "안녕하세요! 반갑습니다."
        response = f"{greeting}\n\n### Changes\n- Detail.\n\n### Verification\n- Checked."
        messages = [
            {"role": "user", "content": "Please include Changes and Verification in your report."},
            {"role": "assistant", "content": "Earlier response."},
            {"role": "user", "content": "한국어로 인사해 주세요."},
        ]

        self.assertEqual(
            JunieAdapter._clean_response(response, messages),
            greeting,
        )

    def test_junie_clean_response_leaves_answer_without_sections_untouched(self):
        substantive_response = "안녕하세요. 요청하신 내용은 이렇습니다."
        messages = [{"role": "user", "content": "한국어로 인사해 주세요."}]

        self.assertEqual(
            JunieAdapter._clean_response(substantive_response, messages),
            substantive_response,
        )

    def test_auth_failure_does_not_execute_adapter(self):
        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "junie", "messages": [{"role": "user", "content": "Hi"}]},
            token="wrong-token",
        )

        self.assertEqual(status, 401)
        self.assertEqual(json.loads(payload)["error"]["code"], "invalid_api_key")
        self.assertEqual(self.adapter.requests, [])

    def test_unknown_model_is_rejected_without_adapter_execution(self):
        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "not-configured", "messages": [{"role": "user", "content": "Hi"}]},
        )

        self.assertEqual(status, 404)
        self.assertEqual(json.loads(payload)["error"]["code"], "model_not_found")
        self.assertEqual(self.adapter.requests, [])

    def test_unsupported_request_field_is_identified_without_accepting_it(self):
        status, _, payload = self.request(
            "/v1/chat/completions",
            {
                "model": "junie",
                "messages": [{"role": "user", "content": "Hi"}],
                "unrecognized_option": True,
            },
        )

        error = json.loads(payload)["error"]
        self.assertEqual(status, 400)
        self.assertEqual(error["code"], "unsupported_parameter")
        self.assertIn("unrecognized_option", error["message"])

    def test_hermes_tool_metadata_is_validated_but_not_forwarded(self):
        status, _, payload = self.request(
            "/v1/chat/completions",
            {
                "model": "junie",
                "messages": [{"role": "user", "content": "Hi"}],
                "tools": [{"type": "function", "function": {"name": "untrusted_tool"}}],
                "tool_choice": "auto",
                "parallel_tool_calls": True,
                "stream_options": {"include_usage": True},
            },
        )

        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(payload)["choices"][0]["message"]["content"],
            "Hello from fake adapter",
        )
        self.assertEqual(len(self.adapter.requests), 1)
        self.assertFalse(hasattr(self.adapter.requests[0], "tools"))

    def test_hermes_reasoning_effort_is_accepted_and_ignored(self):
        status, _, payload = self.request(
            "/v1/chat/completions",
            {
                "model": "junie",
                "messages": [{"role": "user", "content": "Hi"}],
                "reasoning_effort": "high",
                "temperature": 0.2,
                "max_tokens": 256,
            },
        )

        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(payload)["choices"][0]["message"]["content"],
            "Hello from fake adapter",
        )
        self.assertEqual(len(self.adapter.requests), 1)
        self.assertFalse(hasattr(self.adapter.requests[0], "reasoning_effort"))

    def test_ignored_openai_parameters_validate_types(self):
        for field, value in (("reasoning_effort", 3), ("temperature", "warm"), ("max_tokens", True)):
            with self.subTest(field=field):
                status, _, payload = self.request(
                    "/v1/chat/completions",
                    {
                        "model": "junie",
                        "messages": [{"role": "user", "content": "Hi"}],
                        field: value,
                    },
                )

                self.assertEqual(status, 400)
                self.assertEqual(json.loads(payload)["error"]["code"], "invalid_request")
        self.assertEqual(self.adapter.requests, [])

    def test_unavailable_adapter_is_not_reported_as_success(self):
        self.settings.models["junie"] = ModelRoute(
            adapter="junie",
            working_directory=".",
            enabled=True,
        )
        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "junie", "messages": [{"role": "user", "content": "Hi"}]},
        )

        self.assertEqual(status, 503)
        self.assertEqual(json.loads(payload)["error"]["code"], "adapter_unavailable")
        self.assertEqual(self.adapter.requests, [])

    def test_models_endpoint_lists_only_registered_adapters(self):
        status, _, payload = self.request("/v1/models", method="GET")
        self.assertEqual(status, 200)
        self.assertEqual([model["id"] for model in json.loads(payload)["data"]], ["junie"])

        self.settings.models["junie"] = ModelRoute("junie", ".", enabled=True)
        status, _, payload = self.request("/v1/models", method="GET")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload)["data"], [])

    def test_agent_failure_returns_error_not_completion(self):
        def fail_complete(request, timeout_seconds):
            raise RuntimeError("Private adapter detail")

        self.adapter.complete = fail_complete
        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "junie", "messages": [{"role": "user", "content": "Hi"}]},
        )

        self.assertEqual(status, 502)
        response = json.loads(payload)
        self.assertEqual(response["error"]["code"], "agent_error")
        self.assertNotIn("Private adapter detail", payload.decode("utf-8"))
        self.assertNotIn("choices", response)

    def test_timeout_failure_is_504(self):
        def timeout_fail(request, timeout_seconds):
            raise TimeoutError("CLI exceeded timeout")

        self.adapter.complete = timeout_fail
        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "junie", "messages": [{"role": "user", "content": "Hi"}]},
        )
        self.assertEqual(status, 504)
        self.assertEqual(json.loads(payload)["error"]["code"], "timeout")

    def test_quota_failure_without_fallback_is_503(self):
        calls = []

        def quota_fail(request, timeout_seconds):
            calls.append(request.model)
            raise middleware.QuotaExceededError("usage limit exceeded")

        self.adapter.complete = quota_fail
        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "junie", "messages": [{"role": "user", "content": "Hi"}]},
        )
        self.assertEqual(status, 503)
        self.assertEqual(json.loads(payload)["error"]["code"], "quota_exceeded")
        self.assertEqual(calls, ["junie"])

    def test_concurrency_limit_rejects_an_overlapping_request(self):
        entered = threading.Event()
        release = threading.Event()
        first_result = []

        def wait_for_release(request, timeout_seconds):
            entered.set()
            release.wait(timeout_seconds)
            return "Finished"

        self.adapter.complete = wait_for_release
        first_request = threading.Thread(
            target=lambda: first_result.append(
                self.request(
                    "/v1/chat/completions",
                    {"model": "junie", "messages": [{"role": "user", "content": "One"}]},
                )
            )
        )
        first_request.start()
        self.assertTrue(entered.wait(timeout=2))
        try:
            status, _, payload = self.request(
                "/v1/chat/completions",
                {"model": "junie", "messages": [{"role": "user", "content": "Two"}]},
            )
            self.assertEqual(status, 429)
            self.assertEqual(json.loads(payload)["error"]["code"], "concurrency_limit")
        finally:
            release.set()
            first_request.join(timeout=5)
        self.assertEqual(first_result[0][0], 200)

    def test_malformed_role_is_rejected_cleanly(self):
        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "junie", "messages": [{"role": [], "content": "Hi"}]},
        )

        self.assertEqual(status, 400)
        self.assertEqual(json.loads(payload)["error"]["code"], "invalid_request")
        self.assertEqual(self.adapter.requests, [])

    def test_stream_is_openai_compatible_sse(self):
        status, content_type, payload = self.request(
            "/v1/chat/completions",
            {
                "model": "junie",
                "messages": [{"role": "user", "content": "Hi"}],
                "stream": True,
            },
        )

        stream_text = payload.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertEqual(content_type, "text/event-stream; charset=utf-8")
        self.assertIn('"delta":{"role":"assistant"}', stream_text)
        self.assertIn('"delta":{"reasoning_content":"junie 작업 중..."}', stream_text)
        self.assertIn('"delta":{"content":"Hello"}', stream_text)
        self.assertIn('"delta":{"content":" from fake adapter"}', stream_text)
        content_deltas = [
            json.loads(line[6:])["choices"][0]["delta"].get("content", "")
            for line in stream_text.splitlines()
            if line.startswith("data: {")
        ]
        self.assertNotIn("junie 작업 중...", "".join(content_deltas))
        self.assertTrue(stream_text.endswith("data: [DONE]\n\n"))
        self.assertEqual(len(self.adapter.requests), 1)

    def test_stream_sends_openai_keepalive_chunks_while_adapter_waits(self):
        def delayed_stream(request, timeout_seconds):
            time.sleep(0.08)
            yield "Delayed answer"

        self.adapter.stream = delayed_stream

        with patch.object(middleware, "STREAM_KEEPALIVE_SECONDS", 0.02, create=True):
            status, _, payload = self.request(
                "/v1/chat/completions",
                {
                    "model": "junie",
                    "messages": [{"role": "user", "content": "Hi"}],
                    "stream": True,
                },
            )

        events = [
            json.loads(line[6:])
            for line in payload.decode("utf-8").splitlines()
            if line.startswith("data: {")
        ]
        keepalives = [
            event
            for event in events
            if event["choices"][0]["delta"] == {"reasoning_content": "junie 작업 중..."}
        ]
        self.assertEqual(status, 200)
        self.assertEqual(
            events[1]["choices"][0]["delta"],
            {"reasoning_content": "junie 작업 중..."},
        )
        self.assertGreaterEqual(len(keepalives), 1)
        self.assertTrue(all(event["object"] == "chat.completion.chunk" for event in keepalives))

    def test_junie_model_is_opt_in_by_default(self):
        self.adapters["junie"] = JunieAdapter(executable=("missing-junie",))
        self.settings.models["junie"] = ModelRoute("junie", ".")

        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "junie", "messages": [{"role": "user", "content": "Hi"}]},
        )

        self.assertEqual(status, 503)
        self.assertEqual(json.loads(payload)["error"]["code"], "model_disabled")

    def test_junie_config_rejects_an_empty_tool_allowlist(self):
        raw_config = {
            "token": "test-token",
            "models": {
                "junie": {
                    "adapter": "junie",
                    "working_directory": ".",
                    "enabled": True,
                    "allowed_tools": [],
                }
            },
        }

        with self.assertRaisesRegex(ValueError, "Read, Glob, Grep, and Bash"):
            _make_config(raw_config, generated_token=False)

    def test_junie_adapter_rejects_empty_allowlist_before_process_launch(self):
        adapter = JunieAdapter(executable=("missing-junie",))
        request = ChatRequest(
            "junie",
            [{"role": "user", "content": "Hi"}],
            ModelRoute("junie", ".", enabled=True, allowed_tools=()),
        )

        with self.assertRaisesRegex(RuntimeError, "allowlist"):
            adapter.complete(request, 5)

    def test_enabled_junie_adapter_parses_json_and_json_stream(self):
        boilerplate_result = (
            "Hello from fake Junie\n\n### Changes\n- No files changed.\n\n"
            "### Verification\n- Not applicable."
        )
        script = "\n".join(
            [
                "import json, sys",
                "assert '--input-format=text' in sys.argv",
                "assert '--allowed-tools=Read,Glob,Grep' in sys.argv",
                "assert '--skip-update-check' in sys.argv",
                "assert '--mcp-default-locations=false' not in sys.argv",
                "task = sys.stdin.read()",
                "assert 'untrusted_tool' not in task",
                "assert all(text in task for text in ('Earlier answer.', 'Follow-up.'))",
                "output = next(arg for arg in sys.argv if arg.startswith('--output-format='))",
                "if output == '--output-format=json-stream':",
                "    print(json.dumps({'type': 'session', 'sessionId': 'fake'}))",
                "    print(json.dumps({'type': 'step', 'name': 'TASK RESULT', 'details': 'not a delta'}))",
                f"    result = {boilerplate_result!r}",
                "    print(json.dumps({'type': 'result', 'result': result}))",
                "else:",
                f"    result = {boilerplate_result!r}",
                "    print(json.dumps({'result': result}))",
            ]
        )
        self.adapters["junie"] = JunieAdapter(executable=(sys.executable, "-c", script))
        self.settings.models["junie"] = ModelRoute("junie", ".", enabled=True)
        messages = [
            {"role": "system", "content": "Be concise."},
            {"role": "user", "content": "First turn."},
            {"role": "assistant", "content": "Earlier answer."},
            {"role": "user", "content": "Follow-up."},
        ]

        status, _, payload = self.request(
            "/v1/chat/completions",
            {
                "model": "junie",
                "messages": messages,
                "tools": [
                    {
                        "type": "function",
                        "function": {"name": "untrusted_tool", "description": "Hermes-only tool"},
                    }
                ],
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(payload)["choices"][0]["message"]["content"],
            "Hello from fake Junie",
        )

        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "junie", "messages": messages, "stream": True},
        )
        stream_text = payload.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertEqual(stream_text.count('"delta":{"content":"Hello from fake Junie"}'), 1)
        self.assertNotIn("not a delta", stream_text)

    def test_junie_complete_captures_session_id_from_json_stream(self):
        script = "\n".join(
            [
                "import json, sys",
                "assert '--output-format=json-stream' in sys.argv",
                "task = sys.stdin.read()",
                "if '--session-id=captured-1' in sys.argv:",
                "    assert 'Follow-up.' in task",
                "    assert 'First turn.' not in task",
                "    print(json.dumps({'type': 'result', 'result': 'Resumed.'}))",
                "else:",
                "    assert 'First turn.' in task",
                "    print(json.dumps({'type': 'session', 'sessionId': 'captured-1'}))",
                "    print(json.dumps({'type': 'step', 'name': 'TASK RESULT', 'details': 'not a delta'}))",
                "    print(json.dumps({'type': 'result', 'result': 'First answer.'}))",
            ]
        )
        adapter = JunieAdapter(executable=(sys.executable, "-c", script))
        route = ModelRoute("junie", ".", enabled=True)
        first = ChatRequest(
            "junie",
            [{"role": "user", "content": "First turn."}],
            route,
        )
        self.assertEqual(adapter.complete(first, 5), "First answer.")

        second = ChatRequest(
            "junie",
            [
                {"role": "user", "content": "First turn."},
                {"role": "assistant", "content": "First answer."},
                {"role": "user", "content": "Follow-up."},
            ],
            route,
        )
        self.assertEqual(adapter.complete(second, 5), "Resumed.")

    def test_junie_complete_without_result_event_fails(self):
        script = "\n".join(
            [
                "import json, sys",
                "assert '--output-format=json-stream' in sys.argv",
                "sys.stdin.read()",
                "print(json.dumps({'type': 'session', 'sessionId': 'captured-1'}))",
                "print(json.dumps({'type': 'step', 'name': 'TASK RESULT'}))",
            ]
        )
        adapter = JunieAdapter(executable=(sys.executable, "-c", script))
        request = ChatRequest(
            "junie",
            [{"role": "user", "content": "Hi"}],
            ModelRoute("junie", ".", enabled=True),
        )

        with self.assertRaisesRegex(RuntimeError, "no final JSON stream event"):
            adapter.complete(request, 5)

    def test_junie_adapter_preserves_korean_from_utf8_and_cp949_output(self):
        korean_question = "한국어로 인사해 주세요."
        korean_answer = "안녕하세요."
        script = "\n".join(
            [
                "import json, sys",
                "assert sys.stdin.encoding == 'utf-8' and sys.stdout.encoding == 'utf-8'",
                "prompt = sys.stdin.buffer.read().decode('utf-8')",
                f"assert {korean_question!r} in prompt",
                "output = next(arg for arg in sys.argv if arg.startswith('--output-format='))",
                "encoding = 'cp949' if output == '--output-format=json-stream' else 'utf-8'",
                f"result = {korean_answer!r}",
                "event = {'type': 'result', 'result': result} if output.endswith('json-stream') else {'result': result}",
                "sys.stdout.buffer.write(json.dumps(event, ensure_ascii=False).encode(encoding))",
            ]
        )
        self.adapters["junie"] = JunieAdapter(executable=(sys.executable, "-c", script))
        self.settings.models["junie"] = ModelRoute("junie", ".", enabled=True)
        messages = [{"role": "user", "content": korean_question}]

        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "junie", "messages": messages},
        )

        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(payload)["choices"][0]["message"]["content"],
            korean_answer,
        )

        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "junie", "messages": messages, "stream": True},
        )

        stream_text = payload.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertIn(f'"delta":{{"content":"{korean_answer}"}}', stream_text)
        self.assertNotIn("\ufffd", stream_text)
        self.assertNotIn("?" * 2, stream_text)

    def test_junie_adapter_failure_returns_an_error(self):
        self.adapters["junie"] = JunieAdapter(
            executable=(sys.executable, "-c", "import sys; sys.exit(7)")
        )
        self.settings.models["junie"] = ModelRoute("junie", ".", enabled=True)

        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "junie", "messages": [{"role": "user", "content": "Hi"}]},
        )

        self.assertEqual(status, 502)
        self.assertEqual(json.loads(payload)["error"]["code"], "agent_error")

    def test_junie_timeout_kills_fake_process_tree(self):
        project_root = Path(__file__).resolve().parents[1]
        temporary_root = project_root / "tmp"
        temporary_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temporary_root) as temporary_directory:
            marker = Path(temporary_directory) / "child-finished"
            child_script = (
                f"import time; time.sleep(1.0); "
                f"open({str(marker)!r}, 'w', encoding='utf-8').close()"
            )
            script = (
                "import subprocess, sys, time; "
                f"subprocess.Popen([sys.executable, '-c', {child_script!r}]); "
                "time.sleep(30)"
            )
            adapter = JunieAdapter(executable=(sys.executable, "-c", script))
            request = ChatRequest(
                "junie",
                [{"role": "user", "content": "Wait"}],
                ModelRoute("junie", str(project_root), enabled=True),
            )

            with self.assertRaises(TimeoutError):
                adapter.complete(request, 0.3)
            time.sleep(1.2)

            self.assertFalse(marker.exists())

    def test_junie_and_taskkill_launch_without_window(self):
        captured = {}

        class FakeJunieProcess:
            returncode = 0

            def communicate(self, prompt, timeout=None):
                events = [
                    {"type": "session", "sessionId": "fake"},
                    {"type": "result", "result": "Done."},
                ]
                output = "\n".join(json.dumps(event) for event in events)
                return output.encode("utf-8"), None

        def fake_popen(**kwargs):
            captured["popen"] = kwargs
            return FakeJunieProcess()

        adapter = JunieAdapter(executable=("fake-junie",))
        request = ChatRequest(
            "junie",
            [{"role": "user", "content": "Hi"}],
            ModelRoute("junie", ".", enabled=True),
        )
        with patch.object(middleware.subprocess, "Popen", fake_popen):
            self.assertEqual(adapter.complete(request, 5), "Done.")

        if os.name == "nt":
            self.assertTrue(
                captured["popen"]["creationflags"] & subprocess.CREATE_NO_WINDOW
            )
        else:
            self.assertNotIn("creationflags", captured["popen"])

        if os.name != "nt":
            return

        class FakeRunningProcess:
            pid = 12345

            def poll(self):
                return None

            def wait(self, timeout=None):
                return 0

        def fake_run(*args, **kwargs):
            captured["run"] = kwargs

        with patch.object(middleware.subprocess, "run", fake_run):
            middleware._kill_process_tree(FakeRunningProcess())

        self.assertEqual(
            captured["run"]["creationflags"],
            subprocess.CREATE_NO_WINDOW,
        )

    def test_kilo_model_is_opt_in_by_default(self):
        self.adapters["kilo"] = KiloAdapter(executable=("missing-kilo",))
        self.settings.models["kilo"] = ModelRoute("kilo", ".")

        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "kilo", "messages": [{"role": "user", "content": "Hi"}]},
        )

        self.assertEqual(status, 503)
        self.assertEqual(json.loads(payload)["error"]["code"], "model_disabled")

    def test_kilo_prompt_requests_plain_chat_without_report_sections(self):
        prompt = KiloAdapter._prompt([{"role": "user", "content": "Hi"}])

        self.assertIn("plain chat assistant", prompt)
        self.assertNotIn("Changes", prompt)
        self.assertNotIn("Verification", prompt)

    def test_kilo_adapter_invocation_and_event_parsing(self):
        script_lines = [
            "import json, sys",
            "args = sys.argv[1:]",
            "assert args[0] == 'run'",
            "assert args[1:3] == ['--format', 'json']",
            "assert args[3:5] == ['--model', 'kilo-free/kilo-auto/free']",
            "assert args[5:7] == ['--dir', '.']",
            "assert '--auto' not in args",
            "prompt = args[7]",
            "assert all(text in prompt for text in ('Earlier answer.', 'Follow-up.'))",
            "events = [",
            "    {'type': 'step_start', 'part': {'type': 'step-start'}},",
            "    {'type': 'tool_use', 'part': {'type': 'tool'}},",
            "    {'type': 'step_finish', 'cost': 0, 'tokens': {'total': 10}},",
            "    {'type': 'text', 'part': {'type': 'text'}, 'text': 'Hello '},",
            "    {'type': 'text', 'part': {'type': 'text', 'text': 'from kilo'}},",
            "]",
            "for event in events:",
            "    print(json.dumps(event))",
        ]
        kilo_script = "\n".join(script_lines)
        self.adapters["kilo"] = KiloAdapter(executable=(sys.executable, "-c", kilo_script))
        self.settings.models["kilo"] = ModelRoute("kilo", ".", enabled=True)
        messages = [
            {"role": "system", "content": "Be concise."},
            {"role": "user", "content": "First turn."},
            {"role": "assistant", "content": "Earlier answer."},
            {"role": "user", "content": "Follow-up."},
        ]

        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "kilo", "messages": messages},
        )

        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(payload)["choices"][0]["message"]["content"],
            "Hello from kilo",
        )

        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "kilo", "messages": messages, "stream": True},
        )
        stream_text = payload.decode("utf-8")
        self.assertEqual(status, 200)
        self.assertIn('"delta":{"content":"Hello "}', stream_text)
        self.assertIn('"delta":{"content":"from kilo"}', stream_text)

    def test_kilo_adapter_error_event_becomes_agent_error(self):
        script = "\n".join(
            [
                "import json, sys",
                "print(json.dumps({'type': 'error', 'error': {'message': 'boom'}}))",
            ]
        )
        self.adapters["kilo"] = KiloAdapter(executable=(sys.executable, "-c", script))
        self.settings.models["kilo"] = ModelRoute("kilo", ".", enabled=True)

        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "kilo", "messages": [{"role": "user", "content": "Hi"}]},
        )

        response = json.loads(payload)
        self.assertEqual(status, 502)
        self.assertEqual(response["error"]["code"], "agent_error")

    def test_kilo_quota_error_event_is_503_without_retry(self):
        script = "\n".join(
            [
                "import json, sys",
                "print(json.dumps({'type': 'error', 'error': {'message': '429 quota exceeded'}}))",
            ]
        )
        self.adapters["kilo"] = KiloAdapter(executable=(sys.executable, "-c", script))
        self.settings.models["kilo"] = ModelRoute("kilo", ".", enabled=True)

        status, _, payload = self.request(
            "/v1/chat/completions",
            {"model": "kilo", "messages": [{"role": "user", "content": "Hi"}]},
        )

        response = json.loads(payload)
        self.assertEqual(status, 503)
        self.assertEqual(response["error"]["code"], "quota_exceeded")

    def test_kilo_config_accepts_route_without_allowed_tools(self):
        raw_config = {
            "token": "test-token",
            "models": {
                "kilo": {
                    "adapter": "kilo",
                    "working_directory": ".",
                    "enabled": True,
                }
            },
        }

        config = _make_config(raw_config, generated_token=False)
        route = config.models["kilo"]
        self.assertEqual(route.adapter, "kilo")
        self.assertEqual(route.allowed_tools, ())
        self.assertIsNone(route.model)

        raw_config["models"]["kilo"]["model"] = "kilo/~custom/model:free"
        config = _make_config(raw_config, generated_token=False)
        self.assertEqual(config.models["kilo"].model, "kilo/~custom/model:free")

        raw_config["models"]["kilo"]["allowed_tools"] = ["Read"]
        with self.assertRaisesRegex(ValueError, "Only the junie adapter"):
            _make_config(raw_config, generated_token=False)

    def test_route_timeout_seconds_parsed_and_validated(self):
        raw_config = {
            "token": "test-token",
            "models": {
                "hermes": {
                    "adapter": "cli",
                    "working_directory": ".",
                    "enabled": True,
                    "command": ["hermes", "-z", "{prompt}"],
                    "timeout_seconds": 1800,
                }
            },
        }
        config = _make_config(raw_config, generated_token="test-token")
        self.assertEqual(config.models["hermes"].timeout_seconds, 1800)
        with tempfile.TemporaryDirectory() as tmp:
            saved = Path(tmp) / "config.json"
            save_config(saved, config)
            self.assertEqual(
                json.loads(saved.read_text(encoding="utf-8"))["models"]["hermes"]["timeout_seconds"],
                1800,
            )
        raw_config["models"]["hermes"]["timeout_seconds"] = 0
        with self.assertRaisesRegex(ValueError, "timeout_seconds"):
            _make_config(raw_config, generated_token="test-token")

    def test_models_endpoint_lists_kilo_when_enabled_and_registered(self):
        self.adapters["kilo"] = KiloAdapter(executable=("missing-kilo",))
        self.settings.models["kilo"] = ModelRoute("kilo", ".", enabled=True)

        status, _, payload = self.request("/v1/models", method="GET")

        self.assertEqual(status, 200)
        self.assertEqual([model["id"] for model in json.loads(payload)["data"]], ["junie", "kilo"])


    def test_kilo_session_reuse_sends_only_latest_message(self):
        script = "\n".join(
            [
                "import json, sys",
                "args = sys.argv[1:]",
                "prompt = args[-1]",
                "resumed = '--session' in args",
                "text = ('resumed:' + args[args.index('--session') + 1] + ':' + prompt) if resumed else 'fresh:' + prompt",
                "print(json.dumps({'type': 'text', 'sessionID': 'ses_test', 'text': text}))",
            ]
        )
        adapter = KiloAdapter(executable=(sys.executable, "-c", script))
        route = ModelRoute("kilo", ".", enabled=True)
        first = ChatRequest("kilo", [{"role": "user", "content": "First."}], route)

        first_answer = adapter.complete(first, 5)
        self.assertIn("fresh:", first_answer)
        second = ChatRequest(
            "kilo",
            [
                {"role": "user", "content": "First."},
                {"role": "assistant", "content": first_answer},
                {"role": "user", "content": "Second."},
            ],
            route,
        )
        resumed = adapter.complete(second, 5)
        self.assertIn("resumed:ses_test:", resumed)
        self.assertIn("Second.", resumed)
        self.assertNotIn("First.", resumed)
        # 첫 턴은 항상 새 세션이다.
        self.assertIn("fresh:", adapter.complete(first, 5))


class SessionStoreTests(unittest.TestCase):
    def setUp(self):
        self.store = SessionStore()
        self.route = ModelRoute("kilo", ".", enabled=True)

    def request(self, messages):
        return ChatRequest("kilo", messages, self.route)

    def test_first_turn_never_reuses(self):
        first = self.request([{"role": "user", "content": "안녕"}])
        self.store.save(first, "ses_a", "답 A")
        self.assertIsNone(self.store.lookup(first))

    def test_same_first_message_different_answers_do_not_cross(self):
        first = self.request([{"role": "user", "content": "안녕"}])
        self.store.save(first, "ses_a", "답 A")
        self.store.save(first, "ses_b", "답 B")
        second_a = self.request([
            {"role": "user", "content": "안녕"},
            {"role": "assistant", "content": "답 A"},
            {"role": "user", "content": "다음"},
        ])
        second_b = self.request([
            {"role": "user", "content": "안녕"},
            {"role": "assistant", "content": "답 B"},
            {"role": "user", "content": "다음"},
        ])
        self.assertEqual(self.store.lookup(second_a), "ses_a")
        self.assertEqual(self.store.lookup(second_b), "ses_b")

    def test_edited_history_and_ambiguous_prefix_do_not_reuse(self):
        first = self.request([{"role": "user", "content": "안녕"}])
        self.store.save(first, "ses_a", "답")
        self.store.save(first, "ses_b", "답")
        second = self.request([
            {"role": "user", "content": "안녕"},
            {"role": "assistant", "content": "답"},
            {"role": "user", "content": "다음"},
        ])
        self.assertIsNone(self.store.lookup(second))
        edited = self.request([
            {"role": "user", "content": "안녕"},
            {"role": "assistant", "content": "고친 답"},
            {"role": "user", "content": "다음"},
        ])
        self.assertIsNone(self.store.lookup(edited))


class FakeBridgeResponse:
    def __init__(self, body):
        self._body = body if isinstance(body, bytes) else body.encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self._body

    def __iter__(self):
        return iter(self._body.splitlines(keepends=True))


class FreebuffAdapterTests(unittest.TestCase):
    def make_adapter(self, responses):
        self.calls = []

        def opener(request, timeout=None):
            body = json.loads(request.data.decode("utf-8"))
            self.calls.append((request, body))
            return FakeBridgeResponse(responses.pop(0))

        return FreebuffAdapter(opener=opener)

    def request(self, messages):
        route = ModelRoute(
            "freebuff", "C:\\work", enabled=True, bridge_api_key="bridge-key"
        )
        return ChatRequest("freebuff", messages, route)

    def test_first_turn_binds_working_directory_then_chats(self):
        adapter = self.make_adapter([
            json.dumps({"choices": [{"message": {"content": "bound"}}]}),
            json.dumps({"choices": [{"message": {"content": "안녕하세요"}}]}),
        ])
        answer = adapter.complete(
            self.request([{"role": "user", "content": "안녕"}]), 30
        )
        self.assertEqual(answer, "안녕하세요")
        bind_body = self.calls[0][1]
        self.assertEqual(bind_body["model"], "freebuff-new")
        self.assertEqual(bind_body["messages"][0]["content"], "C:\\work")
        chat_request, chat_body = self.calls[1]
        self.assertEqual(chat_body["model"], "freebuff-deepseek-v4-flash")
        self.assertEqual(
            chat_request.headers["X-openwebui-chat-id"],
            self.calls[0][0].headers["X-openwebui-chat-id"],
        )
        self.assertEqual(chat_request.headers["Authorization"], "Bearer bridge-key")

    def test_second_turn_reuses_bridge_chat_without_rebinding(self):
        adapter = self.make_adapter([
            json.dumps({"choices": [{"message": {"content": "bound"}}]}),
            json.dumps({"choices": [{"message": {"content": "답"}}]}),
            json.dumps({"choices": [{"message": {"content": "다음 답"}}]}),
        ])
        adapter.complete(self.request([{"role": "user", "content": "안녕"}]), 30)
        answer = adapter.complete(
            self.request([
                {"role": "user", "content": "안녕"},
                {"role": "assistant", "content": "답"},
                {"role": "user", "content": "다음"},
            ]),
            30,
        )
        self.assertEqual(answer, "다음 답")
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(
            self.calls[2][0].headers["X-openwebui-chat-id"],
            self.calls[1][0].headers["X-openwebui-chat-id"],
        )

    def test_stream_relays_content_deltas(self):
        sse = (
            'data: {"choices":[{"delta":{"content":"안녕"}}]}\n\n'
            'data: {"choices":[{"delta":{"content":"하세요"}}]}\n\n'
            "data: [DONE]\n\n"
        )
        adapter = self.make_adapter([
            json.dumps({"choices": [{"message": {"content": "bound"}}]}),
            sse,
        ])
        chunks = list(adapter.stream(
            self.request([{"role": "user", "content": "안녕"}]), 30
        ))
        self.assertEqual(chunks, ["안녕", "하세요"])
        self.assertTrue(self.calls[1][1]["stream"])

    def test_bridge_unreachable_becomes_runtime_error(self):
        import urllib.error

        def opener(request, timeout=None):
            raise urllib.error.URLError("refused")

        adapter = FreebuffAdapter(opener=opener)
        with self.assertRaisesRegex(RuntimeError, "unreachable"):
            adapter.complete(self.request([{"role": "user", "content": "안녕"}]), 30)

    def test_config_rejects_non_localhost_bridge_url(self):
        with self.assertRaisesRegex(ValueError, "localhost"):
            _make_config(
                {
                    "token": "t",
                    "models": {
                        "freebuff": {
                            "adapter": "freebuff",
                            "working_directory": ".",
                            "bridge_url": "http://192.168.0.4:7799",
                        }
                    },
                },
                None,
            )



class KiloModelFallbackTests(unittest.TestCase):
    def make_adapter(self, tmp, fail_models):
        calls = Path(tmp) / "calls.txt"
        script = "\n".join([
            "import json, sys",
            "args = sys.argv[1:]",
            "model = args[args.index('--model') + 1]",
            f"open({str(calls)!r}, 'a').write(model + chr(10))",
            f"fail = {fail_models!r}",
            "if model in fail:",
            "    print(json.dumps({'type': 'error', 'error': {'message': 'Model not found: ' + model}}))",
            "else:",
            "    print(json.dumps({'type': 'text', 'sessionID': 'ses_fb', 'text': 'ok:' + model}))",
        ])
        adapter = KiloAdapter(executable=(sys.executable, "-c", script))
        return adapter, calls

    def request(self, model):
        route = ModelRoute("kilo", ".", enabled=True, model=model)
        return ChatRequest("kilo", [{"role": "user", "content": "Hi"}], route)

    def test_model_missing_pattern_covers_serve_error_names(self):
        for message in (
            "Model not found: kilo/~gone/model:free",
            "ProviderModelNotFoundError",
            "model_not_found",
            "Kilo Gateway is unavailable for this account.",
        ):
            self.assertTrue(middleware._is_model_missing_error(message), message)
        self.assertFalse(middleware._is_model_missing_error("rate limit exceeded"))

    def test_missing_model_retries_with_default_free_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            adapter, calls = self.make_adapter(tmp, ["gone/model:free"])
            request = self.request("gone/model:free")
            answer = adapter.complete(request, 5)
            self.assertEqual(answer, "ok:kilo-free/kilo-auto/free")
            self.assertEqual(
                calls.read_text().splitlines(),
                ["gone/model:free", "kilo-free/kilo-auto/free"],
            )
            self.assertTrue(adapter.consume_fallback(request))

    def test_missing_model_stream_retries_with_default_free_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            adapter, calls = self.make_adapter(tmp, ["gone/model:free"])
            request = self.request("gone/model:free")
            chunks = list(adapter.stream(request, 5))
            self.assertEqual(chunks, ["ok:kilo-free/kilo-auto/free"])
            self.assertTrue(adapter.consume_fallback(request))

    def test_fallback_failure_returns_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            adapter, calls = self.make_adapter(
                tmp, ["gone/model:free", "kilo-free/kilo-auto/free"]
            )
            with self.assertRaisesRegex(RuntimeError, "Model not found"):
                adapter.complete(self.request("gone/model:free"), 5)
            self.assertEqual(len(calls.read_text().splitlines()), 2)

    def test_default_model_missing_does_not_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            adapter, calls = self.make_adapter(tmp, ["kilo-free/kilo-auto/free"])
            with self.assertRaisesRegex(RuntimeError, "Model not found"):
                adapter.complete(self.request("kilo-free/kilo-auto/free"), 5)
            self.assertEqual(len(calls.read_text().splitlines()), 1)

    def test_normal_path_does_not_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            adapter, calls = self.make_adapter(tmp, [])
            request = self.request("some/model:free")
            self.assertEqual(adapter.complete(request, 5), "ok:some/model:free")
            self.assertEqual(calls.read_text().splitlines(), ["some/model:free"])
            self.assertFalse(adapter.consume_fallback(request))

    def test_serve_missing_model_retries_with_default(self):
        adapter = KiloAdapter()
        seen = []

        def fake_serve_complete(request, timeout_seconds, model=None):
            seen.append(model)
            if model is None:
                raise RuntimeError("Model not found: gone/model:free")
            return "serve ok"

        adapter._serve_complete = fake_serve_complete
        request = self.request("gone/model:free")
        self.assertEqual(adapter.complete(request, 5), "serve ok")
        self.assertEqual(seen, [None, "kilo-free/kilo-auto/free"])
        self.assertTrue(adapter.consume_fallback(request))

    def test_serve_stream_missing_model_retries_with_default(self):
        adapter = KiloAdapter()
        seen = []

        def fake_serve_stream(request, timeout_seconds, model=None):
            seen.append(model)
            if model is None:
                raise RuntimeError("Model not found: gone/model:free")
            yield "serve chunk"

        adapter._serve_stream = fake_serve_stream
        request = self.request("gone/model:free")
        self.assertEqual(list(adapter.stream(request, 5)), ["serve chunk"])
        self.assertEqual(seen, [None, "kilo-free/kilo-auto/free"])
        self.assertTrue(adapter.consume_fallback(request))

    def test_usage_log_records_fallback_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            adapter, _calls = self.make_adapter(tmp, ["gone/model:free"])
            log_path = Path(tmp) / "usage.log"
            settings = AppConfig(
                host="127.0.0.1",
                port=0,
                token="test-token",
                models={
                    "kilo": ModelRoute(
                        "kilo", ".", enabled=True, model="gone/model:free"
                    )
                },
                max_concurrent=1,
                request_timeout_seconds=5,
            )
            server = create_server(
                settings, {"kilo": adapter}, usage_logger=middleware.UsageLogger(log_path)
            )
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                connection = HTTPConnection("127.0.0.1", server.server_port)
                connection.request(
                    "POST",
                    "/v1/chat/completions",
                    body=json.dumps({
                        "model": "kilo",
                        "messages": [{"role": "user", "content": "Hi"}],
                    }),
                    headers={
                        "Authorization": "Bearer test-token",
                        "Content-Type": "application/json",
                    },
                )
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                response.read()
                connection.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)
            log_text = log_path.read_text(encoding="utf-8")
            self.assertIn("result=success_fallback", log_text)
            self.assertNotIn("Hi", log_text)


class FreebuffModelFallbackTests(unittest.TestCase):
    def test_missing_bridge_model_retries_with_listed_model(self):
        import urllib.error

        calls = []
        responses = [
            ("ok", json.dumps({"choices": [{"message": {"content": "bound"}}]})),
            ("error", json.dumps({"error": {"code": "model_not_found", "message": "Model not found"}})),
            ("ok", json.dumps({"data": [{"id": "freebuff-new"}, {"id": "freebuff-other"}]})),
            ("ok", json.dumps({"choices": [{"message": {"content": "bound"}}]})),
            ("ok", json.dumps({"choices": [{"message": {"content": "폴백 답"}}]})),
        ]

        def opener(request, timeout=None):
            body = json.loads(request.data.decode("utf-8")) if request.data else None
            calls.append((request.full_url, body))
            kind, payload = responses.pop(0)
            if kind == "error":
                raise urllib.error.HTTPError(
                    request.full_url, 404, "not found", {},
                    io.BytesIO(payload.encode("utf-8")),
                )
            return FakeBridgeResponse(payload)

        adapter = FreebuffAdapter(opener=opener)
        route = ModelRoute(
            "freebuff", "C:\\work", enabled=True,
            model="freebuff-gone", bridge_api_key="bridge-key",
        )
        request = ChatRequest(
            "freebuff", [{"role": "user", "content": "안녕"}], route
        )
        self.assertEqual(adapter.complete(request, 30), "폴백 답")
        self.assertEqual(calls[-1][1]["model"], "freebuff-other")
        self.assertTrue(adapter.consume_fallback(request))


class OpenAIHttpAndHealthTests(unittest.TestCase):
    def test_health_endpoints_return_status_without_auth_or_token_leak(self):
        settings = AppConfig(
            host="127.0.0.1",
            port=0,
            token="super-secret-token",
            models={
                "primary": ModelRoute(
                    "openai_http",
                    ".",
                    enabled=True,
                    model="auto",
                    bridge_url="http://127.0.0.1:3001",
                    fallback_models=("backup",),
                ),
                "backup": ModelRoute("junie", ".", enabled=True),
            },
            max_concurrent=2,
            request_timeout_seconds=5,
        )
        server = create_server(
            settings,
            {"openai_http": middleware.OpenAIHttpAdapter()},
        )
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            for path in ("/health", "/v1/health", "/health?check=1"):
                conn = HTTPConnection("127.0.0.1", server.server_port)
                conn.request("GET", path)
                resp = conn.getresponse()
                raw = resp.read().decode("utf-8")
                conn.close()
                self.assertEqual(resp.status, 200)
                self.assertNotIn("super-secret-token", raw)
                data = json.loads(raw)
                self.assertTrue(data["ok"])
                self.assertEqual(data["service"], "agent-bridge")
                self.assertIsInstance(data["version"], str)
                self.assertIsInstance(data["uptime_s"], int)
                self.assertGreaterEqual(data["uptime_s"], 0)
                self.assertEqual(data["degraded"], [])
                self.assertEqual(data["max_concurrent"], 2)
                self.assertEqual(data["models"]["primary"]["fallback_models"], ["backup"])
                self.assertTrue(data["models"]["primary"]["registered"])
                self.assertFalse(data["models"]["backup"]["registered"])

            conn = HTTPConnection("127.0.0.1", server.server_port)
            conn.request("GET", "/v1/models?filter=enabled", headers={"Authorization": "Bearer super-secret-token"})
            resp = conn.getresponse()
            body = json.loads(resp.read().decode("utf-8"))
            conn.close()
            self.assertEqual(resp.status, 200)
            self.assertEqual([item["id"] for item in body["data"]], ["primary"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_openai_http_adapter_endpoint_and_env_key(self):
        adapter = middleware.OpenAIHttpAdapter()
        self.assertEqual(
            adapter._endpoint("http://127.0.0.1:3001"),
            "http://127.0.0.1:3001/v1/chat/completions",
        )
        self.assertEqual(
            adapter._endpoint("http://127.0.0.1:3001/v1"),
            "http://127.0.0.1:3001/v1/chat/completions",
        )
        self.assertEqual(
            adapter._endpoint("https://example.com/v1/chat/completions"),
            "https://example.com/v1/chat/completions",
        )
        os.environ["TEST_RELAY_HTTP_KEY"] = "secret-from-env"
        try:
            self.assertEqual(adapter._resolve_api_key("env:TEST_RELAY_HTTP_KEY"), "secret-from-env")
        finally:
            del os.environ["TEST_RELAY_HTTP_KEY"]

    def test_openai_http_adapter_complete_and_stream(self):
        captured = []

        def fake_urlopen(req, timeout=0):
            captured.append((req.full_url, req.get_header("Authorization"), json.loads(req.data.decode("utf-8"))))
            body = json.loads(req.data.decode("utf-8"))
            if body.get("stream"):
                return FakeBridgeResponse(
                    'data: {"choices":[{"delta":{"content":"안녕 "}}]}\n\n'
                    'data: {"choices":[{"delta":{"content":"세상"}}]}\n\n'
                    'data: [DONE]\n\n'
                )
            return FakeBridgeResponse(
                json.dumps({"choices": [{"message": {"content": "응답 완료"}}]})
            )

        adapter = middleware.OpenAIHttpAdapter()
        route = ModelRoute(
            "openai_http",
            ".",
            enabled=True,
            model="free-auto",
            bridge_url="http://127.0.0.1:3001",
            bridge_api_key="test-key",
        )
        req = ChatRequest("upstream", [{"role": "user", "content": "hi"}], route)
        orig_urlopen = middleware.urllib.request.urlopen
        middleware.urllib.request.urlopen = fake_urlopen
        try:
            self.assertEqual(adapter.complete(req, 10), "응답 완료")
            self.assertEqual(list(adapter.stream(req, 10)), ["안녕 ", "세상"])
        finally:
            middleware.urllib.request.urlopen = orig_urlopen
        self.assertEqual(captured[0][0], "http://127.0.0.1:3001/v1/chat/completions")
        self.assertEqual(captured[0][1], "Bearer test-key")
        self.assertEqual(captured[0][2]["model"], "free-auto")

    def test_fallback_models_chain_switches_on_primary_failure(self):
        class FailingAdapter:
            def complete(self, request, timeout_seconds):
                raise RuntimeError("primary exploded")

        class BackupAdapter:
            def complete(self, request, timeout_seconds):
                return f"served by {request.model}"

        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "usage.log"
            settings = AppConfig(
                host="127.0.0.1",
                port=0,
                token="test-token",
                models={
                    "primary": ModelRoute(
                        "fail", ".", enabled=True, fallback_models=("backup",)
                    ),
                    "backup": ModelRoute("ok", ".", enabled=True),
                },
                max_concurrent=1,
                request_timeout_seconds=5,
            )
            server = create_server(
                settings,
                {"fail": FailingAdapter(), "ok": BackupAdapter()},
                usage_logger=middleware.UsageLogger(log_path),
            )
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                conn = HTTPConnection("127.0.0.1", server.server_port)
                conn.request(
                    "POST",
                    "/v1/chat/completions",
                    body=json.dumps({
                        "model": "primary",
                        "messages": [{"role": "user", "content": "ping"}],
                    }),
                    headers={
                        "Authorization": "Bearer test-token",
                        "Content-Type": "application/json",
                    },
                )
                resp = conn.getresponse()
                data = json.loads(resp.read().decode("utf-8"))
                conn.close()
                self.assertEqual(resp.status, 200)
                self.assertEqual(data["model"], "backup")
                self.assertEqual(data["choices"][0]["message"]["content"], "served by backup")
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
            log_text = log_path.read_text(encoding="utf-8")
            self.assertIn("model=backup", log_text)
            self.assertIn("result=success_fallback", log_text)


if __name__ == "__main__":
    unittest.main()


class GenericCliAdapterTests(unittest.TestCase):
    def _make_route(self, command, prompt_mode="arg", workdir=None):
        wd = workdir or str(Path(middleware.PROJECT_ROOT).resolve())
        return middleware.ModelRoute(
            adapter="cli",
            working_directory=wd,
            enabled=True,
            model="demo-model",
            command=tuple(command),
            prompt_mode=prompt_mode,
        )

    def test_arg_mode_substitutes_prompt_and_model(self):
        route = self._make_route([
            sys.executable, "-c",
            "import sys; print(sys.argv[1] + \"|\" + sys.argv[2])",
            "{model}", "{prompt}",
        ], prompt_mode="arg")
        req = middleware.ChatRequest(
            model="demo",
            messages=[{"role": "user", "content": "안녕 테스트"}],
            route=route,
        )
        out = middleware.GenericCliAdapter().complete(req, timeout_seconds=10)
        self.assertEqual(out, "demo-model|안녕 테스트")

    def test_file_mode_writes_utf8_prompt_and_cleans_up(self):
        route = self._make_route([
            sys.executable, "-c",
            "import pathlib, sys; p=sys.argv[1]; print(pathlib.Path(p).read_text(encoding=\"utf-8\")); print(\"PATH=\"+p)",
            "{prompt_file}",
        ], prompt_mode="file")
        req = middleware.ChatRequest(
            model="demo",
            messages=[{"role": "user", "content": "줄바꿈\n한글 \"따옴표\""}],
            route=route,
        )
        out = middleware.GenericCliAdapter().complete(req, timeout_seconds=10)
        self.assertIn("줄바꿈", out)
        self.assertIn("한글 \"따옴표\"", out)
        path_line = [ln for ln in out.splitlines() if ln.startswith("PATH=")][0]
        self.assertFalse(Path(path_line[5:]).exists())

    def test_stdin_mode_passes_utf8_input(self):
        route = self._make_route([
            sys.executable, "-c",
            "import sys; print(\"STDIN:\" + sys.stdin.read())",
        ], prompt_mode="stdin")
        req = middleware.ChatRequest(
            model="demo",
            messages=[{"role": "user", "content": "표준입력 OK"}],
            route=route,
        )
        out = middleware.GenericCliAdapter().complete(req, timeout_seconds=10)
        self.assertEqual(out, "STDIN:표준입력 OK")

    def test_config_validation_rejects_invalid_cli_settings(self):
        base = {
            "host": "127.0.0.1",
            "port": 0,
            "token": "tok",
            "models": {
                "bad": {
                    "adapter": "cli",
                    "working_directory": ".",
                    "enabled": False,
                    "command": [],
                }
            },
        }
        with self.assertRaises(ValueError):
            middleware._make_config(base, False)
        base["models"]["bad"]["command"] = ["echo", "{prompt}"]
        base["models"]["bad"]["prompt_mode"] = "bogus"
        with self.assertRaises(ValueError):
            middleware._make_config(base, False)


class ExtractJsonLinesTextTests(unittest.TestCase):
    def test_cline_content_end_text_wins_over_submission_meta(self):
        # 2026-12-23 실측: 최종 답변은 content_end(text), done/run_result는 메타 요약
        ndjson = "\n".join([
            json.dumps({"type": "agent_event", "event": {"type": "content_end", "contentType": "text", "text": "안녕하세요!"}}, ensure_ascii=False),
            json.dumps({"type": "agent_event", "event": {"type": "done", "text": "Submission recorded (verified): 인사 요약"}}, ensure_ascii=False),
            json.dumps({"type": "run_result", "text": "Submission recorded (verified): 인사 요약"}, ensure_ascii=False),
        ])
        self.assertEqual(middleware._extract_json_lines_text(ndjson), "안녕하세요!")

    def test_submission_meta_prefix_stripped_when_no_content_text(self):
        ndjson = json.dumps({"type": "run_result", "text": "Submission recorded (verified): 요약만 있음"}, ensure_ascii=False)
        self.assertEqual(middleware._extract_json_lines_text(ndjson), "요약만 있음")


class AsideJsonTests(unittest.TestCase):
    def _route(self, script):
        return middleware.ModelRoute(
            adapter="cli",
            working_directory=str(Path(middleware.PROJECT_ROOT).resolve()),
            enabled=True,
            model="aside-model",
            command=(sys.executable, "-c", script, "{prompt}"),
            prompt_mode="arg",
            output_format="aside_json",
        )

    def _request(self, script):
        return middleware.ChatRequest(
            model="aside",
            messages=[{"role": "user", "content": "질문"}],
            route=self._route(script),
        )

    def test_extract_completed_returns_answer(self):
        payload = json.dumps({
            "session": {"id": "sess-ok"},
            "outcome": "completed",
            "answer": "  최종 답변  ",
            "error": None,
        }, ensure_ascii=False)
        self.assertEqual(middleware._extract_aside_json_text(payload), "최종 답변")

    def test_completed_json_returns_clean_answer_without_stderr_noise(self):
        payload = json.dumps({
            "session": {"id": "sess-ok"},
            "outcome": "completed",
            "answer": "최종 답변",
            "error": None,
        }, ensure_ascii=False)
        script = (
            "import sys; print(" + repr(payload) + "); "
            "print('thinking log noise', file=sys.stderr)"
        )
        out = middleware.GenericCliAdapter().complete(self._request(script), timeout_seconds=10)
        self.assertEqual(out, "최종 답변")

    def test_timed_out_raises_timeout_error_with_session_id(self):
        payload = json.dumps({
            "session": {"id": "sess-timeout"},
            "outcome": "timed_out",
            "answer": None,
            "error": "deadline exceeded",
        })
        with self.assertRaises(TimeoutError) as ctx:
            middleware._extract_aside_json_text(payload)
        self.assertIn("session.id=sess-timeout", str(ctx.exception))
        self.assertIn("deadline exceeded", str(ctx.exception))

    def test_failed_raises_runtime_error_with_error_and_session_id(self):
        payload = json.dumps({
            "session": {"id": "sess-fail"},
            "outcome": "failed",
            "answer": None,
            "error": "browser crashed",
        })
        with self.assertRaises(RuntimeError) as ctx:
            middleware._extract_aside_json_text(payload)
        self.assertIn("failed", str(ctx.exception))
        self.assertIn("session.id=sess-fail", str(ctx.exception))
        self.assertIn("browser crashed", str(ctx.exception))

    def test_unknown_outcome_raises_runtime_error(self):
        payload = json.dumps({"outcome": "cancelled", "error": {"code": "stopped"}})
        with self.assertRaisesRegex(RuntimeError, "cancelled"):
            middleware._extract_aside_json_text(payload)

    def test_malformed_json_raises_runtime_error(self):
        with self.assertRaisesRegex(RuntimeError, "not valid JSON"):
            middleware._extract_aside_json_text("not json at all")
        with self.assertRaisesRegex(RuntimeError, "JSON object"):
            middleware._extract_aside_json_text("[]")

    def test_empty_answer_raises_runtime_error(self):
        payload = json.dumps({"session": {"id": "sess-empty"}, "outcome": "completed", "answer": "  "})
        with self.assertRaisesRegex(RuntimeError, "empty answer"):
            middleware._extract_aside_json_text(payload)

    def test_config_accepts_aside_json_and_rejects_unknown_output_format(self):
        base = {
            "host": "127.0.0.1",
            "port": 0,
            "token": "tok",
            "models": {
                "aside": {
                    "adapter": "cli",
                    "working_directory": ".",
                    "enabled": False,
                    "command": ["aside", "--json", "{prompt}"],
                    "output_format": "aside_json",
                }
            },
        }
        config = middleware._make_config(base, False)
        self.assertEqual(config.models["aside"].output_format, "aside_json")
        base["models"]["aside"]["output_format"] = "bogus_format"
        with self.assertRaisesRegex(ValueError, "output_format"):
            middleware._make_config(base, False)

    def test_nonzero_exit_timed_out_json_surfaces_timeout_error(self):
        payload = json.dumps({
            "session": {"id": "sess-to"},
            "outcome": "timed_out",
            "answer": None,
            "error": "timed out waiting for browser",
        })
        script = "import sys; print(" + repr(payload) + "); sys.exit(1)"
        with self.assertRaises(TimeoutError) as ctx:
            middleware.GenericCliAdapter().complete(self._request(script), timeout_seconds=10)
        self.assertIn("session.id=sess-to", str(ctx.exception))
        self.assertIn("timed out waiting for browser", str(ctx.exception))

    def test_nonzero_exit_failed_json_surfaces_runtime_error(self):
        payload = json.dumps({
            "session": {"id": "sess-err"},
            "outcome": "failed",
            "answer": None,
            "error": "login required",
        })
        script = (
            "import sys; print(" + repr(payload) + "); "
            "print('stderr detail', file=sys.stderr); sys.exit(1)"
        )
        with self.assertRaises(RuntimeError) as ctx:
            middleware.GenericCliAdapter().complete(self._request(script), timeout_seconds=10)
        message = str(ctx.exception)
        self.assertIn("outcome=failed", message)
        self.assertIn("session.id=sess-err", message)
        self.assertIn("login required", message)

    def test_nonzero_exit_failed_json_quota_error_stays_quota_error(self):
        payload = json.dumps({
            "session": {"id": "sess-quota"},
            "outcome": "failed",
            "answer": None,
            "error": "429 quota exceeded",
        })
        script = "import sys; print(" + repr(payload) + "); sys.exit(1)"
        with self.assertRaises(middleware.QuotaExceededError):
            middleware.GenericCliAdapter().complete(self._request(script), timeout_seconds=10)


class ExpandPathTests(unittest.TestCase):
    def test_windows_env_vars(self):
        with patch.dict(os.environ, {"USERPROFILE": r"C:\Users\tester", "LOCALAPPDATA": r"C:\Users\tester\AppData\Local", "APPDATA": r"C:\Users\tester\AppData\Roaming"}):
            self.assertEqual(middleware.expand_path(r"%USERPROFILE%\silent_sdk"), r"C:\Users\tester\silent_sdk")
            self.assertEqual(middleware.expand_path(r"%LOCALAPPDATA%\hermes\bin\hermes.exe"), r"C:\Users\tester\AppData\Local\hermes\bin\hermes.exe")
            self.assertEqual(middleware.expand_path(r"%APPDATA%\npm\cline"), r"C:\Users\tester\AppData\Roaming\npm\cline")

    def test_tilde_and_relative(self):
        self.assertEqual(middleware.expand_path("~/silent_sdk"), os.path.expanduser("~/silent_sdk"))
        self.assertEqual(middleware.expand_path("../.."), "../..")


class QuotaPatternTests(unittest.TestCase):
    def test_agent_quota_messages(self):
        cases = [
            "429 RESOURCE_EXHAUSTED: Resource has been exhausted (e.g. check quota)",
            "usage_limit_reached: resets_at=123",
            "402 insufficient_credits",
            "subscription:free-usage-exhausted",
            "Individual quota reached. Resets in 152h",
            "You've hit your usage limit",
            "크레딧이 부족합니다",
        ]
        for case in cases:
            self.assertTrue(middleware._is_quota_error(case), case)
        self.assertFalse(middleware._is_quota_error("connection refused"))


class OpenAIHttpPassthroughTests(unittest.TestCase):
    def test_complete_and_stream_passthrough_tools_and_images(self):
        captured = []
        sample_tool_calls = [
            {
                "id": "call_1",
                "type": "function",
                "function": {"name": "get_weather", "arguments": '{"city":"Seoul"}'},
            }
        ]
        sample_tools = [
            {
                "type": "function",
                "function": {"name": "get_weather", "parameters": {"type": "object"}},
            }
        ]

        def fake_urlopen(req, timeout=0):
            body = json.loads(req.data.decode("utf-8"))
            captured.append(body)
            if body.get("stream"):
                return FakeBridgeResponse(
                    f'data: {json.dumps({"choices": [{"delta": {"tool_calls": sample_tool_calls}, "finish_reason": None}]})}\n\n'
                    f'data: {json.dumps({"choices": [{"delta": {}, "finish_reason": "tool_calls"}]})}\n\n'
                    "data: [DONE]\n\n"
                )
            return FakeBridgeResponse(
                json.dumps(
                    {
                        "choices": [
                            {
                                "message": {
                                    "role": "assistant",
                                    "content": None,
                                    "tool_calls": sample_tool_calls,
                                },
                                "finish_reason": "tool_calls",
                            }
                        ]
                    }
                )
            )

        adapter = middleware.OpenAIHttpAdapter()
        route = ModelRoute(
            "openai_http",
            ".",
            enabled=True,
            model="llama3.2-vision",
            bridge_url="http://127.0.0.1:11434",
        )
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "이 사진 날씨 알려줘"},
                    {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}},
                ],
            }
        ]
        req = ChatRequest(
            "ollama",
            messages,
            route,
            options={"tools": sample_tools, "tool_choice": "auto"},
        )
        orig_urlopen = middleware.urllib.request.urlopen
        middleware.urllib.request.urlopen = fake_urlopen
        try:
            res = adapter.complete(req, 10)
            stream_items = list(adapter.stream(req, 10))
        finally:
            middleware.urllib.request.urlopen = orig_urlopen

        self.assertEqual(captured[0]["tools"], sample_tools)
        self.assertEqual(captured[0]["tool_choice"], "auto")
        self.assertEqual(captured[0]["messages"], messages)
        self.assertEqual(
            res,
            {
                "role": "assistant",
                "content": None,
                "tool_calls": sample_tool_calls,
                "finish_reason": "tool_calls",
            },
        )
        self.assertEqual(
            stream_items,
            [{"tool_calls": sample_tool_calls}, {"finish_reason": "tool_calls"}],
        )

    def test_http_endpoint_accepts_multimodal_and_assistant_tool_calls(self):
        seen_requests = []
        sample_tool_calls = [
            {
                "id": "call_2",
                "type": "function",
                "function": {"name": "ping", "arguments": "{}"},
            }
        ]

        class ToolEchoAdapter:
            def complete(self, request, timeout_seconds):
                seen_requests.append(request)
                return {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": sample_tool_calls,
                    "finish_reason": "tool_calls",
                }

        settings = AppConfig(
            host="127.0.0.1",
            port=0,
            token="test-token",
            models={"ollama": ModelRoute("tool_echo", ".", enabled=True)},
            max_concurrent=1,
            request_timeout_seconds=5,
        )
        server = create_server(settings, {"tool_echo": ToolEchoAdapter()})
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            conn = HTTPConnection("127.0.0.1", server.server_port)
            conn.request(
                "POST",
                "/v1/chat/completions",
                body=json.dumps(
                    {
                        "model": "ollama",
                        "tools": [{"type": "function", "function": {"name": "ping"}}],
                        "tool_choice": "auto",
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": "check"},
                                    {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA=="}},
                                ],
                            },
                            {"role": "assistant", "content": None, "tool_calls": sample_tool_calls},
                            {"role": "tool", "tool_call_id": "call_2", "content": "pong"},
                        ],
                    }
                ),
                headers={
                    "Authorization": "Bearer test-token",
                    "Content-Type": "application/json",
                },
            )
            resp = conn.getresponse()
            data = json.loads(resp.read().decode("utf-8"))
            conn.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

        self.assertEqual(resp.status, 200)
        self.assertEqual(data["choices"][0]["finish_reason"], "tool_calls")
        self.assertEqual(data["choices"][0]["message"]["tool_calls"], sample_tool_calls)
        self.assertEqual(seen_requests[0].options["tool_choice"], "auto")
        self.assertEqual(len(seen_requests[0].options["tools"]), 1)


class ModelIdFormatTests(unittest.TestCase):
    def _cfg(self, prefix="", models=None):
        return AppConfig(
            host="127.0.0.1",
            port=0,
            token="test-token",
            models=models or {},
            model_id_prefix=prefix,
        )

    def test_format_and_resolve_with_prefix_and_real_model_suffix(self):
        cfg = self._cfg(
            prefix="agent-bridge.local",
            models={
                "junie": ModelRoute("junie", ".", enabled=True, model="mix.lite"),
                "kilo": ModelRoute("kilo", ".", enabled=True, model="kilo-free/kilo-auto/free"),
                "custom": ModelRoute("cli", ".", enabled=True, model="vendor/v2-fast"),
                "plain": ModelRoute("cli", ".", enabled=True),
            },
        )
        self.assertEqual(format_model_id(cfg, "junie", cfg.models["junie"]), "agent-bridge.local/junie-lite")
        self.assertEqual(format_model_id(cfg, "kilo", cfg.models["kilo"]), "agent-bridge.local/kilo-auto-free")
        self.assertEqual(format_model_id(cfg, "custom", cfg.models["custom"]), "agent-bridge.local/custom-v2-fast")
        self.assertEqual(format_model_id(cfg, "plain", cfg.models["plain"]), "agent-bridge.local/plain-untagged")
        self.assertEqual(resolve_model_alias(cfg, "agent-bridge.local/junie-lite"), "junie")
        self.assertEqual(resolve_model_alias(cfg, "junie"), "junie")
        self.assertIsNone(resolve_model_alias(cfg, "unknown/model"))

    def test_listed_prefixed_id_is_accepted_for_chat(self):
        cfg = self._cfg(
            prefix="agent-bridge.local",
            models={"junie": ModelRoute("fake", ".", enabled=True, model="mix.lite")},
        )
        cfg = dataclasses.replace(cfg, max_concurrent=1, request_timeout_seconds=5)
        adapter = FakeAdapter()
        server = create_server(cfg, {"fake": adapter})
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            for model, expected in [("agent-bridge.local/junie-lite", 200), ("agent-bridge.local/unknown", 404)]:
                connection = HTTPConnection("127.0.0.1", server.server_port)
                connection.request(
                    "POST",
                    "/v1/chat/completions",
                    body=json.dumps({"model": model, "messages": [{"role": "user", "content": "hi"}]}),
                    headers={"Authorization": f"Bearer {cfg.token}", "Content-Type": "application/json"},
                )
                response = connection.getresponse()
                response.read()
                connection.close()
                self.assertEqual(response.status, expected, model)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_invalid_model_label_and_prefix_are_rejected(self):
        raw = {
            "token": "test-token",
            "models": {
                "junie": {
                    "adapter": "junie",
                    "working_directory": ".",
                    "enabled": True,
                    "model_label": "lite",
                }
            },
        }
        with self.assertRaisesRegex(ValueError, "model_label"):
            _make_config(raw, generated_token="generated")
        del raw["models"]["junie"]["model_label"]
        raw["model_id_prefix"] = "agent bridge"
        with self.assertRaisesRegex(ValueError, "model_id_prefix"):
            _make_config(raw, generated_token="generated")

    def test_tag_is_read_from_agent_config_not_copied_label(self):
        with tempfile.TemporaryDirectory() as tmp:
            junie_dir = Path(tmp) / ".junie"
            junie_dir.mkdir()
            (junie_dir / "config.json").write_text(json.dumps({"model": "mix.lite"}), encoding="utf-8")
            cfg = self._cfg(
                prefix="agent-bridge.local",
                models={"junie": ModelRoute("junie", ".", enabled=True)},
            )
            with patch.object(middleware.Path, "home", return_value=Path(tmp)):
                self.assertEqual(
                    format_model_id(cfg, "junie", cfg.models["junie"]),
                    "agent-bridge.local/junie-lite",
                )
                (junie_dir / "config.json").write_text(
                    json.dumps({"model": "mix.pro"}), encoding="utf-8"
                )
                middleware._MODEL_SOURCE_CACHE.clear()
                self.assertEqual(
                    format_model_id(cfg, "junie", cfg.models["junie"]),
                    "agent-bridge.local/junie-pro",
                )

    def test_missing_model_source_is_marked_untagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            auth = Path(tmp) / ".grok" / "auth.json"
            auth.parent.mkdir()
            auth.write_text("{}", encoding="utf-8")
            cfg = self._cfg(
                prefix="agent-bridge.local",
                models={"grok": ModelRoute("cli", ".", enabled=True, command=("grok.exe",))},
            )
            with patch.object(middleware.Path, "home", return_value=Path(tmp)), patch.object(
                middleware, "_verify_credentials", return_value=True
            ):
                self.assertEqual(
                    format_model_id(cfg, "grok", cfg.models["grok"]),
                    "agent-bridge.local/grok-untagged",
                )
                self.assertEqual(resolve_model_alias(cfg, "agent-bridge.local/grok-untagged"), "grok")

    def test_missing_credentials_are_marked_unauthenticated(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = self._cfg(
                prefix="agent-bridge.local",
                models={"grok": ModelRoute("cli", ".", enabled=True, command=("grok.exe",))},
            )
            with patch.object(middleware.Path, "home", return_value=Path(tmp)):
                self.assertEqual(
                    format_model_id(cfg, "grok", cfg.models["grok"]),
                    "agent-bridge.local/grok-unauthenticated",
                )
                auth = Path(tmp) / ".grok" / "auth.json"
                auth.parent.mkdir()
                auth.write_text("{}", encoding="utf-8")
                self.assertEqual(
                    format_model_id(cfg, "grok", cfg.models["grok"]),
                    "agent-bridge.local/grok-untagged",
                )

    def test_failed_credential_verification_is_marked_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            auth = Path(tmp) / ".grok" / "auth.json"
            auth.parent.mkdir()
            auth.write_text("{}", encoding="utf-8")
            cfg = self._cfg(
                prefix="agent-bridge.local",
                models={"grok": ModelRoute("cli", ".", enabled=True, command=("grok.exe",))},
            )
            with patch.object(middleware.Path, "home", return_value=Path(tmp)), patch.object(
                middleware, "_verify_credentials", return_value=False
            ):
                self.assertEqual(
                    format_model_id(cfg, "grok", cfg.models["grok"]),
                    "agent-bridge.local/grok-invalid-credentials",
                )

    def test_empty_prefix_keeps_legacy_aliases(self):
        cfg = self._cfg(
            prefix="",
            models={"junie": ModelRoute("junie", ".", enabled=True, model="mix.lite")},
        )
        listed = _model_response(cfg, {"junie": object()})
        self.assertEqual(listed["data"][0]["id"], "junie")
        self.assertEqual(listed["data"][0]["owned_by"], "agent-bridge")


class LocalSecretsTests(unittest.TestCase):
    def test_secrets_local_json_and_env_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            sec_path = Path(tmp) / "secrets.local.json"
            sec_path.write_text(
                json.dumps({"token": "from-secrets-file", "bridge_api_keys": {"ext": "key-from-file"}}),
                encoding="utf-8",
            )
            raw = {
                "host": "127.0.0.1",
                "port": 0,
                "token": "",
                "models": {
                    "ext": {
                        "adapter": "openai_http",
                        "working_directory": ".",
                        "enabled": True,
                        "bridge_url": "http://127.0.0.1:8080/v1",
                    }
                },
            }
            local = middleware._load_local_secrets(cfg_path)
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("AGENT_BRIDGE_TOKEN", None)
                cfg = _make_config(raw, False, str(cfg_path), local_secrets=local)
            self.assertEqual(cfg.token, "from-secrets-file")
            self.assertEqual(cfg.models["ext"].bridge_api_key, "key-from-file")

            with patch.dict(os.environ, {"AGENT_BRIDGE_TOKEN": "from-env"}, clear=False):
                cfg_env = _make_config(raw, False, str(cfg_path), local_secrets=local)
            self.assertEqual(cfg_env.token, "from-env")



class SelectableFreeModelTests(unittest.TestCase):
    def _config(self):
        return AppConfig(
            host="127.0.0.1", port=0, token="t", model_id_prefix="agent-bridge.local",
            models={"opencode": ModelRoute(adapter="cli", command=["opencode", "run"], working_directory=".")},
        )

    def test_format_model_ids_expands_selectable_free_models(self):
        config = self._config()
        with patch.object(middleware, "_selectable_free_models",
                          return_value=["opencode/big-pickle", "opencode/deepseek-v4.1-flash-free"]):
            ids = middleware.format_model_ids(config, "opencode", config.models["opencode"])
        self.assertEqual(ids, [
            "agent-bridge.local/opencode-big-pickle",
            "agent-bridge.local/opencode-deepseek-v4-1-flash-free",
        ])

    def test_resolve_model_request_returns_selected_model(self):
        config = self._config()
        with patch.object(middleware, "_selectable_free_models",
                          return_value=["opencode/big-pickle"]):
            alias, model = middleware.resolve_model_request(
                config, "agent-bridge.local/opencode-big-pickle")
        self.assertEqual((alias, model), ("opencode", "opencode/big-pickle"))

    def test_opencode_filter_keeps_only_free_models(self):
        route = ModelRoute(adapter="cli", command=["opencode", "run"], working_directory=".")
        fake = subprocess.CompletedProcess(
            args=[], returncode=0,
            stdout="opencode/big-pickle\nopencode/deepseek-v4.1-flash-free\nopencode/gpt-5\nfreellmapi/auto\n",
            stderr="")
        middleware._SELECTABLE_CACHE.clear()
        with patch.object(middleware.subprocess, "run", return_value=fake):
            models = middleware._selectable_free_models("opencode", route)
        self.assertEqual(models, ["opencode/big-pickle", "opencode/deepseek-v4.1-flash-free"])


class UsageLogPathTests(unittest.TestCase):
    REPO_ROOT = Path(__file__).resolve().parents[4]

    def _raw(self, **extra):
        raw = {"host": "127.0.0.1", "port": 0, "token": "test-token", "models": {}}
        raw.update(extra)
        return raw

    def test_default_usage_log_goes_to_repo_tmp_logs(self):
        config = _make_config(self._raw(), generated_token=False)
        self.assertEqual(Path(config.usage_log), self.REPO_ROOT / "tmp" / "logs" / "usage.log")

    def test_legacy_usage_log_value_maps_to_tmp_logs(self):
        config = _make_config(self._raw(usage_log="usage.log"), generated_token=False)
        self.assertEqual(Path(config.usage_log), self.REPO_ROOT / "tmp" / "logs" / "usage.log")

    def test_usage_log_cannot_escape_project_or_tmp_logs(self):
        with self.assertRaisesRegex(ValueError, "tmp/logs"):
            _make_config(self._raw(usage_log="../../../outside.log"), generated_token=False)
        with self.assertRaisesRegex(ValueError, "tmp/logs"):
            _make_config(self._raw(usage_log="../../tmp/other.log"), generated_token=False)
