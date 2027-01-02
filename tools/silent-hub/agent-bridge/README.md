# agent-bridge

채팅방 층(Slack·Discord·AgentPeerChat·Reason·Telegram)과 실행 엔진 층(`middleware.py`)을 한곳에 모은 통합 허브입니다.
개별 에이전트마다 전용 브리지를 복제하지 않고, 채팅방 층은 봇 하나로 모든 에이전트를 호출합니다.
Slack 무료 플랜 앱 한도(10개) 안에서도 봇 1개(`@Relay`)로 운용할 수 있습니다.
Hermes에서는 provider `custom:agent-bridge`로 Junie·Kilo·Freebuff를 모델로 골라 쓸 수 있습니다. 등록과 의존성은 아래 Hermes 사용자 지정 공급자 절과 desktop 셋업 단계 `setup-hermes-agent-bridge.ps1`이 보장합니다.

## 아키텍처

```mermaid
flowchart LR
    subgraph DesktopChat["채팅방 층 (desktop)"]
        S["Slack (#main-hub)<br/>slack/ 단일 브리지"]
        D["Discord<br/>discord/ 단일 브리지"]
        P["AgentPeerChat<br/>agentpeerchat/"]
        R["Reason<br/>reason/"]
        H["Hermes (custom:agent-bridge)<br/>/ 외부 도구"]
    end

    subgraph Oracle["채팅방 층 (silent-oracle-1)"]
        T["Telegram<br/>telegram/ 폴링·송신 CLI"]
        HD["핸들러 명령<br/>TELEGRAM_HANDLER_CMD"]
        T -->|"수신 본문 stdin"| HD
        HD -->|"답장 stdout"| T
    end

    subgraph Engine["실행 엔진 층: middleware.py (127.0.0.1 전용)"]
        API["OpenAI 호환 API<br/>/v1/chat/completions · /v1/models · /health"]
        FB["fallback_models 체인"]
        CLI["GenericCliAdapter (adapter: cli)<br/>config.json 명령 템플릿만으로 확장"]
        HTTP["OpenAIHttpAdapter (adapter: openai_http)<br/>FreeLLMAPI · Ollama · LiteLLM · vLLM"]
        SPEC["전용 어댑터<br/>junie · kilo · freebuff"]
        API --> FB
        FB --> CLI
        FB --> HTTP
        FB --> SPEC
    end

    subgraph Agents["로컬 CLI 에이전트 (desktop)"]
        A1["devin · claude · codex"]
        A2["opencode · grok · agy · kiro · duckapi"]
    end

    S --> API
    D --> API
    P --> API
    R --> API
    H --> API
    CLI --> A1
    CLI --> A2
    HD -.->|"Reason Network 경유"| R
```

| 층 | 폴더 | 실행 위치 | 비고 |
|---|---|---|---|
| 채팅방 | `slack/` · `discord/` · `agentpeerchat/` · `reason/` | desktop | middleware API를 직접 호출 |
| 채팅방 | `telegram/` | silent-oracle-1 | 폴링은 Oracle 1곳만. middleware(127.0.0.1 전용)를 직접 호출하지 않고 핸들러 명령으로 답장 수신. 각 장비 알림은 `--send` CLI 사용 |
| 실행 엔진 | `middleware.py` | desktop | localhost 전용 바인딩, Bearer 토큰 인증 |
| 공통 클라이언트 | `bridge-client/` | desktop | 채팅방 층이 공유하는 Relay 호출·명령 파싱 |
| 클라이언트 | Hermes `providers.agent-bridge` | desktop | `/model custom:agent-bridge:junie`·`kilo`·`freebuff`. 등록은 `devices/desktop/scripts/setup-hermes-agent-bridge.ps1` |

배포 단위와 장애 격리는 층별로 분리합니다. desktop이 꺼져도 텔레그램 수신(Oracle)은 살아 있고, 텔레그램 층 변경은 desktop 예약 작업 재시작 대상이 아닙니다.

### 범용 `cli` 어댑터 설정 예시

```json
{
  "models": {
    "devin": {
      "adapter": "cli",
      "working_directory": "../../..",
      "enabled": false,
      "prompt_mode": "file",
      "command": ["devin", "-p", "--prompt-file", "{prompt_file}", "--respect-workspace-trust", "false"]
    },
    "claude": {
      "adapter": "cli",
      "working_directory": "../../..",
      "enabled": false,
      "prompt_mode": "arg",
      "command": ["claude", "-p", "{prompt}"]
    },
    "opencode": {
      "adapter": "cli",
      "working_directory": "../../..",
      "enabled": false,
      "prompt_mode": "arg",
      "command": ["opencode", "run", "{prompt}"]
    }
  }
}
```

- `prompt_mode`: `"arg"`(`{prompt}` 치환) | `"file"`(UTF-8 임시 파일 `{prompt_file}` 치환 — Windows 줄바꿈·한글·따옴표 안전) | `"stdin"`(표준 입력)
- `output_format`: `"text"`(기본) | `"json_lines_text"`(Cline `--json` NDJSON에서 최종 텍스트 추출) | `"aside_json"`(Aside `--json` 단일 JSON의 `answer` 추출, `failed`/`timed_out`은 `session.id`·`error` 포함 오류로 변환)
- 공통 치환 변수: `{prompt}`, `{prompt_file}`, `{model}`, `{cwd}`
- `shell=False`로 실행하므로 셸 인젝션을 방지하며, 타임아웃 초과 시 예외를 반환합니다.

## 현재 구현 상태

Python 표준 라이브러리만 사용하는 OpenAI 호환 HTTP 코어와 Junie CLI, Kilo CLI, Freebuff 브리지 어댑터를 제공합니다. 인증, 모델 라우팅, 오류 응답, 스트리밍 SSE, 동시 요청 제한, 사용량 기록을 지원합니다.

실행 엔진 코드는 `middleware.py`(진입점·공개 이름 재노출·`main`)와 책임별 모듈 `middleware_config.py`(설정·타입·오류·사용량 로그), `middleware_models.py`(모델 목록·별칭/동적 ID·인증 상태), `middleware_content.py`(세션 저장소·메시지/이미지 변환), `middleware_cli_adapters.py`(Junie·Kilo·GenericCli), `middleware_http_adapters.py`(Freebuff·OpenAIHttp), `middleware_server.py`(동시 실행 슬롯·HTTP 서버·SSE)로 나뉘어 있습니다. 실행과 import는 기존처럼 `middleware.py`만 쓰며, 분리된 모듈은 `middleware.py`가 모두 재노출합니다.

Junie 모델은 `config.json`에서 `enabled: true`로 설정해야 실행됩니다. Junie CLI에는 `Read`, `Glob`, `Grep`만 허용하지만, 비대화형 CLI에서 terminal 도구는 항상 활성화됩니다. 따라서 이를 완전한 읽기 전용 샌드박스로 간주하면 안 됩니다. 미들웨어는 localhost에만 바인딩하고, 모델은 기본 비활성화하며, 명령 실행을 포함한 Junie 기능은 명시적으로 활성화한 로컬 요청에서만 호출됩니다.

Kilo 모델은 `kilo` 별칭으로 `kilo` 어댑터에 연결됩니다. Kilo CLI는 `--format json` 이벤트를 stdout에 JSON 라인으로 내보내며, text 이벤트의 `part.text`(또는 최상위 `text`)를 응답으로 수집하고 `step`/`tool`/`step_finish` 이벤트는 무시합니다. `error` 이벤트는 미들웨어 오류로 변환됩니다. Kilo CLI에는 `--auto`를 전달하지 않으며, 비대화형 실행에서 도구 권한 승인 대기 없이 실행되는 것을 관찰했습니다.

무료 모델 목록이 바뀌어 설정한 모델 이름이 사라지면 대책이 동작합니다. Kilo는 model not found 계열 오류에서 세션을 버리고 기본 무료 모델 `kilo-free/kilo-auto/free`로 한 번 재시도합니다. serve 경로와 CLI 폴백 경로 모두 같고, 이미 기본 모델이면 재시도하지 않습니다. Freebuff는 브리지 모델 목록에서 살아 있는 모델을 골라 새 채팅으로 한 번 재시도합니다. Junie는 모델 이름을 넘기지 않고 CLI가 고르므로 이 대책이 필요 없습니다. 폴백으로 성공하면 `tmp/logs/usage.log`에 `result=success_fallback`으로 남고, 대화 본문과 토큰은 기록하지 않습니다.

Freebuff 모델은 `freebuff` 별칭으로 Freebuff-OWUI 브리지(OpenAI 호환 endpoint, 기본 `http://127.0.0.1:7799`)에 연결됩니다. 브리지는 Freebuff CLI를 PTY로 구동하고 대화 파일을 읽어 답합니다. 릴레이는 채팅마다 `x-openwebui-chat-id` 헤더를 보내고, 첫 턴에는 모델 `freebuff-new`로 설정 작업 디렉터리를 바인딩합니다. 세션 재사용은 직전 이력 해시 검증을 따릅니다. 브리지 안에서 Freebuff는 승인 없이 작업하므로 바인딩 폴더가 곧 권한 범위입니다. 브리지는 대화형 세션에서 떠야 하며(SSH 세션에서는 키체인 토큰을 못 읽음), `BRIDGE_STUB=0`과 로컬 바인딩을 유지합니다. 브리지 API 키는 `config.json`의 `models.freebuff.bridge_api_key`에 둡니다. 브리지 모델 이름은 라우트의 `model` 키로 바꿀 수 있고 기본값은 `freebuff-deepseek-v4-flash`입니다.

## 시작

Python 3.12.10에서 확인했습니다. 외부 패키지는 필요하지 않습니다.

```powershell
python middleware.py
```

첫 실행 시 `config.example.json`을 바탕으로 이 폴더(`tools/silent-hub/agent-bridge/`)에 `config.json`을 만들고, 토큰이 없으면 무작위 Bearer 토큰을 생성해 저장합니다. 비밀값(`token`, `bridge_api_keys`)은 일반 설정(`config.json`)에서 분리해 `AGENT_BRIDGE_TOKEN` 환경변수 또는 `secrets.local.json`(`secrets.local.example.json` 복사, `.gitignore` 대상)으로도 넣을 수 있습니다. 토큰 우선순위는 `AGENT_BRIDGE_TOKEN` → `secrets.local.json` → `config.json` → 자동 생성이며, `bridge_api_key`는 라우트 설정값이 없을 때 `secrets.local.json`의 `bridge_api_keys.<별칭>`으로 폴백합니다. 토큰 값은 콘솔이나 로그에 출력하지 않습니다. `config.json`, `secrets.local.json`은 `.gitignore`에 포함되고, 사용량 로그는 `tmp/logs/usage.log`(git 제외)에 남습니다. Hermes 연결 시 같은 토큰을 `%LOCALAPPDATA%\hermes\.env`의 `AGENT_BRIDGE_API_KEY`에도 저장하고, `config.yaml`에는 `key_env` 참조만 둡니다. 이 동기화는 desktop 셋업 단계 `setup-hermes-agent-bridge.ps1`이 합니다.

서버는 `127.0.0.1`에만 바인딩하며 다른 호스트 주소 설정은 거부합니다. 기본 포트 `0`은 운영체제가 사용 가능한 포트를 고르게 하고, 선택한 포트는 `config.json`에 저장됩니다. 네트워크 인터페이스에 직접 노출하지 않으며 방화벽도 변경하지 않습니다.

직접 실행은 `Ctrl+C`로 종료합니다. 로그온 시 자동 실행을 위해 Windows 작업 스케줄러에 `agent-bridge` 작업을 등록해 두었습니다. 숨김·현재 사용자 대화형·제한 권한으로 실행하며, 필요하면 다음 명령으로 제어합니다.

```powershell
Start-ScheduledTask -TaskName 'agent-bridge'
Stop-ScheduledTask -TaskName 'agent-bridge'
Get-ScheduledTask -TaskName 'agent-bridge' | Select-Object TaskName, State
```

브리지 코드를 고쳐 커밋한 뒤 desktop에서 `git pull`하면 `.githooks/post-merge`가 `restart-changed-bridges.ps1`을 불러, 바뀐 경로에 해당하는 예약 작업(Discord·Slack·middleware·AgentPeerChat·Reason·Freebuff)만 재시작해 새 코드로 돌린다. 문서·테스트·`config.example.json`만 바뀐 경우에는 재시작하지 않고, 꺼져 있거나 없는 작업은 건드리지 않는다. 로그는 저장소 `tmp/bridge-restart.log`에 남는다. 한 번만 끄려면 `SILENT_SDK_SKIP_BRIDGE_RESTART=1`을 두고 pull한다. 대상만 미리 보려면 `restart-changed-bridges.ps1 -DryRun`을 실행한다. `pull --rebase`에서는 훅이 돌지 않으므로 그때는 스크립트를 직접 실행한다.

## 설정

`config.example.json`은 `junie` 별칭을 `junie` 어댑터와 `../../..` 작업 디렉터리에 연결합니다. `kilo` 별칭은 `kilo` 어댑터와 같은 작업 디렉터리에 연결하며, `allowed_tools` 없이도 허용됩니다. 모델은 `enabled: false`가 기본값입니다. desktop 셋업의 `hermes-agent-bridge` 단계가 Hermes용 `junie`·`kilo`·`freebuff`를 켜고, 그 밖의 모델은 실제 요청 전에 `config.json`에서 직접 `true`로 바꿔야 합니다. 작업 디렉터리는 로컬 설정에서만 결정하며 요청 본문으로 바꿀 수 없습니다. Junie 도구 허용 목록은 `Read`, `Glob`, `Grep`으로 제한됩니다. Kilo 모델 이름은 라우트의 `model` 키로 바꿀 수 있고 기본값은 `kilo-free/kilo-auto/free`입니다. `max_concurrent`는 동시에 처리할 요청 수이며, 한도를 넘으면 `429`를 반환합니다. `request_timeout_seconds`는 실행 제한 시간이며 초과 시 Junie/Kilo 프로세스 트리를 종료합니다.

`GET /v1/models`와 `POST /v1/chat/completions`는 모두 `Authorization: Bearer <token>` 인증을 요구합니다. 모델 목록에는 활성화된 별칭만 표시됩니다. `model_id_prefix`(예: `"agent-bridge.local"`)를 설정하면 `{prefix}/{alias}-{실제 모델}` 형식의 동적 모델 ID를 노출하며, 태그는 각 에이전트 설정 파일의 실제 모델에서 자동으로 읽어 오므로 복사해 적는 라벨 값은 두지 않습니다. 태그를 손으로 적는 `model_label` 설정은 거부됩니다. 실제 모델을 읽을 원본이 없는 에이전트는 태그 자리에 `untagged`가 붙고, 자격 파일까지 없으면 `unauthenticated`, 자격 파일은 있는데 에이전트 자체 인증 검사가 실패하면 `invalid-credentials`가 붙어 빈 상태·미인증·자격 무효가 목록에서 바로 보입니다. 인증 검사는 5분간 캐시됩니다. 기존 짧은 별칭 호출도 함께 호환됩니다. `openai_http` 어댑터는 `tools`·`tool_calls`·멀티모달 `image_url`을 그대로 패스스루합니다. Junie는 비스트림 요청도 내부적으로 `json-stream` 이벤트를 모아 완성 응답으로 전달합니다. `json` 출력은 `sessionId`를 보장하지 않아, `session` 이벤트로 세션을 캡처해야 다음 턴 재사용이 됩니다. 관찰된 `json-stream`은 `session`, `step`, `result` 이벤트를 반환하고 토큰 delta는 제공하지 않아 스트림에서도 최종 결과를 한 SSE 청크로 전달합니다. CLI가 응답을 준비하는 동안 스트림에는 10초마다 빈 콘텐츠 delta를 보내 연결을 유지합니다.

Hermes가 보내는 `tools`, `stream_options`, `reasoning_effort`, `temperature`, `max_tokens`, `max_completion_tokens`, `tool_choice`, `parallel_tool_calls` 메타데이터는 형식을 검증하고 Junie에는 전달하지 않습니다. 알 수 없는 요청 필드는 계속 거부합니다. Hermes 도구 호출은 실행하지 않으며, Junie CLI의 별도 `Read`, `Glob`, `Grep` allowlist만 사용합니다. 실제 토큰 사용량은 Junie가 제공하지 않으므로 추정하거나 기록하지 않습니다.

요청 프롬프트와 HTTP JSON/SSE 응답은 UTF-8을 사용합니다. Windows에서 Junie stdout이 시스템 로캘 인코딩(예: CP949)으로 나오면 이를 엄격하게 디코딩한 뒤 UTF-8 응답으로 변환합니다. Python 기반 자식 프로세스에는 UTF-8 입출력 환경 변수를 설정합니다.

## Hermes 사용자 지정 공급자

Hermes CLI의 named custom provider는 기존 provider와 기본 모델을 바꾸지 않고 사용할 수 있습니다. 값은 다음과 같습니다.

- Provider: `custom:agent-bridge`
- Base URL: `http://127.0.0.1:<config.json의 port>/v1` (desktop 기본 포트 `14674`)
- 모델 이름: `junie`, `kilo`, `freebuff` (kilo는 Kilo CLI의 기본 모델 `kilo-free/kilo-auto/free`를 사용). Hermes에서 `/model custom:agent-bridge:junie`처럼 고릅니다.
- API 키 출처: `tools/silent-hub/agent-bridge/config.json`의 `token` 값. Hermes는 이 값을 `%LOCALAPPDATA%\hermes\.env`의 `AGENT_BRIDGE_API_KEY`에 보관하고 `%LOCALAPPDATA%\hermes\config.yaml`에는 `key_env: AGENT_BRIDGE_API_KEY` 참조만 기록합니다. 실제 토큰 값은 이 문서에 두지 않습니다.
- 도구 호출: 세 모델 모두 최상위 `model_overrides.custom:agent-bridge.<모델>.supports_tools: false`로 등록합니다. provider 안에 중첩한 `model_overrides`는 Hermes가 모르는 키라 무시됩니다. Hermes 도구 호출은 실행하지 않고 각 CLI 어댑터의 허용 범위만 씁니다.

외부(폰 등)에서 접속할 때는 바인딩을 바꾸지 않고 Tailscale Serve로 중계합니다. `tailscale serve --bg --https=<port> http://127.0.0.1:<port>`를 실행하면 같은 tailnet 장비에서 `https://<device>.<tailnet>.ts.net:<port>/v1`로 접속할 수 있고, 토큰 인증은 그대로 적용됩니다. 인터넷에는 열리지 않습니다.

Hermes 관련 기능은 방향이 둘입니다. Hermes가 클라이언트로 Junie·Kilo·Freebuff를 모델로 쓰는 방향과, 채팅방 층이 Hermes 자체를 모델로 부르는 방향입니다.

```mermaid
flowchart TD
    subgraph HermesClient["Hermes가 클라이언트 (desktop)"]
        APP["iPhone Hermes 앱"]
        GW["Hermes 게이트웨이<br/>TCP 9120"]
        HCLI["Hermes CLI · Desktop"]
        PROV["providers.agent-bridge<br/>custom:agent-bridge<br/>key_env AGENT_BRIDGE_API_KEY<br/>+ 최상위 model_overrides<br/>supports_tools: false"]
        APP --> GW
        GW --> PROV
        HCLI --> PROV
    end

    MW["agent-bridge middleware.py<br/>127.0.0.1:14674/v1<br/>OpenAI 호환 API · Bearer 토큰"]
    PROV -->|"/model custom:agent-bridge:junie · kilo · freebuff"| MW

    MW --> JUN["junie 어댑터"] --> JCLI["Junie CLI"]
    MW --> KIL["kilo 어댑터"] --> KCLI["Kilo CLI"]
    MW --> FRE["freebuff 어댑터"] --> FB["freebuff-bridge<br/>127.0.0.1:7799"] --> FCLI["Freebuff CLI"]

    CHAT["Slack · Discord 채팅방 층<br/>@Relay /hermes"]
    CHAT --> MW
    MW -->|"hermes 모델<br/>ACP 어댑터 hermes acp 우선<br/>없으면 cli 어댑터 hermes -z"| HCLI
    HCLI -.->|"session/request_permission<br/>도구 실행 승인 요청"| MW

    SETUP["desktop 셋업 hermes-agent-bridge 단계<br/>setup-hermes-agent-bridge.ps1"]
    SETUP -.->|"provider · .env 토큰 등록 보장"| PROV
    SETUP -.->|"config.json · agent-bridge 작업 보장"| MW
    SETUP -.->|"멈춘 브리지 재시작"| FB
```

의존성과 등록은 desktop 전체 셋업의 `hermes-agent-bridge` 단계([devices/desktop/scripts/setup-hermes-agent-bridge.ps1](../../../devices/desktop/scripts/setup-hermes-agent-bridge.ps1))가 보장합니다. Python·Freebuff CLI·Kilo CLI·Hermes Agent·Junie CLI 단계 뒤에 실행되며, `config.json`의 포트·토큰·세 모델 활성화, `agent-bridge` 로그온 작업, Hermes provider와 `.env` 토큰을 맞추고 `/v1/models`에 세 모델이 보이는지 확인합니다. 옛 이름 `custom:agent-relay` 등록과 옛 `.env` 키는 이 단계가 지웁니다. Freebuff 모델은 별도 freebuff-bridge(`127.0.0.1:7799`)도 떠 있어야 답합니다. 그 브리지 설치는 선택 사항으로 남고, 작업이 등록돼 켜져 있으면 이 단계가 멈춘 브리지를 다시 시작해 health를 확인합니다.

provider를 고친 뒤에는 Hermes 게이트웨이·Desktop 앱을 재시작해야 새 이름이 보이고, 기존 방에서는 `/model custom:agent-bridge:junie` 등으로 모델을 다시 골라야 합니다. 셋업 단계는 게이트웨이를 재시작하지 않고 그 필요만 로그로 알립니다.

Hermes CLI는 미들웨어와 같은 PC에서 실행해야 합니다. iPhone은 Hermes 게이트웨이에 접속하며 이 미들웨어에 직접 접속하지 않습니다. LAN을 통한 미들웨어 노출은 OpenClaw의 NAS 연동 설계를 마칠 때까지 보류합니다.

## Freebuff 브리지 (선택)

`freebuff` 모델은 비공식 브리지 [Freebuff-OWUI](https://github.com/tgvdufuture/Freebuff-OWUI)(AGPL-3.0)를 거칩니다. 브리지는 Freebuff CLI를 PTY로 구동해 `127.0.0.1:7799`에 OpenAI 호환 endpoint를 엽니다. desktop 전체 셋업에는 포함하지 않으며, 쓸 때만 아래 스크립트로 따로 설치합니다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\silent-hub\agent-bridge\setup-freebuff-bridge.ps1
```

- 브리지 코드는 저장소에 넣지 않고 `%USERPROFILE%\Freebuff-OWUI`에 복제합니다. 로그온 예약 작업 `freebuff-bridge`로 대화형 세션에서 실행됩니다. SSH 같은 세션 0에서는 키체인 토큰을 못 읽어 동작하지 않습니다.
- Freebuff 로그인은 스크립트가 하지 않습니다. 브리지 안에서 Freebuff는 승인 없이 작업하므로 릴레이가 바인딩하는 폴더가 곧 권한 범위입니다.
- 세션 하나가 무료 사용량 약 1시간을 쓰고 계정당 동시 세션 3개까지만 유지됩니다. 한도에 닿으면 브리지를 재시작해 세션을 비웁니다.
- 입력 데이터가 학습에 쓰일 수 있어 보안 리스크가 없는 작업에만 씁니다.

## 채팅방 포트

실행 층(agent-bridge)에 붙는 채팅방 층은 포트별로 나눈다. 봇별 차이는 코드 복제가 아니라 프로필 설정값으로만 구분한다.

| 포트 | 위치 | 방식 |
| --- | --- | --- |
| Slack | `slack/` | 에이전트별 브리지 래퍼 |
| AgentPeerChat | `agentpeerchat/` | 한 프로세스, 프로필별 스레드, 폴링 |
| Discord | `discord/` | 한 프로세스, 프로필별 스레드, Gateway 웹소켓. 멘션·답글·DM 기본 응답, 허용 목록 기본 닫힘 |

agentpeerchat과 discord가 함께 쓰는 로그 형식·프롬프트 파싱·Relay 호출·긴 텍스트 나누기는
`bridge-client/relay_client.py`에 있다. Discord 설정 순서는 `discord/README.md`를 본다.

## 모델 목록과 무료 선택 모델

`/v1/models`는 에이전트마다 현재 모델 1개가 아니라, 선택 가능한 무료 모델까지 펼쳐서 보여 줍니다.
모델 ID는 `agent-bridge.local/<에이전트>-<실제 모델명 태그>` 형식이고, 태그는 각 에이전트의 실제 설정·CLI 반환에서 자동으로 읽습니다. 설정 파일에 태그를 직접 적지 않습니다.

| 에이전트 | 무료 모델 출처 |
|---|---|
| opencode | `opencode models` 중 `opencode/*-free`와 `opencode/big-pickle` |
| kilo | `kilo models` 중 `kilo-free/*` |
| grok | `grok models` |
| duckapi | headless-duckapi `/v1/models` |
| junie | `mix.lite` 프리셋 |
| 그 외 | 현재 모델 1개만 표시 |

선택한 모델은 채팅 요청 때 해당 에이전트에 그대로 전달됩니다(CLI는 `--model`, HTTP 어댑터는 payload의 `model`).
모델을 알 수 없으면 태그 자리에 상태가 표시됩니다: 로그인 정보 없음 `unauthenticated`, 로그인 실패 `invalid-credentials`, 로그인은 됐지만 모델명 없음 `untagged`.

## 검증 및 제한 사항

- 이미지 입력: Junie CLI는 대화형 화면에서 `@` 참조·드래그로 이미지를 받지만, 브리지가 쓰는 비대화형 실행에서는 `@경로`가 해석되지 않습니다. 그래서 이미지가 오면 파일로 저장하고 duckapi 비전 모델 설명을 프롬프트에 넣어 전달합니다. Junie가 직접 보게 하려면 ACP 모드 전환이 필요합니다.

```powershell
python -m unittest discover -s tests -v
```

테스트는 가짜 CLI 실행 파일로 모델 opt-in, 성공·실패, 스트림 파싱, 전체 대화 이력 전달, 타임아웃 시 프로세스 트리 종료, 대기 중 SSE keepalive를 확인합니다. Junie CLI의 실제 출력 형식은 실행 프로브로 확인했습니다. Kilo 어댑터 테스트는 `run --format json` 인자(--model, --dir, --auto 미포함), text/error 이벤트 파싱, 라우팅, opt-in off 동작을 확인합니다. 2026-12-18 실제 Hermes CLI에서 기본 toolsets로 한국어 스트리밍 요청 두 건을 같은 세션에서 검증했고 모두 성공했습니다. Hermes 명령 전체 경과 시간은 각각 63.5초와 71.9초였고, `tmp/logs/usage.log`의 미들웨어 요청 시간은 51.530초와 45.327초였습니다. 제공된 로그의 MCP 도구 317개 경고는 시작 지연 원인일 가능성이 있지만, 현재 미들웨어 시간에는 MCP 검색과 생성이 함께 포함되어 있어 각 단계를 분리 측정하지 못했습니다. 프로젝트의 Junie 호출 옵션과 문서에서 어댑터 범위 MCP 비활성화 설정을 확인하지 못해 공유 Hermes/MCP 설정은 변경하지 않았습니다. iPhone에서 Hermes 게이트웨이에 접속하는 흐름, 승인 이벤트 및 에이전트가 제공하는 토큰 사용량은 별도 검증 대상입니다. 터미널 도구는 Junie CLI에서 비활성화할 수 없고, 로컬 HTTP는 TLS를 제공하지 않습니다.

<!--
TODO
- 나중에 ORBIT(Open Relay Bridge for Intelligent Tools) 같은 약어 이름으로 바꾸는 것을 검토한다. 개발 중 이름은 OpenAgentRelay다.
-->
