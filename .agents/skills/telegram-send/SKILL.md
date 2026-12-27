---
name: telegram-send
description: 텔레그램 알림 보내기(송신 전용) 절차. desktop·silent-oracle-1 등 모든 장비·에이전트(opencode 포함)가 지시자에게 텔레그램 메시지를 보낼 때 따른다. 수신(폴링)은 이 스킬 범위 밖이다.
metadata:
  author: silent
  origin: custom
---

# `telegram-send`

지시자에게 텔레그램으로 알림·보고를 보낼 때 쓴다. 송신 전용이며, 답장을 받는 기능은 없다.

## 1. 보내는 방법 (장비별)

메시지 형식은 `[장비][에이전트] 내용`으로 통일한다. 예: `[silent-oracle-1][opencode] 작업 끝났습니다.`

| 장비 | 명령 |
| --- | --- |
| desktop (Windows) | `powershell -NoProfile -File devices\desktop\scripts\notify-telegram.ps1 -Text "내용" -Agent <에이전트명>` (저장소 루트에서 실행) |
| silent-oracle-1 (Linux) | `python3 ~/silent_sdk/tools/telegram-bridge/telegram_bridge.py --send "[silent-oracle-1][<에이전트명>] 내용" --env-file ~/.telegram-notify --sent-log ~/sent.jsonl` |
| 그 밖의 Linux | `bash devices/generic-ubuntu/scripts/notify_telegram.sh "내용" <에이전트명>` |
| imac (macOS) | `bash devices/imac-27-2019/scripts/notify_telegram.sh "내용" <에이전트명>` |

- desktop·generic 스크립트는 `[장비][에이전트]` 접두사를 자동으로 붙인다. Oracle 브리지 명령은 접두사를 본문에 직접 넣는다.
- 4,096자를 넘으면 잘린다. 긴 보고는 요약만 보내고 본문은 원래 채널에 둔다.

## 2. 자격 증명

- 통일 변수명: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.
- 로드 순서: Bitwarden(`bw`, 같은 이름 아이템) → `.env` 파일 → 환경변수. 장비 스크립트의 폴백 경로는 환경변수를 읽지 않으므로, `.env`가 없으면 Bitwarden이 있어야 한다.
- desktop은 Vaultwarden에서 읽는다. silent-oracle-1은 권한 600 파일 `~/.telegram-notify`를 쓴다 (무인 장비에 볼트 열쇠를 두지 않기 위해서다).
- 토큰·채팅 ID를 채팅·코드·로그·커밋에 출력하지 않는다.

## 3. 금지·주의

- `getUpdates` 폴링을 여기서 시작하지 않는다. 같은 봇 토큰으로 폴링이 겹치면 HTTP 409 충돌이 나고, 수신은 별도 서비스 1곳에서만 돌린다.
- desktop·generic 스크립트는 전송 실패 시 경고만 남기고 종료 코드 0을 돌려준다. Oracle 브리지 직접 호출은 실패 시 종료 코드 1이므로, 호출자가 그 코드로 작업 전체를 실패 처리하지 않게 한다. 어느 쪽이든 실패 사실만 함께 알린다.
- Oracle 명령은 `--sent-log`를 지정하지 않으면 실행한 폴더에 `sent.jsonl`을 만든다. 저장소 안에서 실행할 때는 위처럼 홈 경로를 지정한다.
- 시험 전송 전에는 착수 보고를 먼저 한다.
