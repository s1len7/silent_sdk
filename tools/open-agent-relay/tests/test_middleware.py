import dataclasses
import json
import sys
import tempfile
import threading
import time
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import middleware
from middleware import AppConfig, ChatRequest, JunieAdapter, KiloAdapter, ModelRoute, _make_config, create_server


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
        self.assertIn('"delta":{"reasoning_content":"Junie 작업 중..."}', stream_text)
        self.assertIn('"delta":{"content":"Hello"}', stream_text)
        self.assertIn('"delta":{"content":" from fake adapter"}', stream_text)
        content_deltas = [
            json.loads(line[6:])["choices"][0]["delta"].get("content", "")
            for line in stream_text.splitlines()
            if line.startswith("data: {")
        ]
        self.assertNotIn("Junie 작업 중...", "".join(content_deltas))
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
            if event["choices"][0]["delta"] == {"reasoning_content": "Junie 작업 중..."}
        ]
        self.assertEqual(status, 200)
        self.assertEqual(
            events[1]["choices"][0]["delta"],
            {"reasoning_content": "Junie 작업 중..."},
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

        with self.assertRaisesRegex(ValueError, "Read, Glob, and Grep"):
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
                "assert '--mcp-default-locations=false' in sys.argv",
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
            "assert args[3:5] == ['--model', 'kilo/~recursive/flint-latest:free']",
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

    def test_models_endpoint_lists_kilo_when_enabled_and_registered(self):
        self.adapters["kilo"] = KiloAdapter(executable=("missing-kilo",))
        self.settings.models["kilo"] = ModelRoute("kilo", ".", enabled=True)

        status, _, payload = self.request("/v1/models", method="GET")

        self.assertEqual(status, 200)
        self.assertEqual([model["id"] for model in json.loads(payload)["data"]], ["junie", "kilo"])


if __name__ == "__main__":
    unittest.main()