"""agent-bridge middleware 공통 설정·타입·오류·사용량 로그.

기존 middleware.py에서 분리한 모듈이다. 공개 진입점은 middleware.py이며
외부 호출자와 테스트는 계속 middleware.py만 import한다.
"""

import dataclasses
import json
import os
import re
import secrets
import sys
import threading
from pathlib import Path

# 공통 로그 라이브러리 정본(tools/silent-log)을 불러온다
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "silent-log"))
import silent_log  # noqa: E402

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
REPO_ROOT = PROJECT_ROOT.parents[2]
DEFAULT_USAGE_LOG = "../../../tmp/logs/usage.log"
LEGACY_USAGE_LOG = "usage.log"

# Freebuff 어댑터가 라우트에 모델이 없을 때 쓰는 기본 모델
FREEBUFF_DEFAULT_MODEL = "freebuff-deepseek-v4-flash"


def facade_attribute(name, default):
    """middleware facade에 monkeypatch된 속성을 호출 시점에 읽는다.

    테스트가 middleware._verify_credentials처럼 공개 facade 모듈의 속성을
    patch하므로, patch 대상이 되는 훅은 facade에서 먼저 찾고 없으면 이
    모듈의 기본값을 쓴다. middleware.py를 스크립트(__main__)로 직접
    실행할 때는 facade가 없으므로 기본값을 그대로 쓴다.
    """
    facade = sys.modules.get("middleware")
    if facade is not None:
        return getattr(facade, name, default)
    return default


def expand_path(value: str) -> str:
    expanded = re.sub(
        r"%([A-Za-z_][A-Za-z0-9_]*)%",
        lambda m: os.environ.get(m.group(1), m.group(0)),
        value,
    )
    return os.path.expandvars(os.path.expanduser(expanded))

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
    usage_log: str = DEFAULT_USAGE_LOG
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
                self.path.parent.mkdir(parents=True, exist_ok=True)
                silent_log.rotate_if_needed(self.path)
                with self.path.open("a", encoding="utf-8", newline="\n") as log_file:
                    log_file.write(line)
        except OSError:
            _console_print("Usage log write failed.", sys.stderr)


def _console_print(message, stream):
    if stream is not None:
        print(message, file=stream)


def _usage_log_path(value):
    """Resolve usage_log inside the project or the repo tmp/logs directory.

    Old generated configs still say "usage.log", which used to land next to the
    source files; map that legacy default to tmp/logs/usage.log.
    """
    if value == LEGACY_USAGE_LOG:
        value = DEFAULT_USAGE_LOG
    candidate = (PROJECT_ROOT / value).resolve()
    for root in (PROJECT_ROOT, REPO_ROOT / "tmp" / "logs"):
        try:
            candidate.relative_to(root)
            return candidate
        except ValueError:
            continue
    raise ValueError("Usage log must stay inside the project directory or tmp/logs.")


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
            if output_format not in {"text", "json_lines_text", "aside_json"}:
                raise ValueError("The cli adapter output_format must be 'text', 'json_lines_text', or 'aside_json'.")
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

    usage_log = raw.get("usage_log", DEFAULT_USAGE_LOG)
    if not isinstance(usage_log, str) or not usage_log:
        raise ValueError("usage_log must be a project-relative path.")
    usage_path = _usage_log_path(usage_log)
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
