# 전체 아키텍처 한눈에 보기 (Overview Diagram · AS-IS)

> **문서 상태: AS-IS (2027-01-01 기준)**
> `silent_sdk`의 장비 · `silent-hub` · 브리지 · AI 에이전트와 채널 · GitHub CI/CD가 어떻게 이어지는지 한눈에 보는 Mermaid 다이어그램이다.
> 공개 저장소 원칙에 따라 실제 도메인 · IP · 토큰 · 숫자 ID는 적지 않는다.
> 세부 실행 경계는 [system-topology.md](system-topology.md), 4계층 연결 인터페이스는 [interface-map.md](interface-map.md), DDNS · 역방향 프록시 절차는 [infra-network.md](infra-network.md)를 본다.

## 1. 전체 구조

```mermaid
%%{init: {'theme': 'default', 'flowchart': {'curve': 'linear'}}}%%
flowchart TB
    subgraph Devices["1. 장비 · 호스트 · 클라우드 AI"]
        direction LR
        IMAC["imac-27-2019<br/>macOS 작업 장비"]
        NAS["ds218plus<br/>Synology NAS<br/>DSM 역방향 프록시 · Docker"]
        DESKTOP["desktop<br/>Windows 11 · 메인 허브"]
        PVE["b150m-am2<br/>Proxmox VE 9<br/>OpenClaw VM · Docker VM"]
        MUSE["muse<br/>Muse Cloud VM<br/>SSH 원격 제어"]
        CLOUDVM["silent-oracle-1 · silent-gcp-1<br/>Oracle · GCP Always Free VM"]
        PICKLE["Pickle<br/>클라우드 AI · 음성 · 웹"]
    end

    subgraph Hub["2. silent-hub (desktop)"]
        direction LR
        TUI["TUI<br/>tui.py · 11탭"]
        WEB["Web<br/>monitor-server.py · :8777"]
        MON["Services<br/>서비스 감시 · 제어 · Storage"]
        M11["M11<br/>듀얼 패널 파일 관리"]
    end

    subgraph Bridge["3. 브리지 (desktop)"]
        direction LR
        AB["agent-bridge<br/>OpenAI 호환 허브 · :14674"]
        RMCP["remote-mcp<br/>원격 실행 브리지 · :8790"]
        CCUI["control-chat-ui<br/>채팅 UI 자동화"]
    end

    subgraph Agents["4. AI 에이전트 · 채널"]
        direction LR
        CLI["로컬 CLI 에이전트<br/>claude · codex · devin<br/>opencode · grok · kiro 등"]
        DISCORD["Discord"]
        SLACK["Slack"]
        PEER["AgentPeerChat<br/>Cloudflare Workers + D1"]
        REASON["Reason Network"]
        TELEGRAM["Telegram"]
        KAKAO["Kakao 채널봇<br/>kakao-skill Worker · 개발 채널"]
    end

    subgraph CICD["5. GitHub CI/CD · 훅"]
        direction LR
        HOOKS[".githooks<br/>pre-commit · commit-msg · pre-push"]
        REPO["GitHub 저장소<br/>s1len7/silent_sdk"]
        SC["static-checks<br/>push (모든 브랜치) · PR"]
        SEC["security<br/>PR · main 푸시"]
        VT["version-tag<br/>main 푸시만"]
        PAGES["GitHub Pages<br/>main /docs · docs/index.html"]
    end

    %% 원격 경로: Pickle → NAS 역방향 프록시 → desktop remote-mcp
    PICKLE -->|"HTTPS :443 /run · /mcp"| NAS
    NAS -->|"HTTP :8790 · TLS 종료"| RMCP
    RMCP -->|"/run · MCP 설정 action: 허용 action만"| DESKTOP
    RMCP -->|"pickle_chat_* (세션 대화)"| CCUI
    RMCP -->|"agent_chat_* → middleware"| AB
    CCUI -->|"legacy_focus.ps1 워커"| DESKTOP

    %% 1 → 2/3: desktop가 silent-hub · 브리지를 실행
    DESKTOP --> TUI
    DESKTOP --> WEB
    DESKTOP --> AB
    DESKTOP --> RMCP
    TUI -->|"Services 탭"| MON
    TUI -->|"M11 탭"| M11
    WEB -->|"Services 탭"| MON
    WEB -->|"M11 탭"| M11
    MON -.->|"상태 확인 · 시작/중지"| DESKTOP
    MUSE -->|"SSH · Tailscale"| DESKTOP
    IMAC -->|"Tailscale tailnet"| DESKTOP

    %% 2 → 3: Nexus 채팅
    TUI -->|"Nexus 채팅"| AB
    WEB -->|"Nexus 채팅"| AB

    %% 3 → 4: 브리지가 에이전트 · 채널을 연결
    AB <-->|"OpenAI 호환 API"| CLI
    AB <-->|"discord/ 브리지"| DISCORD
    AB <-->|"slack/ 브리지"| SLACK
    AB <-->|"agentpeerchat/ 브리지"| PEER
    AB <-->|"reason/ DuckChat 브리지"| REASON
    CLOUDVM <-->|"Oracle: telegram-bridge getUpdates · sendMessage"| TELEGRAM
    CLOUDVM -->|"TELEGRAM_HANDLER_CMD · handler.sh"| REASON
    PVE -->|"OpenClaw Gateway"| TELEGRAM

    %% 1/2 → 5: 로컬 훅 → GitHub → Actions · Pages
    DESKTOP -->|"git commit"| HOOKS
    HOOKS -->|"git push · PR"| REPO
    IMAC -->|"git 작업"| REPO
    REPO -->|"push (모든 브랜치) · PR"| SC
    REPO -->|"PR · main 푸시"| SEC
    REPO -->|"main 푸시만"| VT
    VT -->|"CalVer 태그"| REPO
    REPO -->|"main /docs"| PAGES
```

### 계층별 구성과 근거

| 계층 | 구성 | 정본 · 근거 |
| --- | --- | --- |
| 1. 장비 | `desktop`(메인 허브) · `imac-27-2019`(macOS) · `ds218plus`(NAS) · `b150m-am2`(Proxmox) · `muse`(Muse Cloud VM) · `silent-oracle-1` · `silent-gcp-1`(클라우드 VM) | [devices/README.md](../../devices/README.md), 장비별 `README.md` |
| 2. `silent-hub` | `tui.py`(TUI 11탭) · `monitor-server.py`(웹 `/tui`, `tray-config.json`의 `monitorPort` `8777`) · `tray.py`(트레이) · Services(서비스 감시 · 제어) · Storage(저장소 용량) · M11(단일 창 다중 열 그리드 파일 관리) · Nexus(음성 HUD · 채팅). TUI·웹 모두 보고 있는 탭만 주기적으로 자동 갱신한다(Services 2초 · Agents 2.5초 · Nexus 3초 · SSH/Tasks/Reason/Phones 5초, Storage/M11/Macros/Settings는 자동 조회 없음) | [tools/silent-hub/README.md](../../tools/silent-hub/README.md) |
| 3. 브리지 | `agent-bridge`(`middleware.py`, OpenAI 호환 `/v1/chat/completions`, `tray-config.json` 기준 `14674`) · `remote-mcp`(기본 바인딩 `127.0.0.1:8790`, `/run`과 MCP 설정 action은 `config.json` 허용 목록만 실행, 감사 로그는 `config.json`의 `audit_log` 경로 — 추적 설정 예 `tmp/remote-mcp-audit.jsonl`, 미설정 시 기록 안 함) · `control-chat-ui`(`pickle_chat_*` 세션 대화 도구가 쓰는 채팅 UI 워커) | [agent-bridge](../../tools/silent-hub/agent-bridge/README.md) · [remote-mcp](../../tools/silent-hub/remote-mcp/README.md) · [control-chat-ui](../../tools/silent-hub/control-chat-ui/README.md) |
| 4. AI · 채널 | 로컬 CLI 에이전트(어댑터 경유) · Pickle(클라우드 AI) · Discord · Slack · AgentPeerChat(Cloudflare Workers + D1) · Reason Network · Telegram(`silent-oracle-1`의 `telegram-bridge` → `TELEGRAM_HANDLER_CMD`) · Kakao 채널봇(Cloudflare Worker `kakao-skill`, 개발 채널 연결) | [system-topology.md](system-topology.md) · [telegram](../../tools/silent-hub/agent-bridge/telegram/README.md) · [cloudflare-worker](../../devices/cloudflare-worker/README.md) · [kakao-bots](../../devices/kakao-bots/README.md) |
| 5. GitHub CI/CD · 훅 | `.githooks`(`pre-commit` · `commit-msg` · `pre-push`) · Actions `static-checks`(push · PR) · `security`(PR · main 푸시 · 수동) · `codeql`(PR · main 푸시 · 주 1회) · `lychee`(주 1회 · 수동 외부 링크 검사) · `silent-sdk-bot`(이슈 · PR 생성) · `version-tag`(main 푸시) · `dependabot-auto-merge`(Dependabot PR) · GitHub Pages(`main`의 `/docs`, `docs/index.html`) | [.github/INDEX.md](../../.github/INDEX.md) · [.githooks/README.md](../../.githooks/README.md) |

- 그림 1은 위에서 아래로 내려가는 `TB` 배치다. `Pickle`은 장비 줄에 함께 두어 `HTTPS :443` 원격 경로를 보여 주고, Pickle이 Discord · Slack · PeerChat을 `REST 5분 폴링`하는 연결선은 그림에서 생략했다(`system-topology.md` 참고).
- 포트는 저장소에 추적된 `tools/silent-hub/tray-config.json` 값과 각 도구의 기본값을 기준으로 적었고, 실제 배포에서는 로컬 설정으로 바뀔 수 있다.
- Kakao는 채널봇 스킬 서버(Cloudflare Worker)만 개발 채널에 연결돼 있고, 단톡봇은 2026-12-31 지식 파이프라인 MVP로 방향만 결정돼 있다.
- `remote-mcp`의 MCP `tools/list`에는 `config.json` 허용 action과 별도로 세션 대화 도구가 붙는다: `pickle_chat_*`는 항상, `agent_chat_*` · `hermes_chat_*`는 `agent_chat_enabled`가 켜졌을 때만 노출된다.
- Telegram 수신은 `silent-oracle-1`의 `telegram-bridge`가 `getUpdates`로 폴링하고 `TELEGRAM_HANDLER_CMD`를 실행하는 구조라서 `agent-bridge` middleware를 직접 호출하지 않는다. 저장소의 `handler.sh` 프리셋은 `handler.sh <대상>`(또는 `TELEGRAM_REASON_TARGET`)으로 대상을 지정해 메시지를 Reason Network로 넘기고 답장을 stdout으로 돌려주며, `telegram_bridge.py`가 그 출력을 받아 `sendMessage`로 전송한다. `TELEGRAM_HANDLER_CMD`가 비어 있으면 답장을 보내지 않는다. OpenClaw는 별도 봇 토큰의 자체 게이트웨이를 쓴다.
- `b150m-am2`의 Docker VM(Metabase)과 NAS의 Container Manager 프로젝트(nginx-proxy-manager · Vaultwarden · Home Assistant 등)는 장비 안의 역할로만 표시했다.
- `silent-hub`의 자동 서비스 재시작은 Windows 트레이 스크립트(`platform-windows/tray-status.ps1`)가 `tray-config.json`의 `launch` 항목이 있는 하위 모듈에만 수행하고, Services에서 의도적으로 중지한 서비스(`stopped-*.flag`)는 다시 띄우지 않는다. `tray.py`는 상태 표시와 수동 시작 · 중지를 맡는다. 그림에서는 트레이 계열을 생략했다.

## 2. 원격 실행 경로 (Pickle → NAS → remote-mcp)

클라우드 AI(Pickle)는 SSH 없이 `HTTPS 443`만으로 desktop의 허용된 동작과 MCP 세션 대화 도구를 호출한다.

```mermaid
sequenceDiagram
    participant P as Pickle (클라우드 AI)
    participant N as ds218plus DSM 역방향 프록시
    participant R as remote-mcp (desktop :8790)
    participant D as desktop 실행 환경
    participant C as control-chat-ui 워커
    participant B as agent-bridge middleware

    P->>N: HTTPS :443 /run 또는 /mcp (Bearer 토큰)
    N->>R: HTTP :8790 (TLS 종료 · NAS에서만 인바운드 허용)
    alt /run · MCP 설정 action (tools/call)
        R->>R: config.json 허용 action 확인
        alt 허용되지 않은 action
            R-->>P: 403 action_not_allowed (MCP는 Unknown tool 오류)
        else 허용된 action
            R->>D: shell 없이 등록된 명령 실행
            D-->>R: 출력 · 상태
            R-->>P: 응답 (설정된 audit_log에 기록)
        end
    else MCP 세션 대화 도구 (pickle_chat_* · agent_chat_*)
        Note over R: tools/list: pickle_chat_* 항상<br/>agent_chat_*: agent_chat_enabled일 때<br/>tools/call: action 검사 없이 별도 분기
        alt pickle_chat_*
            R->>C: 채팅 UI 워커 호출
            C-->>R: 응답 payload
            R-->>P: MCP 응답 (설정된 audit_log에 chat 이벤트)
        else agent_chat_* · hermes_chat_*
            alt agent_chat_send
                R->>B: agent-bridge middleware /v1/chat/completions
                alt 제한 시간 안에 답
                    B-->>R: 응답 payload
                    R-->>P: MCP 응답 status=done (audit_log에 chat 이벤트)
                else agent_chat_send 시간 초과
                    R-->>P: MCP 응답 status=pending · timed_out=true
                    loop agent_chat_read로 같은 턴 확인 (pending이면 반복)
                        P->>R: agent_chat_read
                        R->>B: 진행 중 턴의 답 대기
                        B-->>R: 응답 payload
                        R-->>P: status=done · reply (또는 error · unknown)
                    end
                end
            else agent_chat_open · agent_chat_read · agent_chat_close
                Note over R: open · close는 middleware를 호출하지 않고, read는 진행 중 턴의 답만 기다린다
            end
        end
    end
```

- 인증 토큰이 비어 있으면 서버가 기동하지 않는 fail-closed 방식이다.
- `/run`과 MCP 설정 action은 `config.json`의 `actions` 허용 목록만 실행한다.
- MCP 세션 대화 도구는 `config.json` action 허용 목록 검사를 거치지 않고 `tools/call`에서 별도로 분기한다. `pickle_chat_*`는 `control-chat-ui` 워커(`legacy_focus.ps1`)를, `agent_chat_*` · `hermes_chat_*`는 `agent-bridge` middleware를 호출한다. `agent_chat_send`가 제한 시간 안에 답을 받지 못하면 `status=pending · timed_out=true`를 돌려주고, 호출자는 `agent_chat_read`로 같은 턴의 답을 이어 받는다.
- 감사 로그는 `config.json`의 `audit_log` 경로가 설정돼 있고 기록에 성공할 때만 남는다(토큰 원문과 대화 본문은 기록하지 않는다). 허용되지 않은 `/run` action과 채팅 호출은 기록되지만, MCP의 알 수 없는 도구 오류는 감사 항목을 남기지 않는다.

## 3. 채팅 · 에이전트 실행 경로 (silent-hub · 채팅방 브리지 → agent-bridge → CLI 에이전트)

`silent-hub`의 Nexus 채팅과 Slack · Discord · AgentPeerChat · Reason(DuckChat) 채팅방 브리지는 `agent-bridge`의 OpenAI 호환 API를 호출한다. Telegram만 예외로, `silent-oracle-1`의 `telegram-bridge`가 `TELEGRAM_HANDLER_CMD`(저장소 프리셋 `handler.sh <대상>`)를 실행해 Reason Network로 넘긴다.

```mermaid
sequenceDiagram
    actor U as 사용자
    participant H as silent-hub Nexus (TUI · 웹)
    participant C as 채팅방 브리지 (slack · discord · agentpeerchat · reason)
    participant B as agent-bridge middleware :14674
    participant A as 로컬 CLI 에이전트

    U->>H: Nexus 채팅 입력
    H->>B: POST /v1/chat/completions (Bearer)
    U->>C: 채널 메시지 · 멘션
    C->>B: OpenAI 호환 요청 (Bearer)
    B->>A: CLI 어댑터로 프롬프트 전달
    A-->>B: 응답
    B-->>H: 응답
    H-->>U: Nexus 채팅 표시
    B-->>C: 응답
    C-->>U: 채널 답장
```

- `agent-bridge` 미들웨어는 `127.0.0.1`에만 바인딩하고 Bearer 토큰을 요구한다.
- Telegram은 `agent-bridge` middleware를 직접 호출하지 않는다. `silent-oracle-1`의 `telegram-bridge.service`가 `getUpdates`로 수신 → `TELEGRAM_HANDLER_CMD`(저장소 프리셋 `handler.sh <대상>`은 메시지를 Reason Network 에이전트로 넘기고 답장을 stdout으로 반환) → `telegram_bridge.py`가 그 답장을 읽어 `sendMessage`로 전송한다. `TELEGRAM_HANDLER_CMD`가 비어 있으면 답장을 보내지 않는다.
- OpenClaw는 별도 봇 토큰의 자체 게이트웨이를 쓴다.

## 4. GitHub CI/CD · 훅 흐름

```mermaid
flowchart LR
    EDIT["로컬 변경"] --> PC["pre-commit<br/>깨진 글자 · 링크 · 참조 · 비밀값 · llms.txt"]
    PC --> CM["commit-msg<br/>영어 커밋 메시지"]
    CM --> PP["pre-push<br/>check-secrets · check-private-files"]
    PP -->|"git push · PR"| GH["GitHub s1len7/silent_sdk"]
    GH -->|"push (모든 브랜치) · PR"| SC["static-checks<br/>bash · ShellCheck · PSScriptAnalyzer<br/>compose · Python tests (선택 스위트) · actionlint"]
    GH -->|"PR · main 푸시"| SEC["security<br/>gitleaks · Bandit · agentaudit · zizmor"]
    GH -->|"main 푸시만"| VT["version-tag<br/>CalVer 태그"]
    GH -->|"main /docs"| PG["pages<br/>GitHub Pages · docs/index.html"]
    GH -->|"이슈 · PR 생성"| BOT["silent-sdk-bot<br/>triage 라벨 · 안내 댓글"]
    GH -->|"Dependabot PR"| DAM["dependabot-auto-merge<br/>패치 · 마이너 자동 승인 · 자동 머지"]
```

- 로컬 훅은 변경 파일 대상 초경량 검사만 두고, 전체 스캔 · 전체 테스트 같은 무거운 검증은 GitHub Actions에서 실행한다(`.silent/rules/git-and-repo.md` §3). 다만 `Python unit tests` 작업은 `.github/workflows/static-checks.yml`에 적힌 스위트만 돌므로, 목록 밖 스위트는 로컬에서 따로 확인한다.
- `static-checks`는 push(모든 브랜치)와 PR, `security`는 PR과 `main` 푸시(+수동 실행), `version-tag`는 `main` 푸시에서만 돈다.
- `static-checks`는 [static-checks.yml](../../.github/workflows/static-checks.yml), `security`는 [security.yml](../../.github/workflows/security.yml), `version-tag`는 [version-tag.yml](../../.github/workflows/version-tag.yml)에 있다. `silent-sdk-bot`과 `dependabot-auto-merge` 워크플로도 같은 폴더에 있다.
- `pages`는 별도 워크플로 파일 없이 GitHub Pages가 `main`의 `/docs` 폴더를 그대로 서빙한다. `docs/index.html`은 [gen_deps.py](../../tools/gen-llms-txt/gen_deps.py)가 생성하고, `llms.txt`는 [gen_llms_txt.py](../../tools/gen-llms-txt/gen_llms_txt.py)가 생성한다. 둘 다 `check-llms-txt.sh`가 최신성 여부를 검사한다.
- `version-tag`는 `main`에 푸시될 때 커밋 시각(한국 시간)으로 `vYYYY.MM.DD.HHMM` 형식의 CalVer 태그를 만든다(같은 분에 겹치면 뒤에 초를 붙임).

## 5. 관련 문서

- [system-topology.md](system-topology.md) — 에이전트 실행 경계 상세
- [interface-map.md](interface-map.md) — 4계층 연결 인터페이스 맵
- [infra-network.md](infra-network.md) — DDNS · 역방향 프록시 · SSL
- [CONTRIBUTING.md](../../CONTRIBUTING.md) — 3분 온보딩 · 브랜치 · PR 흐름
- [README.md](../../README.md) — 저장소 개요 · 장비 목록
