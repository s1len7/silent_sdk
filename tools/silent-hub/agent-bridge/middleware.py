"""agent-bridge OpenAI 호환 middleware 진입점(facade).

기존 단일 middleware.py를 책임별 모듈로 나눴다. 이 파일은 예전처럼
`import middleware` 또는 `python middleware.py`로 쓰는 공개 진입점이며,
나눠진 모듈의 모든 이름을 그대로 재노출한다.

- middleware_config.py        설정·비밀값 로딩, 타입, 오류, 사용량 로그
- middleware_models.py        모델 목록·별칭/동적 모델 ID 해석, 인증 상태 점검
- middleware_content.py       세션 저장소, 메시지·이미지 텍스트 변환
- middleware_cli_adapters.py  Junie·Kilo·GenericCli 서브프로세스 어댑터
- middleware_http_adapters.py Freebuff·OpenAIHttp HTTP 브리지 어댑터
- middleware_server.py        동시 실행 슬롯, HTTP 서버·라우팅·SSE 스트리밍
"""

import argparse
import dataclasses
import subprocess  # noqa: F401  테스트가 middleware.subprocess로 patch한다
import sys
import urllib.error  # noqa: F401
import urllib.parse  # noqa: F401
import urllib.request  # noqa: F401  테스트가 middleware.urllib.request로 patch한다
from pathlib import Path  # noqa: F401  테스트가 middleware.Path로 patch한다

from middleware_cli_adapters import (
    ANSI_ESCAPE_PATTERN,
    JUNIE_BOILERPLATE_REPORT_PATTERN,
    JUNIE_REPORT_EXCLUSION_PATTERN,
    JUNIE_REPORT_REQUEST_PATTERN,
    KILO_DEFAULT_MODEL,
    GenericCliAdapter,
    JunieAdapter,
    KiloAdapter,
    _SUBMISSION_META_PREFIX,
    _extract_aside_json_text,
    _extract_json_lines_text,
    _format_cli_prompt,
    _kill_process_tree,
    _strip_submission_meta,
)
from middleware_config import (
    ALLOWED_MESSAGE_ROLES,
    ALLOWED_REQUEST_FIELDS,
    FREEBUFF_DEFAULT_MODEL,
    JUNIE_ALLOWED_TOOLS,
    JUNIE_READ_ONLY_TOOLS,
    MAX_REQUEST_BYTES,
    MODEL_MISSING_PATTERN,
    MODEL_NAME_PATTERN,
    PASSTHROUGH_REQUEST_FIELDS,
    PROJECT_ROOT,
    QUOTA_PATTERN,
    REQUESTED_MODEL_PATTERN,
    STREAM_KEEPALIVE_SECONDS,
    AppConfig,
    ChatRequest,
    FallbackTracker,
    ModelRoute,
    QuotaExceededError,
    RequestFailure,
    UsageLogger,
    _console_print,
    _error_payload,
    _is_model_missing_error,
    _is_quota_error,
    _json_bytes,
    _load_local_secrets,
    _make_config,
    expand_path,
    facade_attribute,
    load_config,
    save_config,
)
from middleware_content import (
    SessionStore,
    _cleanup_old_images,
    _content_text,
    _describe_image,
    _find_session_id,
    _image_part_text,
    _latest_user_text,
)
from middleware_http_adapters import FreebuffAdapter, OpenAIHttpAdapter
from middleware_models import (
    _AUTH_VERIFY_CACHE,
    _AUTH_VERIFY_TTL_SECONDS,
    _MODEL_SOURCE_CACHE,
    _SELECTABLE_CACHE,
    _SELECTABLE_TTL_SECONDS,
    _actual_model,
    _authenticated,
    _cached_model,
    _json_model,
    _model_response,
    _regex_model,
    _route_kind,
    _selectable_free_models,
    _tag_from_model,
    _verify_credentials,
    format_model_id,
    format_model_ids,
    resolve_model_alias,
    resolve_model_request,
)
from middleware_server import DynamicSlots, _SlotLease, create_server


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
