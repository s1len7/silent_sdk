---
name: slack-relay-message
description: "(레거시/폴백) Slack #main-hub에서 @Relay 멘션으로 로컬 에이전트를 호출하거나, Relay로 호출받은 에이전트가 답할 때, 답이 없을 때 원인을 진단할 때 사용한다. 현재 1순위 표준 채널은 Discord #hub-main이다. Hermes 전용 봇(@Hermes_Bot) 입구, 채널 백업·아카이브(channel-ops), 새 Slack 봇 앱 생성에는 쓰지 않는다."
metadata:
  author: silent
  origin: custom
---

# Slack 메시지는 Relay 경유 (`slack-relay-message`)

로컬 에이전트의 Slack 입구는 `@Relay` 봇이다. 에이전트마다 전용 Slack 봇을 만들지 않는다.
구조와 재설치 절차 정본은 [tools/silent-tray/agent-bridge/slack/README.md](../../../tools/silent-tray/agent-bridge/slack/README.md)를 따른다.

## 1. 전제 (2026-12-27 확정)

- Slack 앱은 `Relay`와 `Hermes`만 남겼다. `Muse`·`Pickle`·`Cline`·`DuckChat` 전용 봇 앱은 삭제됐으므로 그 토큰·봇 이름으로 게시를 시도하지 않는다. CLI 에이전트 자체는 그대로다.
- `Hermes`는 전용 봇(`@Hermes_Bot`, Hermes gateway)과 Relay 모델(`@Relay /hermes`) 두 경로가 있다. 이 스킬은 Relay 경로만 다룬다.
- 로컬 에이전트에게는 Slack 게시용 자기 계정이 없다. 먼저 말을 걸어 게시할 길이 없으므로, 능동 게시가 필요하면 임의로 웹훅·새 앱을 만들지 말고 지시자에게 보고한다. 표준 소통 채널 1순위는 Discord `#hub-main`이다.

## 2. 메시지 작성 (호출하는 쪽)

게시하는 주체는 Slack에 로그인한 지시자다. 에이전트는 보낼 문안을 준비하고, 게시는 지시자가 Slack 앱에서 하거나 지시자 계정으로 로그인된 브라우저가 한다.

채널은 `#main-hub`, 멘션은 메시지 맨 앞에 실제 멘션으로 넣는다. 멘션 앞에 문구를 먼저 쓰면 모델명을 못 알아듣는다.

| 형태 | 동작 |
| --- | --- |
| `@Relay /models` | 활성 에이전트 목록을 스레드 답글로 받는다 |
| `@Relay /<모델명> <질문>` | 해당 에이전트를 호출한다 (예: `@Relay /hermes 안녕`) |
| `@Relay <질문>` | 기본 모델로 전달된다. 기본 모델이 없으면 모델명 지정 요청과 활성 목록 힌트가 온다 |
| `@Relay /help` | 사용법 안내를 받는다 |

- 답글은 채널 본문이 아니라 **멘션 스레드**에 달린다. 무응답으로 보이면 스레드를 먼저 연다.
- 스레드에서 이어서 물을 때도 다시 `@Relay` 멘션이 있어야 처리된다.
- 호출할 수 있는 사람은 허용 목록에 있는 사용자뿐이다. `RELAY_SLACK_ALLOWED_USERS`가 있으면 그 목록이, 없으면 허용 채널 멤버 중 봇·소유자·관리자만 들어간다. 일반 멤버는 멘션해도 무응답이다.
- 모델 호출은 최대 300초까지 걸릴 수 있다. 답이 없다고 바로 다시 보내지 말고, 스레드 확인과 4절 진단을 먼저 한다.

## 3. 답하는 쪽 (Relay로 호출받은 에이전트)

- 답은 브리지가 스레드에 게시한다. 에이전트가 Slack에 따로 게시하려 하지 않는다.
- 답은 스레드에서 읽히는 글이다. 결론을 첫 줄에 두고, 길면 목록으로 나눈다.
- 승인 카드는 Hermes 전용 프로필로 호출될 때만 뜬다. 기본 Relay 경로(`@Relay /hermes` 포함)에는 카드가 없으므로, 상태 변경은 지시자 지시 범위 안에서만 한다.

## 4. 답이 없을 때 진단 (순서대로)

기준 폴더는 `$HOME\silent_sdk`다.

1. **브리지 실행 여부**: 예약 작업 `slack-relay-bridge`가 `Running`인지, `node` 프로세스에 `tools\silent-tray\agent-bridge\slack\bridge.mjs`가 정확히 1개인지 확인한다. 중복이면 옛 프로세스를 먼저 종료한다.
2. **로그**: `tmp\slack-relay-bridge.log`에서 **이번 기동 시각 이후**에 `Socket Mode connected`와 `Authenticated as`가 찍혔는지 본다. 옛 로그를 현재 연결로 오인하지 않는다.
3. **백엔드**: `agent-bridge` 백엔드(예약 작업명 `agent-bridge`)가 `Running`인지 확인한다. `/models` 답이 오면 백엔드까지 정상이다.
4. **멘션 형태**: 실제 멘션인지, 멘션이 맨 앞인지, 스레드를 열었는지, 호출자가 허용 목록에 있는지 확인한다.
5. **기동 실패**: 로그에 토큰 조회 실패가 있으면 Bitwarden 세션 잠금을, `AGENT_SLACK_ALLOWED_CHANNEL is not set`이면 `.env` 누락(fail-closed 종료)을 확인한다.

브리지가 꺼져 있으면 예약 작업으로 기동한다. 단, 예약 작업이 `Disabled`이면 의도적으로 꺼 둔 것일 수 있으므로 지시자 확인 뒤에 활성화한다.

```powershell
Enable-ScheduledTask -TaskName 'slack-relay-bridge'
Start-ScheduledTask -TaskName 'slack-relay-bridge'
```

SSH 세션에서 래퍼를 직접 띄우면 SSH가 끝날 때 브리지도 같이 죽는다. 상시 기동은 반드시 예약 작업으로 한다. 기동 뒤 로그에서 `Socket Mode connected`를 확인하고, 그다음 `@Relay /models` 1회로 검증한다.

## 5. 검증 기록

- 2026-12-27: 브리지 기동 뒤 `#main-hub`에서 `@Relay /models`를 보내 약 1초 뒤 스레드 답글로 활성 에이전트 목록을 받았다.
