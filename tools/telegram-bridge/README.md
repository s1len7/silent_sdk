# telegram-bridge

저장소의 공용 텔레그램 봇 단일 소스(Python 표준 라이브러리 전용)입니다.

- **송신(`--send`)**: 여러 장비·스크립트에서 동시에 호출해도 안전합니다.
- **송수신(폴링, `getUpdates`)**: 같은 봇 토큰으로 `getUpdates`를 중복 호출하면 HTTP 409 충돌이 나므로, **`silent-oracle-1`의 `telegram-bridge.service` 1곳에서만** 실행합니다.
- **예외**: `OpenClaw`는 자체 게이트웨이가 봇을 직접 물고 도는 구조이므로 별도 봇 토큰으로 분리 관리합니다.

## 환경변수 및 로드 우선순위

모든 장비에서 아래 통일된 변수명을 사용합니다.

| 변수명 | 용도 |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | 봇 토큰 (필수) |
| `TELEGRAM_CHAT_ID` | `--send` 기본 수신 채팅 ID |
| `TELEGRAM_ALLOW_CHAT_IDS` | 폴링 수신 허용 채팅 ID 목록(쉼표 구분) |
| `TELEGRAM_HANDLER_CMD` | 수신 시 실행할 명령(본문은 stdin, 답장은 stdout) |
| `TELEGRAM_LOG` | 수신 로그 경로(기본 `./messages.jsonl`) |

로드 우선순위(키별 개별 판정):
1. **Bitwarden CLI (`bw`)**: `bw`와 `BW_SESSION`이 사용 가능하면 **환경변수명과 동일한 이름의 아이템**(`login.password` 우선, 없으면 `notes`)에서 읽습니다.
2. **`.env` 파일**: `--env-file`, `TELEGRAM_ENV_FILE`, `./.env` 순서로 찾은 파일에서 읽습니다.
3. **프로세스 환경변수 (`os.environ`)**: 위 두 곳에서 못 찾았을 때 마지막으로 사용합니다.

## 실행

단방향 송신:

```bash
python3 tools/telegram-bridge/telegram_bridge.py --send "hello"
python3 tools/telegram-bridge/telegram_bridge.py --send "hello" --env-file /path/to/.env
```

양방향 송수신(단 1곳, 예: `silent-oracle-1` systemd 사용자 서비스):

```bash
python3 tools/telegram-bridge/telegram_bridge.py
```

서비스 파일은 `telegram-bridge.service`를 사용합니다.
