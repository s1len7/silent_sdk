import argparse
import base64
import dataclasses
import hashlib
import ipaddress
import json
import locale
import os
import queue
import re
import secrets
import shutil
import socket
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import silent_log

silent_log.configure(module="agent-bridge")


MAX_REQUEST_BYTES = 8_388_608  # phone photos as data URIs exceed 1MB
MODEL_NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
REQUESTED_MODEL_PATTERN = re.compile(r"^[A-Za-z0-9._/-]{1,128}$")
PASSTHROUGH_REQUEST_FIELDS = {
    "reasoning_effort",
    "temperature",
    "max_tokens",
    "max_completion_tokens",
    "tool_choice",
    "parallel_tool_calls",
}
ALLOWED_REQUEST_FIELDS = {"model", "messages", "stream", "tools", "stream_options"} | PASSTHROUGH_REQUEST_FIELDS
ALLOWED_MESSAGE_ROLES = {"system", "developer", "user", "assistant", "tool"}
JUNIE_READ_ONLY_TOOLS = ("Read", "Glob", "Grep")
JUNIE_ALLOWED_TOOLS = frozenset(JUNIE_READ_ONLY_TOOLS + ("Bash",))
STREAM_KEEPALIVE_SECONDS = 10
PROJECT_ROOT = Path(__file__).resolve().parent


def expand_path(value: str) -> str:
    expanded = re.sub(
        r"%([A-Za-z_][A-Za-z0-9_]*)%",
        lambda m: os.environ.get(m.group(1), m.group(0)),
        value,
    )
    return os.path.expandvars(os.path.expanduser(expanded))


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


@dataclasses.dataclass(frozen=True)
class ModelRoute:
    adapter: str
    working_directory: str
    enabled: bool = False
    allowed_tools: tuple = JUNIE_READ_ONLY_TOOLS
    model: str = None
    bridge_url: str = "http://127.0.0.1:7799"
    bridge_api_key: str = None
    fallback_models: tuple = ()
    command: tuple = ()
    acp_command: tuple = ()
    prompt_mode: str = "arg"
    output_format: str = "text"
    timeout_seconds: int = None


@dataclasses.dataclass(frozen=True)
class AppConfig:
    host: str
    port: int
    token: str
    models: dict
    max_concurrent: int = 1
    request_timeout_seconds: int = 300
    usage_log: str = "usage.log"
    config_path: str = ""
    model_id_prefix: str = ""


@dataclasses.dataclass(frozen=True)
class ChatRequest:
    model: str
    messages: list
    route: ModelRoute
    options: dict = dataclasses.field(default_factory=dict)
    model_override: str = None


class RequestFailure(Exception):
    def __init__(self, status, code, message, result="error"):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.result = result


MODEL_MISSING_PATTERN = re.compile(
    r"model[_ ]?not[_ ]?found|unknown model|no such model"
    r"|model\b[^.]*\b(?:not available|unavailable|does not exist)\b"
    r"|gateway is unavailable",
    re.IGNORECASE,
)


class QuotaExceededError(RuntimeError):
    """CLI가 사용량 초과를 알린 경우. 재시도·대체 호출을 막는 신호다."""


QUOTA_PATTERN = re.compile(
    # 공통: HTTP 429·402, quota/rate limit 문구
    r"quota|usage[_ ]limit|limit exceeded|exceeded your|rate[_ ]limit"
    r"|too many requests|\b429\b|\b402\b|payment required"
    # 에이전트별: Gemini/Antigravity RESOURCE_EXHAUSTED, Codex usage_limit_reached,
    # Cline insufficient_credits, Grok free-usage-exhausted, 크레딧 소진 계열
    r"|resource[_ ]exhausted|insufficient[_ ](?:credits|quota|funds|balance)"
    r"|credits? (?:exhausted|depleted|ran out)|out of credits|no credits"
    r"|free-usage-exhausted|usage exhausted|limit reached|hit your .*limit"
    r"|사용량.*초과|한도.*초과|크레딧.*(?:부족|소진)",
    re.IGNORECASE,
)


def _is_quota_error(error):
    return bool(QUOTA_PATTERN.search(str(error)))


def _is_model_missing_error(error):
    # 무료 모델 목록이 바뀌어 설정한 이름이 사라진 경우만 골라낸다.
    return bool(MODEL_MISSING_PATTERN.search(str(error)))


class FallbackTracker:
    """폴백 재시도로 성공한 요청을 사용량 로그에 남기기 위한 표시."""

    def __init__(self):
        self._fallback_requests = set()
        self._fallback_lock = threading.Lock()

    def _mark_fallback(self, request):
        with self._fallback_lock:
            self._fallback_requests.add(id(request))

    def consume_fallback(self, request):
        with self._fallback_lock:
            if id(request) in self._fallback_requests:
                self._fallback_requests.discard(id(request))
                return True
            return False


class UsageLogger:
    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def record(self, model, duration_ms, result, detail=None):
        fields = {"model": model, "duration_ms": duration_ms, "result": result}
        if detail:
            fields["error"] = str(detail)[:500]
        line = silent_log.format_line("info", "Request completed", fields) + "\n"
        try:
            with self._lock:
                silent_log.rotate_if_needed(self.path)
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


def _load_local_secrets(config_path):
    """Load optional gitignored secrets.local.json next to config.json."""
    if not config_path:
        return {}
    secrets_path = Path(config_path).resolve().parent / "secrets.local.json"
    if not secrets_path.is_file():
        return {}
    try:
        data = json.loads(secrets_path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("Could not parse secrets.local.json.") from error


def _make_config(raw, generated_token, config_path="", local_secrets=None):
    secrets_map = local_secrets if isinstance(local_secrets, dict) else {}
    bridge_key_map = secrets_map.get("bridge_api_keys")
    if not isinstance(bridge_key_map, dict):
        bridge_key_map = {}

    host = raw.get("host", "127.0.0.1")
    if host != "127.0.0.1":
        raise ValueError("Host must be 127.0.0.1.")

    port = raw.get("port", 0)
    if not isinstance(port, int) or isinstance(port, bool) or not 0 <= port <= 65535:
        raise ValueError("Port must be an integer from 0 to 65535.")

    env_token = os.environ.get("AGENT_BRIDGE_TOKEN", "").strip()
    local_token = secrets_map.get("token") if isinstance(secrets_map.get("token"), str) else ""
    token = env_token or local_token.strip() or raw.get("token")
    if generated_token and not (isinstance(token, str) and token):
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
        working_path = Path(expand_path(working_directory))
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
                raise ValueError("A model route may only allow Junie's Read, Glob, Grep, and Bash tools.")
        else:
            if "allowed_tools" in route_raw and route_raw["allowed_tools"] is not None:
                raise ValueError("Only the junie adapter may configure allowed_tools.")
            allowed_tools = []
        bridge_url = route_raw.get("bridge_url", "http://127.0.0.1:7799")
        bridge_api_key = route_raw.get("bridge_api_key")
        if bridge_api_key is None and isinstance(bridge_key_map.get(alias), str) and bridge_key_map.get(alias):
            bridge_api_key = bridge_key_map[alias]
        if adapter == "freebuff":
            if not isinstance(bridge_url, str) or not re.fullmatch(
                r"http://127\.0\.0\.1(:[0-9]{1,5})?", bridge_url
            ):
                raise ValueError("The freebuff bridge_url must be a localhost HTTP URL.")
            if bridge_api_key is not None and (
                not isinstance(bridge_api_key, str) or not bridge_api_key
            ):
                raise ValueError("The freebuff bridge_api_key must be a non-empty string.")
        elif adapter == "openai_http":
            if not isinstance(bridge_url, str) or not re.fullmatch(
                r"https?://[^\s/]+(?::[0-9]{1,5})?(?:/[^\s]*)?", bridge_url
            ):
                raise ValueError("The openai_http bridge_url must be a valid HTTP(S) URL.")
            bridge_url = bridge_url.rstrip("/")
            if bridge_api_key is not None and (
                not isinstance(bridge_api_key, str) or not bridge_api_key
            ):
                raise ValueError("The openai_http bridge_api_key must be a non-empty string.")
        elif "bridge_url" in route_raw or "bridge_api_key" in route_raw:
            raise ValueError("Only freebuff and openai_http adapters may configure bridge settings.")
        command_raw = route_raw.get("command")
        prompt_mode = route_raw.get("prompt_mode", "arg")
        output_format = route_raw.get("output_format", "text")
        if adapter == "cli":
            if (
                not isinstance(command_raw, list)
                or not command_raw
                or any(not isinstance(part, str) or not part for part in command_raw)
            ):
                raise ValueError("The cli adapter requires a non-empty list of command strings.")
            if prompt_mode not in {"arg", "file", "stdin"}:
                raise ValueError("The cli adapter prompt_mode must be 'arg', 'file', or 'stdin'.")
            if output_format not in {"text", "json_lines_text"}:
                raise ValueError("The cli adapter output_format must be 'text' or 'json_lines_text'.")
            command = tuple(expand_path(part) for part in command_raw)
            acp_raw = route_raw.get("acp_command")
            if acp_raw is not None and (not isinstance(acp_raw, list) or not acp_raw or any(not isinstance(x, str) or not x for x in acp_raw)):
                raise ValueError("acp_command must be a non-empty list of strings.")
            acp_command = tuple(expand_path(part) for part in (acp_raw or ()))
        else:
            if command_raw is not None or "prompt_mode" in route_raw or "output_format" in route_raw:
                raise ValueError("Only the cli adapter may configure command, prompt_mode, or output_format.")
            command = ()
            acp_command = ()
            prompt_mode = "arg"
            output_format = "text"
        timeout_seconds = route_raw.get("timeout_seconds")
        if timeout_seconds is not None and (
            not isinstance(timeout_seconds, int)
            or isinstance(timeout_seconds, bool)
            or timeout_seconds < 1
        ):
            raise ValueError("A model route timeout_seconds must be a positive integer.")
        fallback_models_raw = route_raw.get("fallback_models", [])
        if (
            not isinstance(fallback_models_raw, list)
            or any(
                not isinstance(name, str) or not MODEL_NAME_PATTERN.fullmatch(name)
                for name in fallback_models_raw
            )
            or len(fallback_models_raw) != len(set(fallback_models_raw))
        ):
            raise ValueError("fallback_models must be a list of unique valid model aliases.")
        if "model_label" in route_raw:
            raise ValueError(
                "model_label is not supported: the model tag is derived from the actual model, "
                "so remove model_label from the config."
            )
        models[alias] = ModelRoute(
            adapter,
            str(working_path.resolve()),
            enabled=enabled,
            allowed_tools=tuple(allowed_tools),
            model=model,
            bridge_url=bridge_url,
            bridge_api_key=bridge_api_key,
            fallback_models=tuple(fallback_models_raw),
            command=command,
            acp_command=acp_command,
            prompt_mode=prompt_mode,
            output_format=output_format,
            timeout_seconds=timeout_seconds,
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
    model_id_prefix = raw.get("model_id_prefix", "")
    if not isinstance(model_id_prefix, str):
        raise ValueError("model_id_prefix must be a string.")
    model_id_prefix = model_id_prefix.strip().strip("/")
    if model_id_prefix and not MODEL_NAME_PATTERN.fullmatch(model_id_prefix):
        raise ValueError("model_id_prefix must match [A-Za-z0-9._-]{1,64}.")

    return AppConfig(
        host=host,
        port=port,
        token=token,
        models=models,
        max_concurrent=max_concurrent,
        request_timeout_seconds=timeout,
        usage_log=str(usage_path),
        config_path=str(config_path),
        model_id_prefix=model_id_prefix,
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
            raw = json.loads(example_path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError("Could not read the example configuration.") from error
    else:
        try:
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError("Could not read the configuration file.") from error

    if not isinstance(raw, dict):
        raise ValueError("Configuration must be a JSON object.")
    local_secrets = _load_local_secrets(path)
    env_token = os.environ.get("AGENT_BRIDGE_TOKEN", "").strip()
    local_token = local_secrets.get("token") if isinstance(local_secrets.get("token"), str) else ""
    raw_token = raw.get("token") if isinstance(raw.get("token"), str) else ""
    has_token = bool(env_token or local_token.strip() or raw_token)
    generated_token = not has_token
    return path, _make_config(raw, generated_token, path, local_secrets=local_secrets), generated_token


def save_config(path, config):
    raw = {
        "host": config.host,
        "port": config.port,
        "token": config.token,
        "max_concurrent": config.max_concurrent,
        "request_timeout_seconds": config.request_timeout_seconds,
        "usage_log": os.path.relpath(config.usage_log, PROJECT_ROOT),
        **({"model_id_prefix": config.model_id_prefix} if config.model_id_prefix else {}),
        "models": {
            alias: {
                "adapter": route.adapter,
                "working_directory": route.working_directory,
                "enabled": route.enabled,
                **({"allowed_tools": list(route.allowed_tools)} if route.adapter == "junie" else {}),
                **({"model": route.model} if route.model is not None else {}),
                **(
                    {"timeout_seconds": route.timeout_seconds}
                    if route.timeout_seconds is not None
                    else {}
                ),
                **(
                    {
                        "bridge_url": route.bridge_url,
                        **(
                            {"bridge_api_key": route.bridge_api_key}
                            if route.bridge_api_key is not None
                            else {}
                        ),
                    }
                    if route.adapter in {"freebuff", "openai_http"}
                    else {}
                ),
                **(
                    {"fallback_models": list(route.fallback_models)}
                    if route.fallback_models
                    else {}
                ),
                **(
                    {
                        "command": list(route.command),
                        "prompt_mode": route.prompt_mode,
                        "output_format": route.output_format,
                    }
                    if route.adapter == "cli"
                    else {}
                ),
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


_MODEL_SOURCE_CACHE = {}


def _cached_model(path, extract):
    """Cache only the extracted model string, never the source file contents."""
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    cached = _MODEL_SOURCE_CACHE.get(str(path))
    if cached and cached[0] == mtime:
        return cached[1]
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
    model = extract(text)
    _MODEL_SOURCE_CACHE[str(path)] = (mtime, model)
    return model


def _json_model(path, keys):
    def extract(text):
        try:
            value = json.loads(text)
        except json.JSONDecodeError:
            return None
        for key in keys:
            if not isinstance(value, dict):
                return None
            value = value.get(key)
        return value if isinstance(value, str) and value.strip() else None

    return _cached_model(path, extract)


def _regex_model(path, pattern):
    def extract(text):
        match = re.search(pattern, text, re.M)
        return match.group(1).strip() if match else None

    return _cached_model(path, extract)


def _route_kind(route):
    """Identify the agent by adapter or command executable, not by its config alias."""
    if route.adapter in ("junie", "kilo", "freebuff"):
        return route.adapter
    for part in route.command or ():
        name = re.split(r"[\\/]", str(part))[-1].lower()
        if name.endswith(".exe"):
            name = name[:-4]
        if name in ("cline", "hermes", "opencode", "grok", "devin", "agy", "gemini"):
            return "antigravity" if name == "agy" else name
        if name == "kiro-cli":
            return "kiro"
        if False:
            return name
    return route.adapter


def _actual_model(alias, route):
    """Read the model the agent actually runs from its own config, never a copied label."""
    home = Path.home()
    local_app_data = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
    readers = {
        "junie": lambda: _json_model(home / ".junie" / "config.json", ["model"]),
        "cline": lambda: _json_model(
            home / ".cline" / "data" / "settings" / "providers.json",
            ["providers", "cline", "settings", "model"],
        ),
        "opencode": lambda: _json_model(home / ".config" / "opencode" / "opencode.json", ["model"]),
        "kilo": lambda: _regex_model(
            home / ".config" / "kilo" / "kilo.jsonc", r'^\s{0,2}"model"\s*:\s*"([^"]+)"'
        ),
        "hermes": lambda: _regex_model(
            local_app_data / "hermes" / "config.yaml",
            r'^model:\s*\n(?:[ \t]+[^\n]*\n)*?[ \t]+default:\s*"?([^"\n]+)',
        ),
    }
    kind = _route_kind(route)
    if kind in readers:
        model = readers[kind]()
        if model:
            return model
    if route.model:
        return route.model
    if route.adapter == "freebuff":
        return FREEBUFF_DEFAULT_MODEL
    command = list(route.command or ())
    if "--agent" in command:
        index = command.index("--agent")
        if index + 1 < len(command):
            return command[index + 1]
    if "network" in command:
        index = command.index("network")
        if index + 1 < len(command) and "/" in command[index + 1]:
            return command[index + 1]
    return None


def _authenticated(route):
    """Credential-file presence only: True, False, or None when it cannot be judged."""
    home = Path.home()
    app_data = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
    credential_files = {
        "grok": home / ".grok" / "auth.json",
        "gemini": home / ".gemini" / "oauth_creds.json",
        "antigravity": home / ".gemini" / "oauth_creds.json",
        "devin": app_data / "devin" / "credentials.toml",
    }
    kind = _route_kind(route)
    if kind in credential_files:
        return credential_files[kind].exists()
    if kind == "kiro":
        identities = home / ".kiro" / "identities"
        return identities.is_dir() and any(identities.iterdir())
    return None


_AUTH_VERIFY_CACHE = {}
_AUTH_VERIFY_TTL_SECONDS = 300


def _verify_credentials(route):
    """Run the agent's own auth check: True, False, or None when it cannot be judged.

    Cached for a few minutes so model listing does not spawn CLIs every call.
    """
    kind = _route_kind(route)
    commands = {
        "grok": (["about"], "User Email"),
        "devin": (["auth", "status"], "Logged in"),
        "kiro": (["whoami"], "Logged in"),
        "antigravity": (["usage"], None),
    }
    if kind not in commands or not route.command:
        return None
    cached = _AUTH_VERIFY_CACHE.get(kind)
    if cached and time.monotonic() - cached[0] < _AUTH_VERIFY_TTL_SECONDS:
        return cached[1]
    args, marker = commands[kind]
    executable = os.path.expandvars(str(route.command[0]))
    try:
        result = subprocess.run(
            [executable, *args],
            capture_output=True,
            timeout=15,
            stdin=subprocess.DEVNULL,
        )
        output = (result.stdout + result.stderr).decode("utf-8", "replace")
        valid = result.returncode == 0 and (marker is None or marker in output)
    except (OSError, subprocess.TimeoutExpired):
        valid = None
    _AUTH_VERIFY_CACHE[kind] = (time.monotonic(), valid)
    return valid


def _tag_from_model(alias, model):
    if not model:
        return ""
    name = model.strip()
    if name.startswith("mix."):
        name = name[len("mix."):]
    elif "/" in name:
        # Drop the provider segment, keep the rest: kilo-free/kilo-auto/free -> kilo-auto-free
        name = "-".join(part for part in name.split("/")[1:] if part)
    tag = re.sub(r"[^A-Za-z0-9._-]+", "-", name.replace(":", "-").replace(".", "-")).strip("-")
    if tag.startswith(f"{alias}-"):
        tag = tag[len(alias) + 1:]
    return tag[:64] if tag != alias else ""


def format_model_id(config, alias, route):
    """Build dynamic OpenAI model ID from config prefix, alias, and the actual model tag."""
    if not config.model_id_prefix:
        return alias
    # No readable model source: say whether it is unauthenticated or just untagged.
    suffix = _tag_from_model(alias, _actual_model(alias, route))
    if not suffix:
        if _authenticated(route) is False:
            suffix = "unauthenticated"
        elif _verify_credentials(route) is False:
            suffix = "invalid-credentials"
        else:
            suffix = "untagged"
    base = f"{alias}-{suffix}"
    return f"{config.model_id_prefix}/{base}"


def resolve_model_alias(config, requested_id):
    """Resolve either a short alias or a formatted model_id_prefix ID to its config alias.

    Parsing only, no tag derivation: chat requests must not spawn auth checks.
    """
    if requested_id in config.models:
        return requested_id
    prefix = f"{config.model_id_prefix}/" if config.model_id_prefix else ""
    if prefix and requested_id.startswith(prefix):
        rest = requested_id[len(prefix):]
        for alias in sorted(config.models, key=len, reverse=True):
            if rest == alias or rest.startswith(f"{alias}-"):
                return alias
    return None


_SELECTABLE_CACHE = {}
_SELECTABLE_TTL_SECONDS = 300


def _selectable_free_models(alias, route):
    """Free models the agent itself lists as selectable, cached briefly.

    Only agents with a non-interactive model list are expanded; others keep
    their single current-model entry. Paid models are never listed.
    """
    import time as _time

    now = _time.time()
    cached = _SELECTABLE_CACHE.get(alias)
    if cached and now - cached[0] < _SELECTABLE_TTL_SECONDS:
        return cached[1]
    kind = _route_kind(route)
    models = []
    try:
        if kind in ("opencode", "kilo") and route.command:
            exe = os.path.expandvars(route.command[0])
            out = subprocess.run([exe, "models"], capture_output=True, text=True,
                                 timeout=30, stdin=subprocess.DEVNULL,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for line in out.stdout.splitlines():
                name = line.strip()
                if kind == "opencode" and name.startswith("opencode/") and (
                        name.endswith("-free") or name == "opencode/big-pickle"):
                    models.append(name)
                elif kind == "kilo" and name.startswith("kilo-free/"):
                    models.append(name)
        elif kind == "grok" and route.command:
            exe = os.path.expandvars(route.command[0])
            out = subprocess.run([exe, "models"], capture_output=True, text=True,
                                 timeout=30, stdin=subprocess.DEVNULL,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for line in out.stdout.splitlines():
                name = line.strip().lstrip("* ").split(" ")[0]
                if name.startswith("grok-"):
                    models.append(name)
        elif route.adapter == "openai_http" and route.bridge_url:
            base = route.bridge_url.rstrip("/")
            url = base + "/models" if base.endswith("/v1") else base + "/v1/models"
            with urllib.request.urlopen(url, timeout=10) as response:
                models = [m["id"] for m in json.load(response).get("data", []) if m.get("id")]
        elif kind == "junie":
            models = ["mix.lite"]
    except Exception:
        models = []
    _SELECTABLE_CACHE[alias] = (now, models)
    return models


def format_model_ids(config, alias, route):
    """One model ID per selectable free model, else the single current entry."""
    if not config.model_id_prefix:
        return [alias]
    models = _selectable_free_models(alias, route)
    if not models:
        return [format_model_id(config, alias, route)]
    ids = []
    for model in models:
        tag = _tag_from_model(alias, model)
        if tag:
            ids.append(f"{config.model_id_prefix}/{alias}-{tag}")
    return ids or [format_model_id(config, alias, route)]


def resolve_model_request(config, requested_id):
    """Resolve a requested ID to (alias, selectable model or None)."""
    alias = resolve_model_alias(config, requested_id)
    if alias is None:
        return None, None
    prefix = f"{config.model_id_prefix}/" if config.model_id_prefix else ""
    if prefix and requested_id.startswith(prefix):
        rest = requested_id[len(prefix):]
        if rest.startswith(f"{alias}-"):
            suffix = rest[len(alias) + 1:]
            for model in _selectable_free_models(alias, config.models[alias]):
                if _tag_from_model(alias, model) == suffix:
                    return alias, model
    return alias, None

def _model_response(config, adapters):
    return {
        "object": "list",
        "data": [
            {
                "id": model_id,
                "object": "model",
                "created": 0,
                "owned_by": config.model_id_prefix or "agent-bridge",
            }
            for alias, route in sorted(config.models.items())
            if route.enabled and route.adapter in adapters
            for model_id in format_model_ids(config, alias, route)
        ],
    }


class SessionStore:
    """직전 이력 전체 해시가 일치하는 CLI 세션만 재사용한다.

    Hermes는 세션 식별자를 보내지 않고 전체 이력만 보낸다. 답이 끝나면
    요청 이력에 답을 붙인 해시를 세션에 기록하고, 다음 요청은 마지막
    사용자 메시지를 뺀 이력 해시가 정확히 하나의 세션과 일치할 때만
    그 세션을 이어받는다. 첫 턴(assistant 메시지 없음)은 항상 새
    세션이므로 첫 메시지가 같은 서로 다른 대화가 섞이지 않는다.
    클라이언트가 이력을 자르거나 편집하면 일치하지 않아 새 세션이
    되는 안전한 실패로 끝난다.
    """

    MAX_ENTRIES = 64

    def __init__(self):
        self._entries = []  # {model, session_id, history_hash}
        self._lock = threading.Lock()

    @staticmethod
    def _history_hash(model, messages):
        canonical = json.dumps(
            [{"role": m["role"], "content": m["content"]} for m in messages],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return hashlib.sha256(f"{model}\n{canonical}".encode("utf-8")).hexdigest()

    def lookup(self, request):
        if not any(m["role"] == "assistant" for m in request.messages):
            return None
        prefix_hash = self._history_hash(request.model, request.messages[:-1])
        with self._lock:
            matches = [
                e for e in self._entries
                if e["model"] == request.model and e["history_hash"] == prefix_hash
            ]
            if len(matches) != 1:
                return None
            return matches[0]["session_id"]

    def save(self, request, session_id, answer):
        if not session_id:
            return
        history = list(request.messages) + [{"role": "assistant", "content": answer}]
        entry = {
            "model": request.model,
            "session_id": session_id,
            "history_hash": self._history_hash(request.model, history),
        }
        with self._lock:
            self._entries = [
                e for e in self._entries
                if not (e["model"] == request.model and e["session_id"] == session_id)
            ]
            self._entries.append(entry)
            del self._entries[:-self.MAX_ENTRIES]

    def clear(self, request):
        if not any(m["role"] == "assistant" for m in request.messages):
            return
        prefix_hash = self._history_hash(request.model, request.messages[:-1])
        with self._lock:
            self._entries = [
                e for e in self._entries
                if not (e["model"] == request.model and e["history_hash"] == prefix_hash)
            ]


def _describe_image(path, data):
    """Describe an image via the local headless-duckapi vision model, cached by hash."""
    import hashlib
    digest = hashlib.sha256(data).hexdigest()
    cache = path.parent / f"{digest}.txt"
    if cache.exists():
        return cache.read_text(encoding="utf-8")
    ext = path.suffix.lstrip(".").replace("jpg", "jpeg")
    payload = {
        "model": "gpt-6-luna",
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": "이 이미지를 자세히 설명하세요. 보이는 텍스트는 그대로 옮기세요."},
            {"type": "image_url", "image_url": {"url": f"data:image/{ext};base64," + base64.b64encode(data).decode()}},
        ]}],
    }
    try:
        request = urllib.request.Request(
            "http://127.0.0.1:14675/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            text = json.load(response)["choices"][0]["message"]["content"].strip()[:2000]
    except Exception:
        return ""
    if text:
        cache.write_text(text, encoding="utf-8")
    return text

def _cleanup_old_images(directory, max_age_seconds=7 * 24 * 3600):
    import time as _time
    cutoff = _time.time() - max_age_seconds
    try:
        for old in directory.iterdir():
            try:
                if old.is_file() and old.stat().st_mtime < cutoff:
                    old.unlink()
            except OSError:
                pass
    except OSError:
        pass


def _image_part_text(part):
    """Turn an image content part into a local file path line for CLI agents.

    CLI agents cannot receive image parts, so a data URI is saved to a temp
    file and its path is handed over; the agent reads it with its file tools.
    """
    url = ""
    if isinstance(part, dict):
        image_url = part.get("image_url")
        if isinstance(image_url, dict):
            url = str(image_url.get("url", ""))
        elif isinstance(image_url, str):
            url = image_url
        elif part.get("type") == "image":
            url = str(part.get("url", ""))
    if not url:
        return ""
    if url.startswith("data:"):
        header, _, payload = url.partition(",")
        extension = ".png"
        for mime, ext in (("image/jpeg", ".jpg"), ("image/gif", ".gif"), ("image/webp", ".webp")):
            if mime in header:
                extension = ext
        try:
            data = base64.b64decode(payload)
        except Exception:
            return "[첨부 이미지: 디코딩 실패]"
        directory = Path(__file__).resolve().parents[3] / "tmp" / "agent-bridge-images"
        directory.mkdir(parents=True, exist_ok=True)
        _cleanup_old_images(directory)
        path = directory / f"{uuid.uuid4().hex}{extension}"
        path.write_bytes(data)
        description = _describe_image(path, data)
        if description:
            return f"[이미지 내용 설명]\n{description}"
        return f"[첨부 이미지 파일: {path} - 이 파일을 열어 읽으세요]"
    return f"[첨부 이미지: {url}]"


def _content_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        lines = []
        for part in content:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "text":
                lines.append(str(part.get("text", "")))
            elif part.get("type") in ("image_url", "image"):
                lines.append(_image_part_text(part))
        return "\n".join(line for line in lines if line)
    return ""

def _latest_user_text(messages):
    for m in reversed(messages):
        if m["role"] == "user":
            content = m.get("content")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                return _content_text(content)
    if messages:
        content = messages[-1].get("content")
        return content if isinstance(content, str) else ""
    return ""


def _find_session_id(events):
    for event in events:
        if not isinstance(event, dict):
            continue
        for field in ("sessionID", "sessionId", "session_id"):
            value = event.get(field)
            if isinstance(value, str) and value:
                return value
    return None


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
        "powershell -NoProfile -File tools/silent-tray/agent-bridge/discord/send.ps1 "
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
                        print(
                            f"kilo serve fallback failed, falling back to CLI: {fallback_error}",
                            file=sys.stderr,
                        )
                        answer = self._cli_complete(
                            request, timeout_seconds, KILO_DEFAULT_MODEL
                        )
                        self._mark_fallback(request)
                        return answer
                # serve 경로가 실패하면 원인을 남기고 CLI 실행으로 폴백한다.
                print(f"kilo serve failed, falling back to CLI: {error}", file=sys.stderr)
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
                        print(
                            f"kilo serve fallback failed, falling back to CLI: {error}",
                            file=sys.stderr,
                        )
                        chunks = self._cli_stream_chunks(
                            request, timeout_seconds, KILO_DEFAULT_MODEL
                        )
                        self._mark_fallback(request)
                        yield from chunks
                        return
                    if not (can_fallback and _is_model_missing_error(error)):
                        print(
                            f"kilo serve failed, falling back to CLI: {error}",
                            file=sys.stderr,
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


FREEBUFF_DEFAULT_MODEL = "freebuff-deepseek-v4-flash"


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
            print(f"[middleware] error detail extract failed: {exc}", file=sys.stderr)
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
                print(f"freebuff bridge unreachable: {error}", file=sys.stderr)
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
            print(f"freebuff bridge unreachable: {error}", file=sys.stderr)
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
            try:
                completed = subprocess.run(
                    cmd,
                    input=stdin_data,
                    cwd=os.path.expandvars(route.working_directory),
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout_seconds,
                    shell=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except subprocess.TimeoutExpired as error:
                raise TimeoutError(
                    f"CLI '{route.command[0]}' exceeded {timeout_seconds}s timeout."
                ) from error
            except OSError as error:
                raise RuntimeError(f"Failed to run CLI '{route.command[0]}': {error}") from error
            stdout = ANSI_ESCAPE_PATTERN.sub("", completed.stdout or "").strip()
            stderr = ANSI_ESCAPE_PATTERN.sub("", completed.stderr or "").strip()
            if completed.returncode != 0:
                detail = (stderr or stdout or f"exit code {completed.returncode}")[:500]
                message = f"CLI '{route.command[0]}' failed (code={completed.returncode}): {detail}"
                if _is_quota_error(detail):
                    raise QuotaExceededError(message)
                raise RuntimeError(message)
            output = stdout or stderr
            if not output:
                raise RuntimeError(f"CLI '{route.command[0]}' returned empty output.")
            if route.output_format == "json_lines_text":
                output = _extract_json_lines_text(output)
            return output
        finally:
            if tmp_dir:
                shutil.rmtree(tmp_dir, ignore_errors=True)

    def stream(self, request, timeout_seconds):
        yield self.complete(request, timeout_seconds)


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
            return {
                "ok": True,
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
            }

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
                        event_type, content = stream_events.get(timeout=STREAM_KEEPALIVE_SECONDS)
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


def main():
    parser = argparse.ArgumentParser(description="OpenAI-compatible agent middleware")
    parser.add_argument("--config", default="config.json")
    arguments = parser.parse_args()

    try:
        config_path, config, generated_token = load_config(arguments.config)
        server = create_server(
            config,
            adapters={
                "junie": JunieAdapter(),
                "kilo": KiloAdapter(),
                "freebuff": FreebuffAdapter(),
                "openai_http": OpenAIHttpAdapter(),
                "cli": GenericCliAdapter(),
            },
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
