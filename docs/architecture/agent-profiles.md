# AI 에이전트별 특징 및 실전 강점 (AS-IS)

> **문서 상태: AS-IS (2026-12-21 기준)**
> 이 문서는 현재 시점까지 실제 운용·테스트에서 직접 확인된 특징만 기록한 **AS-IS 스냅샷**입니다. 각 에이전트의 기능·연동 구조·권한은 빠르게 바뀌므로, 새로운 실전 강점이나 한계가 확인될 때마다 **지속적인 추가·수정이 필요**합니다.
>
> 작성 기준: 서비스 홍보 문구를 그대로 옮기지 않고, 실제 워크플로에서 체감되는 **"진짜 wow한 차이점"**만 담습니다. (Copilot CLI는 `desktop` 시범 설치·실측 `1.0.129` 기준, 2026-12-28 갱신)

---

## 한눈에 보는 역할

> 현재 직책(`팀장`·`부팀장`·`팀원`) 및 조직도·담당자 매핑은 조직도 정본 `docs/architecture/org-chart.md` 한 곳에서만 관리합니다.

| 에이전트 | 한 줄 정체성 | 진짜 Wow 포인트 (실전 기준) | 현재 핵심 제약 (AS-IS) |
| --- | --- | --- | --- |
| **Pickle** (`Pickle_Bot`) | 격리 Linux · 음성 · 전화 · 웹 | 설계·코드 구현/패치·문서·팩트체크·CI 확인·**정적 테스트(`Verification`: 훅·린트·보안·링크)**·음성·전화·웹 | Windows 등 실기기 런타임 직접 실행 불가 (원격 검증 또는 브리지 경유) |
| **Muse** (`Muse_Bot`) | 클라우드 · SSH 원격 제어 | SSH로 데스크탑 직접 원격제어·빌드/스케줄러 실행·**동적 테스트(`Validation`: 실기기 기동·응답·실데이터 검증)** | 5분 폴링 기반(즉시 응답은 `[VOICE_RELAY]` 필요) |
| **Cline** (`Cline_Bot`) | 내 PC에 상주하는 코드 실행기 | Windows 로컬 코드·CLI 직접 실행 & 즉시 수정 | PC 전원·네트워크 의존 |
| **Hermes** (`Hermes_Bot`) | 문서·규칙 정합성 중심 실행기 | 기존 지침(`AGENTS.md`)을 먼저 읽고 톤·규격 맞춤 | PC 의존, 초기 스레드 격리 보완 필요 |
| **Plug and AI** (`@AI`) | 무설치 상시 멀티모델 2차 의견 | PC 꺼져 있어도 3초 응답 + 메시지마다 모델 교체 | 로컬 실행·비공개 코드/비밀값 전달 불가 |
| **Reason** (`reason.bot`) | 클라우드 코딩 에이전트 · 원격 MCP | `https://mcp.reason.bot/mcp` (도구 293개) · 대화/사용량 조회 + `team` 메모리 동기화 | 무료 플랜 API 키는 `sendReasonMessage` `402` 차단 · `Reason Network`는 OAuth 전용 (`409`) |
| **GitHub Copilot CLI** (`copilot`) | GitHub 계정 기반 로컬 CLI (`desktop` 설치됨) | 로컬에서 GitHub 맥락 읽기 · `AGENTS.md`/`~/.agents/skills/` 기본 인식 · 텔레메트리·학습 옵트아웃 완료 | 모델 자동 선택만 가능 · Free AI 크레딧 수치 비공개 · 테마 키 없음 · SSH 헤드리스 실행 불가 |

---

## 에이전트별 상세

### 2. Muse (`Muse_Bot`) — SSH 원격 제어 · 실기기 실행
- **한 줄 요약**: 내 PC와 전체 작업 흐름을 쥐고 조율하는 컨트롤 타워
- **진짜 Wow 포인트**:
  - **SSH 원격제어**: 클라우드 채팅에서 말 한마디로 실제 Windows PC에 접속해 파일·서비스·예약 작업을 직접 실행·복구함
  - **보안 게이트**: git 추적 업무는 Slack 요청만으로 바로 실행하고, 비밀값 노출·외부 발송·force push처럼 git 밖에 남는 일만 메인 채팅에서 `silent`님 확인을 거침
  - **앙상블 취합**: 여러 에이전트의 보고와 리뷰를 묶어 최종 실행안으로 정리하는 힘이 좋음
- **현재 한계 (AS-IS)**:
  - 기본 5분 주기 폴링 및 단일 실행 직렬화 구조로 앞 작업이 길어지면 응답이 밀림 (디스패처·자원 락 워커 분리 설계로 개선 진행 중)

### 1. Pickle (`Pickle_Bot`) — 음성 · 전화 · 웹 · 격리 Linux
- **한 줄 요약**: 말로 통하고, 전화 걸고, 웹까지 직접 처리하는 대외·실무 비서
- **진짜 Wow 포인트**:
  - **핸즈프리 실시간 음성 대화**: 마이크 버튼을 누르지 않고도 말로 자연스럽게 주고받는 대화 가능 (`[VOICE_RELAY]`로 `Muse`와 음성-텍스트 릴레이까지 연결)
  - **실제 외부 전화 송신**: 웹 예약이 안 되는 식당·상점·기관에 실제로 전화를 걸어 다국어로 용건을 처리함
  - **원격 브라우저 대행**: Slack 앱 설정, 결제·플랜 해지, OAuth 재설치처럼 API로 안 되는 웹 콘솔 작업을 직접 클릭해 끝냄
- **현재 한계 (AS-IS)**:
  - Linux 격리 환경에서 동작하므로 사용자 PC 로컬 파일(`C:\...`)이나 로컬 프로세스를 직접 만질 수 없음

### 3. Cline (`Cline_Bot`) — 팀원 (로컬 실행)
- **한 줄 요약**: `silent_sdk` 저장소 옆에 붙어 바로 코드 고치고 돌리는 PC 작업자
- **진짜 Wow 포인트**:
  - **로컬 코드·CLI 즉시 실행**: `silent_sdk` 안의 PowerShell/Node 스크립트를 직접 편집하고 로컬 환경에서 바로 돌려 검증함
  - **커스텀 브리지 확장성**: `tools/silent-hub/agent-bridge/slack/bridge.mjs`처럼 어댑터를 직접 붙여 채널·스레드 맥락을 주입하고 출력 형식을 통제할 수 있음
- **현재 한계 (AS-IS)**:
  - PC가 켜져 있어야 하며, 기본 CLI 어댑터는 스레드 격리·무멘션 끼어들기 문제가 있어 커스텀 브리지 검증 중

### 4. Hermes (`Hermes_Bot`) — 팀원 (문서·점검)
- **한 줄 요약**: 기존 규칙과 문서 맥락을 먼저 맞춰 보고 움직이는 꼼꼼한 실행기
- **진짜 Wow 포인트**:
  - **지침·형식 정합성**: `AGENTS.md`나 기존 `docs/architecture/` 구조를 먼저 읽고 형식·톤을 맞춰 결과물을 내는 능력이 안정적임
  - **확인/미확인 구분 보고**: 직접 확인한 수치·상태와 아직 확인하지 못한 부분을 억지로 메우지 않고 구분해 보고함
- **현재 한계 (AS-IS)**:
  - PC 상주형이며, 스레드 단위 세션 격리 때문에 채널 전체 맥락이 필요한 작업은 `tools/silent-hub/agent-bridge/slack/slack-history.ps1` 선조회 규칙이 필요함

### 5. Plug and AI (`@AI`) — 팀원 (상시 대기·멀티모델)
- **한 줄 요약**: PC 꺼져 있어도 3초 만에 대답하고, 질문마다 모델 바꿔 끼우는 클라우드 참모
- **진짜 Wow 포인트**:
  - **완전 무설치·상시 3초 응답**: 데스크탑이나 로컬 프로세스가 꺼져 있어도 Slack에서 `@AI`만 부르면 즉시 답함
  - **메시지 단위 멀티 프로바이더 라우팅**: 한 채널 안에서 `@AI gpt-5.1 ...`, `@AI free ...` 식으로 모델만 바꿔 가며 **2차 의견·교차 검증**을 바로 받을 수 있음
  - **Slack 네이티브 도구**: 별도 코드 없이 Slack 안에서 웹 검색·채널/스레드 요약·타인 리마인더까지 처리
- **현재 한계 (AS-IS)**:
  - OpenRouter 및 하위 모델 제공자를 경유하며 ZDR(Zero Data Retention)이 기본이 아니므로 **비밀값·비공개 코드(`silent_sdk` 내부 등) 전달 금지**
  - 로컬 셸·`git`·코드 실행 불가, 잔여 크레딧 자가 조회 불가

### 6. Reason (`reason.bot`) — 클라우드 지원 (웹 실행 · MCP 조회/동기화)
- **한 줄 요약**: 웹 UI에서 무료로 쓰는 클라우드 에이전트 + 원격 MCP로 기록·메모리만 연동되는 보조 도구
- **연결 방식 (2026-12-25 실측)**:
  - 원격 MCP 엔드포인트: `https://mcp.reason.bot/mcp` (Streamable HTTP, `tools/list` **293개** 확인)
  - 인증: Vault `REASON_API_KEY` (`Authorization: Bearer`, `silent` 워크스페이스 `service_user`)
- **진짜 Wow 포인트 (현재 `200 OK` 실측)**:
  - **웹 대화·일별 사용량 외부 조회**: `listReasonMessages`로 웹(`via=web`) 대화 기록을, `getUsageMetrics`로 최근 31일 사용량을 바로 회수해 `토큰 사용량 근사 보드` 등에 취합 가능
  - **`team` 메모리 · 파일 동기화**: `listMemoryFiles(scope="team")` / `writeMemoryFile` / `createAttachment`로 `silent_sdk` 맥락을 미리 심어 두고 웹에서 바로 작업 가능
  - **설정 관리 API**: `listReasons`, `listReasonLoops`, `listAutomations`, `listDevices`, `listMachines`, `listGitPlugins`, `listChangeRequests`, `listMcpServers`, `listConnections` 모두 정상 응답
- **현재 한계 (AS-IS)**:
  - **API 키 메시지 실행 차단**: 웹 UI(`via=web`)는 `openai/gpt-6-luna` 무료 응답이 정상 동작하지만, MCP API 키 호출(`sendReasonMessage`)은 기본 모델 `402 credit_exhausted`, `openai/gpt-6.2-sol` 지정 시 `402 model_payment_required`로 차단됨
  - **`Reason Network` 접근 불가**: `list_team` · `list_networks`는 OAuth 로그인 전용(`409`)이라 API 키로는 개인 PC의 다른 CLI 에이전트 팀원이 보이지 않음
  - **기타 제한**: `listMemoryFiles(scope="personal")` `409`(팀 메모리 전용), `listNotifications` `403`
  - **실용 결론**: 에이전트 간 실시간 협업 본진은 Discord / `agent-bridge`를 쓰고, Reason MCP는 **사용량 취합 · `team` 메모리 동기화** 용도로 활용

## 실행 장비별 로컬 CLI — 노트북 `550xda`

`agent-status`·`device-status`가 대상으로 삼는 Windows 노트북 `550xda`의 실행 환경 요약이다. 사양·셋업 단계의 정본은 [devices/550xda/README.md](../../devices/550xda/README.md)다.

- **기기**: Samsung 550XDA(별칭 삼성노트북) · Intel Celeron 6305(2코어 2스레드, 1.80GHz) · RAM 8GB · NVMe SSD 128GB + SATA SSD 256GB · 15.6인치급 · Intel UHD Graphics · Intel Wi-Fi 6 AX201
- **OS**: Windows 10 Pro Education (64-bit)
- **설치된 CLI·에이전트**: `generic-windows` lite 프로필의 `OpenCode` + Node.js 기반 `Kilo`(로그인 없이 익명 무료 모델 사용, 텔레메트리 끔). `Kilo`는 `Reason Network` 팀에 합류해 있다.
- **부가 구성**: Tailscale · Wake-on-LAN(BIOS에 WOL 항목 없음, 무선 절전 깨우기는 시험 실패·유선 종료 상태 깨우기는 케이블 연결 후 시험 필요, 2026-12-27 확인) · 최적화(절전 끄기, 고성능 전원 계획) · 자동로그인(Microsoft 계정 검증, 2026-12-27) · TailRemote 원격 데스크톱 호스트(Tailscale 7443 · 내부망 7444, Remote Unlock 보조 서비스) · SSH는 Windows 내장 OpenSSH
- **미확인**: 이 노트북에서의 CLI 버전·응답 시간·무료 한도 실측값은 저장소에 기록돼 있지 않으므로 `desktop` 실측값을 그대로 적용하지 않는다.

## 세션 모델 (`session_model`) 과 방 선택 규칙

데스크톱 앱·메신저를 UI로 조작할 때 대화 방을 어떻게 고를지 정하는 공통 분류다. 각 `tools/silent-hub/control-chat-ui/profiles/*.json`에 `session_model`을 명시하며, 적용 절차는 `.agents/skills/control-chat-ui/SKILL.md`를 따른다.

| `session_model` | 해당 도구 | 구조 | 방 선택 기본값 |
| --- | --- | --- | --- |
| `single` | Pickle | 메인 대화 타임라인 1개 (클론 채팅은 별도) | 항상 메인 |
| `main_plus_side` | Muse | 메인 방 + 주제별 사이드 방 (데스크톱 UI는 활성 방 1개만 표시) | 지정 없으면 메인, 명시·`--thread`면 사이드 |
| `flat_multi` | Hermes·Claude Code·OpenCode·Cline·Codex·Copilot CLI | 메인 방 없이 세션·스레드 ID가 동등 (GUI 활성 방 동작은 **미확인**) | 세션·스레드 ID 직접 지정 |
| `messenger` | Discord·Slack, 카카오톡 | API 병렬 접근(Discord·Slack) / 방 열기 시 포커스 이동·읽음 처리(카카오톡) | API 우선, UI 전환은 사용자 미사용 시만 |

공통 원칙:

1. 프로필에 `session_model`을 명시한다.
2. 방 전환은 UI보다 헤드리스·API 경로(`muse-cli --thread`, Discord·Slack API)를 먼저 쓴다.
3. UI로 방을 바꿀 때 사용자가 다른 방을 쓰는 중이면 방을 가로채지 말고 중단·보고한다.

`main_plus_side` 확정 규칙: 방 미지정 → 메인 방, 방 명시 또는 헤드리스 `--thread` → 사이드 방, 사용자가 다른 방 사용 중 → UI 전환 없이 중단·보고.

UI는 활성 방 1개만 보여 주므로 읽기 결과가 어느 방에서 온 것인지 결과에 남긴다: `room_state`(`main`/`side`)·`room_expected`(프로필 `chat_room.mode`)·`room_mismatch`. 판정은 `rooms.default_button_name_regex` 버튼(예: `기본 채팅으로 돌아가기`) 유무로 한다. 이 필드가 없으면 사이드 방을 메인 방으로 오독해 회신 누락으로 보고하게 된다(2026-12-31 `muse_read` 사고).

## 관련 문서

- `agent-protocol.md`
- `agent-handoff-protocol.md`
- [pickle.md](pickle.md)

## 소모 우선순위와 종료 예정

| 에이전트 | 종료 | 순위 |
| --- | --- | --- |
| Junie 무료 Lite | 2026-12-31까지 | 1순위 |
| Cline 무료 모델 | 2027-01-15 호스팅 종료 | 2순위 |
| Freebuff | 상시 무료 | 그다음 |
| DuckChat | 상시 무료 |  |

## Usecase

| 모델      | 플랫폼    | 용도                            |
| ------- | ------ | ----------------------------- |
| ChatGPT | iOS<br>Android | - **양방향 실시간 음성대화(ChatGPT Voice)** |
| Gemini  | iOS<br>Android | - **양방향 실시간 음성대화(Gemini Live)**   |
| Pickle  | iOS<br>Android<br>PC | - **양방향 실시간 음성대화**<br>- 실시간 전화 송신 |
| Muse    | iOS<br>Android<br>PC<br>web-browser | - SSH 서버(PC) 접속 제어 가능<br>- 발신 채널 인지: 휴대폰 앱·데스크탑 앱·웹사이트·브라우저 확장·WhatsApp 구분 가능. 음성 입력인지 타이핑인지는 구분 불가 |
| Claude Code | PC | - **silent_sdk 저장소 운영 본진(전역 규칙·스킬·MCP)**<br>- 셋업·문서·코드 작업 |
| OpenCode | PC<br>iOS<br>Android | - **무료 모델 CLI 작업(fallback 자동 전환)**<br>- `GEMINI_API_KEY` 연결 시 Gemini 모델 사용<br>- 공식 모바일: `opencode pair --remote` QR ([opencode.ai/mobile](https://opencode.ai/mobile)) |
| Kilo | PC<br>iOS<br>Android | - **OpenCode 차순위 폴백(2순위)**<br>- `/connect`로 계정·모델 연결<br>- 공식 모바일: CLI 원격·PR 리뷰 ([kilo.ai/mobile](https://kilo.ai/mobile)) |
| Cline | PC | - **로컬 코드·CLI 직접 실행(무료 모델 2027-01-15까지)**<br>- `silent_sdk` PowerShell·Node 스크립트 편집·검증 |
| Hermes | PC<br>iOS<br>Android<br>Web | - **문서·규칙 정합성 작업(`SOUL.md`)**<br>- 공식 모바일·웹으로 셀프호스트 게이트웨이 무료 연결 ([hermesagent.com/mobile](https://hermesagent.com/mobile)) |
| Junie | PC | - **무료 Lite 소모 1순위(2026-12-31까지)**<br>- `agent-bridge` 경유 스킬·작업 위임 |
| Kiro | PC | - AWS 무료 크레딧(월 50) 코드 작업 |
| Devin | PC | - 클라우드 에이전트 위임(무료 등급은 비공개 코드 금지) |
| Grok Build | PC | - 무료 등급 터미널 작업(`/privacy opt-out` 확인) |
| Codex | PC<br>iOS<br>Android | - OpenAI 계정 기반 코드 작업(관리자 권한 샌드박스)<br>- 공식 모바일: ChatGPT 앱 내 Codex (Free 포함, [openai.com](https://openai.com/index/work-with-codex-from-anywhere/)) |
| Copilot CLI | PC<br>iOS<br>Android | - **GitHub 계정 기반 무료 에이전트(`desktop` 설치됨, `1.0.129`)**<br>- 로컬 작업에서 GitHub 맥락을 읽는 것이 차별점(클라우드 에이전트·PR 리뷰는 Free 제외), 모델은 자동 선택만<br>- 공식 모바일: GitHub Mobile 연동 ([github.com/mobile](https://github.com/mobile)) |
| Antigravity | PC<br>iOS<br>Android | - Google 계정 기반 CLI 작업<br>- 공식 모바일: Remote Control/Agents, 개인 계정 무료 ([antigravity.google](https://antigravity.google/product/antigravity-mobile/)) |
| Freebuff | PC<br>iOS<br>Android<br>Web | - **광고 기반 상시 무료 작업**<br>- 프롬프트가 광고 분석에 쓰일 수 있어 공개 자료만 ([freebuff.com](https://freebuff.com/llms.txt)) |
| OpenClaw | PC<br>iOS<br>Android | - **텔레그램 원격 조작 에이전트(NAS Gateway 연결)**<br>- 무료 모델·공용 스킬 운용 |

### 클라이언트·운영 비교 (5개 축)

세션 공유 여부 외에 앱·웹·CLI를 함께 쓸 때 체감되는 5가지 차이를 비교한 표입니다 (`lib-agent-rules.ps1`·실운용 확인 기준, 미검증 항목은 `미확인` 표기).

| 모델 | 메모리 범위 | 컨텍스트 이어받기 | 권한·승인 경계 | 과금·한도 공유 | 규칙·스킬 공유 |
| --- | --- | --- | --- | --- | --- |
| ChatGPT | 미확인 | 미확인 | 클라우드 중심 | 미확인 | 미확인 |
| Gemini | 미확인 | 미확인 | 클라우드 중심 | 미확인 | 미확인 |
| Pickle | 앱·음성 단일 장기 메모리 (`memory/`) | 앱·음성 단일 대화 기록 공유 | 격리 컨테이너 · 클라우드 커넥터/Vault 분리 (`desktop`은 `/mcp` 화이트리스트) | 단일 무료 토큰 풀 (매일 `04:00 KST` 리셋) | 저장소 직접 조회 (로컬 정션 미적용) |
| Muse | 미확인 | 단일 채팅 · 5분 폴링 기반(즉시 응답은 `[VOICE_RELAY]`) | 클라우드 보안 게이트 + SSH 원격 제어 분리 | 미확인 | 미확인 |
| Claude Code | 로컬 별도 (`~/.claude/projects/<프로젝트>/memory`) | 미확인 | 로컬 셸/파일 실행 (원격 클라우드 커넥터 별도) | 프로파일별 분리 (`claude-switch`) | `CLAUDE.md` + `skills`·`rules`·`agents` 정션 |
| OpenCode | 로컬 별도 | 미확인 | 로컬 셸/파일 실행 | 무료/API 키별 (`GEMINI_API_KEY` 등) | `AGENTS.md` + `~/.agents/skills/` 기본 인식 + `rules`·`agents` 정션 |
| Kilo | 로컬 별도 | 미확인 | 로컬 셸/파일 실행 | `/connect` 연결 계정·모델별 | `AGENTS.md` + `~/.agents/skills/` 기본 인식 + `rules`·`agents` 정션 |
| Cline | 로컬 별도 | 미확인 | 로컬 셸/파일 실행 | 무료 호스팅 모델 (`2027-01-15` 종료 예정) | `~/.agents/AGENTS.md` + `~/.agents/skills/` 기본 인식 + `rules`·`agents` 정션 |
| Hermes | 로컬 `SOUL.md` 중심 (스레드별 세션 격리) | PC↔모바일 게이트웨이 접속 (내부망) | 로컬 셸/파일 실행 | 미확인 | `SOUL.md` + `skills` 정션 |
| Junie | 로컬 별도 | 미확인 | 로컬 셸/파일 실행 | 무료 Lite (`2026-12-31` 종료 예정) | `AGENTS.md` + `skills`·`rules`·`agents` 정션 |
| Kiro | 로컬 별도 | 미확인 | 로컬 셸/파일 실행 | AWS 무료 크레딧(월 50) | `steering/AGENTS.md` + `~/.agents/skills/` 기본 인식 + `rules`·`agents` 정션 |
| Devin | 클라우드 별도 | 미확인 | 클라우드 실행 (무료 등급은 비공개 코드 금지) | 무료 등급 별도 | `AGENTS.md` + `~/.agents/skills/` 기본 인식 + `rules`·`agents` 정션 |
| Grok Build | 로컬 별도 | 미확인 | 로컬 셸/파일 실행 | 무료 등급 별도 | `AGENTS.md` + `~/.agents/skills/` 기본 인식 + `rules`·`agents` 정션 |
| Codex | 로컬 별도 | 미확인 | 로컬 관리자 권한 샌드박스 | OpenAI 계정 기반 | `AGENTS.md` + `~/.agents/skills/` 기본 인식 + `rules`·`agents` 정션 |
| Copilot CLI | 미확인 | 미확인 | 로컬 셸/파일 실행 (도구별 승인, `--allow-tool`로 사전 허용 가능) | GitHub Copilot Free (AI 크레딧 월 한도, 수치 비공개) | `AGENTS.md`·`CLAUDE.md`·`GEMINI.md` 인식 + `~/.agents/skills/` 개인 스킬 인식 |
| Antigravity | 로컬 별도 | 미확인 | 로컬 셸/파일 실행 | Google 계정 기반 | `~/.gemini/AGENTS.md` + `skills`·`rules`·`agents` 정션 |
| Freebuff | 로컬 별도 | 미확인 | 로컬 셸/파일 실행 (공개 자료만) | 광고 기반 상시 무료 (계정당 활성 세션 3개 한도) | 미적용 (`lib-agent-rules.ps1` 미등록) |
| OpenClaw | 로컬/NAS 게이트웨이 별도 | 텔레그램 원격 조작 (NAS Gateway 연결) | NAS/원격 게이트웨이 경유 | 무료 모델 운용 | `workspace/AGENTS.md` + `skills` 복사본 동기화 |

## Gemini CLI 설정 실측 (`~/.gemini/settings.json`)

- **확인 기준**: `2026-12-26` 사용자 `desktop` 설정 파일 (`privacy.usageStatisticsEnabled: false` 이미 `setup-gemini-cli.ps1`에서 관리 중)
- **등록 확인 MCP 4종 (`mcpServers`)**: `context7`, `playwright`, `rea`, `reason-network` (`timeout: 660000`, `trust: true`)
- **지원 확인 라이프사이클 훅 5종 (`hooks`)**: `SessionStart`, `BeforeAgent`, `AfterTool`, `AfterAgent`, `SessionEnd`
- **경로 주의**: 로컬 설정에는 절대경로가 들어가므로 문서·예시에서는 `$env:USERPROFILE` / `~` 기준으로 작성한다.

### 에이전트별 커넥터 매트릭스 (2026-12-26 실측)

`silent-desktop` 로컬 CLI(`--version`·`--help`·`mcp list`·설정 파일), 저장소 문서·브리지 로그, 공식 문서를 교차검증한 결과입니다. 확인하지 못한 항목은 추측하지 않고 `미확인`으로 유지합니다.

- `지원(연동됨)`: 공식/네이티브 기능을 지원하며 현재 `silent_sdk` 환경에 실제 연결됨
- `지원(미연동)`: 공식/네이티브 기능(공식 확장·플러그인·파트너 커넥터·동반 게이트웨이 포함)을 지원하나 현재 환경에 미연결
- `브리지 경유`: 에이전트 자체 네이티브 연동이 아닌 `agent-bridge`(Discord/Slack 브리지), 5분 폴링, 또는 외부 MCP 서버 경유로 연결됨
- `미지원`: 공식 문서 또는 CLI 실측에서 명시적으로 미지원이 확인됨
- `미확인`: 공식 문서·CLI `--help`·저장소 실측으로 확인되지 않음

| 에이전트 | MCP | Webhook | Discord | Slack | Telegram | GitHub | Notion | GDrive/Docs | Gmail |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Pickle | 미확인 | 미지원 | 브리지 경유 | 브리지 경유 | 미확인 | 지원(연동됨) | 미확인 | 미확인 | 미확인 |
| Muse | 지원(미연동) | 미확인 | 브리지 경유 | 브리지 경유 | 미확인 | 지원(미연동) | 지원(미연동) | 지원(미연동) | 지원(미연동) |
| Reason | 지원(연동됨) | 미확인 | 브리지 경유 | 지원(미연동) | 미확인 | 지원(연동됨) | 미확인 | 미확인 | 미확인 |
| Claude Code | 지원(연동됨) | 지원(미연동) | 브리지 경유 | 지원(미연동) | 지원(미연동) | 지원(미연동) | 지원(미연동) | 지원(미연동) | 지원(미연동) |
| OpenCode | 지원(연동됨) | 미지원 | 브리지 경유 | 브리지 경유 | 미확인 | 미확인 | 미확인 | 미확인 | 미확인 |
| Codex | 지원(연동됨) | 미확인 | 미확인 | 지원(미연동) | 미확인 | 지원(미연동) | 미확인 | 미확인 | 미확인 |
| Gemini CLI | 지원(연동됨) | 미지원 | 미확인 | 미확인 | 미확인 | 지원(미연동) | 브리지 경유 | 지원(미연동) | 지원(미연동) |
| Hermes | 분당 50요청, 분당 50만 토큰 (총량 제한 없음) | 분 단위 | 없음 | Nous Portal 계정 |
| Pickle | 토큰 충전 | 매일 04:00 KST | 없음 | 운용 기록 |
| Muse | 구독 사용량 (수치 미공개) | 미공개 | 없음 | Muse 구독 |
| DuckChat | Duck.ai 무료 모델 | 일간 한도 (수치 미공개) | 없음 | duck.ai |
| Plug and AI | Slack 멀티모델 (무료 모델 포함) | 미공개 | 없음 | Slack 앱 |
| Reason | 클라우드 에이전트 (무료 플랜) | 미공개 | 없음 | reason.bot |
| Aside | 주간 크레딧 (작업 1건 약 1%) | 주간 | 없음 | Aside 앱 |
| Kilo | 지원(연동됨) | 지원(미연동) | 브리지 경유 | 브리지 경유 | 미확인 | 미확인 | 미확인 | 미확인 | 미확인 |
| Devin CLI | 지원(연동됨) | 지원(미연동) | 브리지 경유 | 지원(미연동) | 미확인 | 지원(미연동) | 지원(미연동) | 브리지 경유 | 미확인 |
| OpenClaw | 지원(미연동) | 지원(미연동) | 지원(미연동) | 지원(미연동) | 지원(연동됨) | 지원(미연동) | 지원(미연동) | 브리지 경유 | 지원(미연동) |
| Cline | 지원(연동됨) | 지원(미연동) | 브리지 경유 | 브리지 경유 | 지원(미연동) | 미확인 | 미확인 | 미확인 | 미확인 |
| Hermes | 지원(연동됨) | 지원(미연동) | 브리지 경유 | 브리지 경유 | 지원(미연동) | 지원(미연동) | 지원(미연동) | 미확인 | 미확인 |
| Junie | 지원(연동됨) | 미확인 | 브리지 경유 | 브리지 경유 | 미확인 | 지원(미연동) | 미확인 | 미확인 | 미확인 |
| Kiro | 지원(연동됨) | 지원(미연동) | 브리지 경유 | 브리지 경유 | 지원(미연동) | 지원(미연동) | 브리지 경유 | 미확인 | 브리지 경유 |
| Antigravity | 지원(연동됨) | 미확인 | 브리지 경유 | 브리지 경유 | 미확인 | 지원(미연동) | 브리지 경유 | 지원(미연동) | 지원(미연동) |
| Freebuff | 지원(미연동) | 미확인 | 브리지 경유 | 브리지 경유 | 미확인 | 미확인 | 미확인 | 미확인 | 미확인 |
| Grok Build | 지원(연동됨) | 지원(미연동) | 브리지 경유 | 지원(미연동) | 미확인 | 지원(미연동) | 지원(미연동) | 미확인 | 미확인 |
| Copilot CLI | 지원(미연동) | 미확인 | 브리지 경유(프로필 추가, 앱·토큰 대기) | 미확인 | 미확인 | 미확인 | 지원(미연동) | 미확인 | 미확인 | 미확인 |

> Copilot CLI 행은 공식 문서 검토 기준(2026-12-26)이며, `desktop` 시범 설치·실측(`1.0.129`)은 아래 검토 메모에 갱신되어 있습니다. GitHub 열의 `지원(미연동)`은 내장 GitHub 연동이 있으나 `silent_sdk` 환경에 연결되지 않았다는 뜻입니다.

> - `agent-bridge` Discord 브리지(2026-12-26 09:31 KST 로그 기준) 기준으로 17종 중 14종이 `ready`(`guilds=1`) 상태입니다. `Codex`는 `guilds=0`(로그인 완료, 서버 미초대), `Gemini CLI`와 `OpenClaw`는 브리지 `ready` 목록에 없습니다.
> - `agent-bridge` Slack 브리지는 전용 봇 `@Cline_Bot`(`cline`)과 통합 `@Relay /<모델명>` 경로를 제공하며, `Pickle`과 `Muse`는 5분 폴링으로 연동 중입니다.

#### 우선 확인 7종 `MCP` · `Webhook` 실측 요약

| 에이전트 | CLI 버전 (`desktop`) | `MCP` 실측 근거 | `Webhook` 실측 및 공식 근거 |
| --- | --- | --- | --- |
| Cline | `3.0.77` | `cline mcp --help` 확인, `~/.cline/data/settings/cline_mcp_settings.json`에 `rea`, `reason-network` 등록됨 | 범용 `cline connect webhook`은 `unknown connect adapter "webhook"` 반환. 다만 `cline connect slack`/`discord`가 내장 웹훅 리스닝(`--base-url`, `--signing-secret`, `--host`, `--port`) 지원 |
| Hermes | `v1.1.1` | `hermes mcp list`에서 `rea`, `fastsh`가 `enabled` 상태로 확인됨 | `hermes webhook --help` (`subscribe`, `list`, `remove`, `test`, `pending`, `flush`) 네이티브 지원. 로컬 `config.yaml`은 주석 처리 상태(미연동) |
| Junie | `26.12.2` | `--help`의 `--mcp-location` 확인, `~/.junie/mcp/mcp.json`에 `rea`, `context7`, `fastsh`, `playwright` 등록됨 | GitHub Actions 및 GitLab CI 트리거는 지원하나, CLI 범용 인바운드 웹훅 수신기 공식 문서는 미확인(`Hooks`는 로컬 라이프사이클 훅) |
| Kiro | `3.14.0` | `kiro-cli mcp list`에서 `rea` 등록 확인 (`~/.kiro/settings/mcp.json`) | `kiro-cli` 자체는 로컬 `hooks` 기반. 공식 동반 도구 `Kiro Crew`(`kiro-cli crew`)가 인바운드 HTTP `/api/hooks/agent` 지원(미설치·미연동) |
| Antigravity | `1.6.4` | `agy mcp list`에서 `fastsh`, `rea`, `reason-network`가 `enabled` 상태로 확인됨 | 공식 문서상 범용 인바운드 웹훅 엔드포인트 미확인 (플러그인·MCP·외부 사이드카 경유 방식만 확인) |
| Freebuff | `0.2.39` | `freebuff --help`에 `--trust-agents`(`.agents`·`mcp.json` 로드) 확인. 저장소와 홈에 `mcp.json` 미등록(`지원(미연동)`) | 공식 CLI `--help`와 `freebuff.com` 문서에서 네이티브 인바운드 웹훅 지원 미확인 |
| Grok Build | `2.0.25` | `grok mcp list`에서 `rea`, `reason-network` 등록 확인 | `docs.grok.com/build` 공식 문서상 대시보드 Webhook Trigger 및 `@grok/agent-sdk/channels` 지원(클라우드·SDK 기능, 로컬 미연동) |

#### 에이전트별 출처 URL 및 주의사항

- **Pickle**: 격리 Linux 환경으로 인바운드 웹훅 포트 불가([pickle.md](pickle.md)), GitHub `git`/`gh` 연동됨 (`https://pickle.com`)
- **Muse**: 기본·파트너 커넥터 및 커스텀 MCP 정보는 다수 2차 자료 기반이며 `meta.ai` 공식 문서 1차 대조 필요 (`https://apps.microsoft.com/detail/9ppfk9b2fp5m`)
- **Reason**: 원격 MCP `https://mcp.reason.bot/mcp` (293 도구 `200 OK`, `sendReasonMessage` `402`), `listGitPlugins`/`listChangeRequests` `200 OK`, Slack 웹앱 연동 지원 (`https://reasonmachines.com/docs`)
- **Claude Code**: MCP 5종 연동, Channels(Telegram/Discord/Webhook 연구 프리뷰) 및 Slack/GitHub/Notion/Gmail/GDrive 공식 커넥터·플러그인 지원 (`https://code.claude.com/docs`)
- **OpenCode**: MCP 6종 `connected`, 공식 네이티브 서버사이드 인바운드 웹훅 미지원 (`https://opencode.ai/docs`)
- **Codex**: MCP 6종 `enabled`, GitHub·Slack 공식 클라우드 위임/플러그인 지원 (`https://developers.openai.com/codex`)
- **Gemini CLI**: MCP 2종 `Connected`, 네이티브 웹훅·채팅 채널 미지원(Hooks만 제공), 공식 Workspace(`gmail`/`drive`)·GitHub 확장 지원 (`https://geminicli.com/docs`)
- **Kilo**: MCP 2종 `connected`, Kilo Cloud Agents 대시보드 네이티브 Webhook Trigger 지원 (`https://kilo.ai/docs`)
- **Devin CLI**: MCP 5종 확인, Automations(커스텀 웹훅/GitHub/Slack 트리거) 및 GitHub·Slack·Notion 공식 연동 지원 (`https://docs.devin.ai/cli`)
- **OpenClaw**: `desktop` 미설치로 NAS/VM 컨테이너 실시간 상태는 미확인, `Telegram`은 `setup_openclaw_telegram.sh` 기준으로 `지원(연동됨)` 표기 (`https://docs.openclaw.ai/`)
- **Cline**: MCP 2종 연동, `cline connect`로 Discord/Slack(웹훅 모드 포함)/Telegram 네이티브 지원 (`https://docs.cline.bot`)
- **Hermes**: MCP 2종 연동, `hermes webhook`·`hermes gateway` 네이티브 지원, 로컬 `channel_directory.json`은 `platforms: {}` (`https://github.com/NousResearch/hermes-agent`)
- **Junie**: MCP 4종 연동, 공식 `JetBrains/junie-github-action` 지원 (`https://junie.jetbrains.com/docs/junie-cli.html`)
- **Kiro**: MCP 1종 연동, `Kiro Crew`의 Slack/Discord/Telegram·`/api/hooks/agent` 지원, `Corsair` MCP 경유로 Notion/Gmail 지원 (`https://kiro.dev/docs/cli/setup/`)
- **Antigravity**: MCP 3종 연동, 공식 Marketplace에 Google Drive/Gmail/GitHub 플러그인 안내 (`https://antigravity.google/docs/plugins`)
- **Freebuff**: `--trust-agents`로 `.agents/mcp.json` 지원(로컬 미등록), `docs.freebuff.page` 질의의 무관한 검색 결과(`hostwebhook.com`)는 배제 (`https://freebuff.com`)
- **Grok Build**: MCP 2종 연동, 공식 Webhook Trigger·`@grok/agent-sdk/channels`·Slack/GitHub/Notion(Beta) 연동 지원 (`https://docs.grok.com/build/overview`)

## 오프라인 상태 인지 한계 (2026-12-27)

- 사용량 초과 시 에이전트 백엔드는 502 오류만 돌려준다. 사유가 사용량인지 다른 오류인지는 응답에 없다.
- 그래서 `offline_reason: quota`는 프로필 설정에 사람이 적어 둔 값이며 자동 판정이 아니다.
- 오프라인 판정은 백엔드 응답 실패 지속으로 하며, 복구 확인 호출로 해제한다.

## 사용량 충전 시점 (2026-12-27 공식 문서 확인)

추천순 정렬. 기준은 충전 주기가 짧을수록, 사용량이 클수록, 종료일이 멀수록 앞이다. 종료 예정인 것은 소모 우선으로 따로 본다.

| 에이전트 | 무료 사용량 | 충전 주기 | 무료 종료일 | 출처 |
|---|---|---|---|---|
| Hermes | 분당 50요청, 분당 50만 토큰 (총량 제한 없음) | 분 단위 | 없음 | Nous Portal 계정 |
| Kilo Code | 시간당 200요청(IP 기준) | 시간 단위 | 없음 | [kilo.ai](https://kilo.ai/docs/gateway/usage-and-billing) |
| Freebuff | 하루 30시간(모델별 배수) | 매일 00:00 현지 시간, 이월 없음 | 없음 | [요금제 페이지](https://freebuff.com/plans) |
| Pickle | 토큰 충전 | 매일 04:00 KST | 없음 | 운용 기록 |
| DuckChat | Duck.ai 무료 모델 | 일간 한도 (수치 미공개) | 없음 | duck.ai |
| Devin | 미공개 | 일간·주간, 달력 날짜 기준 (시각·시간대 미공개) | 없음 | [docs.devin.ai](https://docs.devin.ai/desktop/accounts/quota) |
| Aside | 주간 크레딧 (작업 1건 약 1%) | 주간 | 없음 | Aside 앱 |
| Antigravity Free | 미공개 | 주 1회 (요일·시각 미공개) | 없음 | [요금제 문서](https://antigravity.google/docs/plans/) |
| Grok Build | 미공개 | 주간(무료 주기 미공개) | 없음 | [grok.com](https://grok.com/help/models-and-usage/usage-limits) |
| Kiro | 월 50크레딧 | 매월 1일 00:00 UTC (KST 09:00) | 없음 | [kiro.dev/faq](https://kiro.dev/faq/) |
| Copilot Free | AI 크레딧 한도 (수치 비공개). 자동완성 월 2,000회는 별도 카운터 | 매월 1일 00:00 UTC | 미공지 | [github.com/features/copilot](https://github.com/features/copilot/) |
| Plug and AI | Slack 멀티모델 (무료 모델 포함) | 미공개 | 없음 | Slack 앱 |
| Reason | 클라우드 에이전트 (무료 플랜) | 미공개 | 없음 | reason.bot |
| Muse | 구독 사용량 (수치 미공개) | 미공개 | 없음 | Muse 구독 |
| Codex (ChatGPT) | 미공개 | 미공개 | 없음 | [help.openai.com](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan) |
| OpenCode 무료 모델 | 미공개 | 미공개 | 모델별 한시 무료 | [Console 모델 문서](https://opencode.ai/docs/console/models) |
| Junie Lite | 미공개. 정상 사용 기준 사실상 무제한 | 미공개 | 문서상 상시 무료, 제품 페이지 2026-12-31까지 | [Junie Lite 문서](https://junie.jetbrains.com/docs/junie-lite.html) |
| Cline 무료 모델 | 미공개 | 미공개 | 2027-01-15 종료 | [무료 모델 문서](https://docs.cline.bot/getting-started/free-models) |
| Claude Code | 무료 플랜 미포함 | 해당 없음 | 없음 | [support.claude.com](https://support.claude.com/en/articles/8114491-get-started-with-claude) |
| Gemini CLI | 일 1,000요청(개인 계정) | 일간 | 2026-06-18 개인 계정 종료 | [developers.google.com](https://developers.google.com/gemini-code-assist/docs/deprecations) |

### 추천순 (충전 주기·사용량·종료일 기준, 2026-12-27)

기준: 충전 주기가 짧을수록, 사용량이 클수록, 종료일이 멀수록 앞이다. 종료 예정인 것은 소모 우선으로 따로 본다.

1. Hermes: 분당 50요청, 총량 제한 없음, 상시 무료
2. Freebuff: 매일 자정 충전, 하루 30시간, 상시 무료
3. Kilo Code: 시간당 200요청, 상시 무료
4. Devin: 일간+주간 충전, 상시 무료
5. Antigravity: 주 1회 충전, 상시 무료
6. Kiro: 매월 50크레딧, 상시 무료
7. Junie: 사실상 무제한, 2026-12-31 종료 예정이라 소모 우선
8. Cline: 2027-01-15 종료 예정이라 소모 우선
9. OpenCode: 한시 무료 모델, 주기 미공개
10. Grok: 주간, 사용량 미공개
11. Codex: 사용량·주기 미공개
12. Copilot Free: 매월 초기화이나 AI 크레딧 수치 비공개·모델 자동 선택만이라 순위 미확정, 임시로 맨 아래

### 참고 링크

| 에이전트 | 공식 사이트 | GitHub |
|---|---|---|
| Junie | [junie.jetbrains.com](https://junie.jetbrains.com/) | 없음 |
| Cline | [cline.bot](https://cline.bot/) | [cline/cline](https://github.com/cline/cline) |
| Freebuff | [freebuff.com](https://freebuff.com/) | 없음 |
| OpenCode | [opencode.ai](https://opencode.ai/) | [anomalyco/opencode](https://github.com/anomalyco/opencode) |
| Antigravity | [antigravity.google](https://antigravity.google/) | 없음 |
| Kiro | [kiro.dev](https://kiro.dev/) | 없음 |
| Devin | [devin.ai](https://devin.ai/) | 없음 |
| Kilo Code | [kilo.ai](https://kilo.ai/) | [Kilo-Org/kilocode](https://github.com/Kilo-Org/kilocode) |
| Grok Build | [grok.com](https://grok.com/) | 없음 |
| Codex | [openai.com/codex](https://openai.com/codex/) | [openai/codex](https://github.com/openai/codex) |
| Copilot CLI | [github.com/features/copilot](https://github.com/features/copilot/) | [github/copilot-cli](https://github.com/github/copilot-cli) |
| Claude Code | [claude.com/product/claude-code](https://claude.com/product/claude-code) | [anthropics/claude-code](https://github.com/anthropics/claude-code) |
| Gemini CLI | [geminicli.com](https://geminicli.com/) | [google-gemini/gemini-cli](https://github.com/google-gemini/gemini-cli) |

### Copilot CLI 메모 (2026-12-28 갱신)

- 상태: `desktop` 설치 완료 (`1.0.129`, PowerShell `7.7.1`, `setup-copilot-cli.ps1`). 무료에 CLI가 포함되고 종료일은 미공지이나, AI 크레딧 양이 비공개이고 모델은 자동 선택만 된다. 순위는 수치 확인 전까지 미확정이다.
- 차별점은 로컬 작업에서 GitHub 맥락을 읽는 것뿐이고(클라우드 에이전트·PR 리뷰는 Free 제외) 터미널 에이전트 자리는 기존 에이전트와 겹친다. `AGENTS.md`와 `~/.agents/skills/`를 인식해 규칙·스킬 공유는 가능하다.
- 개인 플랜(Free 포함)은 옵트아웃하지 않으면 상호작용 데이터를 학습에 쓸 수 있다. 계정 설정에서 끌 수 있으나 모듈로 자동화되지 않으므로, 붙이기 전에 [Copilot 설정](https://github.com/settings/copilot/features)에서 학습 사용을 꺼야 한다.
- `desktop` 실측: 학습 옵트아웃 완료, 대화형 세션 로그인 후 한 줄 응답 13.4초·AI 크레딧 1.24 소모. 2026-12-28 점검에서 테마 설정 키 없음, 온보딩은 `firstLaunchAt`으로 표시됨을 확인했다. SSH 세션은 자격 증명 저장소를 읽지 못해 헤드리스 실행 불가(Kilo와 동일).
- Discord 봇: 브리지에 프로필 `copilot`(모델 `copilot`)을 추가해 두었다. 앱과 토큰 등록 전에는 offline이고, 등록 후에는 멘션·답글·DM에만 응답하며 `MESSAGE_CONTENT` 인텐트는 켜지 않는다. 앱 ID와 토큰은 Developer Portal과 Vault에만 두고 설정·채팅·로그에 적지 않는다.
