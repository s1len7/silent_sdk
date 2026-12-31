"""Freebuff·OpenAIHttp HTTP 브리지 어댑터.

기존 middleware.py에서 분리한 모듈이다.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

from middleware_config import (
    FREEBUFF_DEFAULT_MODEL,
    FallbackTracker,
    QuotaExceededError,
    _console_print,
    _is_model_missing_error,
    _is_quota_error,
    _json_bytes,
)
from middleware_content import SessionStore


class FreebuffAdapter(FallbackTracker):
    """Freebuff-OWUI 브리지(OpenAI 호환 endpoint)를 HTTP로 부른다.

    브리지는 Freebuff CLI를 PTY로 구동하고 대화 파일을 읽어 답한다.
    채팅마다 x-openwebui-chat-id 헤더로 프로젝트 폴더를 바인딩해야 하며,
    첫 바인딩은 모델 freebuff-new에 폴더 경로를 보내는 방식이다.
    세션 식별자는 브리지 채팅 ID이고, 재사용 판정은 다른 어댑터와
    같은 직전 이력 해시 검증을 따른다. 작업 폴더는 설정 매핑만 쓰며
    요청에서 경로를 받지 않는다. 브리지 안에서 Freebuff는 승인 없이
    작업하므로 바인딩 폴더가 곧 권한 범위다.
    """

    def __init__(self, opener=None):
        super().__init__()
        self.sessions = SessionStore()
        self._opener = opener or urllib.request.urlopen

    def _post(self, route, chat_id, body, timeout_seconds):
        request = urllib.request.Request(
            f"{route.bridge_url}/v1/chat/completions",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "x-openwebui-chat-id": chat_id,
                **(
                    {"Authorization": f"Bearer {route.bridge_api_key}"}
                    if route.bridge_api_key
                    else {}
                ),
            },
        )
        return self._opener(request, timeout=timeout_seconds)

    def _bind(self, route, chat_id, timeout_seconds):
        body = {
            "model": "freebuff-new",
            "messages": [{"role": "user", "content": route.working_directory}],
            "stream": False,
        }
        with self._post(route, chat_id, body, timeout_seconds) as response:
            response.read()

    @staticmethod
    def _body(request, stream, model=None):
        return {
            "model": model or request.route.model or FREEBUFF_DEFAULT_MODEL,
            "messages": request.messages,
            "stream": stream,
        }

    @staticmethod
    def _bridge_error(error):
        detail = ""
        try:
            payload = json.loads(error.read().decode("utf-8", "replace"))
            bridge_error = payload.get("error", {})
            if isinstance(bridge_error, dict):
                detail = " ".join(
                    str(bridge_error.get(key, ""))
                    for key in ("code", "message")
                ).strip()
            else:
                detail = str(bridge_error)
        except Exception as exc:  # 오류 상세 추출 실패 시 원문 유지, 단 로그는 남김
            _console_print(f"[middleware] error detail extract failed: {exc}", sys.stderr)
        return detail

    def _fallback_model(self, route, configured, timeout_seconds):
        # 브리지 모델 목록에서 살아 있는 모델을 골라 재시도한다.
        request = urllib.request.Request(
            f"{route.bridge_url}/v1/models",
            method="GET",
            headers={
                **(
                    {"Authorization": f"Bearer {route.bridge_api_key}"}
                    if route.bridge_api_key
                    else {}
                ),
            },
        )
        try:
            with self._opener(request, timeout=timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8", "replace"))
            model_ids = [
                item.get("id")
                for item in payload.get("data", [])
                if isinstance(item, dict) and isinstance(item.get("id"), str)
            ]
        except Exception:
            model_ids = []
        candidates = [
            model_id
            for model_id in model_ids
            if model_id not in (configured, "freebuff-new")
        ]
        if FREEBUFF_DEFAULT_MODEL in candidates:
            return FREEBUFF_DEFAULT_MODEL
        if candidates:
            return candidates[0]
        if configured != FREEBUFF_DEFAULT_MODEL:
            return FREEBUFF_DEFAULT_MODEL
        return None

    def _open_chat(self, request, stream, timeout_seconds, model=None, force_new=False):
        if not request.route.enabled:
            raise RuntimeError("The Freebuff model is not enabled in local configuration.")
        chat_id = None if force_new else self.sessions.lookup(request)
        reused = chat_id is not None
        if not reused:
            chat_id = f"relay-{uuid.uuid4().hex}"
            try:
                self._bind(request.route, chat_id, timeout_seconds)
            except (urllib.error.URLError, OSError) as error:
                _console_print(f"freebuff bridge unreachable: {error}", sys.stderr)
                raise RuntimeError(f"Freebuff bridge is unreachable: {error}") from error
        try:
            return chat_id, self._post(
                request.route, chat_id, self._body(request, stream, model), timeout_seconds
            )
        except urllib.error.HTTPError as error:
            code = self._bridge_error(error)
            if error.code in (402, 429) or _is_quota_error(code):
                raise QuotaExceededError(
                    f"Freebuff quota exceeded (HTTP {error.code}: {code or 'no code'})."
                ) from error
            if not (reused and code == "chat_unbound"):
                raise RuntimeError(
                    f"Freebuff bridge returned HTTP {error.code} ({code or 'no code'})."
                ) from error
            # 브리지 바인딩이 사라졌으면 같은 채팅 ID로 다시 바인딩해 한 번 더 시도한다.
            self._bind(request.route, chat_id, timeout_seconds)
            return chat_id, self._post(
                request.route, chat_id, self._body(request, stream, model), timeout_seconds
            )
        except (urllib.error.URLError, OSError) as error:
            _console_print(f"freebuff bridge unreachable: {error}", sys.stderr)
            raise RuntimeError(f"Freebuff bridge is unreachable: {error}") from error

    def _open_with_fallback(self, request, stream, timeout_seconds):
        try:
            return self._open_chat(request, stream, timeout_seconds)
        except RuntimeError as error:
            if isinstance(error, QuotaExceededError) or not (_is_model_missing_error(error) or "refused" in str(error).lower()):
                raise
            configured = request.route.model or FREEBUFF_DEFAULT_MODEL
            fallback = self._fallback_model(
                request.route, configured, timeout_seconds
            )
            if not fallback or fallback == configured:
                raise
            # 모델이 사라졌으면 새 채팅으로 전체 이력을 다시 보낸다.
            self.sessions.clear(request)
            chat_id, response = self._open_chat(
                request, stream, timeout_seconds, model=fallback, force_new=True
            )
            self._mark_fallback(request)
            return chat_id, response

    def complete(self, request, timeout_seconds):
        chat_id, response = self._open_with_fallback(request, False, timeout_seconds)
        with response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
        choices = payload.get("choices") or []
        content = ""
        if choices and isinstance(choices[0], dict):
            content = (choices[0].get("message") or {}).get("content") or ""
        if not isinstance(content, str) or not content:
            raise RuntimeError("Freebuff bridge returned no text content.")
        self.sessions.save(request, chat_id, content)
        return content

    def stream(self, request, timeout_seconds):
        chat_id, response = self._open_with_fallback(request, True, timeout_seconds)
        answer_parts = []
        deadline = time.time() + timeout_seconds
        with response:
            for raw_line in response:
                if time.time() > deadline:
                    raise TimeoutError("Freebuff bridge exceeded the configured request timeout.")
                line = raw_line.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError:
                    continue
                choices = chunk.get("choices") or []
                if not choices or not isinstance(choices[0], dict):
                    continue
                delta = choices[0].get("delta") or {}
                content = delta.get("content")
                if isinstance(content, str) and content:
                    answer_parts.append(content)
                    yield content
        if not answer_parts:
            raise RuntimeError("Freebuff bridge returned no text deltas.")
        self.sessions.save(request, chat_id, "".join(answer_parts))


class OpenAIHttpAdapter:
    """Generic OpenAI-compatible HTTP upstream (FreeLLMAPI, Ollama, LiteLLM, vLLM, etc.)."""

    def _resolve_api_key(self, raw_key):
        if not raw_key:
            return None
        if raw_key.startswith("env:"):
            env_name = raw_key[4:].strip()
            return os.environ.get(env_name) or None
        return raw_key

    def _endpoint(self, bridge_url):
        base = bridge_url.rstrip("/")
        if base.endswith("/v1/chat/completions"):
            return base
        if base.endswith("/v1"):
            return f"{base}/chat/completions"
        return f"{base}/v1/chat/completions"

    def _post(self, request, stream, timeout_seconds):
        payload = {
            "model": request.model_override or request.route.model or request.model,
            "messages": request.messages,
            "stream": stream,
        }
        if request.options:
            for key, value in request.options.items():
                if key not in payload:
                    payload[key] = value
        headers = {"Content-Type": "application/json"}
        api_key = self._resolve_api_key(request.route.bridge_api_key)
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        http_request = urllib.request.Request(
            self._endpoint(request.route.bridge_url),
            data=_json_bytes(payload),
            headers=headers,
            method="POST",
        )
        try:
            return urllib.request.urlopen(http_request, timeout=timeout_seconds)
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:200]
            if error.code in (402, 429) or _is_quota_error(detail):
                raise QuotaExceededError(f"Upstream quota exceeded (HTTP {error.code}): {detail}") from error
            raise RuntimeError(f"Upstream HTTP error {error.code}: {detail}") from error
        except (urllib.error.URLError, OSError) as error:
            raise RuntimeError(f"Upstream unreachable: {error}") from error

    def complete(self, request, timeout_seconds):
        response = self._post(request, False, timeout_seconds)
        with response:
            data = json.loads(response.read().decode("utf-8", "replace"))
        choices = data.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            raise RuntimeError("Upstream returned no choices.")
        choice = choices[0]
        message = choice.get("message") or {}
        tool_calls = message.get("tool_calls")
        if isinstance(tool_calls, list) and tool_calls:
            return {
                "role": "assistant",
                "content": message.get("content"),
                "tool_calls": tool_calls,
                "finish_reason": choice.get("finish_reason") or "tool_calls",
            }
        content = message.get("content") or ""
        if not isinstance(content, str) or not content:
            raise RuntimeError("Upstream returned no text content.")
        return content

    def stream(self, request, timeout_seconds):
        response = self._post(request, True, timeout_seconds)
        emitted = False
        deadline = time.time() + timeout_seconds
        with response:
            for raw_line in response:
                if time.time() > deadline:
                    raise TimeoutError("Upstream exceeded the configured request timeout.")
                line = raw_line.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError:
                    continue
                choices = chunk.get("choices") or []
                if not choices or not isinstance(choices[0], dict):
                    continue
                choice = choices[0]
                delta = choice.get("delta") or {}
                content = delta.get("content")
                if isinstance(content, str) and content:
                    emitted = True
                    yield content
                tool_calls = delta.get("tool_calls")
                if isinstance(tool_calls, list) and tool_calls:
                    emitted = True
                    yield {"tool_calls": tool_calls}
                finish_reason = choice.get("finish_reason")
                if isinstance(finish_reason, str) and finish_reason and finish_reason != "stop":
                    yield {"finish_reason": finish_reason}
        if not emitted:
            raise RuntimeError("Upstream returned no text deltas.")
