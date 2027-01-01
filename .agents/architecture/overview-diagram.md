# 전체 아키텍처 한눈에 보기 (Overview Diagram · AS-IS)

> **문서 상태: AS-IS (2027-01-01 기준)**
> `silent_sdk`의 장비 · `silent-hub` · 브리지 · AI 에이전트와 채널 · GitHub CI/CD가 어떻게 이어지는지 한눈에 보는 Mermaid 다이어그램이다.
> 공개 저장소 원칙에 따라 실제 도메인 · IP · 토큰 · 숫자 ID는 적지 않는다.
> 세부 실행 경계는 [system-topology.md](system-topology.md), 4계층 연결 인터페이스는 [interface-map.md](interface-map.md), DDNS · 역방향 프록시 절차는 [infra-network.md](infra-network.md)를 본다.

## 1. 전체 구조

```mermaid
%%{init: {'theme': 'default', 'flowchart': {'curve': 'linear'}}}%%
flowchart LR
    subgraph Devices["1. 장비 · 호스트"]
        DESKTOP["desktop<br/>Windows 11 · 메인 허브"]
        IMAC["imac-27-2019<br/>macOS 작업 장비"]
        NAS["ds218plus<br/>Synology NAS<br/>DSM 역방향 프록시 · Docker"]
        PVE["b150m-am2<br/>Proxmox VE 9<br/>OpenClaw VM · Docker VM"]
        MUSE["muse<br/>Muse Cloud VM<br/>SSH 원격 제어"]
        CLOUDVM["silent-oracle-1 · silent-gcp-1<br/>Oracle · GCP Always Free VM"]
    end

    subgraph Hub["2. silent-hub (desktop)"]
        TUI["TUI<br/>tui.py · 9탭"]
        WEB["Web<br/>monitor-server.py · :8777"]
        MON["TUI Monitor<br/>서비스 감시 · 제어"]
        M11["M11<br/>듀얼 패널 파일 관리"]
    end

    subgraph Bridge["3. 브리지"]
        AB["agent-bridge<br/>OpenAI 호환 허브 · :14674"]
        RMCP["remote-mcp<br/>화이트리스트 원격 실행 · :8790"]
    end

    subgraph Agents["4. AI 에이전트 · 채널"]
        CLI["로컬 CLI 에이전트<br/>claude · codex · devin<br/>opencode · grok · kiro 등"]
        PICKLE["Pickle<br/>클라우드 AI"]
        DISCORD["Discord"]
        SLACK["Slack"]
        TELEGRAM["Telegram"]
        PEER["AgentPeerChat<br/>Cloudflare Workers + D1"]
        KAKAO["Kakao 채널봇<br/>kakao-skill Worker · 개발 채널"]
    end

    subgraph CICD["5. GitHub CI/CD · 훅"]
        HOOKS[".githooks<br/>pre-commit · commit-msg · pre-push"]
        REPO["GitHub 저장소<br/>s1len7/silent_sdk"]
        WF["Actions<br/>static-checks · security · version-tag"]
        PAGES["GitHub Pages<br/>main /docs · docs/index.html"]
    end

    %% 1 → 2: desktop가 silent-hub를 실행
    DESKTOP --> TUI
    DESKTOP --> WEB
    TUI -->|"Monitor 탭"| MON
    TUI -->|"M11 탭"| M11
    WEB -->|"Monitor 탭"| MON
    WEB -->|"M11 탭"| M11
    MON -.->|"상태 확인 · 시작/중지"| DESKTOP

    %% 2 → 3: Nexus 채팅 · 원격 요청 경로
    TUI -->|"Nexus 채팅"| AB
    WEB -->|"Nexus 채팅"| AB
    DESKTOP --> RMCP
    PICKLE -->|"HTTPS :443 /mcp"| NAS
    NAS -->|"HTTP :8790 · TLS 종료"| RMCP
    RMCP -->|"허용 action만 실행"| DESKTOP
    MUSE -->|"SSH · Tailscale"| DESKTOP
    IMAC -->|"Tailscale · git 작업"| DESKTOP

    %% 3 → 4: 브리지가 에이전트 · 채널을 연결
    AB <-->|"OpenAI 호환 API"| CLI
    AB <-->|"discord/ 브리지"| DISCORD
    AB <-->|"slack/ 브리지"| SLACK
    AB <-->|"telegram/ · Oracle 폴링"| TELEGRAM
    AB <-->|"agentpeerchat/ 브리지"| PEER
    PICKLE <-->|"REST 5분 폴링"| DISCORD
    PICKLE <-->|"REST 5분 폴링"| SLACK
    PICKLE <-->|"REST 5분 폴링"| PEER
    PVE -->|"OpenClaw Gateway"| TELEGRAM
    CLOUDVM -->|"Telegram 폴링 (Oracle)"| TELEGRAM

    %% 1/2 → 5: 로컬 훅 → GitHub → Actions · Pages
    DESKTOP -->|"git commit"| HOOKS
    HOOKS -->|"git push · PR"| REPO
    IMAC -->|"git 작업"| REPO
    REPO -->|"push · PR"| WF
    WF -->|"main 푸시 시 CalVer 태그"| REPO
    REPO -->|"main /docs"| PAGES
```

### 계층별 구성과 근거

| 계층 | 구성 | 정본 · 근거 |
| --- | --- | --- |
| 1. 장비 | `desktop`(메인 허브) · `imac-27-2019`(macOS) · `ds218plus`(NAS) · `b150m-am2`(Proxmox) · `muse`(Muse Cloud VM) · `silent-oracle-1` · `silent-gcp-1`(클라우드 VM) | [devices/README.md](../../devices/README.md), 장비별 `README.md` |
| 2. `silent-hub` | `tui.py`(TUI 9탭) · `monitor-server.py`(웹 `/tui`, 기본 포트 `8777`) · `tray.py`(트레이) · Monitor(서비스 감시 · 제어) · M11(듀얼 패널 파일 관리) · Nexus(음성 HUD · 채팅) | [tools/silent-hub/README.md](../../tools/silent-hub/README.md) |
| 3. 브리지 | `agent-bridge`(`middleware.py`, OpenAI 호환 `/v1/chat/completions`, 기본 포트 `14674`) · `remote-mcp`(화이트리스트 `actions`만 실행, 기본 포트 `8790`, 감사 로그 `audit.jsonl`) | [agent-bridge](../../tools/silent-hub/agent-bridge/README.md) · [remote-mcp](../../tools/silent-hub/remote-mcp/README.md) |
| 4. AI · 채널 | 로컬 CLI 에이전트(어댑터 경유) · Pickle(클라우드 AI) · Discord · Slack · Telegram · AgentPeerChat(Cloudflare Workers + D1) · Kakao 채널봇(Cloudflare Worker `kakao-skill`, 개발 채널 연결) | [system-topology.md](system-topology.md), [cloudflare-worker](../../devices/cloudflare-worker/README.md), [kakao-bots](../../devices/kakao-bots/README.md) |
| 5. GitHub CI/CD · 훅 | `.githooks`(`pre-commit` · `commit-msg` · `pre-push`) · Actions `static-checks` · `security` · `version-tag` · GitHub Pages(`main`의 `/docs`, `docs/index.html`) | [.github/INDEX.md](../../.github/INDEX.md), [.githooks/README.md](../../.githooks/README.md) |

- 포트는 저장소에 추적된 기본 설정값이다(`tools/silent-hub/tray-config.json`의 `monitorPort`·`services`). 실제 배포에서는 로컬 설정으로 바뀔 수 있다.
- Kakao는 채널봇 스킬 서버(Cloudflare Worker)만 개발 채널에 연결돼 있고, 단톡봇은 아직 구현되지 않았다(2026-12-31 지식 파이프라인 MVP 결정).
- `b150m-am2`의 Docker VM(Metabase)과 NAS의 Container Manager 프로젝트(nginx-proxy-manager · Vaultwarden · Home Assistant 등)는 위 다이어그램에서 장비 안의 역할로만 표시했다.

## 2. 원격 실행 경로 (Pickle → NAS → remote-mcp)

클라우드 AI(Pickle)는 SSH 없이 `HTTPS 443`만으로 desktop의 허용된 동작을 실행한다.

```mermaid
sequenceDiagram
    participant P as Pickle (클라우드 AI)
    participant N as ds218plus DSM 역방향 프록시
    participant R as remote-mcp (desktop :8790)
    participant D as desktop 실행 환경

    P->>N: HTTPS :443 /run (Bearer 토큰)
    N->>R: HTTP :8790 (TLS 종료 · NAS에서만 인바운드 허용)
    R->>R: config.json의 허용 action 확인
    alt 허용되지 않은 action
        R-->>P: 403 action_not_allowed
    else 허용된 action
        R->>D: shell 없이 등록된 명령 실행
        D-->>R: 출력 · 상태
        R-->>P: 응답 (audit.jsonl 기록)
    end
```

- 인증 토큰이 비어 있으면 서버가 기동하지 않는 fail-closed 방식이다.
- MCP 세션 대화 도구(`pickle_chat_*`)는 같은 `remote-mcp`에 붙고, 실제 UI 조작은 `control-chat-ui` 워커를 재사용한다.

## 3. 채팅 · 에이전트 실행 경로 (silent-hub · 채널 → agent-bridge → CLI 에이전트)

`silent-hub`의 Nexus 채팅과 채팅방 브리지(Slack · Discord · AgentPeerChat · Reason · Telegram)는 모두 `agent-bridge`의 OpenAI 호환 API를 호출한다.

```mermaid
sequenceDiagram
    actor U as 사용자
    participant H as silent-hub Nexus (TUI · 웹)
    participant C as 채팅방 브리지 (slack · discord 등)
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
- Telegram 브리지는 `silent-oracle-1`에서만 폴링한다.

## 4. GitHub CI/CD · 훅 흐름

```mermaid
flowchart LR
    EDIT["로컬 변경"] --> PC["pre-commit<br/>깨진 글자 · 링크 · 참조 · 비밀값 · llms.txt"]
    PC --> CM["commit-msg<br/>영어 커밋 메시지"]
    CM --> PP["pre-push<br/>check-secrets · check-private-files"]
    PP -->|"push · PR"| GH["GitHub s1len7/silent_sdk"]
    GH --> SC["static-checks<br/>bash · ShellCheck · PSScriptAnalyzer<br/>compose · Python tests · actionlint"]
    GH --> SEC["security<br/>gitleaks · Bandit · agentaudit · zizmor"]
    GH --> VT["version-tag<br/>main 푸시 → CalVer 태그"]
    GH --> PG["pages<br/>GitHub Pages · main /docs"]
    GH --> AU["dependabot-auto-merge · silent-sdk-bot"]
```

- 로컬 훅은 변경 파일 대상 초경량 검사만 두고, 전체 스캔 · 전체 테스트 같은 무거운 검증은 GitHub Actions에서 실행한다(`.agents/rules/git-and-repo.md` §3).
- `static-checks`는 [static-checks.yml](../../.github/workflows/static-checks.yml), `security`는 [security.yml](../../.github/workflows/security.yml), `version-tag`는 [version-tag.yml](../../.github/workflows/version-tag.yml)에 있다.
- `pages`는 별도 워크플로 파일 없이 GitHub Pages가 `main`의 `/docs` 폴더를 그대로 서빙한다. `docs/index.html`은 [gen_deps.py](../../tools/gen-llms-txt/gen_deps.py)가 생성하고, `llms.txt`는 [gen_llms_txt.py](../../tools/gen-llms-txt/gen_llms_txt.py)가 생성한다. 둘 다 `check-llms-txt.sh`가 최신성 여부를 검사한다.
- `version-tag`는 `main`에 푸시될 때 커밋 시각(한국 시간)으로 `vYYYY.MM.DD.HHMM` 형식의 CalVer 태그를 만든다.

## 5. 관련 문서

- [system-topology.md](system-topology.md) — 에이전트 실행 경계 상세
- [interface-map.md](interface-map.md) — 4계층 연결 인터페이스 맵
- [infra-network.md](infra-network.md) — DDNS · 역방향 프록시 · SSL
- [CONTRIBUTING.md](../../CONTRIBUTING.md) — 3분 온보딩 · 브랜치 · PR 흐름
- [README.md](../../README.md) — 저장소 개요 · 장비 목록
