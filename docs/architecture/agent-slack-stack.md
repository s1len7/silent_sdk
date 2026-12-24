# Slack 에이전트 스택 구조

Slack에서 여러 CLI 에이전트를 부르는 구조는 공통 부분과 에이전트 전용
부분으로 나눕니다. 공통 포트는 하나로 붙이고, 에이전트마다 다른 소스만
따로 뺍니다.

## Layered Architecture Diagram

```mermaid
flowchart TB
    S["Slack 채널 · 멘션<br/>(@Relay /모델명 질문 · 전용 봇 멘션)"]
    SR["공통 포트: slack-relay<br/>(Socket Mode · 채널/사용자 검사 · 스레드 답글 · 오류 형식)"]
    OAR["공통 미들웨어: OpenAgentRelay<br/>(어댑터 등록 · 모델 라우팅 · 동시 실행 제한 · 사용량 기록)"]
    A1["Cline 어댑터 (전용)"]
    A2["Junie 어댑터 (전용)"]
    A3["Kilo 어댑터 (전용)"]
    C1["Cline CLI"]
    C2["Junie CLI"]
    C3["Kilo CLI"]

    S --> SR --> OAR
    OAR --> A1 --> C1
    OAR --> A2 --> C2
    OAR --> A3 --> C3
```

| 층 | 위치 | 공통/전용 | 핵심 역할 |
| --- | --- | --- | --- |
| Slack 채널·멘션 | Slack 워크스페이스 | 공통 입구 | `@Relay /<모델명> <질문>` 및 전용 봇 멘션 |
| 공통 포트 `slack-relay` | `tools/open-agent-relay/slack/` | 공통 | Socket Mode 수신, 허용 검사, 스레드 답글, 오류 형식 (프로필은 설정값으로만 구분) |
| 공통 미들웨어 `OpenAgentRelay` | `tools/open-agent-relay/` | 공통 | 어댑터 등록, 모델 라우팅, 동시 실행 제한, 사용량 기록 |
| 에이전트 어댑터 | `OpenAgentRelay` 내부 | 전용 | CLI별 실행 인자, 출력 형식, 최종 답변 추출 |
| CLI 본체 | 각 장비 로컬 | 전용 | 실제 작업 수행 |

## 층별 역할

- Slack 채널·멘션: 사람이 에이전트를 부르는 입구입니다. 기본 봇
  `@Relay`의 `/<모델명> <질문>` 형식과, 전용 봇 멘션을 함께 씁니다.
- 공통 포트 `slack-relay`(`tools/open-agent-relay/slack/`): Slack Socket Mode
  수신, 허용 채널·사용자 검사, 스레드 답글, 오류 답글 형식을 공통으로
  맡습니다. 봇 이름과 기본 모델 같은 봇별 차이는 코드 복제가 아니라
  프로필 설정값으로 구분합니다. 토큰 값은 코드와 문서에 적지 않고
  볼트에서 읽습니다.
- 공통 미들웨어 `OpenAgentRelay`(`tools/open-agent-relay/`): 등록된
  어댑터 목록과 모델 이름으로 요청을 라우팅합니다. 동시 실행 제한과
  사용량 기록도 이 층에서 공통으로 처리합니다.
- 에이전트 어댑터: CLI마다 다른 실행 인자, 출력 형식, 최종 답변 추출
  방식만 전용 소스로 분리합니다. 새 에이전트를 붙일 때는 공통 포트를
  복제하지 않고 어댑터 등록만 추가합니다.
- CLI: 실제 작업을 수행하는 에이전트 본체입니다.

## 원칙

- 공통 기능(수신, 인증 검사, 답글, 오류 형식, 라우팅)은 한곳에만 둡니다.
- 에이전트 전용 차이는 어댑터와 프로필 설정값으로만 표현합니다.
- 같은 Slack 토큰으로 두 프로세스가 동시에 수신하면 멘션마다 중복
  응답하므로, 전용 봇을 공통 포트로 옮길 때는 옛 프로세스를 먼저
  멈추고 전환합니다. Hermes처럼 자체 gateway가 멘션을 받는 에이전트는
  전용 프로필을 가동하지 않고 Relay 모델 호출로만 붙입니다.

## 관련 문서

- [agent-profiles.md](agent-profiles.md) — 에이전트 역할 및 프로필
- [agent-protocol.md](agent-protocol.md) — 에이전트 간 협업 규칙
- [tools/open-agent-relay/slack/README.md](../../tools/open-agent-relay/slack/README.md) — 공통 포트 실행·재설치 절차
- [tools/open-agent-relay/README.md](../../tools/open-agent-relay/README.md) — 공통 미들웨어 어댑터 등록
