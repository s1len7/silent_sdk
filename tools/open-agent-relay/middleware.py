import argparse
import dataclasses
import ipaddress
import json
import locale
import os
import queue
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


MAX_REQUEST_BYTES = 1_048_576
MODEL_NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
IGNORED_REQUEST_FIELDS = {
    "reasoning_effort",
    "temperature",
    "max_tokens",
    "max_completion_tokens",
    "tool_choice",
    "parallel_tool_calls",
}
ALLOWED_REQUEST_FIELDS = {"model", "messages", "stream", "tools", "stream_options"} | IGNORED_REQUEST_FIELDS
ALLOWED_MESSAGE_ROLES = {"system", "developer", "user", "assistant", "tool"}
JUNIE_READ_ONLY_TOOLS = ("Read", "Glob", "Grep")
JUNIE_ALLOWED_TOOLS = frozenset(JUNIE_READ_ONLY_TOOLS)
STREAM_KEEPALIVE_SECONDS = 10
PROJECT_ROOT = Path(__file__).resolve().parent
JUNIE_BOILERPLATE_REPORT_PATTERN = re.compile(
    r"(?:\r?\n)+### Changes[ \t]*\r?\n(?P<changes>[\s\S]*?)"
    r"(?:\r?\n)+### Verification[ \t]*\r?\n(?P<verification>[\s\S]*)\Z",
    re.IGNORECASE,
)
JUNIE_REPORT_REQUEST_PATTERN = re.compile(
    r"\b(?:include|add|provide|write|show|return|use|report|finish with|end with|"
    r"respond with|answer with|format as)\b",
    re.IGNORECASE,
)
JUNIE_REPORT_EXCLUSION_PATTERN = re.compile(
    r"\b(?:do not|don't|never|avoid|omit|exclude)\b",
    re.IGNORECASE,
)


def _kill_process_tree(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired):
            process.kill()
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


@dataclasses.dataclass(frozen=True)
class ModelRoute:
    adapter: str
    working_directory: str
    enabled: bool = False
    allowed_tools: tuple = JUNIE_READ_ONLY_TOOLS
    model: str = None


@dataclasses.dataclass(frozen=True)
class AppConfig:
    host: str
    port: int
    token: str
    models: dict
    max_concurrent: int = 1
    request_timeout_seconds: int = 300
    usage_log: str = "usage.log"


@dataclasses.dataclass(frozen=True)
class ChatRequest:
    model: str
    messages: list
    route: ModelRoute


class RequestFailure(Exception):
    def __init__(self, status, code, message, result="error"):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.result = result


class UsageLogger:
    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def record(self, model, duration_ms, result):
        timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        line = (
            f'ts={timestamp} level=info msg="Request completed" '
            f"model={model} duration_ms={duration_ms} result={result}\n"
        )
        try:
            with self._lock:
                with self.path.open("a", encoding="utf-8", newline="\n") as log_file:
                    log_file.write(line)
        except OSError:
            _console_print("Usage log write failed.", sys.stderr)


def _console_print(message, stream):
    if stream is not None:
        print(message, file=stream)


def _project_path(value, description):
    candidate = (PROJECT_ROOT / value).resolve()
    try:
        candidate.relative_to(PROJECT_ROOT)
    except ValueError as error:
        raise ValueError(f"{description} must stay inside the project directory.") from error
    return candidate


def _make_config(raw, generated_token):
    host = raw.get("host", "127.0.0.1")
    if host != "127.0.0.1":
        raise ValueError("Host must be 127.0.0.1.")

    port = raw.get("port", 0)
    if not isinstance(port, int) or isinstance(port, bool) or not 0 <= port <= 65535:
        raise ValueError("Port must be an integer from 0 to 65535.")

    token = raw.get("token")
    if generated_token:
        token = secrets.token_urlsafe(32)
    if not isinstance(token, str) or not token:
        raise ValueError("A non-empty bearer token is required.")

    models_raw = raw.get("models", {})
    if not isinstance(models_raw, dict):
        raise ValueError("Models must be a JSON object.")
    models = {}
    for alias, route_raw in models_raw.items():
        if not isinstance(alias, str) or not MODEL_NAME_PATTERN.fullmatch(alias):
            raise ValueError("A model alias has an invalid format.")
        if not isinstance(route_raw, dict):
            raise ValueError("A model route must be a JSON object.")
        adapter = route_raw.get("adapter")
        working_directory = route_raw.get("working_directory")
        if not isinstance(adapter, str) or not adapter:
            raise ValueError("A model route needs an adapter name.")
        if not isinstance(working_directory, str) or not working_directory:
            raise ValueError("A model route needs a working directory.")
        working_path = Path(working_directory)
        if not working_path.is_absolute():
            working_path = PROJECT_ROOT / working_path
        if not working_path.is_dir():
            raise ValueError("A configured model working directory does not exist.")
        model = route_raw.get("model")
        if model is not None and (not isinstance(model, str) or not model):
            raise ValueError("A model route model must be a non-empty string.")
        enabled = route_raw.get("enabled", False)
        if not isinstance(enabled, bool):
            raise ValueError("A model route enabled flag must be a boolean.")
        if adapter == "junie":
            allowed_tools = route_raw.get("allowed_tools", list(JUNIE_READ_ONLY_TOOLS))
            if (
                not isinstance(allowed_tools, list)
                or not allowed_tools
                or any(not isinstance(tool, str) or tool not in JUNIE_ALLOWED_TOOLS for tool in allowed_tools)
                or len(allowed_tools) != len(set(allowed_tools))
            ):
                raise ValueError("A model route may only allow Junie's Read, Glob, and Grep tools.")
        else:
            if "allowed_tools" in route_raw and route_raw["allowed_tools"] is not None:
                raise ValueError("Only the junie adapter may configure allowed_tools.")
            allowed_tools = []
        models[alias] = ModelRoute(
            adapter,
            str(working_path.resolve()),
            enabled=enabled,
            allowed_tools=tuple(allowed_tools),
            model=model,
        )

    max_concurrent = raw.get("max_concurrent", 1)
    timeout = raw.get("request_timeout_seconds", 300)
    for value, name in ((max_concurrent, "max_concurrent"), (timeout, "request_timeout_seconds")):
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise ValueError(f"{name} must be a positive integer.")

    usage_log = raw.get("usage_log", "usage.log")
    if not isinstance(usage_log, str) or not usage_log:
        raise ValueError("usage_log must be a project-relative path.")
    usage_path = _project_path(usage_log, "Usage log")

    return AppConfig(
        host=host,
        port=port,
        token=token,
        models=models,
        max_concurrent=max_concurrent,
        request_timeout_seconds=timeout,
        usage_log=str(usage_path),
    )


def load_config(config_path):
    requested_path = Path(config_path)
    path = (PROJECT_ROOT / requested_path if not requested_path.is_absolute() else requested_path).resolve()
    try:
        path.relative_to(PROJECT_ROOT)
    except ValueError as error:
        raise ValueError("Configuration must stay inside the project directory.") from error

    if not path.exists():
        example_path = PROJECT_ROOT / "config.example.json"
        try:
            raw = json.loads(example_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError("Could not read the example configuration.") from error
    else:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError("Could not read the configuration file.") from error

    if not isinstance(raw, dict):
        raise ValueError("Configuration must be a JSON object.")
    generated_token = not isinstance(raw.get("token"), str) or not raw.get("token")
    return path, _make_config(raw, generated_token), generated_token


def save_config(path, config):
    raw = {
        "host": config.host,
        "port": config.port,
        "token": config.token,
        "max_concurrent": config.max_concurrent,
        "request_timeout_seconds": config.request_timeout_seconds,
        "usage_log": os.path.relpath(config.usage_log, PROJECT_ROOT),
        "models": {
            alias: {
                "adapter": route.adapter,
                "working_directory": route.working_directory,
                "enabled": route.enabled,
                **({"allowed_tools": list(route.allowed_tools)} if route.adapter == "junie" else {}),
                **({"model": route.model} if route.model is not None else {}),
            }
            for alias, route in config.models.items()
        },
    }
    Path(path).write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")


def _json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _error_payload(code, message):
    error_type = "server_error" if code in {
        "agent_error",
        "adapter_unavailable",
        "concurrency_limit",
        "model_disabled",
        "working_directory_unavailable",
    } else "invalid_request_error"
    return {
        "error": {
            "message": message,
            "type": error_type,
            "code": code,
        }
    }


def _model_response(config, adapters):
    return {
        "object": "list",
        "data": [
            {
                "id": alias,
                "object": "model",
                "created": 0,
                "owned_by": "agent-middleware",
            }
            for alias, route in sorted(config.models.items())
            if route.enabled and route.adapter in adapters
        ],
    }


class JunieAdapter:
    def __init__(self, executable=None):
        self.executable = tuple(executable) if isinstance(executable, (tuple, list)) else executable

    def _executable_command(self):
        if self.executable is not None:
            return list(self.executable) if isinstance(self.executable, tuple) else [self.executable]

        data_directory = (
            os.environ.get("JUNIE_DATA")
            or os.environ.get("JUNIE_DATA_DIR")
            or str(Path.home() / ".local" / "share" / "junie")
        )
        junie_directory = Path(data_directory)
        try:
            version = (junie_directory / "current").read_text(encoding="utf-8").strip()
        except OSError as error:
            raise RuntimeError("Junie CLI is not installed or its current version is unavailable.") from error
        executable = junie_directory / "versions" / version / "junie" / "junie.exe"
        if not executable.is_file():
            raise RuntimeError("Junie CLI executable is not available.")
        return [str(executable)]

    @staticmethod
    def _prompt(messages):
        history = json.dumps(messages, ensure_ascii=False, separators=(",", ":"))
        return (
            "Answer the latest message using all history below in order; preserve roles.\n"
            "Respond as a plain chat assistant in the user's language. Do not add "
            "Changes or Verification report sections unless you actually changed files.\n"
            "Conversation history (JSON):\n"
            f"{history}"
        )

    @staticmethod
    def _clean_response(result, messages):
        report = JUNIE_BOILERPLATE_REPORT_PATTERN.search(result)
        if report is None:
            return result

        latest_user_message = next(
            (message["content"] for message in reversed(messages) if message["role"] == "user"),
            "",
        )
        has_report_topic = re.search(
            r"\b(?:report|changes|verification)\b",
            latest_user_message,
            re.IGNORECASE,
        )
        if (
            has_report_topic
            and JUNIE_REPORT_REQUEST_PATTERN.search(latest_user_message)
            and not JUNIE_REPORT_EXCLUSION_PATTERN.search(latest_user_message)
        ):
            return result

        return result[:report.start()].rstrip()

    def _run(self, request, timeout_seconds, output_format):
        if not request.route.enabled:
            raise RuntimeError("The Junie model is not enabled in local configuration.")
        allowed_tools = request.route.allowed_tools
        if not allowed_tools or any(tool not in JUNIE_ALLOWED_TOOLS for tool in allowed_tools):
            raise RuntimeError("Junie tool configuration exceeds the read-only allowlist.")

        command = self._executable_command() + [
            "--input-format=text",
            "--project",
            request.route.working_directory,
            f"--allowed-tools={','.join(allowed_tools)}",
            f"--output-format={output_format}",
            "--skip-update-check",
            "--mcp-default-locations=false",
        ]
        process_options = {
            "args": command,
            "cwd": request.route.working_directory,
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.DEVNULL,
            "env": {
                **os.environ,
                "PYTHONUTF8": "1",
                "PYTHONIOENCODING": "utf-8",
            },
        }
        if os.name == "nt":
            process_options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            process_options["start_new_session"] = True

        process = subprocess.Popen(**process_options)
        try:
            output, _ = process.communicate(
                self._prompt(request.messages).encode("utf-8"),
                timeout=timeout_seconds,
            )
        except subprocess.TimeoutExpired as error:
            _kill_process_tree(process)
            process.communicate()
            raise TimeoutError("Junie CLI exceeded the configured request timeout.") from error
        if process.returncode != 0:
            raise RuntimeError("Junie CLI exited with an error.")
        return output

    @staticmethod
    def _decode_output(output):
        try:
            return output.decode("utf-8-sig")
        except UnicodeDecodeError:
            encoding = locale.getpreferredencoding(False)
            if encoding.lower().replace("-", "") in {"utf8", "utf8sig"}:
                raise
            return output.decode(encoding)

    @staticmethod
    def _json_events(output):
        text = JunieAdapter._decode_output(output)
        try:
            document = json.loads(text)
        except json.JSONDecodeError:
            document = None
        if isinstance(document, dict):
            return [document]

        events = []
        for line in text.splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict):
                events.append(event)
        return events

    def complete(self, request, timeout_seconds):
        output = self._run(request, timeout_seconds, "json")
        for event in reversed(self._json_events(output)):
            result = event.get("result")
            if isinstance(result, str):
                return self._clean_response(result, request.messages)
        raise RuntimeError("Junie CLI returned no JSON result.")

    def stream(self, request, timeout_seconds):
        output = self._run(request, timeout_seconds, "json-stream")
        for event in self._json_events(output):
            if event.get("type") == "result" and isinstance(event.get("result"), str):
                yield self._clean_response(event["result"], request.messages)
                return
        raise RuntimeError("Junie CLI returned no final JSON stream event.")


KILO_DEFAULT_MODEL = "kilo/~recursive/flint-latest:free"


class KiloAdapter:
    def __init__(self, executable=None):
        self.executable = tuple(executable) if isinstance(executable, (tuple, list)) else executable

    def _executable_command(self):
        if self.executable is not None:
            return list(self.executable) if isinstance(self.executable, tuple) else [self.executable]
        kilo = shutil.which("kilo")
        appdata = os.environ.get("APPDATA")
        if not kilo and appdata:
            candidate = Path(appdata) / "npm" / "kilo.cmd"
            if candidate.is_file():
                kilo = str(candidate)
        if kilo:
            # kilo.cmd를 거치면 cmd가 여러 줄 JSON 프롬프트 인자를 깨뜨리므로
            # node로 CLI 본체를 직접 실행한다.
            entry = Path(kilo).parent / "node_modules" / "@kilocode" / "cli" / "bin" / "kilo"
            node = shutil.which("node")
            if entry.is_file() and node:
                return [node, str(entry)]
            return [kilo]
        raise RuntimeError("Kilo CLI is not installed or not on PATH.")

    @staticmethod
    def _prompt(messages):
        history = json.dumps(messages, ensure_ascii=False, separators=(",", ":"))
        return (
            "Answer the latest message using all history below in order; preserve roles.\n"
            "Respond as a plain chat assistant in the user's language.\n"
            "Conversation history (JSON):\n"
            f"{history}"
        )

    def _run(self, request, timeout_seconds):
        if not request.route.enabled:
            raise RuntimeError("The Kilo model is not enabled in local configuration.")
        model = request.route.model or KILO_DEFAULT_MODEL
        command = self._executable_command() + [
            "run",
            "--format",
            "json",
            "--model",
            model,
            "--dir",
            request.route.working_directory,
            self._prompt(request.messages),
        ]
        process_options = {
            "args": command,
            "cwd": request.route.working_directory,
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.DEVNULL,
            "env": {
                **os.environ,
                "PYTHONUTF8": "1",
                "PYTHONIOENCODING": "utf-8",
            },
        }
        if os.name == "nt":
            process_options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            process_options["start_new_session"] = True

        process = subprocess.Popen(**process_options)
        try:
            output, _ = process.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired as error:
            _kill_process_tree(process)
            process.communicate()
            raise TimeoutError("Kilo CLI exceeded the configured request timeout.") from error
        if process.returncode != 0:
            raise RuntimeError("Kilo CLI exited with an error.")
        return output

    @staticmethod
    def _event_error(event):
        if not isinstance(event, dict) or event.get("type") != "error":
            return None
        error = event.get("error")
        if isinstance(error, dict) and isinstance(error.get("message"), str) and error["message"]:
            return error["message"]
        if isinstance(error, str) and error:
            return error
        message = event.get("message")
        if isinstance(message, str) and message:
            return message
        return "Kilo CLI returned an error event."

    @staticmethod
    def _event_text(event):
        if not isinstance(event, dict):
            return None
        text = event.get("text")
        if not isinstance(text, str) or not text:
            part = event.get("part")
            if isinstance(part, dict):
                text = part.get("text")
        if isinstance(text, str) and text:
            return text
        return None

    def _collect_events(self, events, request):
        texts = []
        for event in events:
            if not isinstance(event, dict):
                continue
            message = self._event_error(event)
            if message is not None:
                raise RuntimeError(message)
            text = self._event_text(event)
            if text is not None:
                texts.append(text)
        if not texts:
            raise RuntimeError("Kilo CLI returned no text events.")
        return JunieAdapter._clean_response("".join(texts), request.messages)

    def complete(self, request, timeout_seconds):
        output = self._run(request, timeout_seconds)
        events = JunieAdapter._json_events(output)
        return self._collect_events(events, request)

    def stream(self, request, timeout_seconds):
        output = self._run(request, timeout_seconds)
        events = JunieAdapter._json_events(output)
        for event in events:
            if not isinstance(event, dict):
                continue
            message = self._event_error(event)
            if message is not None:
                raise RuntimeError(message)
            text = self._event_text(event)
            if text is not None:
                yield JunieAdapter._clean_response(text, request.messages)


def create_server(config, adapters, usage_logger=None):
    try:
        bind_address = ipaddress.ip_address(config.host)
    except ValueError as error:
        raise ValueError("Host must be a specific private IPv4 address.") from error
    if bind_address.version != 4 or str(bind_address) != "127.0.0.1":
        raise ValueError("Host must be 127.0.0.1; LAN binding is disabled.")
    if not config.token:
        raise ValueError("A bearer token is required.")

    class MiddlewareServer(ThreadingHTTPServer):
        daemon_threads = True
        request_queue_size = 16

        def __init__(self, address, handler):
            self.execution_slots = threading.BoundedSemaphore(config.max_concurrent)
            super().__init__(address, handler)

        def process_request(self, request, client_address):
            if not self.execution_slots.acquire(blocking=False):
                payload = _json_bytes(
                    _error_payload("concurrency_limit", "The server is busy.")
                )
                response = (
                    b"HTTP/1.1 429 Too Many Requests\r\n"
                    b"Content-Type: application/json; charset=utf-8\r\n"
                    b"Connection: close\r\n"
                    + f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii")
                    + payload
                )
                try:
                    request.sendall(response)
                except OSError:
                    pass
                self.shutdown_request(request)
                return
            try:
                super().process_request(request, client_address)
            except Exception:
                self.execution_slots.release()
                raise

        def process_request_thread(self, request, client_address):
            try:
                super().process_request_thread(request, client_address)
            finally:
                self.execution_slots.release()

    class Handler(BaseHTTPRequestHandler):
        server_version = "AgentMiddleware/0.1"

        def log_message(self, format_string, *args):
            return

        def _authorized(self):
            header = self.headers.get("Authorization", "")
            prefix = "Bearer "
            provided = header[len(prefix):] if header.startswith(prefix) else ""
            try:
                return bool(provided) and secrets.compare_digest(provided, config.token)
            except TypeError:
                return False

        def _send_json(self, status, payload):
            body = _json_bytes(payload)
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _fail(self, failure, model="unknown", started=None):
            self._send_json(
                failure.status,
                _error_payload(failure.code, failure.message),
            )
            if usage_logger is not None:
                duration = int((time.monotonic() - started) * 1000) if started else 0
                usage_logger.record(model, duration, failure.result)

        def do_GET(self):
            started = time.monotonic()
            if self.path != "/v1/models":
                self._fail(RequestFailure(404, "not_found", "Endpoint not found."), started=started)
                return
            if not self._authorized():
                self._fail(
                    RequestFailure(401, "invalid_api_key", "Invalid authentication credentials.", "auth_failure"),
                    started=started,
                )
                return
            self._send_json(200, _model_response(config, adapters))

        def _read_chat_request(self):
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                raise RequestFailure(415, "unsupported_media_type", "Content-Type must be application/json.")
            try:
                content_length = int(self.headers.get("Content-Length", ""))
            except ValueError as error:
                raise RequestFailure(400, "invalid_request", "A valid Content-Length is required.") from error
            if content_length < 1:
                raise RequestFailure(400, "invalid_request", "Request body is required.")
            if content_length > MAX_REQUEST_BYTES:
                raise RequestFailure(413, "request_too_large", "Request body exceeds the size limit.")
            try:
                body = json.loads(self.rfile.read(content_length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise RequestFailure(400, "invalid_request", "Request body must be valid JSON.") from error
            if not isinstance(body, dict):
                raise RequestFailure(400, "invalid_request", "Request body must be a JSON object.")

            unsupported = set(body) - ALLOWED_REQUEST_FIELDS
            if unsupported:
                names = ", ".join(sorted(name[:64] for name in unsupported)[:10])
                raise RequestFailure(
                    400,
                    "unsupported_parameter",
                    f"Request contains unsupported parameters: {names}.",
                )
            tools = body.get("tools", [])
            if not isinstance(tools, list) or len(tools) > 128 or any(not isinstance(tool, dict) for tool in tools):
                raise RequestFailure(400, "invalid_request", "The tools field must be a list of tool definitions.")
            stream_options = body.get("stream_options", {})
            if (
                not isinstance(stream_options, dict)
                or set(stream_options) - {"include_usage"}
                or any(not isinstance(value, bool) for value in stream_options.values())
            ):
                raise RequestFailure(400, "invalid_request", "The stream_options field is invalid.")
            reasoning_effort = body.get("reasoning_effort")
            if reasoning_effort is not None and (
                not isinstance(reasoning_effort, str) or not reasoning_effort or len(reasoning_effort) > 32
            ):
                raise RequestFailure(400, "invalid_request", "The reasoning_effort field is invalid.")
            temperature = body.get("temperature")
            if temperature is not None and (
                not isinstance(temperature, (int, float))
                or isinstance(temperature, bool)
                or not 0 <= temperature <= 2
            ):
                raise RequestFailure(400, "invalid_request", "The temperature field is invalid.")
            for field in ("max_tokens", "max_completion_tokens"):
                value = body.get(field)
                if value is not None and (
                    not isinstance(value, int) or isinstance(value, bool) or value < 1
                ):
                    raise RequestFailure(400, "invalid_request", f"The {field} field is invalid.")
            tool_choice = body.get("tool_choice")
            if tool_choice is not None and not isinstance(tool_choice, (str, dict)):
                raise RequestFailure(400, "invalid_request", "The tool_choice field is invalid.")
            parallel_tool_calls = body.get("parallel_tool_calls")
            if parallel_tool_calls is not None and not isinstance(parallel_tool_calls, bool):
                raise RequestFailure(400, "invalid_request", "The parallel_tool_calls field is invalid.")
            model = body.get("model")
            if not isinstance(model, str) or not MODEL_NAME_PATTERN.fullmatch(model):
                raise RequestFailure(400, "invalid_request", "A valid model name is required.")
            messages = body.get("messages")
            if not isinstance(messages, list) or not messages:
                raise RequestFailure(400, "invalid_request", "A non-empty messages array is required.")
            for message in messages:
                if (
                    not isinstance(message, dict)
                    or not isinstance(message.get("role"), str)
                    or message.get("role") not in ALLOWED_MESSAGE_ROLES
                    or not isinstance(message.get("content"), str)
                ):
                    raise RequestFailure(400, "invalid_request", "Messages need a supported role and text content.")
            stream = body.get("stream", False)
            if not isinstance(stream, bool):
                raise RequestFailure(400, "invalid_request", "The stream field must be a boolean.")
            return model, messages, stream

        def do_POST(self):
            started = time.monotonic()
            model = "unknown"
            if self.path != "/v1/chat/completions":
                self._fail(RequestFailure(404, "not_found", "Endpoint not found."), started=started)
                return
            if not self._authorized():
                self._fail(
                    RequestFailure(401, "invalid_api_key", "Invalid authentication credentials.", "auth_failure"),
                    started=started,
                )
                return
            try:
                model, messages, stream = self._read_chat_request()
                route = config.models.get(model)
                if route is None:
                    raise RequestFailure(404, "model_not_found", "The requested model does not exist.", "model_not_found")
                if not route.enabled:
                    raise RequestFailure(
                        503,
                        "model_disabled",
                        "The requested model is disabled in local configuration.",
                        "model_disabled",
                    )
                adapter = adapters.get(route.adapter)
                if adapter is None:
                    raise RequestFailure(
                        503,
                        "adapter_unavailable",
                        "The configured agent adapter is unavailable.",
                        "adapter_unavailable",
                    )
                if not Path(route.working_directory).is_dir():
                    raise RequestFailure(
                        503,
                        "working_directory_unavailable",
                        "The configured working directory is unavailable.",
                        "working_directory_unavailable",
                    )
                request = ChatRequest(model, messages, route)
                if stream:
                    self._stream_response(adapter, request, started)
                else:
                    self._complete_response(adapter, request, started)
            except RequestFailure as failure:
                self._fail(failure, model, started)

        def _complete_response(self, adapter, request, started):
            try:
                content = adapter.complete(request, config.request_timeout_seconds)
                if not isinstance(content, str):
                    raise TypeError("Adapter response must be text.")
            except Exception as error:
                self._fail(
                    RequestFailure(502, "agent_error", "The agent request failed.", "agent_failure"),
                    request.model,
                    started,
                )
                return

            payload = {
                "id": f"chatcmpl-{uuid.uuid4().hex}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": request.model,
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": content},
                        "finish_reason": "stop",
                    }
                ],
            }
            self._send_json(200, payload)
            if usage_logger is not None:
                usage_logger.record(request.model, int((time.monotonic() - started) * 1000), "success")

        def _stream_response(self, adapter, request, started):
            stream_id = f"chatcmpl-{uuid.uuid4().hex}"
            created = int(time.time())
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-transform")
            self.send_header("Connection", "close")
            self.end_headers()

            def send_chunk(delta, finish_reason=None):
                chunk = {
                    "id": stream_id,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": request.model,
                    "choices": [
                        {"index": 0, "delta": delta, "finish_reason": finish_reason}
                    ],
                }
                self.wfile.write(b"data: " + _json_bytes(chunk) + b"\n\n")
                self.wfile.flush()

            try:
                send_chunk({"role": "assistant"})
                send_chunk({"reasoning_content": "Junie 작업 중..."})
                stream_events = queue.Queue()

                def produce_stream_events():
                    try:
                        for item in adapter.stream(request, config.request_timeout_seconds):
                            stream_events.put(("content", item))
                    except Exception as error:
                        stream_events.put(("error", error))
                    finally:
                        stream_events.put(("done", None))

                threading.Thread(target=produce_stream_events, daemon=True).start()
                while True:
                    try:
                        event_type, content = stream_events.get(timeout=STREAM_KEEPALIVE_SECONDS)
                    except queue.Empty:
                        send_chunk({"reasoning_content": "Junie 작업 중..."})
                        continue
                    if event_type == "done":
                        break
                    if event_type == "error":
                        raise content
                    if not isinstance(content, str):
                        raise TypeError("Adapter stream events must be text.")
                    if content:
                        send_chunk({"content": content})
                send_chunk({}, "stop")
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()
            except Exception:
                error = _json_bytes(_error_payload("agent_error", "The agent request failed."))
                try:
                    self.wfile.write(b"event: error\ndata: " + error + b"\n\n")
                    self.wfile.flush()
                except OSError:
                    pass
                if usage_logger is not None:
                    usage_logger.record(request.model, int((time.monotonic() - started) * 1000), "agent_failure")
                return
            if usage_logger is not None:
                usage_logger.record(request.model, int((time.monotonic() - started) * 1000), "success")

    return MiddlewareServer((config.host, config.port), Handler)


def main():
    parser = argparse.ArgumentParser(description="OpenAI-compatible agent middleware")
    parser.add_argument("--config", default="config.json")
    arguments = parser.parse_args()

    try:
        config_path, config, generated_token = load_config(arguments.config)
        server = create_server(
            config,
            adapters={"junie": JunieAdapter(), "kilo": KiloAdapter()},
            usage_logger=UsageLogger(config.usage_log),
        )
    except (OSError, RuntimeError, ValueError) as error:
        _console_print(f"Configuration error: {error}", sys.stderr)
        return 1

    config = dataclasses.replace(config, port=server.server_port)
    try:
        save_config(config_path, config)
    except OSError:
        server.server_close()
        _console_print("Could not save the local configuration.", sys.stderr)
        return 1

    if generated_token:
        _console_print("Generated a bearer token and saved it in the local config file.", sys.stdout)
    _console_print(f"Listening on {config.host}:{config.port}.", sys.stdout)
    _console_print(
        "Junie tools allowed: Read, Glob, Grep; the non-interactive terminal tool remains enabled.",
        sys.stdout,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        _console_print("Server stopped.", sys.stdout)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())