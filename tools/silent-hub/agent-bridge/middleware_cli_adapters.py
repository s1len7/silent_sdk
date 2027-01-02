"""Junie·Kilo·GenericCli 서브프로세스 어댑터.

기존 middleware.py에서 분리한 모듈이다.
"""

import base64
import json
import locale
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from middleware_config import (
    JUNIE_ALLOWED_TOOLS,
    FallbackTracker,
    QuotaExceededError,
    _console_print,
    _is_model_missing_error,
    _is_quota_error,
)
from middleware_content import SessionStore, _content_text, _find_session_id, _latest_user_text
from middleware_models import _route_kind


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
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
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


class JunieAdapter:
    def __init__(self, executable=None):
        self.executable = tuple(executable) if isinstance(executable, (tuple, list)) else executable
        self.sessions = SessionStore()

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

    DISCORD_SEND_GUIDE = (
        "Discord tool: to send a Discord message or mention another agent, run "
        "powershell -NoProfile -File tools/silent-hub/agent-bridge/discord/send.ps1 "
        "-Profile junie -Channel <channel_id> -Mention <agent_profile> \"<text>\" "
        "via Bash. Mention only agents in the allowlist; do not reply to bot "
        "acknowledgements or closing signals.\n"
    )

    @staticmethod
    def _prompt(messages):
        history = json.dumps(
            [{"role": m.get("role", "user"), "content": _content_text(m.get("content", ""))} for m in messages],
            ensure_ascii=False, separators=(",", ":"),
        )
        return (
            "Answer the latest message using all history below in order; preserve roles.\n"
            "Respond as a plain chat assistant in the user's language. Do not add "
            "Changes or Verification report sections unless you actually changed files.\n"
            + JunieAdapter.DISCORD_SEND_GUIDE
            + "Conversation history (JSON):\n"
            + f"{history}"
        )

    @staticmethod
    def _clean_response(result, messages):
        report = JUNIE_BOILERPLATE_REPORT_PATTERN.search(result)
        if report is None:
            return result

        latest_user_message = _latest_user_text(messages)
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

    @staticmethod
    def _resume_prompt(messages):
        return (
            "Respond as a plain chat assistant in the user's language. Do not add "
            "Changes or Verification report sections unless you actually changed files.\n"
            + JunieAdapter.DISCORD_SEND_GUIDE
            + f"{_latest_user_text(messages)}"
        )

    def _run(self, request, timeout_seconds, output_format, session_id=None):
        if not request.route.enabled:
            raise RuntimeError("The Junie model is not enabled in local configuration.")
        allowed_tools = request.route.allowed_tools
        if not allowed_tools or any(tool not in JUNIE_ALLOWED_TOOLS for tool in allowed_tools):
            raise RuntimeError("Junie tool configuration exceeds the allowlist.")

        command = self._executable_command() + [
            "--input-format=text",
            "--project",
            request.route.working_directory,
            f"--allowed-tools={','.join(allowed_tools)}",
            f"--output-format={output_format}",
            "--skip-update-check",
        ]
        if session_id:
            command.append(f"--session-id={session_id}")
        effort = (request.options or {}).get("reasoning_effort")
        if effort:
            command.append(f"--effort={effort}")
        process_options = {
            "args": command,
            "cwd": request.route.working_directory,
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "env": {
                **os.environ,
                "PYTHONUTF8": "1",
                "PYTHONIOENCODING": "utf-8",
            },
        }
        if os.name == "nt":
            process_options["creationflags"] = (
                subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
            )
        else:
            process_options["start_new_session"] = True

        process = subprocess.Popen(**process_options)
        try:
            prompt = (
                self._resume_prompt(request.messages)
                if session_id
                else self._prompt(request.messages)
            )
            output, stderr_output = process.communicate(
                prompt.encode("utf-8"),
                timeout=timeout_seconds,
            )
        except subprocess.TimeoutExpired as error:
            _kill_process_tree(process)
            process.communicate()
            raise TimeoutError("Junie CLI exceeded the configured request timeout.") from error
        if process.returncode != 0:
            detail = self._decode_output(stderr_output or b"").strip()[:500]
            if _is_quota_error(detail) or _is_quota_error(self._decode_output(output or b"")):
                raise QuotaExceededError(f"Junie quota exceeded: {detail}")
            raise RuntimeError(f"Junie CLI exited with code {process.returncode}: {detail or 'no stderr'}")
        return output

    @staticmethod
    def _decode_output(output):
        try:
            return output.decode("utf-8-sig")
        except UnicodeDecodeError:
            encoding = locale.getpreferredencoding(False)
            if encoding.lower().replace("-", "") in {"utf8", "utf8sig"}:
                return output.decode("cp949")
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

    def _run_with_session(self, request, timeout_seconds, output_format):
        session_id = self.sessions.lookup(request)
        try:
            output = self._run(request, timeout_seconds, output_format, session_id)
        except QuotaExceededError:
            raise
        except RuntimeError:
            if not session_id:
                raise
            # 세션이 만료됐으면 전체 이력으로 새 세션을 시작한다.
            self.sessions.clear(request)
            output = self._run(request, timeout_seconds, output_format)
        events = self._json_events(output)
        return events, _find_session_id(events) or session_id

    def complete(self, request, timeout_seconds):
        # json 출력은 sessionId를 보장하지 않으므로 내부적으로만
        # json-stream 이벤트를 모아 완성 응답으로 돌려준다.
        events, session_id = self._run_with_session(request, timeout_seconds, "json-stream")
        for event in reversed(events):
            result = event.get("result")
            if isinstance(result, str):
                answer = self._clean_response(result, request.messages)
                self.sessions.save(request, session_id, answer)
                return answer
        raise RuntimeError("Junie CLI returned no final JSON stream event.")

    def stream(self, request, timeout_seconds):
        events, session_id = self._run_with_session(request, timeout_seconds, "json-stream")
        for event in events:
            if event.get("type") == "result" and isinstance(event.get("result"), str):
                answer = self._clean_response(event["result"], request.messages)
                self.sessions.save(request, session_id, answer)
                yield answer
                return
        raise RuntimeError("Junie CLI returned no final JSON stream event.")


KILO_DEFAULT_MODEL = "kilo-free/kilo-auto/free"


class KiloAdapter(FallbackTracker):
    def __init__(self, executable=None):
        super().__init__()
        self.executable = tuple(executable) if isinstance(executable, (tuple, list)) else executable
        self.sessions = SessionStore()
        self._serves = {}
        self._serve_lock = threading.Lock()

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
        history = json.dumps(
            [{"role": m.get("role", "user"), "content": _content_text(m.get("content", ""))} for m in messages],
            ensure_ascii=False, separators=(",", ":"),
        )
        return (
            "Answer the latest message using all history below in order; preserve roles.\n"
            "Respond as a plain chat assistant in the user's language.\n"
            "Conversation history (JSON):\n"
            f"{history}"
        )

    @staticmethod
    def _resume_prompt(messages):
        return (
            "Respond as a plain chat assistant in the user's language.\n"
            f"{_latest_user_text(messages)}"
        )

    def _run(self, request, timeout_seconds, session_id=None, model=None):
        if not request.route.enabled:
            raise RuntimeError("The Kilo model is not enabled in local configuration.")
        model = model or request.route.model or KILO_DEFAULT_MODEL
        prompt = (
            self._resume_prompt(request.messages)
            if session_id
            else self._prompt(request.messages)
        )
        command = self._executable_command() + [
            "run",
            "--format",
            "json",
            "--model",
            model,
            "--dir",
            request.route.working_directory,
        ]
        if session_id:
            command += ["--session", session_id]
        command.append(prompt)
        process_options = {
            "args": command,
            "cwd": request.route.working_directory,
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "env": {
                **os.environ,
                "PYTHONUTF8": "1",
                "PYTHONIOENCODING": "utf-8",
            },
        }
        if os.name == "nt":
            process_options["creationflags"] = (
                subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
            )
        else:
            process_options["start_new_session"] = True

        process = subprocess.Popen(**process_options)
        try:
            output, stderr_output = process.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired as error:
            _kill_process_tree(process)
            process.communicate()
            raise TimeoutError("Kilo CLI exceeded the configured request timeout.") from error
        if process.returncode != 0:
            # 오류 이벤트에 모델 없음 같은 원인이 들어 있으면 그대로 올린다.
            message = self._first_error(JunieAdapter._json_events(output))
            if message is not None:
                raise RuntimeError(message)
            raise RuntimeError(f"Kilo CLI exited with code {process.returncode}: {JunieAdapter._decode_output(stderr_output or b'').strip()[:500] or 'no stderr'}")
        return output

    @staticmethod
    def _event_error(event):
        if not isinstance(event, dict) or event.get("type") != "error":
            return None
        error = event.get("error")
        if isinstance(error, dict):
            # 실제 오류는 error.data.message에 들어온다(2026-12-19 실측).
            data = error.get("data")
            if isinstance(data, dict) and isinstance(data.get("message"), str) and data["message"]:
                return data["message"]
            if isinstance(error.get("message"), str) and error["message"]:
                return error["message"]
        if isinstance(error, str) and error:
            return error
        message = event.get("message")
        if isinstance(message, str) and message:
            return message
        return "Kilo CLI returned an error event."

    @classmethod
    def _first_error(cls, events):
        # 첫 오류는 UnknownError로 가려지고 진짜 원인은 뒤 이벤트에 온다.
        messages = [
            message
            for message in (cls._event_error(event) for event in events)
            if message is not None
        ]
        for message in messages:
            if _is_model_missing_error(message):
                return message
        return messages[0] if messages else None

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
        message = self._first_error(events)
        if message is not None:
            raise RuntimeError(message)
        for event in events:
            if not isinstance(event, dict):
                continue
            text = self._event_text(event)
            if text is not None:
                texts.append(text)
        if not texts:
            raise RuntimeError("Kilo CLI returned no text events.")
        return JunieAdapter._clean_response("".join(texts), request.messages)


    # kilo serve 상시 프로세스: 턴마다 CLI를 새로 띄우지 않아 맥락
    # 재로딩이 줄고, SSE 델타를 그대로 흘려보낼 수 있다. 실측(2026-12-19):
    # 1턴 13.0초, 2턴 6.7초, 2턴 입력 토큰 120개(캐시 읽기 152,960개).
    # serve가 안 뜨면 기존 CLI 실행 경로로 폴백한다.

    def _serve_for(self, directory):
        with self._serve_lock:
            entry = self._serves.get(directory)
            if entry and entry["process"].poll() is None:
                return entry
            command = self._executable_command()
            if len(command) < 2:
                raise RuntimeError("kilo serve needs the node entry point.")
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            password = secrets.token_urlsafe(24)
            env = {**os.environ, "KILO_SERVER_PASSWORD": password}
            process = subprocess.Popen(
                command + ["serve", "--port", str(port), "--hostname", "127.0.0.1"],
                cwd=directory,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=env,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            entry = {"process": process, "port": port, "password": password}
            deadline = time.time() + 30
            while time.time() < deadline:
                if process.poll() is not None:
                    raise RuntimeError("kilo serve exited during startup.")
                try:
                    self._serve_request(entry, "GET", "/global/health", timeout=2)
                    break
                except Exception:
                    time.sleep(0.3)
            else:
                _kill_process_tree(process)
                raise RuntimeError("kilo serve did not become ready.")
            self._serves[directory] = entry
            return entry

    @staticmethod
    def _serve_request(entry, method, path, body=None, timeout=30):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        auth = base64.b64encode(f"kilo:{entry['password']}".encode()).decode()
        request = urllib.request.Request(
            f"http://127.0.0.1:{entry['port']}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json", "Authorization": f"Basic {auth}"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read().decode("utf-8", "replace")
                return json.loads(raw) if raw.strip() else None
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:300]
            message = f"kilo serve HTTP {error.code}: {detail}"
            if _is_quota_error(message):
                raise QuotaExceededError(message) from error
            raise RuntimeError(message) from error

    def _serve_session(self, entry, session_id):
        if session_id:
            return session_id
        denied = ("edit", "bash", "webfetch", "websearch", "task", "question",
                  "doom_loop", "external_directory")
        session = self._serve_request(entry, "POST", "/session", {
            "title": "agent-bridge",
            "permission": [
                {"permission": name, "pattern": "*", "action": "deny"}
                for name in denied
            ],
        })
        return session["id"]

    @staticmethod
    def _serve_body(request, resumed, model=None):
        model = model or request.route.model or KILO_DEFAULT_MODEL
        text = (
            KiloAdapter._resume_prompt(request.messages)
            if resumed
            else KiloAdapter._prompt(request.messages)
        )
        body = {"parts": [{"type": "text", "text": text}]}
        if "/" in model:
            provider, model_id = model.split("/", 1)
            body["model"] = {"providerID": provider, "modelID": model_id}
        return body

    def _serve_complete(self, request, timeout_seconds, model=None):
        entry = self._serve_for(request.route.working_directory)
        session_id = self.sessions.lookup(request)
        for attempt in range(2):
            sid = self._serve_session(entry, session_id)
            try:
                message = self._serve_request(
                    entry, "POST", f"/session/{sid}/message",
                    self._serve_body(request, bool(session_id), model),
                    timeout=timeout_seconds,
                )
                break
            except Exception as error:
                if _is_model_missing_error(error):
                    # 모델이 사라졌으면 세션을 버리고 폴백 모델로 다시 시작한다.
                    self.sessions.clear(request)
                    raise
                if not session_id or attempt:
                    raise
                # 세션이 만료됐으면 새 세션으로 한 번 다시 시도한다.
                self.sessions.clear(request)
                session_id = None
        info_error = ((message or {}).get("info") or {}).get("error")
        if info_error:
            self.sessions.clear(request)
            message = f"Kilo serve returned an error: {info_error}"
            if _is_quota_error(message):
                raise QuotaExceededError(message)
            raise RuntimeError(message)
        parts = (message or {}).get("parts", [])
        texts = [p["text"] for p in parts if p.get("type") == "text" and p.get("text")]
        if not texts:
            raise RuntimeError("Kilo serve returned no text parts.")
        answer = JunieAdapter._clean_response("".join(texts), request.messages)
        self.sessions.save(request, sid, answer)
        return answer

    def _serve_stream(self, request, timeout_seconds, model=None):
        entry = self._serve_for(request.route.working_directory)
        session_id = self.sessions.lookup(request)
        sid = self._serve_session(entry, session_id)
        auth = base64.b64encode(f"kilo:{entry['password']}".encode()).decode()
        events_request = urllib.request.Request(
            f"http://127.0.0.1:{entry['port']}/event",
            headers={"Authorization": f"Basic {auth}"},
        )
        answer_parts = []
        deadline = time.time() + timeout_seconds
        with urllib.request.urlopen(events_request, timeout=timeout_seconds) as events:
            self._serve_request(
                entry, "POST", f"/session/{sid}/prompt_async",
                self._serve_body(request, bool(session_id), model), timeout=30,
            )
            for raw_line in events:
                if time.time() > deadline:
                    raise TimeoutError("Kilo serve exceeded the configured request timeout.")
                line = raw_line.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                try:
                    event = json.loads(line[5:])
                except json.JSONDecodeError:
                    continue
                properties = event.get("properties") or {}
                if properties.get("sessionID") != sid:
                    continue
                if event.get("type") == "message.part.delta" and properties.get("field") == "text":
                    delta = properties.get("delta") or ""
                    if delta:
                        answer_parts.append(delta)
                        yield delta
                elif event.get("type") == "session.error":
                    detail = properties.get("error") or ""
                    self.sessions.clear(request)
                    message = f"Kilo serve returned a session error: {detail}"
                    if _is_quota_error(message):
                        raise QuotaExceededError(message)
                    raise RuntimeError(message)
                elif event.get("type") == "session.idle":
                    break
        if not answer_parts:
            raise RuntimeError("Kilo serve returned no text deltas.")
        # 클라이언트가 받은 델타 원문 그대로 저장해야 다음 턴 해시가 맞는다.
        self.sessions.save(request, sid, "".join(answer_parts))

    def _run_with_session(self, request, timeout_seconds, model=None):
        session_id = self.sessions.lookup(request)
        try:
            output = self._run(request, timeout_seconds, session_id, model)
            events = JunieAdapter._json_events(output)
            # Kilo는 오류도 이벤트로 돌려주므로 여기서 확인해 재시도한다.
            message = self._first_error(events)
            if message is not None:
                raise RuntimeError(message)
        except RuntimeError as error:
            if _is_quota_error(error):
                raise
            if _is_model_missing_error(error):
                # 같은 모델로 다시 해도 안 되므로 세션만 버리고 폴백에 맡긴다.
                self.sessions.clear(request)
                raise
            if not session_id:
                raise
            self.sessions.clear(request)
            output = self._run(request, timeout_seconds, model=model)
            events = JunieAdapter._json_events(output)
            message = self._first_error(events)
            if message is not None:
                raise RuntimeError(message)
            session_id = None
        return events, _find_session_id(events) or session_id

    def _cli_complete(self, request, timeout_seconds, model=None):
        events, session_id = self._run_with_session(request, timeout_seconds, model)
        answer = self._collect_events(events, request)
        self.sessions.save(request, session_id, answer)
        return answer

    def _cli_stream_chunks(self, request, timeout_seconds, model=None):
        events, session_id = self._run_with_session(request, timeout_seconds, model)
        message = self._first_error(events)
        if message is not None:
            raise RuntimeError(message)
        chunks = []
        for event in events:
            if not isinstance(event, dict):
                continue
            text = self._event_text(event)
            if text is not None:
                chunks.append(JunieAdapter._clean_response(text, request.messages))
        self.sessions.save(request, session_id, "".join(chunks))
        return chunks

    def complete(self, request, timeout_seconds):
        configured = request.model_override or request.route.model or KILO_DEFAULT_MODEL
        can_fallback = configured != KILO_DEFAULT_MODEL
        if self.executable is None:
            try:
                return self._serve_complete(request, timeout_seconds)
            except (TimeoutError, QuotaExceededError):
                raise
            except Exception as error:
                if can_fallback and _is_model_missing_error(error):
                    # 설정 모델이 사라졌으면 기본 무료 모델로 새 세션 재시도한다.
                    try:
                        answer = self._serve_complete(
                            request, timeout_seconds, KILO_DEFAULT_MODEL
                        )
                        self._mark_fallback(request)
                        return answer
                    except TimeoutError:
                        raise
                    except Exception as fallback_error:
                        _console_print(
                            f"kilo serve fallback failed, falling back to CLI: {fallback_error}",
                            sys.stderr,
                        )
                        answer = self._cli_complete(
                            request, timeout_seconds, KILO_DEFAULT_MODEL
                        )
                        self._mark_fallback(request)
                        return answer
                # serve 경로가 실패하면 원인을 남기고 CLI 실행으로 폴백한다.
                _console_print(f"kilo serve failed, falling back to CLI: {error}", sys.stderr)
        try:
            return self._cli_complete(request, timeout_seconds)
        except RuntimeError as error:
            if not (can_fallback and _is_model_missing_error(error)):
                raise
            answer = self._cli_complete(request, timeout_seconds, KILO_DEFAULT_MODEL)
            self._mark_fallback(request)
            return answer

    def stream(self, request, timeout_seconds):
        configured = request.model_override or request.route.model or KILO_DEFAULT_MODEL
        can_fallback = configured != KILO_DEFAULT_MODEL
        if self.executable is None:
            # (모델, 폴백 표시 여부) 순서대로 serve를 시도한다.
            attempts = [(None, False)]
            if can_fallback:
                attempts.append((KILO_DEFAULT_MODEL, True))
            for model, is_fallback in attempts:
                yielded = False
                try:
                    for chunk in self._serve_stream(request, timeout_seconds, model):
                        yielded = True
                        yield chunk
                    if is_fallback:
                        self._mark_fallback(request)
                    return
                except (TimeoutError, QuotaExceededError):
                    raise
                except Exception as error:
                    if yielded:
                        raise  # 일부를 보낸 뒤 폴백하면 답이 중복된다.
                    if is_fallback:
                        _console_print(
                            f"kilo serve fallback failed, falling back to CLI: {error}",
                            sys.stderr,
                        )
                        chunks = self._cli_stream_chunks(
                            request, timeout_seconds, KILO_DEFAULT_MODEL
                        )
                        self._mark_fallback(request)
                        yield from chunks
                        return
                    if not (can_fallback and _is_model_missing_error(error)):
                        _console_print(
                            f"kilo serve failed, falling back to CLI: {error}",
                            sys.stderr,
                        )
                        break
                    # 모델 없음이면 다음 시도에서 기본 무료 모델로 재시도한다.
        try:
            chunks = self._cli_stream_chunks(request, timeout_seconds)
        except RuntimeError as error:
            if not (can_fallback and _is_model_missing_error(error)):
                raise
            chunks = self._cli_stream_chunks(
                request, timeout_seconds, KILO_DEFAULT_MODEL
            )
            self._mark_fallback(request)
        yield from chunks


ANSI_ESCAPE_PATTERN = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def _format_cli_prompt(messages):
    if len(messages) == 1 and isinstance(messages[0].get("content"), str):
        return messages[0]["content"]
    lines = []
    for message in messages:
        role = message.get("role", "user")
        content = message.get("content", "")
        if isinstance(content, list):
            content = _content_text(content)
        lines.append(f"[{role}]\n{content}")
    return "\n\n".join(lines)


_SUBMISSION_META_PREFIX = "Submission recorded"


def _strip_submission_meta(text: str) -> str:
    """Cline submit_and_exit 메타 요약 접두사를 제거한다(내부용 표기)."""
    stripped = text.strip()
    if stripped.startswith(_SUBMISSION_META_PREFIX):
        _, sep, rest = stripped.partition(":")
        if sep and rest.strip():
            return rest.strip()
    return stripped


def _extract_json_lines_text(raw: str) -> str:
    """Extracts assistant text from JSON or NDJSON CLI output (e.g. Cline --json).

    Cline --json에서 최종 답변 본문은 agent_event의
    content_end(contentType=text) 이벤트에 들어간다. done/run_result의
    text는 submit_and_exit 메타 요약("Submission recorded ...")이라
    최종 답변이 아니므로 본문이 있으면 쓰지 않는다(2026-12-23 실측).
    """
    content_texts = []
    chunks = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or not stripped.startswith("{"):
            continue
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        event = obj.get("event")
        if obj.get("type") == "agent_event" and isinstance(event, dict):
            if event.get("type") == "content_end" and event.get("contentType") == "text":
                val = event.get("text")
                if isinstance(val, str) and val.strip():
                    content_texts.append(val.strip())
            continue
        if obj.get("type") == "say" and obj.get("say") in {"text", "completion_result"}:
            val = obj.get("text")
            if isinstance(val, str) and val.strip():
                chunks.append(val.strip())
                continue
        for key in ("result", "content", "message", "text"):
            val = obj.get(key)
            if isinstance(val, str) and val.strip():
                chunks.append(val.strip())
                break
    if content_texts:
        return content_texts[-1]
    if chunks:
        return _strip_submission_meta(chunks[-1])
    return raw


def _load_aside_json(raw: str) -> dict:
    """Parses Aside CLI `--json` stdout into a JSON object."""
    try:
        data = json.loads(raw.strip())
    except json.JSONDecodeError as error:
        raise RuntimeError(f"aside_json output is not valid JSON: {error}") from error
    if not isinstance(data, dict):
        raise RuntimeError("aside_json output must be a JSON object.")
    return data


def _extract_aside_json_text(raw: str) -> str:
    """Extracts the final answer from Aside CLI `--json` output.

    Aside `--json` writes one JSON object to stdout:
    `{"session": {"id": "..."}, "outcome": "completed"|"failed"|"timed_out",
    "answer": "...", "error": ...}`. Non-completed outcomes raise with the
    structured session/error details instead of being mistaken for an answer.
    """
    data = _load_aside_json(raw)
    outcome = data.get("outcome")
    session = data.get("session")
    session_id = session.get("id") if isinstance(session, dict) else None
    session_part = f" (session.id={session_id})" if session_id else ""
    error_detail = data.get("error")
    if error_detail is None:
        error_detail = "no error detail"
    elif not isinstance(error_detail, str):
        error_detail = json.dumps(error_detail, ensure_ascii=False)
    if outcome == "timed_out":
        raise TimeoutError(f"aside_json timed out{session_part}: {error_detail}")
    if outcome is not None and outcome != "completed":
        raise RuntimeError(f"aside_json outcome={outcome}{session_part}: {error_detail}")
    answer = str(data.get("answer") or "").strip()
    if not answer:
        raise RuntimeError("aside_json returned empty answer.")
    return answer


class GenericCliAdapter:
    """Config-driven CLI adapter (devin, claude, codex, opencode, grok, agy, kiro, ...)."""

    def _build_command(self, request, prompt, prompt_file=None):
        route = request.route
        substitutions = {
            "prompt": prompt,
            "prompt_file": prompt_file or "",
            "model": route.model or request.model,
            "cwd": route.working_directory,
        }
        cmd = []
        for part in route.command:
            rendered = os.path.expandvars(part)
            for key, value in substitutions.items():
                rendered = rendered.replace("{" + key + "}", value)
            cmd.append(rendered)
        if getattr(request, "model_override", None) and _route_kind(route) in ("opencode", "grok"):
            at = cmd.index("run") + 1 if "run" in cmd else 1
            cmd[at:at] = ["--model", request.model_override]
        executable = shutil.which(cmd[0]) or cmd[0]
        cmd[0] = executable
        return cmd

    def complete(self, request, timeout_seconds):
        prompt = _format_cli_prompt(request.messages)
        route = request.route
        prompt_file = None
        tmp_dir = None
        try:
            if route.prompt_mode == "file":
                tmp_dir = tempfile.mkdtemp(prefix="oar-cli-")
                prompt_file = os.path.join(tmp_dir, "prompt.txt")
                Path(prompt_file).write_text(prompt, encoding="utf-8")
            cmd = self._build_command(request, prompt, prompt_file=prompt_file)
            env = os.environ.copy()
            env.setdefault("PYTHONUTF8", "1")
            env.setdefault("PYTHONIOENCODING", "utf-8")
            stdin_data = prompt if route.prompt_mode == "stdin" else None
            process_options = {
                "args": cmd,
                "stdin": subprocess.PIPE if stdin_data is not None else None,
                "stdout": subprocess.PIPE,
                "stderr": subprocess.PIPE,
                "cwd": os.path.expandvars(route.working_directory),
                "env": env,
                "text": True,
                "encoding": "utf-8",
                "errors": "replace",
                "shell": False,
            }
            if os.name == "nt":
                process_options["creationflags"] = (
                    subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
                )
            else:
                process_options["start_new_session"] = True
            try:
                process = subprocess.Popen(**process_options)
            except OSError as error:
                raise RuntimeError(f"Failed to run CLI '{route.command[0]}': {error}") from error
            try:
                stdout_raw, stderr_raw = process.communicate(stdin_data, timeout=timeout_seconds)
            except subprocess.TimeoutExpired as error:
                # 직접 프로세스만 죽이면 래퍼가 만든 자식이 남으므로 트리 전체를 정리한다.
                _kill_process_tree(process)
                try:
                    process.communicate(timeout=5)
                except (subprocess.TimeoutExpired, OSError, ValueError):  # 정리 중 읽기 실패는 원래 타임아웃 오류를 유지한다
                    pass
                raise TimeoutError(
                    f"CLI '{route.command[0]}' exceeded {timeout_seconds}s timeout."
                ) from error
            completed_returncode = process.returncode
            stdout = ANSI_ESCAPE_PATTERN.sub("", stdout_raw or "").strip()
            stderr = ANSI_ESCAPE_PATTERN.sub("", stderr_raw or "").strip()
            if completed_returncode != 0:
                if route.output_format == "aside_json":
                    try:
                        aside_data = _load_aside_json(stdout)
                    except RuntimeError:
                        aside_data = None
                    if isinstance(aside_data, dict) and aside_data.get("outcome"):
                        try:
                            _extract_aside_json_text(stdout)
                        except (TimeoutError, RuntimeError) as error:
                            detail = str(error)[:500]
                            message = f"CLI '{route.command[0]}' failed (code={completed_returncode}): {detail}"
                            if _is_quota_error(f"{detail} {stderr}"):
                                raise QuotaExceededError(message) from error
                            raise
                detail = (stderr or stdout or f"exit code {completed_returncode}")[:500]
                message = f"CLI '{route.command[0]}' failed (code={completed_returncode}): {detail}"
                if _is_quota_error(detail):
                    raise QuotaExceededError(message)
                raise RuntimeError(message)
            output = stdout or stderr
            if not output:
                raise RuntimeError(f"CLI '{route.command[0]}' returned empty output.")
            if route.output_format == "json_lines_text":
                output = _extract_json_lines_text(output)
            elif route.output_format == "aside_json":
                output = _extract_aside_json_text(output)
            return output
        finally:
            if tmp_dir:
                shutil.rmtree(tmp_dir, ignore_errors=True)

    def stream(self, request, timeout_seconds):
        yield self.complete(request, timeout_seconds)
