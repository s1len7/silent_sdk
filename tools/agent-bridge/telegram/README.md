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
| `TELEGRAM_LOG` | 수신 로그 경로(기본 `tools/agent-bridge/telegram/state/messages.jsonl`) |
| `TELEGRAM_SENT_LOG` | 발신 `message_id` 기록 경로(기본 `tools/agent-bridge/telegram/state/sent.jsonl`, `--cleanup`용) |

로드 우선순위(키별): **① Bitwarden(`bw get item <변수명>`) → ② `.env` 파일 → ③ `os.environ`**.

답장 핸들러는 같은 폴더의 `handler.sh`가 정본입니다. 수신 본문을 Reason Network 에이전트에게 넘기고 답장을 stdout으로 돌려줍니다. 대상은 인자로 지정합니다.

```text
TELEGRAM_HANDLER_CMD=/home/<user>/silent_sdk/tools/agent-bridge/telegram/handler.sh <user>/<agent>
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
