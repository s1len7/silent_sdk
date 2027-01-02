# agent-bridge/telegram (텔레그램 층)

저장소의 공용 텔레그램 봇 단일 소스(Python 표준 라이브러리 전용)입니다.

- **송신·관리 명령**: 여러 장비·스크립트에서 동시에 호출해도 안전합니다.
- **송수신(폴링, `getUpdates`)**: HTTP 409 충돌을 막기 위해 **`silent-oracle-1`의 `telegram-bridge.service` 1곳에서만** 실행합니다.
- **예외**: `OpenClaw`는 자체 게이트웨이 구조이므로 별도 봇 토큰으로 분리 관리합니다.

## 환경변수 및 로드 우선순위

| 변수명 | 용도 |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | 봇 토큰 (필수) |
| `TELEGRAM_CHAT_ID` | 기본 수신 채팅 ID |
| `TELEGRAM_ALLOW_CHAT_IDS` | 폴링 수신 허용 채팅 ID 목록(쉼표 구분) |
| `TELEGRAM_HANDLER_CMD` | 수신 시 실행할 명령(본문 stdin, 답장 stdout) |
| `TELEGRAM_LOG` | 수신 로그 경로(기본 `tools/silent-hub/agent-bridge/telegram/state/messages.jsonl`) |
| `TELEGRAM_SENT_LOG` | 발신 `message_id` 기록 경로(기본 `tools/silent-hub/agent-bridge/telegram/state/sent.jsonl`, `--cleanup`용) |

로드 우선순위(키별): **① Bitwarden(`bw get item <변수명>`) → ② `.env` 파일 → ③ `os.environ`**.

`messages.jsonl`·`sent.jsonl` JSONL 로그는 공용 `silent-log` 상한(1 MB × 3개 보관, 회전본 14일)으로 회전한다.

답장 핸들러는 같은 폴더의 `handler.sh`가 정본입니다. 수신 본문을 Reason Network 에이전트에게 넘기고 답장을 stdout으로 돌려줍니다. 대상은 인자로 지정합니다.

```text
TELEGRAM_HANDLER_CMD=/home/<user>/silent_sdk/tools/silent-hub/agent-bridge/telegram/handler.sh <user>/<agent>
```

## 명령어

| 명령 | 설명 |
| --- | --- |
| `(인자 없음)` | 양방향 폴링(`getUpdates`, `silent-oracle-1` 1곳 전용) |
| `--send "내용" [--silent] [--reply-to ID]` | 텍스트 전송 (`sent.jsonl` 자동 기록) |
| `--edit ID "새 내용"` | 기존 메시지 수정(상태판 덮어쓰기) |
| `--delete ID` | 메시지 1건 삭제(48시간 이내) |
| `--cleanup` | `sent.jsonl`의 48시간 이내 메시지 100개 단위 일괄 삭제 |
| `--pin ID [--silent]` / `--unpin ID\|all` | 메시지 고정 / 해제 |
| `--react ID "👀"` | 이모지 리액션 설정(빈 문자열로 해제) |
| `--typing [ACTION]` | 상단 활동 표시(`sendChatAction`, 기본 `typing`) |
| `--file PATH [--caption "설명"]` | 파일 전송(`sendDocument`, `sent.jsonl` 기록) |
| `--photo PATH [--caption "설명"]` | 사진 전송(`sendPhoto`, `sent.jsonl` 기록) |
| `--commands "status:상태,cleanup:청소"` | `/` 메뉴 명령 등록(JSON 파일 경로도 가능) |

공통 옵션: `--chat-id ID`, `--env-file PATH`, `--sent-log PATH`.

> 텔레그램 Bot API는 히스토리 조회 API가 없고 48시간 지난 메시지는 삭제할 수 없습니다. `--cleanup`은 `sent.jsonl`에 기록된 최근 48시간 이내 메시지만 지웁니다.

## 어댑터 검토 (2026-12-28)

텔레그램 층이 agent-bridge 어댑터로서 기술적으로 가능하고 범용성이 충분한지 검토한 기록이다.
구현 지시가 아니라 후속 작업 판단 자료이며, 필요할 때 이 절을 근거로 작업한다.

### 결론과 현재 구조

핵심 송수신 코드는 이미 이 폴더에 구현돼 상시 장비에서 운영 중이다.
다른 채팅방 층(Slack·Discord·AgentPeerChat·Reason)과 동급(모델 라우팅·세션 분리·명령 파싱 기준)이 되려면 아래 보완 3가지가 필요하다.
승인(approvals)·스트리밍·첨부 수신은 그 기준에 포함하지 않았으며 별도 검토 대상이다.

```text
텔레그램 메시지
→ 상시 장비의 telegram-bridge가 getUpdates 폴링으로 수신
→ TELEGRAM_HANDLER_CMD 명령 실행 (본문 stdin, 답장 stdout)
→ handler.sh <대상>이 Reason Network로 에이전트에게 전달
→ 답장을 sendMessage로 텔레그램에 직접 전송
```

- 텔레그램으로 보내는 전송 자체는 Reason Network를 거치지 않는다. 각 장비가 `api.telegram.org`의 `sendMessage`를 직접 호출하고, Reason 경유 구간은 수신 메시지를 에이전트에게 넘기는 부분뿐이다.
- Muse는 공식 연결로는 텔레그램을 직접 받지 못한다(2026-12-28 기준 Muse 환경). 메신저 연결은 WhatsApp만 제공되고 텔레그램 커넥터가 없으며, Muse VM은 인바운드 연결을 받지 않아 웹훅도 불가능하다.
- 커스텀 커넥터로 Muse VM이 직접 폴링하는 것은 기술적으로 가능하다. Discord 봇 커넥터가 토큰 등록 + 주기 폴링으로 에이전트를 깨우는 방식으로 동작 중이고, 텔레그램 토큰의 URL 경로 방식도 커스텀 커넥터가 지원한다. 단, Discord는 채널 히스토리를 다시 읽는 방식이고 텔레그램 `getUpdates`는 offset으로 소비·확인하는 방식이라 중복·누락 동작이 다르므로 offset 영속화가 전제다. 폴러를 옮겨야 하고 즉시 답장 대신 폴링 주기만큼 늦어질 수 있다.

### 이미 범용인 부분

1. 답장 처리가 `TELEGRAM_HANDLER_CMD` 명령 하나로 분리돼 있어, 대상 에이전트를 바꿔도 텔레그램 코드는 그대로다. 현재 `handler.sh`는 Reason 경유 프리셋이며 대상은 인자로 받는다.
2. Python 표준 라이브러리만 쓰고 폴링 방식이라 공개 URL이나 인바운드 포트가 필요 없다. Slack(Socket Mode)·Discord(Gateway)도 아웃바운드 연결이라 이 점은 동등하고, 텔레그램의 우위는 봇 생성 절차가 단순하고 워크스페이스 앱 한도가 없다는 쪽이다.
3. 송신 쪽은 전송·수정·삭제·고정·리액션·파일·사진·명령 메뉴를 갖췄고, 긴 답장은 4096자 단위로 자동 분할한다.
4. 허용 채팅 목록이 비면 폴링을 거부하는 안전장치가 있다.
5. 토큰 로드는 Bitwarden → `.env` → 환경변수 순이며, Bitwarden이 없어도 동작하므로 특정 비밀값 저장소에 묶이지 않는다.

### 보완 3가지 (후속 작업 후보)

1. **middleware 직접 연동**: 다른 층은 desktop middleware API(OpenAI 호환)를 직접 호출해 모델 라우팅을 한다. 텔레그램만 별도 장비에 떨어져 있어 핸들러 경유이며, middleware가 `127.0.0.1` 전용이라 원격에서 직접 호출할 수 없다. 같은 장비면 HTTP, 원격이면 Reason이나 터널을 고르는 핸들러 프리셋이 있어야 층 간 대칭이 맞는다. 단, `127.0.0.1` 전용은 보안 설계이므로 터널 프리셋은 그 경계를 우회하는 것이다. 인증 토큰을 어느 장비까지 공유할지 범위를 함께 정해야 한다.
2. **핸들러 메타데이터와 명령 파싱**: 핸들러에는 본문만 전달되고 `chat_id`·보낸 사람·메시지 ID가 넘어가지 않는다. 그룹 `chat_id`를 허용 목록에 넣으면 수신 자체는 되지만 보낸 사람 구분과 대화 세션 분리가 안 되고, 그룹에서는 봇 privacy mode 때문에 멘션·명령만 보이는 제약도 있다. 다른 층에 있는 명령 파싱(`/models`, 에이전트 지정)도 없다. 메타데이터 전달 방식(환경변수 또는 JSON stdin, 기존 핸들러 하위호환 유지)을 정해야 한다.
3. **운영 견고성**: 핸들러가 동기 실행이라 긴 답장 동안 다음 메시지가 대기한다(브리지 타임아웃 300초, 현재 `handler.sh` 기본값 240초로 핸들러 교체 시 달라진다). `getUpdates` offset이 메모리에만 있어 재시작 시 최근 메시지를 다시 처리할 수 있다. 수신은 텍스트만 받고 사진·파일·음성은 무시하며, 수신 중 typing 표시를 폴링 경로에서 쓰지 않는다.

### 보안과 제약

- 허용 채팅의 메시지가 도구 실행 가능한 에이전트로 직행하는 구조다. 개인 채팅만 허용하면 위험이 낮지만, 그룹 채팅을 허용하면 다른 참여자의 메시지가 곧 에이전트 지시가 되므로 프롬프트 인젝션과 권한 범위를 함께 검토해야 한다. 범용 배포 시 허용 목록 기본 닫힘과 보낸 사람 구분(보완 2번)이 전제다.
- 봇 1개에 폴러는 1곳만 가능하다. 2곳에서 폴링하면 HTTP 409 충돌이 난다.
- 현재 형태는 "범용 송수신 + 고정 대상 핸들러" 수준이다. 봇 생성이 쉽고 무료이며 워크스페이스 앱 한도가 없어(계정당 봇 20개 한도는 있다), 범용 배포 관점에서는 오히려 Slack보다 유리하다.
