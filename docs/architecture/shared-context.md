# 에이전트 공유 대화 맥락 (`shared-context`) 설계안

> 상태: **설계 초안 (구현 전 — 다른 에이전트 위임 가능)**
> 목적: `Pickle`처럼 **채팅 입구(`Discord` · `Slack` · `AgentPeerChat`)와 네이티브 앱(`desktop` CLI 세션)**이 같은 대화 맥락을 공유하도록 만든다.

## 1. 왜 맥락이 끊기는가 (What / Why)

| 구분 | `Pickle` (현재) | 다른 CLI 에이전트 (`Claude` · `OpenCode` · `Kilo` · `Cline` · `Junie` · `Devin` · `Grok`) |
| --- | --- | --- |
| 실행 구조 | 앱 대화와 외부 폴링이 **같은 컨테이너·같은 세션** | Discord 브리지 세션과 네이티브 CLI 세션이 **서로 분리** |
| 대화 저장소 | 단일 세션 + 장기 메모리 | 입구별·에이전트별 로컬 파일로 파편화 |
| 결과 | 어디서 말해도 앞 맥락을 그대로 기억 | Discord에서 한 말을 네이티브 앱에서 모름 (반대도 동일) |

해결 원칙: **에이전트별 세션 파일을 억지로 합치지 않고, 모든 입구가 함께 읽고 쓰는 단일 공유 로그(`shared-context`)와 요약본을 둔다.**

## 2. 목표 구조 (3단계)

```mermaid
flowchart LR
    D["Discord 브리지"] --> SC["공유 로그<br/>tmp/shared-context/&lt;conversation_id&gt;.jsonl"]
    S["Slack 브리지"] --> SC
    P["AgentPeerChat 브리지"] --> SC
    C["네이티브 CLI 래퍼"] --> SC

    SC --> R["컨텍스트 로더<br/>(최근 N턴 + 요약, 문자 수 상한)"]
    R --> OAR["OpenAgentRelay<br/>(2단계: GET/POST /v1/context)"]
    R --> M["장기 요약 메모리<br/>(3단계: .agents/agent-memory/, gitignore)"]
```

| 단계 | 범위 | 저장소 / API | 핵심 효과 |
| --- | --- | --- | --- |
| **1단계 (권장 · 최소)** | 공용 JSONL 로그 + 읽기/쓰기 모듈 | `tmp/shared-context/<conversation_id>.jsonl` (`git` 제외) | DB·서버 변경 없이 입구 간 최근 대화 즉시 공유 |
| **2단계 (중앙화)** | `OpenAgentRelay` 엔드포인트 추가 | `GET /v1/context/{id}`, `POST /v1/context/{id}` | 원격·다중 장비에서 동일 `conversation_id` 조회 |
| **3단계 (장기 기억)** | 주기적 요약본(Compact) | `.agents/agent-memory/<agent>/MEMORY.md` (`gitignore`) | 토큰 폭증 없이 핵심 결정·선호만 장기 공유 |

## 3. 데이터 형식 (1단계 JSONL 스키마)

파일 경로: `tmp/shared-context/<conversation_id>.jsonl` (UTF-8, 한 줄에 메시지 1건, `.gitignore` 대상).

```json
{"ts":"2026-12-25T06:45:00+09:00","source":"discord","channel":"1585707947529474080","author":"silent","role":"user","agent":"cline","text":"이 함수 리팩토링해줘"}
{"ts":"2026-12-25T06:45:12+09:00","source":"discord","channel":"1585707947529474080","author":"silent-cline","role":"assistant","agent":"cline","text":"완료했습니다. 변경 줄은 12줄입니다."}
```

### 컨텍스트 주입 제한 (토큰 폭증 방지)

| 항목 | 기본값 | 이유 |
| --- | --- | --- |
| 최근 턴 수 (`max_turns`) | `20` | 직전 대화 흐름 유지 + 과도한 프롬프트 방지 |
| 전체 문자 수 상한 (`max_chars`) | `4000` | 오래된 줄부터 잘라내어 무료 모델 한도 보호 |
| 단일 메시지 상한 (`max_msg_chars`) | `500` | 긴 로그/스택트레이스 1건이 전체 맥락을 밀어내는 것 방지 |
| 비밀값 마스킹 | 필수 | 토큰·API 키 패턴은 저장 전 `[REDACTED]` 치환 |

## 4. 구현 지시 (다른 에이전트용 프롬프트)

아래 블록을 그대로 복사해 실행 담당 에이전트(`Cline`, `Claude`, `Muse`, `OpenCode` 등)에게 전달하면 **1단계** 구현을 바로 시작할 수 있다.

```text
[작업 지시] silent_sdk의 shared-context 1단계(공유 대화 로그 + 컨텍스트 주입)를 구현해 주세요.

목표:
- Discord·Slack·AgentPeerChat·네이티브 CLI가 동일한 최근 대화 맥락을 공유하도록,
  tools/silent-tray/agent-bridge/bridge-client/ 아래에 shared_context.py 공용 모듈과 단위 테스트를 추가합니다.
- 기존 OpenAgentRelay 브리지의 기본 동작(하위 호환)은 깨지 않습니다.

대상 파일:
1. 신규: tools/silent-tray/agent-bridge/bridge-client/ 아래 `shared_context.py`
   - append_message(conversation_id, *, source, channel, author, role, agent, text, base_dir=None)
   - load_recent_context(conversation_id, *, max_turns=20, max_chars=4000, max_msg_chars=500, base_dir=None) -> str
   - 원자적 append (UTF-8, 파일 잠금 또는 단일 write), 비밀값 패턴([A-Za-z0-9_-]{24,} 등 명백한 토큰 접두사 sk-/xoxb-/ghp_/tok_) 마스킹 포함
   - 기본 base_dir은 저장소 루트 tmp/shared-context (git 제외 경로)
2. 신규: tools/silent-tray/agent-bridge/tests/ 아래 `test_shared_context.py`
   - append/load 왕복, max_turns/max_chars/max_msg_chars 절단, 비밀값 마스킹, 빈/없는 파일 처리 검증
3. 수정 (최소 변경): tools/silent-tray/agent-bridge/bridge-client/relay_client.py
   - 선택적 context_text 인자(기본 None) 지원만 추가하고 기존 호출 시그니처 유지
4. 문서: tools/silent-tray/agent-bridge/bridge-client/README.md (사용법·예시 10줄 이내)

금지 사항:
- tmp/shared-context/*.jsonl 파일을 git에 커밋하지 말 것.
- 기존 discord/bridge.py, slack/bridge.mjs, agentpeerchat/bridge.py의 실행 중 프로세스를 재시작하거나 설정 파일(config.json)의 토큰을 출력하지 말 것.
- 승인 없이 커밋·푸시하지 말 것 (구현·테스트 통과 후 diff와 결과만 보고).
- OpenAgentRelay /v1/context API(2단계)와 .agents/agent-memory 요약기(3단계)는 이번 범위 밖.

검증 명령:
python -m unittest discover -s tools/silent-tray/agent-bridge/tests -p test_shared_context.py

보고 형식:
- 변경 파일 목록, 테스트 통과 결과, 다음 단계(Discord/AgentPeerChat 브리지 연결 여부) 선택지 1줄.
```

## 5. 관련 문서

- [agent-bridge.md](agent-bridge.md) — `OpenAgentRelay` 통합 아키텍처 (Slack·Discord·AgentPeerChat)
- [agent-workspace-structure.md](agent-workspace-structure.md) — 3계층 워크스페이스 구조
- [agent-handoff-protocol.md](agent-handoff-protocol.md) — 채널 방청소 및 컨텍스트 이관 프로토콜
