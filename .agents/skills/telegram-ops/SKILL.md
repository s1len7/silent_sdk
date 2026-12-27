---
name: telegram-ops
description: tools/telegram-bridge로 텔레그램 메시지 전송·수정·청소·고정·리액션·파일 전송·명령 메뉴를 다룰 때
metadata:
  author: silent
  origin: custom
---

# `telegram-ops`

공용 단일 소스 [`tools/telegram-bridge/telegram_bridge.py`](../../../tools/telegram-bridge/README.md) 사용 절차다. (규칙 정본: [verification-and-security.md §5](../../rules/verification-and-security.md#5-비밀값-로드-표준-및-단일-폴러-원칙))

## 사전 경계

- **단일 폴러**: 인자 없는 폴링(`getUpdates`)은 `silent-oracle-1`의 `telegram-bridge.service` **1곳**에서만 실행한다.
- **`OpenClaw` 분리**: 자체 게이트웨이가 봇을 직접 점유하므로 별도 봇 토큰으로 유지한다.
- **비밀값 순서**: ① Bitwarden(`TELEGRAM_BOT_TOKEN` · `TELEGRAM_CHAT_ID` · `TELEGRAM_ALLOW_CHAT_IDS`) → ② `.env` → ③ OS env. 토큰 값은 출력하지 않는다.

## 주요 명령 (순수 stdlib, 실행 시 0토큰)

| 명령 | 용도 |
| --- | --- |
| `--send "내용" [--silent] [--reply-to ID]` | 텍스트 전송 (`sent.jsonl`에 `message_id` 기록) |
| `--edit ID "새 내용"` | 기존 메시지 수정(상태판 덮어쓰기) |
| `--delete ID` / `--cleanup` | 48시간 이내 단건 삭제 / `sent.jsonl` 100개 단위 일괄 삭제 |
| `--pin ID [--silent]` / `--unpin ID\|all` | 메시지 고정 / 해제 |
| `--react ID "👀"` | 이모지 리액션(빈 문자열 해제) |
| `--typing [ACTION]` | 상단 활동 표시(`sendChatAction`) |
| `--file PATH` / `--photo PATH` | 파일·사진 전송 (`--caption` 선택) |
| `--commands "cmd:desc,..."` | `/` 메뉴 명령 등록(JSON 파일 지원) |

공통 옵션: `--chat-id ID`, `--env-file PATH`, `--sent-log PATH`.

## 한계 (방 청소)

- 텔레그램 Bot API는 히스토리 조회 API가 없고 48시간 초과 메시지는 삭제할 수 없다.
- `--cleanup`은 `sent.jsonl`에 기록된 최근 48시간 이내 메시지만 삭제한다. 이미 쌓인 옛 메시지는 앱에서 기록 삭제로 정리한다.
