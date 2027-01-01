"""동시 실행 슬롯과 HTTP 서버·라우팅·SSE 스트리밍.

기존 middleware.py에서 분리한 모듈이다.
"""

import ipaddress
import json
import os
import queue
import secrets
import socket
import sys
import threading
import time
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from middleware_config import (
    ALLOWED_MESSAGE_ROLES,
    ALLOWED_REQUEST_FIELDS,
    MAX_REQUEST_BYTES,
    REQUESTED_MODEL_PATTERN,
    STREAM_KEEPALIVE_SECONDS,
    ChatRequest,
    QuotaExceededError,
    RequestFailure,
    _console_print,
    _error_payload,
    _is_quota_error,
    _json_bytes,
    facade_attribute,
)
from middleware_models import _model_response, resolve_model_request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import health_contract  # noqa: E402

SERVICE_NAME = "agent-bridge"
SERVICE_VERSION = "0.1"
STARTED_AT = time.monotonic()


class DynamicSlots:
    """설정 파일의 max_concurrent를 요청마다 다시 읽는 동시 실행 제한."""

    def __init__(self, limit, config_path=""):
        self._lock = threading.Lock()
        self._limit = limit
        self._active = 0
        self._config_path = config_path
        self._mtime = self._stat_mtime()

    def _stat_mtime(self):
        try:
            return Path(self._config_path).stat().st_mtime if self._config_path else None
        except OSError:
            return None

    def _refresh_limit(self):
        mtime = self._stat_mtime()
        if mtime is None or mtime == self._mtime:
            return
        self._mtime = mtime
        try:
            raw = json.loads(Path(self._config_path).read_text(encoding="utf-8"))
            value = raw.get("max_concurrent", self._limit)
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
            self._limit = value

    @property
    def limit(self):
        with self._lock:
            self._refresh_limit()
            return self._limit

    def acquire(self, blocking=False):
        with self._lock:
            self._refresh_limit()
            if self._active >= self._limit:
                return False
            self._active += 1
            return True

    def release(self):
        with self._lock:
            if self._active > 0:
                self._active -= 1


class _SlotLease:
    """요청 하나가 점유한 실행 슬롯. 응답을 보내기 전에 반납할 수 있고 중복 반납은 무시한다."""

    def __init__(self, slots):
        self._slots = slots
        self._lock = threading.Lock()
        self._released = False

    def release(self):
        with self._lock:
            if self._released:
                return
            self._released = True
        self._slots.release()


def create_server(config, adapters, usage_logger=None, approval_store=None, run_store=None):
    from acp_adapter import AcpSubprocessAdapter, RunStore
    from approvals import ApprovalConflictError, ApprovalStore

    active_approvals = approval_store if approval_store is not None else ApprovalStore()
    active_runs = run_store if run_store is not None else RunStore(active_approvals)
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
            self.execution_slots = DynamicSlots(config.max_concurrent, config.config_path)
            self._slot_leases = {}
            self._slot_leases_lock = threading.Lock()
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
                    # 요청 본문을 읽지 않고 닫으면 RST가 나가 클라이언트가
                    # 429 대신 연결 오류(fetch failed)를 본다. 본문을 비우고 닫는다.
                    request.shutdown(socket.SHUT_WR)
                    request.settimeout(0.5)
                    while request.recv(65536):
                        pass
                except OSError:
                    pass
                self.shutdown_request(request)
                return
            lease = _SlotLease(self.execution_slots)
            with self._slot_leases_lock:
                self._slot_leases[id(request)] = lease
            try:
                super().process_request(request, client_address)
            except Exception:
                with self._slot_leases_lock:
                    self._slot_leases.pop(id(request), None)
                lease.release()
                raise

        def process_request_thread(self, request, client_address):
            try:
                super().process_request_thread(request, client_address)
            finally:
                with self._slot_leases_lock:
                    lease = self._slot_leases.pop(id(request), None)
                if lease is not None:
                    lease.release()

        def release_slot(self, connection):
            with self._slot_leases_lock:
                lease = self._slot_leases.get(id(connection))
            if lease is not None:
                lease.release()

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

        def _release_slot(self):
            # 슬롯을 응답 전송 전에 반납해야 클라이언트가 응답을 받은 직후 보내는
            # 다음 연결이 핸들러 스레드 정리 지연 때문에 429를 받지 않는다.
            release = getattr(self.server, "release_slot", None)
            if release is not None:
                release(self.connection)

        def _send_json(self, status, payload):
            self._release_slot()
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
                usage_logger.record(model, duration, failure.result, failure.message if failure.status >= 500 else None)

        def _health_payload(self):
            return health_contract.build_health(
                SERVICE_NAME,
                version=SERVICE_VERSION,
                started_at=STARTED_AT,
                extra={
                    "adapters": sorted(adapters.keys()),
                    "models": {
                        alias: {
                            "adapter": route.adapter,
                            "enabled": route.enabled,
                            "registered": route.adapter in adapters,
                            "fallback_models": list(route.fallback_models),
                        }
                        for alias, route in sorted(config.models.items())
                    },
                    "max_concurrent": self.server.execution_slots.limit,
                },
            )

        def do_GET(self):
            started = time.monotonic()
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path
            if path in {"/health", "/v1/health"}:
                self._send_json(200, self._health_payload())
                return
            if path.startswith("/v1/runs/"):
                if not self._authorized():
                    self._fail(
                        RequestFailure(401, "invalid_api_key", "Invalid authentication credentials.", "auth_failure"),
                        started=started,
                    )
                    return
                run_id = path[len("/v1/runs/"):]
                if not run_id or "/" in run_id:
                    self._fail(RequestFailure(404, "not_found", "Run not found."), started=started)
                    return
                record = active_runs.get(run_id)
                if record is None:
                    self._fail(RequestFailure(404, "not_found", "Run not found."), started=started)
                    return
                self._send_json(200, record)
                return
            if path == "/v1/approvals":
                if not self._authorized():
                    self._fail(
                        RequestFailure(401, "invalid_api_key", "Invalid authentication credentials.", "auth_failure"),
                        started=started,
                    )
                    return
                query = urllib.parse.parse_qs(parsed.query)
                status_filter = query.get("status", [None])[0]
                if status_filter is not None and status_filter not in {"pending", "allowed", "denied", "expired"}:
                    self._fail(
                        RequestFailure(400, "invalid_request", "Unsupported approval status filter."),
                        started=started,
                    )
                    return
                self._send_json(200, {"items": active_approvals.list_approvals(status=status_filter)})
                return
            if path != "/v1/models":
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
            if not isinstance(model, str) or not REQUESTED_MODEL_PATTERN.fullmatch(model):
                raise RequestFailure(400, "invalid_request", "A valid model name is required.")
            messages = body.get("messages")
            if not isinstance(messages, list) or not messages:
                raise RequestFailure(400, "invalid_request", "A non-empty messages array is required.")
            for message in messages:
                role = message.get("role") if isinstance(message, dict) else None
                content = message.get("content") if isinstance(message, dict) else None
                valid_content = isinstance(content, str)
                if not valid_content and isinstance(content, list) and content:
                    valid_content = all(
                        isinstance(part, dict)
                        and part.get("type") in {"text", "image_url"}
                        for part in content
                    )
                if (
                    not valid_content
                    and content is None
                    and role == "assistant"
                    and isinstance(message.get("tool_calls"), list)
                ):
                    valid_content = True
                if (
                    not isinstance(message, dict)
                    or not isinstance(role, str)
                    or role not in ALLOWED_MESSAGE_ROLES
                    or not valid_content
                ):
                    raise RequestFailure(
                        400,
                        "invalid_request",
                        "Messages need a supported role and text/multimodal content (or assistant tool_calls).",
                    )
            stream = body.get("stream", False)
            if not isinstance(stream, bool):
                raise RequestFailure(400, "invalid_request", "The stream field must be a boolean.")
            options = {}
            if tools:
                options["tools"] = tools
            for opt_key in ("tool_choice", "parallel_tool_calls", "temperature", "max_tokens", "max_completion_tokens", "reasoning_effort", "stream_options"):
                if body.get(opt_key) is not None:
                    options[opt_key] = body[opt_key]
            return model, messages, stream, options

        def do_POST(self):
            started = time.monotonic()
            model = "unknown"
            path = urllib.parse.urlsplit(self.path).path
            if path == "/v1/runs":
                if not self._authorized():
                    self._fail(
                        RequestFailure(401, "invalid_api_key", "Invalid authentication credentials.", "auth_failure"),
                        started=started,
                    )
                    return
                try:
                    content_length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads(self.rfile.read(content_length).decode("utf-8")) if content_length > 0 else {}
                    if not isinstance(body, dict):
                        raise ValueError("JSON body must be an object.")
                    run_model = str(body.get("model", "hermes")).strip()
                    prompt = str(body.get("prompt", "")).strip()
                    if not prompt:
                        raise ValueError("prompt is required.")
                    cwd = str(body.get("cwd", ".")).strip() or "."
                    command = body.get("command")
                    if command is None:
                        route = config.models.get(run_model)
                        acp_command = getattr(route, "acp_command", ()) if route else ()
                        if route is None or not (acp_command or route.command):
                            raise ValueError("command is required when model is not configured for ACP.")
                        command = list(acp_command or route.command)
                    if not isinstance(command, list) or not command:
                        raise ValueError("command must be a non-empty list.")
                    acp = AcpSubprocessAdapter(command=command, approvals=active_approvals, model=run_model)
                    record = active_runs.start(adapter=acp, model=run_model, prompt=prompt, cwd=cwd)
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
                    self._fail(RequestFailure(400, "invalid_request", str(error)), started=started)
                    return
                self._send_json(202, record)
                return
            if path.startswith("/v1/approvals/"):
                if not self._authorized():
                    self._fail(
                        RequestFailure(401, "invalid_api_key", "Invalid authentication credentials.", "auth_failure"),
                        started=started,
                    )
                    return
                approval_id = path[len("/v1/approvals/"):]
                if not approval_id or "/" in approval_id:
                    self._fail(RequestFailure(404, "not_found", "Approval not found."), started=started)
                    return
                try:
                    content_length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads(self.rfile.read(content_length).decode("utf-8")) if content_length > 0 else {}
                    if not isinstance(body, dict):
                        raise ValueError("JSON body must be an object.")
                    record = active_approvals.decide(
                        approval_id,
                        decision=str(body.get("decision", "")),
                        scope=str(body.get("scope", "once")),
                        actor=str(body.get("actor", "owner")),
                    )
                except KeyError:
                    self._fail(RequestFailure(404, "not_found", "Approval not found."), started=started)
                    return
                except ApprovalConflictError as error:
                    self._fail(RequestFailure(409, "approval_conflict", str(error)), started=started)
                    return
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
                    self._fail(RequestFailure(400, "invalid_request", str(error)), started=started)
                    return
                self._send_json(200, record.to_dict())
                return
            if path != "/v1/chat/completions":
                self._fail(RequestFailure(404, "not_found", "Endpoint not found."), started=started)
                return
            if not self._authorized():
                self._fail(
                    RequestFailure(401, "invalid_api_key", "Invalid authentication credentials.", "auth_failure"),
                    started=started,
                )
                return
            try:
                model, messages, stream, options = self._read_chat_request()
                resolved_alias, model_override = resolve_model_request(config, model)
                route = config.models.get(resolved_alias) if resolved_alias is not None else None
                if route is None:
                    raise RequestFailure(404, "model_not_found", "The requested model does not exist.", "model_not_found")
                model = resolved_alias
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
                if not Path(os.path.expandvars(route.working_directory)).is_dir():
                    raise RequestFailure(
                        503,
                        "working_directory_unavailable",
                        "The configured working directory is unavailable.",
                        "working_directory_unavailable",
                    )
                request = ChatRequest(model, messages, route, options=options, model_override=model_override)
                if stream:
                    self._stream_response(adapter, request, started)
                else:
                    self._complete_response(adapter, request, started)
            except RequestFailure as failure:
                self._fail(failure, model, started)

        def _complete_response(self, adapter, request, started):
            candidates = [(request.model, adapter, request)]
            for fb_alias in request.route.fallback_models:
                if fb_alias == request.model:
                    continue
                fb_route = config.models.get(fb_alias)
                if fb_route is None or not fb_route.enabled:
                    continue
                fb_adapter = adapters.get(fb_route.adapter)
                if fb_adapter is None or not Path(os.path.expandvars(fb_route.working_directory)).is_dir():
                    continue
                candidates.append((fb_alias, fb_adapter, ChatRequest(fb_alias, request.messages, fb_route, options=request.options)))

            assistant_message = None
            finish_reason = "stop"
            served_model = request.model
            served_adapter = adapter
            served_request = request
            used_chain_fallback = False
            last_error = None
            for idx, (cand_model, cand_adapter, cand_request) in enumerate(candidates):
                try:
                    result_obj = cand_adapter.complete(cand_request, cand_request.route.timeout_seconds or config.request_timeout_seconds)
                    if isinstance(result_obj, dict) and isinstance(result_obj.get("tool_calls"), list):
                        assistant_message = {
                            "role": "assistant",
                            "content": result_obj.get("content"),
                            "tool_calls": result_obj["tool_calls"],
                        }
                        finish_reason = result_obj.get("finish_reason") or "tool_calls"
                    elif isinstance(result_obj, str):
                        assistant_message = {"role": "assistant", "content": result_obj}
                        finish_reason = "stop"
                    else:
                        raise TypeError("Adapter response must be text or tool_calls dict.")
                    served_model = cand_model
                    served_adapter = cand_adapter
                    served_request = cand_request
                    used_chain_fallback = idx > 0
                    break
                except Exception as error:
                    last_error = error
                    # 사용량 초과는 대체 모델로 넘어가지 않고 바로 503으로 분류한다.
                    if isinstance(error, QuotaExceededError) or _is_quota_error(error):
                        break
                    continue

            if assistant_message is None:
                _console_print(f"Agent request failed: {type(last_error).__name__}: {last_error}", sys.stderr)
                if isinstance(last_error, TimeoutError):
                    self._fail(
                        RequestFailure(504, "timeout", "The agent request timed out.", "timeout"),
                        request.model,
                        started,
                    )
                elif isinstance(last_error, QuotaExceededError) or _is_quota_error(last_error):
                    self._fail(
                        RequestFailure(503, "quota_exceeded", f"quota exceeded for this model: {str(last_error)[:500]}", "quota_exceeded"),
                        request.model,
                        started,
                    )
                else:
                    self._fail(
                        RequestFailure(502, "agent_error", "The agent request failed", "agent_failure"),
                        request.model,
                        started,
                    )
                return

            payload = {
                "id": f"chatcmpl-{uuid.uuid4().hex}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": served_model,
                "choices": [
                    {
                        "index": 0,
                        "message": assistant_message,
                        "finish_reason": finish_reason,
                    }
                ],
            }
            self._send_json(200, payload)
            if usage_logger is not None:
                adapter_fallback = getattr(served_adapter, "consume_fallback", lambda _request: False)(served_request)
                result = "success_fallback" if (used_chain_fallback or adapter_fallback) else "success"
                usage_logger.record(served_model, int((time.monotonic() - started) * 1000), result)

        def _stream_response(self, adapter, request, started):
            keepalive_seconds = facade_attribute("STREAM_KEEPALIVE_SECONDS", STREAM_KEEPALIVE_SECONDS)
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
                send_chunk({"reasoning_content": f"{request.model} 작업 중..."})
                stream_events = queue.Queue()

                def produce_stream_events():
                    try:
                        for item in adapter.stream(request, request.route.timeout_seconds or config.request_timeout_seconds):
                            stream_events.put(("content", item))
                    except Exception as error:
                        stream_events.put(("error", error))
                    finally:
                        stream_events.put(("done", None))

                threading.Thread(target=produce_stream_events, daemon=True).start()
                final_finish_reason = "stop"
                while True:
                    try:
                        event_type, content = stream_events.get(timeout=keepalive_seconds)
                    except queue.Empty:
                        send_chunk({"reasoning_content": f"{request.model} 작업 중..."})
                        continue
                    if event_type == "done":
                        break
                    if event_type == "error":
                        raise content
                    if isinstance(content, dict):
                        if isinstance(content.get("tool_calls"), list):
                            send_chunk({"tool_calls": content["tool_calls"]})
                        if isinstance(content.get("finish_reason"), str) and content["finish_reason"]:
                            final_finish_reason = content["finish_reason"]
                        continue
                    if not isinstance(content, str):
                        raise TypeError("Adapter stream events must be text or tool_calls dict.")
                    if content:
                        send_chunk({"content": content})
                send_chunk({}, final_finish_reason)
                self._release_slot()
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()
            except Exception as stream_error:
                code = "quota_exceeded" if _is_quota_error(stream_error) else "agent_error"
                error = _json_bytes(_error_payload(code, "The agent request failed"))
                try:
                    self._release_slot()
                    self.wfile.write(b"event: error\ndata: " + error + b"\n\n")
                    self.wfile.flush()
                except OSError:
                    pass
                if usage_logger is not None:
                    usage_logger.record(request.model, int((time.monotonic() - started) * 1000), "agent_failure", str(stream_error)[:500])
                return
            if usage_logger is not None:
                result = (
                    "success_fallback"
                    if getattr(adapter, "consume_fallback", lambda _request: False)(request)
                    else "success"
                )
                usage_logger.record(request.model, int((time.monotonic() - started) * 1000), result)

    return MiddlewareServer((config.host, config.port), Handler)
